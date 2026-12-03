from typing import Literal, Optional
from typing_extensions import TypedDict
from pydantic import BaseModel, Field
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt
from tools import llm, calculate_order_totals, save_order


# ---------------------------------------------------------------------------
# Pydantic model – the hand-off "baton" between Sales and Operations
# ---------------------------------------------------------------------------
class StationeryOrder(BaseModel):
    """A structured order extracted from a BrightPage Stationery customer's message."""
    customer_name: str = Field(description="Customer's name")
    item: Literal[
        "spiral notebook (200 pgs)",
        "a4 copier paper ream (500 sheets)",
        "gel pen pack (10 pens, blue/black)",
        "pastel highlighter set (6 colors)",
        "heavy-duty stapler + pins",
        "sticky notes pack (400 sheets)",
        "geometry box set",
        "whiteboard marker set (4 colors)",
        "permanent marker (black)",
        "clear file folder (pack of 5)",
    ] = Field(description="Exact matching item from the BrightPage Stationery catalogue")
    qty: int = Field(description="Quantity ordered", ge=1)
    delivery_type: Literal["home_delivery", "store_pickup"] = Field(
        description="Whether the customer wants home_delivery or store_pickup"
    )
    delivery_date: str = Field(description="Requested delivery or pickup date as the customer said it")
    notes: Optional[str] = Field(default=None, description="Optional delivery or packing notes")


# ---------------------------------------------------------------------------
# Shared state – keys filled in progressively by each node
# ---------------------------------------------------------------------------
class BrightPageState(TypedDict, total=False):
    message:  str    # raw customer message
    order:    dict   # written by sales (Pydantic + pricing totals)
    approved: bool   # written by owner_approval
    reply:    str    # written by operations or decline


extractor = llm.with_structured_output(StationeryOrder)


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------
def sales(state: BrightPageState) -> dict:
    """Sales & Support: extract and validate the stationery order, compute totals."""
    order = extractor.invoke(state["message"])
    totals = calculate_order_totals(order.item, order.qty, order.delivery_type)
    return {
        "order": {
            **order.model_dump(),
            "notes": order.notes or "",
            **totals,
        }
    }


def owner_approval(state: BrightPageState) -> dict:
    """Human-in-the-loop: pause and wait for the store owner's yes / no."""
    decision = interrupt(
        {"question": "Approve this BrightPage Stationery order?", "order": state["order"]}
    )
    return {"approved": str(decision).strip().lower() in ("yes", "y")}


def operations(state: BrightPageState) -> dict:
    """Operations: save the confirmed order and send a confirmation reply."""
    o = state["order"]
    save_order(o)
    return {
        "reply": (
            f"Confirmed, {o['customer_name']}! "
            f"{o['qty']} × {o['item']} ({o['delivery_type']}) for {o['delivery_date']} "
            f"– Total Rs {o['total']:.0f} "
            f"(discount Rs {o['discount']:.0f}, delivery Rs {o['delivery_fee']})."
        )
    }


def decline(state: BrightPageState) -> dict:
    """Politely inform the customer that the order could not be confirmed."""
    return {
        "reply": "Sorry, we can't confirm this stationery order right now. The store owner will contact you shortly."
    }


def after_approval(state: BrightPageState) -> str:
    """Conditional edge: route to operations (yes) or decline (no)."""
    return "operations" if state.get("approved") else "decline"


# ---------------------------------------------------------------------------
# Graph assembly
# ---------------------------------------------------------------------------
builder = StateGraph(BrightPageState)
builder.add_node("sales",          sales)
builder.add_node("owner_approval", owner_approval)
builder.add_node("operations",     operations)
builder.add_node("decline",        decline)

builder.add_edge(START,           "sales")
builder.add_edge("sales",         "owner_approval")
builder.add_conditional_edges(
    "owner_approval",
    after_approval,
    {"operations": "operations", "decline": "decline"},
)
builder.add_edge("operations", END)
builder.add_edge("decline",    END)

graph = builder.compile(checkpointer=InMemorySaver())

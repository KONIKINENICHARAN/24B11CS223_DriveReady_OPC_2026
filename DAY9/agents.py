import logging
import os
from typing import Literal, Optional
from pydantic import BaseModel, Field
from langchain.agents import create_agent
from langgraph.types import interrupt
from tools import (
    llm,
    get_price,
    is_open,
    search_faq,
    calculate_order_totals,
    save_order,
    send_email,
)

log = logging.getLogger("team")


# ---------------------------------------------------------------------------
# Pydantic models – structured hand-off between Sales & Support and Operations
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


class OrderCheck(BaseModel):
    """Checks whether a customer message contains a complete stationery order."""
    complete: bool = Field(
        description="True ONLY if customer_name, catalogue item, qty (>= 1), delivery_type, and delivery_date are ALL given"
    )
    order: Optional[StationeryOrder] = Field(
        default=None,
        description="Fill ONLY when complete is true",
    )


# ---------------------------------------------------------------------------
# Role 1: Sales & Support
# ---------------------------------------------------------------------------
SALES_PROMPT = """You are Sales & Support for BrightPage Stationery & Office Supplies.
Use get_price, is_open, and search_faq; never guess prices, hours, or policies.
If the customer wants to order, make sure you have: customer_name, catalogue item,
quantity, delivery_type (home_delivery or store_pickup), and delivery_date; ask for anything missing.
When an order is complete, state the total and say the store owner will confirm it.
Keep replies friendly and under 60 words."""

sales_agent = create_agent(
    model=llm,
    tools=[get_price, is_open, search_faq],
    system_prompt=SALES_PROMPT,
)
checker = llm.with_structured_output(OrderCheck)


def sales(state: dict) -> dict:
    """Sales & Support: answer questions or collect and validate a complete order."""
    result = sales_agent.invoke({"messages": [{"role": "user", "content": state["message"]}]})
    update = {
        "reply": result["messages"][-1].content,
        "done": state.get("done", []) + ["sales"],
    }
    try:
        check = checker.invoke(state["message"])
    except Exception:
        check = None
    if check and check.complete and check.order:
        o = check.order.model_dump()
        o["notes"] = o.get("notes") or ""
        o.update(calculate_order_totals(o["item"], o["qty"], o["delivery_type"]))
        update["order"] = o
    log.info("sales: order=%s", update.get("order"))
    return update


# ---------------------------------------------------------------------------
# Role 2: Marketing
# ---------------------------------------------------------------------------
def marketing(state: dict) -> dict:
    """Marketing: draft short promotional posts for BrightPage Stationery (owner reviews before posting)."""
    post = llm.invoke([
        (
            "system",
            "You write short, warm Instagram/WhatsApp posts for BrightPage Stationery & Office Supplies. "
            "Under 45 words. Never invent prices, discounts, or offers the owner didn't give.",
        ),
        ("human", state["message"]),
    ]).content
    log.info("marketing: draft post written")
    return {
        "post": post,
        "reply": "Draft post for you to review:\n" + post,
        "done": state.get("done", []) + ["marketing"],
    }


# ---------------------------------------------------------------------------
# Human-in-the-loop: Owner Approval
# ---------------------------------------------------------------------------
def owner_approval(state: dict) -> dict:
    """Pause the graph and wait for the store owner's yes / no."""
    decision = interrupt({"question": "Approve this BrightPage Stationery order?", "order": state["order"]})
    approved = str(decision).strip().lower() in ("yes", "y")
    log.info("owner_approval: approved=%s", approved)
    return {"approved": approved}


# ---------------------------------------------------------------------------
# Role 3: Operations (and Decline)
# ---------------------------------------------------------------------------
def operations(state: dict) -> dict:
    """Operations: save approved order to Google Sheets (or CSV fallback), email invoice, and confirm."""
    o = state["order"]
    save_order(o)
    invoice = (
        f"INVOICE · BrightPage Stationery & Office Supplies\n"
        f"{o['customer_name']} · {o['qty']} × {o['item']} ({o['delivery_type']}) · {o['delivery_date']}\n"
        f"Discount: Rs {o['discount']:.0f} | Delivery: Rs {o['delivery_fee']} | Total: Rs {o['total']:.0f}"
    )
    owner_email = os.environ.get("OWNER_EMAIL", "").strip()
    if owner_email:
        send_email(owner_email, f"Invoice: {o['customer_name']} · Rs {o['total']:.0f}", invoice)
    log.info("operations: saved and invoiced Rs %.0f", o["total"])
    return {
        "invoice": invoice,
        "reply": f"Confirmed, {o['customer_name']}!\n{invoice}",
        "done": state.get("done", []) + ["operations"],
    }


def decline(state: dict) -> dict:
    """Politely inform the customer that the order could not be confirmed."""
    log.info("decline: owner said no")
    return {
        "reply": "Sorry, we can't confirm this stationery order right now. The store owner will contact you shortly."
    }

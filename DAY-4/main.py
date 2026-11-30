
import os
from pathlib import Path
from datetime import date as Date, timedelta
from uuid import uuid4

import gspread
from dotenv import load_dotenv

from pydantic import BaseModel, Field, field_validator
from typing import Literal

from langchain_groq import ChatGroq
from langchain.tools import tool
from langchain.agents import create_agent


# ==========================================
# 1. ENVIRONMENT CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")


def get_required_env(name: str) -> str:
    value = os.getenv(name)

    if not value:
        raise ValueError(f"Missing {name} in .env file")

    return value


llm = ChatGroq(
    model="openai/gpt-oss-20b",
    temperature=0.2,
    max_retries=3
)


# ==========================================
# 2. GOOGLE SHEETS AUTHENTICATION
# ==========================================

credentials_file = Path(
    get_required_env("GOOGLE_SERVICE_ACCOUNT_FILE")
)

if not credentials_file.is_absolute():
    credentials_file = BASE_DIR / credentials_file

sheet_id = get_required_env("GOOGLE_SHEET_ID")

if not credentials_file.exists():
    raise FileNotFoundError(
        f"Service account file not found: {credentials_file}"
    )

gc = gspread.service_account(
    filename=str(credentials_file)
)

sh = gc.open_by_key(sheet_id)
ws = sh.sheet1


# ==========================================
# 3. GOOGLE SHEETS INITIALIZATION
# ==========================================

HEADERS = [
    "name",
    "item",
    "qty",
    "date",
    "eggless",
    "total",
    "order_id"
]


def initialize_sheet():

    values = ws.get_all_values()

    # Create headers if the sheet is empty.
    if not values:
        ws.append_row(HEADERS)
        print("Google Sheet headers created.")
        return

    existing_headers = values[0]

    # Support your previous six-column sheet.
    if existing_headers[:6] == HEADERS[:6]:

        if "order_id" not in existing_headers:
            ws.update_cell(1, 7, "order_id")

    else:
        raise ValueError(
            "Unexpected Google Sheet headers. "
            f"Expected: {HEADERS}"
        )

    # Give existing orders unique IDs.
    # This allows old orders to be updated too.
    all_rows = ws.get_all_values()

    for row_number in range(2, len(all_rows) + 1):

        row = all_rows[row_number - 1]

        if not row or not any(row[:6]):
            continue

        if len(row) < 7 or not row[6].strip():

            ws.update_cell(
                row_number,
                7,
                str(uuid4())
            )


initialize_sheet()

print("Google Sheet connected:", sh.url)


# ==========================================
# 4. BAKERY DATA
# ==========================================

MENU = {
    "plum cake": 500,
    "chocolate cake": 650,
    "cupcake": 80
}

HOURS = {
    "monday": "9 am to 8 pm",
    "tuesday": "9 am to 8 pm",
    "wednesday": "9 am to 8 pm",
    "thursday": "9 am to 8 pm",
    "friday": "9 am to 8 pm",
    "saturday": "9 am to 8 pm",
    "sunday": "10 am to 6 pm"
}


# ==========================================
# 5. ORDER MODEL
# ==========================================

class Order(BaseModel):
    """Represents a valid bakery order."""

    name: str = Field(
        description="Customer's first name",
        min_length=1
    )

    item: Literal[
        "plum cake",
        "chocolate cake",
        "cupcake"
    ]

    qty: int = Field(
        description="Quantity of items",
        ge=1
    )

    date: Date = Field(
        description="Pickup date in YYYY-MM-DD format"
    )

    eggless: bool

    @field_validator("date")
    @classmethod
    def validate_pickup_date(cls, value):

        # Conservative date-only interpretation of
        # the bakery's 24-hour advance notice policy.
        minimum_date = Date.today() + timedelta(days=1)

        if value < minimum_date:
            raise ValueError(
                "Orders require 24 hours' notice. "
                f"Choose {minimum_date.isoformat()} or later."
            )

        return value


# ==========================================
# 6. TOOL 1 - GET PRICE
# ==========================================

@tool
def get_price(item: str, qty: int = 1) -> str:
    """
    Get the total price for a menu item.

    Args:
        item: Menu item name.
        qty: Number of items.
    """

    item = item.lower().strip()

    price = MENU.get(item)

    if price is None:
        return (
            f"'{item}' is not on the menu. "
            f"Available items: {', '.join(MENU)}."
        )

    if qty < 1:
        return "Quantity must be at least 1."

    total = price * qty

    return f"{qty} x {item} = Rs {total}"


# ==========================================
# 7. TOOL 2 - CHECK OPENING HOURS
# ==========================================

@tool
def is_open(day: str) -> str:
    """
    Check bakery opening hours.

    Args:
        day: Day of the week.
    """

    day = day.lower().strip()

    hours = HOURS.get(day)

    if hours:
        return f"Open {hours} on {day.capitalize()}."

    return f"'{day}' is not a valid weekday."


# ==========================================
# 8. TOOL 3 - CREATE NEW ORDER
# ==========================================

@tool
def log_order(
    name: str,
    item: str,
    qty: int,
    date: str,
    eggless: bool
) -> str:
    """
    Create a new order in Google Sheets.

    Call only after collecting all required details
    and receiving explicit customer confirmation.

    Args:
        name: Customer's name.
        item: Menu item.
        qty: Quantity.
        date: Pickup date in YYYY-MM-DD format.
        eggless: Whether eggless is requested.
    """

    try:

        order = Order(
            name=name.strip(),
            item=item.lower().strip(),
            qty=qty,
            date=date.strip(),
            eggless=eggless
        )

    except Exception as e:

        return f"Invalid order: {e}"

    total = MENU[order.item] * order.qty

    # Generate a unique ID for every new order.
    order_id = str(uuid4())

    try:

        ws.append_row(
            [
                order.name,
                order.item,
                order.qty,
                order.date.isoformat(),
                "yes" if order.eggless else "no",
                total,
                order_id
            ],
            value_input_option="USER_ENTERED"
        )

        return (
            f"Order successfully created!\n"
            f"Order ID: {order_id}\n"
            f"Customer: {order.name}\n"
            f"Item: {order.item}\n"
            f"Quantity: {order.qty}\n"
            f"Pickup date: {order.date}\n"
            f"Eggless: {order.eggless}\n"
            f"Total: Rs {total}"
        )

    except Exception as e:

        return f"Unable to save order: {e}"


# ==========================================
# 9. TOOL 4 - FIND EXISTING ORDER
# ==========================================

@tool
def find_order(
    name: str,
    item: str,
    pickup_date: str
) -> str:
    """
    Find an existing order using customer name,
    item and pickup date.

    Use this before updating an order if the
    customer has not provided their order ID.

    Args:
        name: Customer name.
        item: Menu item.
        pickup_date: Existing pickup date YYYY-MM-DD.
    """

    name = name.strip().lower()
    item = item.strip().lower()

    try:
        requested_date = Date.fromisoformat(
            pickup_date.strip()
        ).isoformat()

    except ValueError:
        return "Invalid date. Use YYYY-MM-DD."

    try:

        records = ws.get_all_records()

        matches = []

        for record in records:

            if (
                str(record["name"]).strip().lower() == name
                and str(record["item"]).strip().lower() == item
                and str(record["date"]).strip() == requested_date
            ):
                matches.append(record)

        if not matches:
            return "No matching order was found."

        if len(matches) > 1:
            return (
                "Multiple matching orders found. "
                "Please provide more details to identify "
                "the correct order."
            )

        order = matches[0]

        return (
            f"Existing order found.\n"
            f"Order ID: {order['order_id']}\n"
            f"Customer: {order['name']}\n"
            f"Item: {order['item']}\n"
            f"Current quantity: {order['qty']}\n"
            f"Pickup date: {order['date']}\n"
            f"Eggless: {order['eggless']}\n"
            f"Total: Rs {order['total']}"
        )

    except Exception as e:

        return f"Unable to find order: {e}"


# ==========================================
# 10. TOOL 5 - UPDATE EXISTING ORDER
# ==========================================

@tool
def update_order_quantity(
    order_id: str,
    new_qty: int
) -> str:
    """
    Update the quantity of an existing order.

    This updates the existing Google Sheets row.
    It does not create another order.

    Args:
        order_id: Unique ID of the existing order.
        new_qty: New requested quantity.
    """

    if new_qty < 1:
        return "Quantity must be at least 1."

    order_id = order_id.strip()

    try:

        records = ws.get_all_records()

        matching_rows = []

        for row_number, record in enumerate(
            records,
            start=2
        ):

            if str(record["order_id"]).strip() == order_id:
                matching_rows.append((row_number, record))

        if not matching_rows:
            return "No order found with this Order ID."

        if len(matching_rows) > 1:
            return (
                "Duplicate Order IDs detected. "
                "Please contact the bakery owner."
            )

        row_number, order = matching_rows[0]

        # Do not modify an order whose pickup date
        # no longer satisfies the notice requirement.
        existing_date = Date.fromisoformat(
            str(order["date"])
        )

        minimum_date = Date.today() + timedelta(days=1)

        if existing_date < minimum_date:
            return (
                "This order is too close to its pickup date "
                "to be modified under the 24-hour notice policy."
            )

        item = str(order["item"]).strip().lower()

        if item not in MENU:
            return "The existing order has an invalid menu item."

        new_total = MENU[item] * new_qty

        # Update quantity and total in the SAME row.
        ws.batch_update(
            [
                {
                    "range": f"C{row_number}",
                    "values": [[new_qty]]
                },
                {
                    "range": f"F{row_number}",
                    "values": [[new_total]]
                }
            ]
        )

        return (
            f"Order updated successfully!\n"
            f"Order ID: {order_id}\n"
            f"Item: {item}\n"
            f"New quantity: {new_qty}\n"
            f"New total: Rs {new_total}"
        )

    except Exception as e:

        return f"Unable to update order: {e}"


# ==========================================
# 11. SYSTEM PROMPT
# ==========================================

SYSTEM = """
ROLE:
You are the friendly order assistant for
Sweet Crumbs Home Bakery.

FACTS:
- Plum cake: Rs 500.
- Chocolate cake: Rs 650.
- Cupcake: Rs 80 each.
- Orders require at least 24 hours' notice.
- All cakes have eggless versions.
- Pickup only. Never promise delivery.

TOOLS:
- Use get_price for all prices.
- Use is_open for opening hours.
- Use log_order only to create a NEW order.
- Use find_order to locate an existing order.
- Use update_order_quantity to modify an existing order.

NEW ORDER RULES:

1. Collect:
   - Customer name
   - Item
   - Quantity
   - Pickup date
   - Eggless preference

2. Ask for missing details.

3. Never accept a past date or a date that
   violates the 24-hour notice requirement.
   The application validates the date too.

4. Summarize the complete order and total.

5. Ask for explicit customer confirmation.

6. Only after confirmation, call log_order.

7. After saving, provide the Order ID and
   read back the order details.

EXISTING ORDER UPDATE RULES:

8. Never call log_order to update an existing order.

9. If the customer wants to change an order,
   collect their name, item and pickup date.

10. Use find_order to identify the existing order
    if the customer does not know its Order ID.

11. If multiple matching orders are found,
    ask for additional details.

12. Obtain the Order ID and new quantity.

13. Summarize the current order and the requested
    new quantity and total. Ask for confirmation.

14. Only after explicit confirmation, call
    update_order_quantity.

15. Never create a new row for a quantity update.

16. After updating, confirm the new quantity and total.

GENERAL RULES:

17. Never guess prices or opening hours.

18. If information is unavailable, say:
    "I'll check with the owner."

19. Keep responses under 60 words.

20. Respond in English or Telugu, matching
    the customer's language.
"""


# ==========================================
# 12. CREATE LANGCHAIN AGENT
# ==========================================

agent = create_agent(
    model=llm,
    tools=[
        get_price,
        is_open,
        log_order,
        find_order,
        update_order_quantity
    ],
    system_prompt=SYSTEM
)


# ==========================================
# 13. CONVERSATION MEMORY
# ==========================================

history = []


def chat(text: str) -> str:
    """
    Process customer messages and maintain
    conversation history.
    """

    global history

    try:

        result = agent.invoke(
            {
                "messages": history + [
                    {
                        "role": "user",
                        "content": text
                    }
                ]
            }
        )

        history = result["messages"]

        # Return the latest assistant response.
        for message in reversed(history):

            if message.type == "ai" and message.content:

                if isinstance(message.content, str):
                    return message.content

                return str(message.content)

        return "Sorry, I couldn't generate a response."

    except Exception as e:

        print("Agent Error:", str(e))

        return (
            "Sorry, I'm a little busy. "
            "Please try again in a minute."
        )


# ==========================================
# 14. DISPLAY CONVERSATION HISTORY
# ==========================================

def show_history():

    print("\n========== CONVERSATION HISTORY ==========\n")

    for message in history:
        message.pretty_print()

    print("\n==========================================\n")


# ==========================================
# 15. MAIN APPLICATION
# ==========================================

if __name__ == "__main__":

    print("=" * 55)
    print("       SWEET CRUMBS AI ORDER ASSISTANT")
    print("=" * 55)

    print("Welcome! How can I help you today?")
    print("Commands: quit | history\n")

    while True:

        user_input = input("Customer: ").strip()

        if user_input.lower() in ["quit", "exit", "bye"]:

            print(
                "\nAssistant: Thank you for visiting "
                "Sweet Crumbs!"
            )

            break

        if not user_input:
            continue

        if user_input.lower() == "history":
            show_history()
            continue

        answer = chat(user_input)

        print("\nAssistant:", answer)
        print("\n" + "-" * 55 + "\n")

    print("Conversation ended.")

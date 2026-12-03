import csv
import os
from dotenv import load_dotenv, find_dotenv
from langchain_groq import ChatGroq

load_dotenv(find_dotenv(), override=True)   # reads GROQ_API_KEY from .env

llm = ChatGroq(model="openai/gpt-oss-20b", temperature=0.2, max_retries=3)

STATIONERY_CATALOGUE = {
    "spiral notebook (200 pgs)":         85,
    "a4 copier paper ream (500 sheets)": 320,
    "gel pen pack (10 pens, blue/black)": 150,
    "pastel highlighter set (6 colors)": 180,
    "heavy-duty stapler + pins":         240,
    "sticky notes pack (400 sheets)":     95,
    "geometry box set":                  160,
    "whiteboard marker set (4 colors)":  120,
    "permanent marker (black)":           35,
    "clear file folder (pack of 5)":     110,
}

ORDER_FIELDS = [
    "customer_name",
    "item",
    "qty",
    "delivery_type",
    "delivery_date",
    "unit_price",
    "discount",
    "delivery_fee",
    "total",
    "notes",
]


def calculate_order_totals(item: str, qty: int, delivery_type: str) -> dict:
    """Compute unit_price, bulk discount, delivery_fee, and final total."""
    unit_price = STATIONERY_CATALOGUE[item]
    subtotal = unit_price * qty
    discount = round(subtotal * 0.10, 2) if (qty >= 10 or subtotal > 1000) else 0.0
    after_discount = subtotal - discount
    delivery_fee = 0 if (delivery_type == "store_pickup" or after_discount > 500) else 40
    total = after_discount + delivery_fee
    return {
        "unit_price": unit_price,
        "discount": discount,
        "delivery_fee": delivery_fee,
        "total": total,
    }


def save_order(order: dict, path: str = "data/orders.csv") -> None:
    """Append one approved BrightPage Stationery order to the CSV orders file."""
    os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
    is_new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=ORDER_FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow({field: order.get(field, "") for field in ORDER_FIELDS})

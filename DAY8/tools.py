import csv
import os
import chromadb
from dotenv import load_dotenv, find_dotenv
from langchain.tools import tool
from langchain_groq import ChatGroq

load_dotenv(find_dotenv(), override=True)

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

BRIGHTPAGE_HOURS = {
    "monday": "9:00 AM to 8:30 PM",
    "tuesday": "9:00 AM to 8:30 PM",
    "wednesday": "9:00 AM to 8:30 PM",
    "thursday": "9:00 AM to 8:30 PM",
    "friday": "9:00 AM to 8:30 PM",
    "saturday": "9:00 AM to 8:30 PM",
    "sunday": "10:00 AM to 4:00 PM",
}

BRIGHTPAGE_FAQS = {
    "delivery":       "We deliver locally within city limits. Local home delivery is free for orders above Rs 500, and Rs 40 for orders of Rs 500 or below.",
    "out_of_city":    "We only offer delivery within local city limits and do not ship outside the city.",
    "payment":        "We accept UPI, cash on delivery, and card payments. Orders above Rs 1000 require a 50% advance by UPI.",
    "cancellation":   "Order cancellation is free up to 12 hours before the scheduled delivery or pickup time; after that, the advance is not refunded.",
    "bulk_discount":  "Customers get a 10% bulk discount automatically when buying 10 or more identical items or when order subtotal exceeds Rs 1000.",
    "returns":        "Damaged or defective stationery items are replaced free of charge within 3 days with the original receipt.",
    "custom_print":   "Custom notebook cover printing and school branding orders require 48 hours' notice and a minimum of 20 units.",
    "gift_wrapping":  "Gift wrapping is free on request for geometry box sets and highlighter gift packs.",
    "hours":          "Store opening hours are Monday to Saturday 9:00 AM to 8:30 PM, and Sunday 10:00 AM to 4:00 PM.",
    "pickup":         "Store pickup is always free during opening hours with zero delivery fee.",
    "same_day":       "Orders placed before 3:00 PM are delivered the same evening; orders after 3:00 PM are delivered the next morning.",
    "gst_invoice":    "GST tax invoices are provided for all office and school bulk orders on request.",
    "school_kits":    "Custom back-to-school stationery kits can be packed together when ordered 24 hours ahead.",
    "paper_quality":  "Our A4 copier paper reams are 75 GSM bright white sheets suitable for laser and inkjet printers.",
    "pen_refills":    "Gel pens and permanent markers are sold in sealed packs; individual loose refills are not stocked.",
    "unlisted_items": "If a customer asks for an unlisted product like laptops, electronics, or textbooks, say you will check with the store manager.",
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

# Persistent ChromaDB collection saved on disk in data/chroma/
_chroma_client = chromadb.PersistentClient(path="data/chroma")
_faq_collection = _chroma_client.get_or_create_collection(name="brightpage_faq")
_faq_collection.upsert(
    ids=list(BRIGHTPAGE_FAQS.keys()),
    documents=list(BRIGHTPAGE_FAQS.values()),
)


def _resolve_stationery_item(query: str) -> tuple[str | None, int | None]:
    """Find exact or partial catalogue match for a stationery item name."""
    cleaned = query.lower().strip()
    if cleaned in STATIONERY_CATALOGUE:
        return cleaned, STATIONERY_CATALOGUE[cleaned]
    for name, price in STATIONERY_CATALOGUE.items():
        if cleaned in name or name in cleaned:
            return name, price
    return None, None


@tool
def get_price(item: str, qty: int = 1) -> str:
    """Look up the price of a BrightPage Stationery item and calculate subtotal for qty."""
    matched, unit_price = _resolve_stationery_item(item)
    if matched is None:
        return f"'{item}' is not in the BrightPage Stationery catalogue. Offer to check with the store manager."
    subtotal = unit_price * qty
    discount = round(subtotal * 0.10, 2) if (qty >= 10 or subtotal > 1000) else 0.0
    final = subtotal - discount
    if discount > 0:
        return f"{qty} x {matched} @ Rs {unit_price} = Rs {subtotal} (10% bulk discount: -Rs {discount:.0f}, after discount: Rs {final:.0f})"
    return f"{qty} x {matched} @ Rs {unit_price} = Rs {subtotal}"


@tool
def is_open(day: str) -> str:
    """Check BrightPage Stationery opening hours for a given day of the week."""
    hours = BRIGHTPAGE_HOURS.get(day.lower().strip())
    if hours is None:
        return f"Please specify a valid day of the week (Monday–Sunday); '{day}' was not recognized."
    return f"BrightPage Stationery is open on {day.strip().capitalize()} from {hours}."


@tool
def search_faq(question: str) -> str:
    """Search BrightPage Stationery store FAQs and policies (delivery, payment, returns, printing, discounts)."""
    hits = _faq_collection.query(query_texts=[question], n_results=2)["documents"][0]
    return "\n".join(hits)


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

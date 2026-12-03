"""
bot.py – Telegram front door for BrightPage Stationery & Office Supplies.

Run from DAY9/:
    python bot.py
"""
import asyncio
import logging
import os
import uuid

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)
from langgraph.types import Command
from langgraph.errors import GraphRecursionError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    handlers=[logging.FileHandler("team.log", encoding="utf-8"), logging.StreamHandler()],
)
logging.getLogger("httpx").setLevel(logging.WARNING)

from team import graph
from tools import STATIONERY_CATALOGUE

log = logging.getLogger("team")
OWNER_CHAT_ID = int(os.environ.get("OWNER_CHAT_ID", "0") or "0")
pending: dict[str, int] = {}   # thread_id -> customer chat id


def run_team(payload: dict | Command, tid: str) -> dict:
    """Run the Day 8 BrightPage team graph synchronously inside a worker thread."""
    config = {"configurable": {"thread_id": tid}, "recursion_limit": 15}
    return graph.invoke(payload, config)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Hi! I'm the BrightPage Stationery & Office Supplies helper. "
        "Ask about items, prices, delivery, or send /menu to see our catalogue."
    )


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(f"Your chat id is {update.effective_chat.id}")


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lines = ["BrightPage Stationery & Office Supplies – Menu:"]
    for item, price in STATIONERY_CATALOGUE.items():
        lines.append(f"• {item}: Rs {price}")
    lines.append("\n10% bulk discount on 10+ identical items or subtotal > Rs 1000.")
    lines.append("Free home delivery above Rs 500 (otherwise Rs 40). Store pickup is always free.")
    await update.message.reply_text("\n".join(lines))


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    text = (update.message.text or "").strip()

    # Prevent customers from spoofing "Owner:"
    if text.lower().startswith("owner:"):
        text = text[6:].strip()
    if OWNER_CHAT_ID and chat_id == OWNER_CHAT_ID:
        text = "Owner: " + text

    tid = str(uuid.uuid4())
    role_tag = "owner" if (OWNER_CHAT_ID and chat_id == OWNER_CHAT_ID) else "customer"
    log.info("telegram: new request from %s", role_tag)

    try:
        result = await asyncio.to_thread(run_team, {"message": text, "done": []}, tid)
    except GraphRecursionError:
        await update.message.reply_text(
            "Sorry, that took longer than expected. The store owner will reply personally."
        )
        return
    except Exception:
        log.exception("team error")
        await update.message.reply_text(
            "Sorry, something went wrong. Please try again in a minute."
        )
        return

    if "__interrupt__" in result:
        o = result["__interrupt__"][0].value["order"]
        pending[tid] = chat_id
        buttons = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("Approve", callback_data=f"yes|{tid}"),
                InlineKeyboardButton("Decline", callback_data=f"no|{tid}"),
            ]
        ])
        if OWNER_CHAT_ID:
            await context.bot.send_message(
                OWNER_CHAT_ID,
                f"New stationery order: {o['customer_name']} · {o['qty']} × {o['item']} "
                f"({o['delivery_type']}) · {o['delivery_date']} · Rs {o['total']:.0f}",
                reply_markup=buttons,
            )
        else:
            log.warning("OWNER_CHAT_ID is 0; cannot forward approval buttons to owner.")

    await update.message.reply_text(result.get("reply", "Thanks! We'll get back to you."))


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if OWNER_CHAT_ID and query.from_user.id != OWNER_CHAT_ID:
        return

    answer, tid = query.data.split("|", 1)
    customer = pending.pop(tid, None)
    if customer is None:
        await query.edit_message_text("Already handled.")
        return

    result = await asyncio.to_thread(run_team, Command(resume=answer), tid)
    status_line = "\nApproved ✅" if answer == "yes" else "\nDeclined ❌"
    await query.edit_message_text((query.message.text or "") + status_line)
    await context.bot.send_message(customer, result["reply"])


def main() -> None:
    token = (
        os.environ.get("TELEGRAM_BOT_TOKEN")
        or os.environ.get("TELEGRAM_TOKEN")
        or ""
    ).strip()
    if not token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN (or TELEGRAM_TOKEN) is missing from .env. Get one from @BotFather on Telegram."
        )
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

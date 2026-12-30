from decimal import Decimal

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.repositories.catalog import CatalogRepository
from app.services.llm import get_llm_provider
from app.services.notifier import ManagerNotifier
from app.services.support_engine import SupportEngine

router = Router()

MAIN_MENU_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Browse Catalog"), KeyboardButton(text="Shipping & Returns")],
        [KeyboardButton(text="Talk to Manager")],
    ],
    resize_keyboard=True,
    input_field_placeholder="Ask about prices, stock, sizing, or shipping...",
)


def _build_engine(session: AsyncSession) -> SupportEngine:
    settings = get_settings()
    return SupportEngine(
        session=session,
        llm_provider=get_llm_provider(settings),
        notifier=ManagerNotifier(
            bot_token=settings.telegram_bot_token,
            manager_chat_id=settings.manager_chat_id,
        ),
        store_name=settings.store_name,
    )


def _user_identity(message: Message) -> tuple[str, str, str | None]:
    user = message.from_user
    if user is None:
        return "tg_unknown", "Customer", None
    external_id = f"tg_{user.id}"
    full_name = " ".join(part for part in [user.first_name, user.last_name] if part).strip()
    return external_id, full_name or user.username or "Customer", user.username


@router.message(Command("start"))
async def handle_start(message: Message) -> None:
    settings = get_settings()
    _, full_name, _ = _user_identity(message)
    await message.answer(
        f"Hi {full_name}! 👋 Welcome to {settings.store_name} Support.\n\n"
        "Ask me about product prices, live stock availability, sizing, shipping, or returns. "
        "Every price and stock count comes directly from our store database — I never guess!\n\n"
        "Commands:\n"
        "• /catalog — view current catalog\n"
        "• /human — connect to a manager\n"
        "• /help — usage tips",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


@router.message(Command("help"))
async def handle_help(message: Message) -> None:
    await message.answer(
        "Here are a few things you can ask:\n"
        "• \"How much is the CloudRunner Pro?\"\n"
        "• \"Is TrailBlazer GTX in stock?\"\n"
        "• \"What is your return policy?\"\n"
        "• \"How long does shipping take?\"\n\n"
        "Use /catalog to list all available items or /human to escalate to a support manager.",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


@router.message(Command("catalog"))
@router.message(F.text.casefold() == "browse catalog")
async def handle_catalog(message: Message, session: AsyncSession) -> None:
    repo = CatalogRepository(session)
    products = await repo.list_products(active_only=True)
    if not products:
        await message.answer("Our catalog is currently empty. Please check back soon!")
        return

    lines = ["Live Store Catalog:"]
    for p in products:
        stock_label = (
            f"In stock ({p.stock_quantity})"
            if p.stock_quantity > 5
            else (f"Low stock ({p.stock_quantity})" if p.stock_quantity > 0 else "Out of stock")
        )
        price = f"${Decimal(p.price):.2f}" if p.currency.upper() == "USD" else f"{Decimal(p.price):.2f} {p.currency}"
        lines.append(f"• {p.name} ({p.sku}) — {price} | {stock_label}")

    await message.answer("\n".join(lines), reply_markup=MAIN_MENU_KEYBOARD)


@router.message(Command("human"))
@router.message(F.text.casefold() == "talk to manager")
async def handle_human(message: Message, session: AsyncSession) -> None:
    external_id, full_name, username = _user_identity(message)
    engine = _build_engine(session)
    result = await engine.handle_message(
        external_user_id=external_id,
        full_name=full_name,
        text="Please connect me to a human manager.",
        channel="telegram",
        username=username,
    )
    await message.answer(result.reply, reply_markup=MAIN_MENU_KEYBOARD)


@router.message(F.text)
async def handle_text_message(message: Message, session: AsyncSession) -> None:
    text = (message.text or "").strip()
    if not text:
        return

    if message.bot is not None:
        await message.bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)

    external_id, full_name, username = _user_identity(message)
    engine = _build_engine(session)
    result = await engine.handle_message(
        external_user_id=external_id,
        full_name=full_name,
        text=text,
        channel="telegram",
        username=username,
    )

    reply_text = result.reply
    # Strip lightweight markdown bold markers for clean plain-text Telegram output
    reply_text = reply_text.replace("**", "")
    await message.answer(reply_text, reply_markup=MAIN_MENU_KEYBOARD)

import html as html_mod

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter

from models import Listing


def format_listing(l: Listing) -> str:
    def esc(s): return html_mod.escape(str(s))
    parts: list[str] = []

    head = l.title or "Объявление"
    parts.append(f"<b>{esc(head)}</b>")

    meta = []
    if l.rooms:
        meta.append(f"{l.rooms} pokoje" if 2 <= l.rooms < 5 else f"{l.rooms} pokoi")
    if l.area:
        meta.append(f"{l.area:g} m²")
    if l.extra.get("floor") is not None:
        meta.append(f"piętro {l.extra['floor']}")
    if l.extra.get("agency"):
        meta.append(f"agencja: {l.extra['agency']}")
    if meta:
        parts.append(" • ".join(esc(m) for m in meta))

    parts.append(f"📍 {esc(l.district)}")

    price_line = "💰 Zapytaj o cenę"
    if l.price is not None:
        price_line = f"💰 {l.price:,} zł".replace(",", " ")
        if l.price_per_m2:
            price_line += f"  (~{l.price_per_m2:,} zł/m²)".replace(",", " ")
    parts.append(price_line)

    parts.append(f"<a href=\"{esc(l.url)}\">Открыть объявление</a>")
    return "\n".join(parts)


async def send_listing(bot: Bot, chat_id: int, l: Listing) -> None:
    text = format_listing(l)
    try:
        if l.image_url and l.image_url.startswith("http"):
            await bot.send_photo(
                chat_id,
                photo=l.image_url,
                caption=text,
                parse_mode=ParseMode.HTML,
            )
        else:
            await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML,
                                   disable_web_page_preview=False)
    except TelegramRetryAfter as e:
        import asyncio
        await asyncio.sleep(e.retry_after)
        await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML)
    except TelegramBadRequest:
        # например, битая картинка — шлём текстом
        await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML)


async def send_alert(bot: Bot, chat_id: int, message: str) -> None:
    await bot.send_message(
        chat_id,
        f"⚠️ <b>Бот: проблема</b>\n\n{html_mod.escape(message)}",
        parse_mode=ParseMode.HTML,
    )

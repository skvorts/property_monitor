# ============================================================
# Файл: main.py  (точка входа — ОДИН цикл проверки, без while True;
# периодичность обеспечивает GitHub Actions cron)
# ============================================================
import asyncio
import logging
import os
import sys

import aiohttp
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

import config
from state import State
from models import Listing
from notifier import send_alert, send_listing
from parsers.otodom import parse_otodom

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("main")


async def check_once(bot: Bot, state: State) -> bool:
    """Один проход по всем подпискам. Возвращает True, если state изменился."""
    changed = False
    sent = 0
    failed_feeds: list[str] = []

    async with aiohttp.ClientSession(headers=config.HTTP_HEADERS) as session:
        for name, url in config.SEARCHES.items():
            try:
                listings = await parse_otodom(session, url, name)
            except Exception:
                log.exception("%s: ошибка парсинга", name)
                failed_feeds.append(name)
                listings = []
            else:
                log.info("%s: получено %d объявлений", name, len(listings))

            for l in listings:
                try:
                    status = state.register(l)
                    if status != "seen":
                        changed = True
                except Exception:
                    log.exception("%s: ошибка записи состояния", l.id)
                    continue

                if status in ("new", "changed") and sent < config.MAX_MESSAGES_PER_RUN:
                    await send_listing(bot, config.TELEGRAM_CHAT_ID, l)
                    sent += 1
                elif status == "new" and sent >= config.MAX_MESSAGES_PER_RUN:
                    log.warning("%s: лимит сообщений исчерпан, объявление помечено виденным", l.url)

    if failed_feeds:
        await send_alert(
            bot, config.TELEGRAM_CHAT_ID,
            "Подписка вернула ошибку. Вероятно, сайт заблокировал IP "
            "(GitHub-runner: проверь в логах) или сменилась вёрстка: "
            + ", ".join(failed_feeds),
        )

    return changed


async def main() -> None:
    if not os.environ.get("BOT_TOKEN") or not os.environ.get("CHAT_ID"):
        print("ERROR: задай переменные окружения BOT_TOKEN и CHAT_ID "
              "(в GitHub — Repository Secrets)")
        sys.exit(1)

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    state = State(config.STATE_FILE)

    try:
        changed = await check_once(bot, state)
    finally:
        await bot.session.close()

    if changed:
        state.save()
        print("::set-output name=state_changed::true")
        print("State обновлён — workflow закоммитит state.json обратно.")
    else:
        print("Изменений нет, state.json не трогаем.")


if __name__ == "__main__":
    asyncio.run(main())

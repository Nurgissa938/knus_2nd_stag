"""
KNUS Grant Bot — Точка входа
Запуск: python main.py
"""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from logging.handlers import RotatingFileHandler

from config import settings
from handlers import registration, video, admin, common
from middlewares.auth import AuthMiddleware
from services.database import init_db
from services.scheduler import start_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[
        logging.StreamHandler(),
        RotatingFileHandler("bot.log", maxBytes=4_000_000,
                            backupCount=3, encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


async def main():
    await init_db()
    logger.info("База данных инициализирована")

    storage = MemoryStorage()

    bot = Bot(token=settings.BOT_TOKEN)
    dp = Dispatcher(storage=storage)

    dp.message.middleware(AuthMiddleware())
    dp.callback_query.middleware(AuthMiddleware())

    dp.include_router(common.router)
    dp.include_router(registration.router)
    dp.include_router(admin.router)
    dp.include_router(video.router)

    scheduler = await start_scheduler(bot)
    logger.info("Планировщик запущен")
    logger.info("Бот запущен. Ожидание сообщений...")

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        scheduler.shutdown()
        await bot.session.close()
        logger.info("Бот остановлен")


if __name__ == "__main__":
    asyncio.run(main())

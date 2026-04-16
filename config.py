"""
Конфигурация бота.
Все секреты читаются из переменных окружения (.env файла).
Айтишник заполняет .env один раз — больше ничего менять не нужно.
"""

from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    #    Telegram
    BOT_TOKEN: str                          # Токен от @BotFather
    # Telegram ID администраторов (через запятую)
    ADMIN_IDS: List[int] = []

    #    База данных
    DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost:5432/knus_bot"

    #    Google Sheets
    # Файл сервисного аккаунта Google
    GOOGLE_CREDENTIALS_FILE: str = "credentials.json"
    GOOGLE_SHEET_ID: str                    # ID таблицы из URL Google Sheets
    TELEGRAM_CHANNEL_ID: int = 0           # ID канала для пересылки видео

    #    Дедлайн для напоминаний
    DEADLINE_DATE: str = "2025-05-01"      # Дата дедлайна (YYYY-MM-DD)
    REMINDER_DAYS_BEFORE: int = 3          # За сколько дней напоминать

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

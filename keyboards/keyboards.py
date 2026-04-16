"""
Клавиатуры и кнопки бота.
Всё что видит пользователь в виде кнопок — здесь.
"""

from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardRemove
)
from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder


def kb_share_contact() -> ReplyKeyboardMarkup:
    """Кнопка 'Поделиться номером телефона' — появляется при /start."""
    builder = ReplyKeyboardBuilder()
    builder.add(KeyboardButton(
        text="📱 Поделиться номером телефона",
        request_contact=True
    ))
    builder.adjust(1)
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)


def kb_remove() -> ReplyKeyboardRemove:
    """Убирает клавиатуру."""
    return ReplyKeyboardRemove()


def kb_video_choice() -> InlineKeyboardMarkup:
    """Выбор способа отправки видео."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📹 Загрузить видео в бот", callback_data="video_upload")
    )
    builder.row(
        InlineKeyboardButton(text="🔗 Отправить ссылку", callback_data="video_link")
    )
    return builder.as_markup()


def kb_confirm_data(data: dict) -> InlineKeyboardMarkup:
    """Подтверждение введённых данных."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Всё верно", callback_data="confirm_data"),
        InlineKeyboardButton(text="✏️ Исправить", callback_data="edit_data")
    )
    return builder.as_markup()


def kb_admin_main() -> InlineKeyboardMarkup:
    """Главное меню администратора."""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats"))
    builder.row(InlineKeyboardButton(text="📤 Экспорт в Sheets", callback_data="admin_export"))
    builder.row(InlineKeyboardButton(text="📋 Список без видео", callback_data="admin_no_video"))
    builder.row(InlineKeyboardButton(text="📞 Загрузить телефоны", callback_data="admin_upload_phones"))
    builder.row(InlineKeyboardButton(text="🔔 Разослать напоминание", callback_data="admin_send_reminder"))
    builder.adjust(1)
    return builder.as_markup()


def kb_cities() -> ReplyKeyboardMarkup:
    """Быстрый выбор города (можно написать вручную)."""
    builder = ReplyKeyboardBuilder()
    cities = ["Алматы", "Астана", "Шымкент", "Қарағанды", "Атырау", "Другой город"]
    for city in cities:
        builder.add(KeyboardButton(text=city))
    builder.adjust(2)
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)

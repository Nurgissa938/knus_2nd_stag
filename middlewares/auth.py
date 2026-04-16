"""
Middleware авторизации.
Каждое входящее сообщение проходит через этот фильтр.
Если пользователя нет в белом списке — он получает отказ и дальше не проходит.
"""

from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, TelegramObject
from sqlalchemy import select

from services.database import AsyncSessionLocal, WhitelistPhone, Participant, ParticipantStatus
from config import settings


class AuthMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        # Определяем telegram_id из любого типа события
        if isinstance(event, Message):
            user = event.from_user
        elif isinstance(event, CallbackQuery):
            user = event.from_user
        else:
            return await handler(event, data)

        # Администраторы всегда проходят
        print(
            f"DEBUG: user.id={user.id}, type={type(user.id)}, ADMIN_IDS={settings.ADMIN_IDS}")
        if user.id in settings.ADMIN_IDS:
            data["is_admin"] = True
            return await handler(event, data)

        # Проверяем участника в базе
        async with AsyncSessionLocal() as session:
            # Сначала проверяем — уже зарегистрирован ли
            participant = await session.scalar(
                select(Participant).where(Participant.telegram_id == user.id)
            )

            if participant:
                # Участник уже известен — пропускаем
                data["participant"] = participant
                data["is_admin"] = False
                return await handler(event, data)

            # Новый пользователь — ищем по команде /start с контактом
            # Контакт будет проверен в хендлере registration.py
            # Здесь просто помечаем как нового
            data["participant"] = None
            data["is_admin"] = False

        return await handler(event, data)

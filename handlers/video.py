"""
Хендлер приёма видео.
Принимает: файл прямо в бот ИЛИ ссылку (Instagram/TikTok/YouTube).
Загружает видео на Google Drive, сохраняет в БД и Google Sheets.
"""

import re
import logging
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery

from sqlalchemy import select

from services.database import (
    AsyncSessionLocal, Participant, Video,
    ParticipantStatus, ActionLog
)
from services.google_sheets import sheets_service
from keyboards.keyboards import kb_video_choice
from config import settings

router = Router()
logger = logging.getLogger(__name__)

MAX_VIDEO_DURATION = 100  # секунд (1:40 с запасом от 1:30)
MAX_VIDEO_SIZE_MB = 200


class VideoStates(StatesGroup):
    waiting_video = State()   # Ждём файл
    waiting_link = State()   # Ждём ссылку


# Выбор варианта отправки
@router.callback_query(F.data == "video_upload")
async def choose_upload(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "📹 Отправьте видео-визитку прямо сюда.\n\n"
        "⚠️ Требования:\n"
        "• Длительность: до 1:30 минуты\n"
        "• Формат: MP4, MOV\n"
        "• Размер: до 200 МБ\n\n"
        "Просто прикрепите видео к сообщению 👇"
    )
    await state.set_state(VideoStates.waiting_video)


@router.callback_query(F.data == "video_link")
async def choose_link(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "🔗 Отправьте ссылку на ваше видео.\n\n"
        "Поддерживаются:\n"
        "• Instagram Reels\n"
        "• TikTok\n"
        "• YouTube (видео или Shorts)\n\n"
        "Просто вставьте ссылку в сообщение 👇"
    )
    await state.set_state(VideoStates.waiting_link)


# Приём видеофайла
@router.message(VideoStates.waiting_video, F.video | F.document)
async def handle_video_file(message: Message, state: FSMContext):
    """Принимает видеофайл, загружает на Google Drive."""

    # Определяем тип файла
    if message.video:
        file_obj = message.video
        duration = file_obj.duration
        file_size = file_obj.file_size
        file_id = file_obj.file_id
    elif message.document:
        file_obj = message.document
        duration = None
        file_size = file_obj.file_size
        file_id = file_obj.file_id

        # Проверяем MIME-тип документа
        if file_obj.mime_type not in ("video/mp4", "video/quicktime", "video/mpeg"):
            await message.answer(
                "⚠️ Пожалуйста, отправьте видеофайл (MP4 или MOV).\n"
                "Если хотите отправить ссылку — нажмите /start и выберите другой вариант."
            )
            return
    else:
        await message.answer("⚠️ Пожалуйста, отправьте видеофайл.")
        return

    # Проверка длительности
    if duration and duration > MAX_VIDEO_DURATION:
        await message.answer(
            f"⚠️ Видео слишком длинное ({duration // 60}:{duration % 60:02d}).\n"
            f"Максимальная длина: 1:30.\n\n"
            f"Пожалуйста, сократите видео и отправьте снова."
        )
        return

    # Проверка размера
    if file_size and file_size > MAX_VIDEO_SIZE_MB * 1024 * 1024:
        await message.answer(
            f"⚠️ Файл слишком большой ({file_size // 1024 // 1024} МБ).\n"
            f"Максимум: {MAX_VIDEO_SIZE_MB} МБ."
        )
        return

    processing_msg = await message.answer("⏳ Загружаю видео... Это может занять до 30 секунд.")

    async with AsyncSessionLocal() as session:
        participant = await session.scalar(
            select(Participant).where(
                Participant.telegram_id == message.from_user.id)
        )

        if not participant:
            await message.answer("❌ Ошибка: участник не найден. Нажмите /start")
            return

        drive_url = None

        video_record = Video(
            participant_id=participant.id,
            file_id=file_id,
            duration_seconds=duration,
            file_size_bytes=file_size
        )
        session.add(video_record)

        participant.status = ParticipantStatus.VIDEO_SENT
        session.add(ActionLog(
            telegram_id=message.from_user.id,
            action="video_uploaded",
            detail=f"duration={duration}s"
        ))
        await session.commit()

        # Пересылаем в канал организаторов
        try:
            caption = (
                f"👤 {participant.full_name}\n"
                f"📍 {participant.city} | 🎂 {participant.age} лет\n"
                f"📞 {participant.phone}\n"
                f"🆔 @{participant.telegram_username or participant.telegram_id}"
            )
            await message.bot.send_video(
                chat_id=settings.TELEGRAM_CHANNEL_ID,
                video=file_id,
                caption=caption
            )
        except Exception as e:
            logger.error(f"Channel forward error: {e}")

        # Обновляем Google Sheets
        try:
            await sheets_service.update_participant(participant, video_record)
        except Exception as e:
            logger.error(f"Sheets update error: {e}")

    await state.clear()
    await processing_msg.delete()
    await message.answer(
        "🎉 <b>Отлично! Видео получено!</b>\n\n"
        "✅ Ваша заявка на 2 этап принята.\n"
        f"👤 {participant.full_name}\n"
        f"📍 {participant.city}\n\n"
        "Ожидайте результатов. Организаторы свяжутся с вами.",
        parse_mode="HTML"
    )


# Приём ссылки
@router.message(VideoStates.waiting_link, F.text)
async def handle_video_link(message: Message, state: FSMContext):
    """Принимает ссылку на видео."""
    link = message.text.strip()

    if not is_valid_video_link(link):
        await message.answer(
            "⚠️ Неверный формат ссылки.\n\n"
            "Принимаются ссылки на:\n"
            "• Instagram (instagram.com/reel/...)\n"
            "• TikTok (tiktok.com/...)\n"
            "• YouTube (youtube.com/watch?v=... или youtu.be/...)"
        )
        return

    async with AsyncSessionLocal() as session:
        participant = await session.scalar(
            select(Participant).where(
                Participant.telegram_id == message.from_user.id)
        )

        if not participant:
            await message.answer("❌ Ошибка. Нажмите /start")
            return

        # Проверяем — не отправлено ли уже
        existing_video = await session.scalar(
            select(Video).where(Video.participant_id == participant.id)
        )
        if existing_video:
            await message.answer("ℹ️ Вы уже отправили видео. Если хотите заменить — обратитесь к организаторам.")
            return

        video_record = Video(
            participant_id=participant.id,
            external_link=link
        )
        session.add(video_record)

        participant.status = ParticipantStatus.VIDEO_SENT
        session.add(ActionLog(
            telegram_id=message.from_user.id,
            action="video_link_sent",
            detail=f"link={link}"
        ))
        await session.commit()

        # Пересылаем ссылку в канал организаторов
        try:
            caption = (
                f"👤 {participant.full_name}\n"
                f"📍 {participant.city} | 🎂 {participant.age} лет\n"
                f"📞 {participant.phone}\n"
                f"🔗 {link}"
            )
            await message.bot.send_message(
                chat_id=settings.TELEGRAM_CHANNEL_ID,
                text=caption
            )
        except Exception as e:
            logger.error(f"Channel forward error: {e}")

        try:
            await sheets_service.update_participant(participant, video_record)
        except Exception as e:
            logger.error(f"Sheets update error: {e}")

    await state.clear()
    await message.answer(
        "🎉 <b>Ссылка получена!</b>\n\n"
        "✅ Ваша заявка на 2 этап принята.\n"
        f"👤 {participant.full_name}\n"
        f"📍 {participant.city}\n\n"
        "Ожидайте результатов!",
        parse_mode="HTML"
    )


# Если пользователь отправляет видео не в том состоянии
@router.message(F.video | F.document)
async def handle_unexpected_video(message: Message):
    """Ловим видео вне контекста состояния."""
    if message.from_user.id in settings.ADMIN_IDS:
        return
    async with AsyncSessionLocal() as session:
        participant = await session.scalar(
            select(Participant).where(
                Participant.telegram_id == message.from_user.id)
        )

    if participant and participant.status == ParticipantStatus.DATA_FILLED:
        await message.answer(
            "Вижу видео! Выберите способ отправки:",
            reply_markup=kb_video_choice()
        )
    elif participant and participant.status == ParticipantStatus.VIDEO_SENT:
        await message.answer("✅ Вы уже отправили видео.")
    else:
        await message.answer("Сначала пройдите регистрацию: /start")


# Валидация ссылки
def is_valid_video_link(link: str) -> bool:
    patterns = [
        r"https?://(www\.)?instagram\.com/(reel|p)/[\w\-]+",
        r"https?://(www\.)?tiktok\.com/@[\w\.]+/video/\d+",
        r"https?://(vm\.)?tiktok\.com/[\w]+",
        r"https?://(www\.)?youtube\.com/watch\?v=[\w\-]+",
        r"https?://youtu\.be/[\w\-]+",
        r"https?://(www\.)?youtube\.com/shorts/[\w\-]+",
    ]
    return any(re.match(p, link) for p in patterns)

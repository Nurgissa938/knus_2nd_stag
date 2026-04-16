"""
Общие хендлеры: /start, /help, /status
"""

from aiogram import Router
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

from services.database import AsyncSessionLocal, Participant, ParticipantStatus
from keyboards.keyboards import kb_share_contact
from sqlalchemy import select

router = Router()

WELCOME_TEXT = """
👋 Добро пожаловать в бот 2 этапа гранта KNUS!

Здесь вы:
1️⃣ Заполните анкету (ФИО, город, возраст)
2️⃣ Отправите видео-визитку (до 1:30 мин)

Для начала нажмите кнопку ниже и поделитесь номером телефона — это нужно для проверки вашего участия в 1 этапе.
"""

STATUS_LABELS = {
    ParticipantStatus.NOT_STARTED:  "⬜ Не начал",
    ParticipantStatus.FILLING_DATA: "🟡 Заполняет данные",
    ParticipantStatus.DATA_FILLED:  "🟠 Данные заполнены",
    ParticipantStatus.VIDEO_SENT:   "🟢 Видео отправлено",
    ParticipantStatus.COMPLETED:    "✅ Завершил этап",
}


@router.message(CommandStart())
async def cmd_start(message: Message):
    """
    Точка входа. Просит поделиться телефоном.
    Далее логика переходит в registration.py
    """
    async with AsyncSessionLocal() as session:
        participant = await session.scalar(
            select(Participant).where(Participant.telegram_id == message.from_user.id)
        )

    if participant and participant.status == ParticipantStatus.COMPLETED:
        await message.answer(
            f"✅ Вы уже завершили 2 этап!\n\n"
            f"👤 {participant.full_name}\n"
            f"📍 {participant.city}\n"
            f"Статус: {STATUS_LABELS[participant.status]}"
        )
        return

    if participant and participant.status == ParticipantStatus.VIDEO_SENT:
        await message.answer(
            "✅ Ваше видео уже получено! Ожидайте результатов."
        )
        return

    if participant:
        # Уже зарегистрирован, но не завершил — продолжаем
        from handlers.registration import continue_registration
        await continue_registration(message, participant)
        return

    # Новый пользователь
    await message.answer(WELCOME_TEXT, reply_markup=kb_share_contact())


@router.message(Command("status"))
async def cmd_status(message: Message):
    """Проверка своего статуса."""
    async with AsyncSessionLocal() as session:
        participant = await session.scalar(
            select(Participant).where(Participant.telegram_id == message.from_user.id)
        )

    if not participant:
        await message.answer("Вы ещё не зарегистрированы. Нажмите /start")
        return

    status_text = STATUS_LABELS.get(participant.status, "Неизвестно")
    video_info = ""
    if participant.video:
        if participant.video.external_link:
            video_info = f"\n🔗 Ссылка: {participant.video.external_link}"
        elif participant.video.drive_url:
            video_info = f"\n📹 Видео загружено"

    await message.answer(
        f"📋 Ваша анкета:\n\n"
        f"👤 {participant.full_name or '(не заполнено)'}\n"
        f"📍 {participant.city or '(не заполнено)'}\n"
        f"🎂 {participant.age or '(не заполнено)'} лет\n"
        f"📞 {participant.phone or '(не заполнено)'}\n"
        f"Статус: {status_text}{video_info}"
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "ℹ️ Команды:\n\n"
        "/start — начать регистрацию\n"
        "/status — посмотреть свою анкету\n"
        "/help — эта справка\n\n"
        "По вопросам: обратитесь к организаторам KNUS"
    )

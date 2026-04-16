"""
Административные команды.
Доступны только пользователям из ADMIN_IDS в .env

Команды:
  /admin         — главное меню
  /stats         — статистика
  /export        — выгрузить в Google Sheets
  /upload_phones — загрузить список телефонов из CSV
  /remind        — разослать напоминание вручную
"""

import csv
import io
import logging
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, Document

from sqlalchemy import select, func

from services.database import (
    AsyncSessionLocal, Participant, WhitelistPhone,
    ParticipantStatus, ActionLog
)
from services.google_sheets import sheets_service
from keyboards.keyboards import kb_admin_main
from config import settings

router = Router()
logger = logging.getLogger(__name__)


# Фильтр: только администратор
class IsAdmin(object):
    """Фильтр для проверки прав администратора."""

    async def __call__(self, message: Message) -> bool:
        return message.from_user.id in settings.ADMIN_IDS


class AdminStates(StatesGroup):
    uploading_phones = State()


# /admin — главное меню
@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if message.from_user.id not in settings.ADMIN_IDS:
        return

    await message.answer(
        "🔧 <b>Панель администратора KNUS</b>\n\n"
        "Выберите действие:",
        reply_markup=kb_admin_main(),
        parse_mode="HTML"
    )


# Статистика
@router.message(Command("stats"))
@router.callback_query(F.data == "admin_stats")
async def show_stats(event: Message | CallbackQuery):
    user = event.from_user if isinstance(
        event, CallbackQuery) else event.from_user
    if user.id not in settings.ADMIN_IDS:
        return

    async with AsyncSessionLocal() as session:
        # Считаем по статусам
        total_whitelist = await session.scalar(select(func.count(WhitelistPhone.id)))
        total_registered = await session.scalar(select(func.count(Participant.id)))

        counts = {}
        for status in ParticipantStatus:
            count = await session.scalar(
                select(func.count(Participant.id)).where(
                    Participant.status == status)
            )
            counts[status] = count

    text = (
        f"📊 <b>Статистика 2 этапа KNUS</b>\n\n"
        f"📋 В белом списке: <b>{total_whitelist}</b>\n"
        f"🤖 Зашли в бот: <b>{total_registered}</b>\n\n"
        f"По статусам:\n"
        f"⬜ Не начали: <b>{counts.get(ParticipantStatus.NOT_STARTED, 0)}</b>\n"
        f"🟡 Заполняют: <b>{counts.get(ParticipantStatus.FILLING_DATA, 0)}</b>\n"
        f"🟠 Данные есть, нет видео: <b>{counts.get(ParticipantStatus.DATA_FILLED, 0)}</b>\n"
        f"🟢 Видео отправлено: <b>{counts.get(ParticipantStatus.VIDEO_SENT, 0)}</b>\n"
        f"✅ Завершили: <b>{counts.get(ParticipantStatus.COMPLETED, 0)}</b>\n\n"
        f"📈 Конверсия (видео/список): "
        f"<b>{counts.get(ParticipantStatus.VIDEO_SENT, 0) / max(total_whitelist, 1) * 100:.1f}%</b>"
    )

    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb_admin_main(), parse_mode="HTML")
    else:
        await event.answer(text, parse_mode="HTML")


# Экспорт в Google Sheets
@router.message(Command("export"))
@router.callback_query(F.data == "admin_export")
async def export_to_sheets(event: Message | CallbackQuery):
    user = event.from_user
    if user.id not in settings.ADMIN_IDS:
        return

    msg = event.message if isinstance(event, CallbackQuery) else event
    processing = await msg.answer("⏳ Экспортирую данные в Google Sheets...")

    async with AsyncSessionLocal() as session:
        participants = await session.scalars(
            select(Participant).order_by(Participant.created_at)
        )
        participants = list(participants)

    try:
        url = await sheets_service.export_all(participants)
        await processing.edit_text(
            f"✅ Данные экспортированы!\n\n"
            f"📊 Всего записей: {len(participants)}\n"
            f"🔗 {url}"
        )
    except Exception as e:
        logger.error(f"Export error: {e}")
        await processing.edit_text(f"❌ Ошибка экспорта: {e}")


# Список без видео
@router.callback_query(F.data == "admin_no_video")
async def show_no_video(callback: CallbackQuery):
    if callback.from_user.id not in settings.ADMIN_IDS:
        return

    async with AsyncSessionLocal() as session:
        participants = await session.scalars(
            select(Participant).where(
                Participant.status.in_([
                    ParticipantStatus.NOT_STARTED,
                    ParticipantStatus.FILLING_DATA,
                    ParticipantStatus.DATA_FILLED,
                ])
            ).order_by(Participant.created_at)
        )
        participants = list(participants)

    if not participants:
        await callback.message.edit_text(
            "✅ Все участники отправили видео!",
            reply_markup=kb_admin_main()
        )
        return

    lines = [f"📋 <b>Не отправили видео ({len(participants)} чел.):</b>\n"]
    for p in participants[:50]:  # Показываем первые 50
        name = p.full_name or f"ID:{p.telegram_id}"
        status = "📝" if p.status == ParticipantStatus.DATA_FILLED else "⬜"
        lines.append(f"{status} {name} | {p.city or '—'} | {p.phone or '—'}")

    if len(participants) > 50:
        lines.append(
            f"\n... и ещё {len(participants) - 50} человек. Используйте /export для полного списка.")

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=kb_admin_main(),
        parse_mode="HTML"
    )


# Загрузка белого списка
@router.message(Command("upload_phones"))
@router.callback_query(F.data == "admin_upload_phones")
async def upload_phones_start(event: Message | CallbackQuery, state: FSMContext):
    user = event.from_user
    if user.id not in settings.ADMIN_IDS:
        return

    msg = event.message if isinstance(event, CallbackQuery) else event
    await msg.answer(
        "📎 Отправьте CSV-файл со списком телефонов.\n\n"
        "Формат файла:\n"
        "<code>phone,full_name</code>\n"
        "<code>+77001234567,Иванов Иван Иванович</code>\n"
        "<code>+77009876543,Петрова Анна</code>\n\n"
        "Первая строка — заголовок (пропускается автоматически).",
        parse_mode="HTML"
    )
    await state.set_state(AdminStates.uploading_phones)


@router.message(F.document)
async def handle_phones_csv(message: Message, state: FSMContext):
    if message.from_user.id not in settings.ADMIN_IDS:
        return

    if not message.document.file_name.endswith(".csv"):
        await message.answer("⚠️ Нужен файл с расширением .csv")
        return

    processing = await message.answer("⏳ Обрабатываю файл...")

    # Скачиваем файл
    file = await message.bot.get_file(message.document.file_id)
    file_bytes = await message.bot.download_file(file.file_path)
    content = file_bytes.read().decode("utf-8-sig")  # utf-8-sig убирает BOM

    # Парсим CSV
    added = 0
    skipped = 0
    errors = 0

    async with AsyncSessionLocal() as session:
        reader = csv.DictReader(io.StringIO(content))
        for row in reader:
            try:
                # Пробуем разные названия колонок
                phone = (
                    row.get("phone") or
                    row.get("Phone") or
                    row.get("телефон") or
                    row.get("Телефон") or
                    list(row.values())[0]
                ).strip()

                full_name = (
                    row.get("full_name") or
                    row.get("name") or
                    row.get("ФИО") or
                    row.get("Name") or
                    ""
                ).strip()

                if not phone:
                    errors += 1
                    continue

                # Нормализуем телефон
                from handlers.registration import normalize_phone
                phone = normalize_phone(phone)

                # Проверяем дубликаты
                existing = await session.scalar(
                    select(WhitelistPhone).where(WhitelistPhone.phone == phone)
                )
                if existing:
                    skipped += 1
                    continue

                session.add(WhitelistPhone(
                    phone=phone, full_name=full_name or None))
                added += 1

            except Exception as e:
                logger.error(f"CSV row error: {e}")
                errors += 1

        await session.commit()

    await state.clear()
    await processing.edit_text(
        f"✅ Файл обработан!\n\n"
        f"➕ Добавлено: <b>{added}</b>\n"
        f"⏭ Пропущено (уже были): <b>{skipped}</b>\n"
        f"❌ Ошибок: <b>{errors}</b>",
        parse_mode="HTML"
    )


# Ручная рассылка напоминаний
@router.message(Command("remind"))
@router.callback_query(F.data == "admin_send_reminder")
async def send_reminders_manual(event: Message | CallbackQuery):
    user = event.from_user
    if user.id not in settings.ADMIN_IDS:
        return

    msg = event.message if isinstance(event, CallbackQuery) else event
    processing = await msg.answer("⏳ Рассылаю напоминания...")

    from services.scheduler import send_reminders
    count = await send_reminders(event.bot if isinstance(event, CallbackQuery) else event.bot)

    await processing.edit_text(
        f"✅ Напоминания разосланы!\n"
        f"📨 Отправлено: <b>{count}</b> участникам",
        parse_mode="HTML"
    )

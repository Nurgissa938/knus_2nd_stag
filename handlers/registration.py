"""
Регистрация участника — FSM (машина состояний).

Поток: телефон → фамилия → имя → отчество → город → возраст → подтверждение
"""

import re
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, Contact

from sqlalchemy import select

from services.database import (
    AsyncSessionLocal, Participant, WhitelistPhone,
    ParticipantStatus, ActionLog
)
from keyboards.keyboards import kb_cities, kb_confirm_data, kb_remove, kb_video_choice

router = Router()


# Состояния FSM
class RegStates(StatesGroup):
    waiting_contact = State()  # Ожидаем контакт (телефон)
    waiting_lastname = State()  # Фамилия
    waiting_firstname = State()  # Имя
    waiting_patronymic = State()  # Отчество
    waiting_city = State()  # Город
    waiting_age = State()  # Возраст
    confirming_data = State()  # Подтверждение данных


# Приём контакта (телефон)
@router.message(F.contact)
async def handle_contact(message: Message, state: FSMContext):
    """
    Пользователь нажал кнопку 'Поделиться номером'.
    Проверяем телефон в белом списке.
    """
    contact: Contact = message.contact

    # Нормализуем телефон (убираем всё кроме цифр и +)
    phone = normalize_phone(contact.phone_number)

    async with AsyncSessionLocal() as session:
        # Проверяем белый список
        whitelist_entry = await session.scalar(
            select(WhitelistPhone).where(WhitelistPhone.phone == phone)
        )

        if not whitelist_entry:
            # Пробуем альтернативные форматы
            whitelist_entry = await find_phone_variants(session, phone)

        if not whitelist_entry:
            await message.answer(
                "❌ Ваш номер не найден в списке участников 1 этапа.\n\n"
                "Если вы уверены, что участвовали — обратитесь к организаторам.",
                reply_markup=kb_remove()
            )
            return

        # Проверяем, не зарегистрирован ли уже
        existing = await session.scalar(
            select(Participant).where(
                Participant.telegram_id == message.from_user.id)
        )

        if existing:
            await message.answer(
                "ℹ️ Вы уже начали регистрацию. Продолжаем...",
                reply_markup=kb_remove()
            )
            await continue_registration(message, existing, state)
            return

        # Создаём участника
        participant = Participant(
            telegram_id=message.from_user.id,
            telegram_username=message.from_user.username,
            phone=phone,
            status=ParticipantStatus.FILLING_DATA
        )
        session.add(participant)

        log = ActionLog(
            telegram_id=message.from_user.id,
            action="registered_phone",
            detail=f"phone={phone}"
        )
        session.add(log)
        await session.commit()

    await message.answer(
        "✅ Номер подтверждён! Вы в списке участников.\n\n"
        "Теперь заполним анкету. Это займёт 1–2 минуты.\n\n"
        "Введите вашу <b>фамилию</b>:",
        reply_markup=kb_remove(),
        parse_mode="HTML"
    )
    await state.set_state(RegStates.waiting_lastname)


# Фамилия
@router.message(RegStates.waiting_lastname)
async def handle_lastname(message: Message, state: FSMContext):
    text = message.text.strip()
    if not is_valid_name(text):
        await message.answer("⚠️ Пожалуйста, введите корректную фамилию (только буквы, дефис).")
        return

    await state.update_data(last_name=text.title())
    await message.answer(f"Отлично! Теперь введите ваше <b>имя</b>:", parse_mode="HTML")
    await state.set_state(RegStates.waiting_firstname)


# Имя
@router.message(RegStates.waiting_firstname)
async def handle_firstname(message: Message, state: FSMContext):
    text = message.text.strip()
    if not is_valid_name(text):
        await message.answer("⚠️ Пожалуйста, введите корректное имя (только буквы, дефис).")
        return

    await state.update_data(first_name=text.title())
    await message.answer("Введите ваше <b>отчество</b> (или напишите «нет»):", parse_mode="HTML")
    await state.set_state(RegStates.waiting_patronymic)


# Отчество
@router.message(RegStates.waiting_patronymic)
async def handle_patronymic(message: Message, state: FSMContext):
    text = message.text.strip()
    patronymic = None if text.lower() in ("нет", "no", "-", "—") else text.title()

    await state.update_data(patronymic=patronymic)
    await message.answer(
        "Выберите или введите ваш <b>город</b>:",
        reply_markup=kb_cities(),
        parse_mode="HTML"
    )
    await state.set_state(RegStates.waiting_city)


# Город
@router.message(RegStates.waiting_city)
async def handle_city(message: Message, state: FSMContext):
    city = message.text.strip()
    if len(city) < 2 or len(city) > 100:
        await message.answer("⚠️ Укажите корректное название города.")
        return

    await state.update_data(city=city)
    await message.answer(
        "Введите ваш <b>возраст</b> (число):",
        reply_markup=kb_remove(),
        parse_mode="HTML"
    )
    await state.set_state(RegStates.waiting_age)


# Возраст
@router.message(RegStates.waiting_age)
async def handle_age(message: Message, state: FSMContext):
    try:
        age = int(message.text.strip())
        if not (14 <= age <= 35):
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Введите корректный возраст (от 14 до 35 лет).")
        return

    await state.update_data(age=age)
    data = await state.get_data()

    # Показываем итоговую анкету для подтверждения
    summary = format_summary(data)
    await message.answer(
        f"📋 Проверьте данные:\n\n{summary}\n\nВсё верно?",
        reply_markup=kb_confirm_data(data),
        parse_mode="HTML"
    )
    await state.set_state(RegStates.confirming_data)


# Подтверждение
@router.callback_query(RegStates.confirming_data, F.data == "confirm_data")
async def confirm_data(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()

    async with AsyncSessionLocal() as session:
        participant = await session.scalar(
            select(Participant).where(
                Participant.telegram_id == callback.from_user.id)
        )
        if participant:
            participant.last_name = data.get("last_name")
            participant.first_name = data.get("first_name")
            participant.patronymic = data.get("patronymic")
            participant.city = data.get("city")
            participant.age = data.get("age")
            participant.status = ParticipantStatus.DATA_FILLED
            await session.commit()

    await state.clear()
    await callback.message.edit_text(
        "✅ Данные сохранены!\n\n"
        "Теперь отправьте <b>видео-визитку</b> (до 1:30 минуты).\n\n"
        "📌 Расскажите в видео:\n"
        "• Кто вы и чем занимаетесь\n"
        "• Почему вы хотите получить грант KNUS\n"
        "• Какой у вас проект или цель\n\n"
        "Выберите способ отправки:",
        reply_markup=kb_video_choice(),
        parse_mode="HTML"
    )


@router.callback_query(RegStates.confirming_data, F.data == "edit_data")
async def edit_data(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text("Хорошо, давайте исправим. Введите вашу <b>фамилию</b>:", parse_mode="HTML")
    await state.set_state(RegStates.waiting_lastname)


# Вспомогательные функции
async def continue_registration(message: Message, participant: Participant, state: FSMContext = None):
    """Продолжает регистрацию с нужного шага."""
    if participant.status == ParticipantStatus.DATA_FILLED:
        await message.answer(
            "Вы заполнили анкету. Осталось отправить видео-визитку:",
            reply_markup=kb_video_choice()
        )
    elif participant.status == ParticipantStatus.FILLING_DATA:
        if not participant.last_name:
            await message.answer("Продолжаем. Введите вашу <b>фамилию</b>:", parse_mode="HTML")
            if state:
                await state.set_state(RegStates.waiting_lastname)
        elif not participant.first_name:
            await message.answer("Введите ваше <b>имя</b>:", parse_mode="HTML")
            if state:
                await state.set_state(RegStates.waiting_firstname)
        else:
            await message.answer("Введите ваш <b>город</b>:", reply_markup=kb_cities(), parse_mode="HTML")
            if state:
                await state.set_state(RegStates.waiting_city)


def normalize_phone(phone: str) -> str:
    """Приводит телефон к формату +7XXXXXXXXXX."""
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("8") and len(digits) == 11:
        digits = "7" + digits[1:]
    if not digits.startswith("+"):
        digits = "+" + digits
    return digits


async def find_phone_variants(session, phone: str):
    """Ищет телефон в разных форматах (+7, 8, без кода)."""
    variants = set()
    digits = re.sub(r"\D", "", phone)

    variants.add("+" + digits)
    if digits.startswith("7"):
        variants.add("+7" + digits[1:])
        variants.add("8" + digits[1:])
    if digits.startswith("8"):
        variants.add("+7" + digits[1:])

    for v in variants:
        result = await session.scalar(
            select(WhitelistPhone).where(WhitelistPhone.phone == v)
        )
        if result:
            return result
    return None


def is_valid_name(text: str) -> bool:
    return bool(re.match(r"^[А-ЯЁа-яёA-Za-z\-\s]{2,60}$", text))


def format_summary(data: dict) -> str:
    patronymic = data.get("patronymic") or "—"
    return (
        f"👤 <b>ФИО:</b> {data.get('last_name')} {data.get('first_name')} {patronymic}\n"
        f"📍 <b>Город:</b> {data.get('city')}\n"
        f"🎂 <b>Возраст:</b> {data.get('age')} лет"
    )

"""
Планировщик автоматических напоминаний.
Каждый день в 10:00 (Астана UTC+5) проверяет,
кто не отправил видео, и отправляет напоминание.
"""

import logging
from datetime import datetime, date

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from aiogram import Bot
from sqlalchemy import select

from services.database import AsyncSessionLocal, Participant, ParticipantStatus
from config import settings

logger = logging.getLogger(__name__)


async def send_reminders(bot: Bot) -> int:
    """
    Рассылает напоминания участникам, которые не отправили видео.
    Возвращает количество отправленных напоминаний.
    """
    deadline = datetime.strptime(settings.DEADLINE_DATE, "%Y-%m-%d").date()
    days_left = (deadline - date.today()).days

    if days_left < 0:
        logger.info("Дедлайн прошёл, напоминания не отправляются")
        return 0

    async with AsyncSessionLocal() as session:
        # Участники, которые зашли в бот, но не отправили видео
        participants = await session.scalars(
            select(Participant).where(
                Participant.status.in_([
                    ParticipantStatus.FILLING_DATA,
                    ParticipantStatus.DATA_FILLED,
                ])
            )
        )
        participants = list(participants)

    count = 0
    for participant in participants:
        try:
            if days_left > 5:
                message = (
                    f"👋 Напоминание!\n\n"
                    f"Вы ещё не отправили видео-визитку для 2 этапа гранта KNUS.\n\n"
                    f"📅 Дедлайн: {deadline.strftime('%d.%m.%Y')}\n"
                    f"⏰ Осталось: {days_left} дней\n\n"
                    f"Нажмите /start чтобы продолжить."
                )
            elif days_left > 1:
                message = (
                    f"⚠️ <b>Важно! Дедлайн через {days_left} дня!</b>\n\n"
                    f"Вы не отправили видео-визитку для 2 этапа гранта KNUS.\n\n"
                    f"📅 Последний день: {deadline.strftime('%d.%m.%Y')}\n\n"
                    f"👉 Нажмите /start — это займёт 2 минуты!"
                )
            else:
                message = (
                    f"🚨 <b>ПОСЛЕДНИЙ ДЕНЬ!</b>\n\n"
                    f"Сегодня последний день для отправки видео-визитки.\n\n"
                    f"Не упустите шанс получить грант KNUS!\n\n"
                    f"👉 /start — отправьте видео прямо сейчас!"
                )

            await bot.send_message(
                participant.telegram_id,
                message,
                parse_mode="HTML"
            )

            # Обновляем дату последнего напоминания
            async with AsyncSessionLocal() as session:
                p = await session.scalar(
                    select(Participant).where(Participant.id == participant.id)
                )
                if p:
                    p.reminder_sent = True
                    p.last_reminder_at = datetime.now()
                    await session.commit()

            count += 1

        except Exception as e:
            # Пользователь заблокировал бота или другая ошибка
            logger.warning(
                f"Не удалось отправить напоминание {participant.telegram_id}: {e}")

    logger.info(f"Напоминания отправлены: {count}/{len(participants)}")
    return count


async def start_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="Asia/Almaty")

    # Ежедневное напоминание в 10:00 по Алматы
    scheduler.add_job(
        send_reminders,
        trigger=CronTrigger(hour=12, minute=10),
        args=[bot],
        id="daily_reminder",
        replace_existing=True,
    )

    # Дополнительное напоминание в 18:00 за 3 дня до дедлайна
    async def reminder_if_near_deadline():
        deadline = datetime.strptime(settings.DEADLINE_DATE, "%Y-%m-%d").date()
        days_left = (deadline - date.today()).days
        if days_left <= settings.REMINDER_DAYS_BEFORE:
            await send_reminders(bot)

    scheduler.add_job(
        reminder_if_near_deadline,
        trigger=CronTrigger(hour=18, minute=0),
        id="evening_reminder",
        replace_existing=True,
    )

    scheduler.start()
    return scheduler

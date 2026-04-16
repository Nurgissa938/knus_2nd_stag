from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    BigInteger, String, Integer, DateTime, Text,
    Enum, Boolean, ForeignKey, func
)
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from config import settings

#    Движок базы данных
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


#    Базовый класс
class Base(DeclarativeBase):
    pass


class ParticipantStatus(str, PyEnum):
    NOT_STARTED = "not_started"    # Не начал
    FILLING_DATA = "filling_data"   # Заполняет данные
    DATA_FILLED = "data_filled"    # Данные заполнены
    VIDEO_SENT = "video_sent"     # Видео отправлено
    COMPLETED = "completed"      # Завершил этап


#    Белый список телефонов
class WhitelistPhone(Base):
    __tablename__ = "whitelist_phones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    phone: Mapped[str] = mapped_column(
        String(20), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(
        String(200), nullable=True)  # ФИО из 1 этапа
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now())


#   Участник
class Participant(Base):
    __tablename__ = "participants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, unique=True, index=True, nullable=False)
    telegram_username: Mapped[str] = mapped_column(String(100), nullable=True)

    # Данные из регистрации
    phone: Mapped[str] = mapped_column(String(20), nullable=True)
    last_name: Mapped[str] = mapped_column(String(100), nullable=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=True)
    patronymic: Mapped[str] = mapped_column(String(100), nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=True)
    age: Mapped[int] = mapped_column(Integer, nullable=True)

    # Статус и метаданные
    status: Mapped[ParticipantStatus] = mapped_column(
        Enum(ParticipantStatus),
        default=ParticipantStatus.NOT_STARTED,
        nullable=False
    )

    reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    last_reminder_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now())

    # Связь с видео
    video: Mapped["Video"] = relationship(
        "Video", back_populates="participant", uselist=False)

    @property
    def full_name(self) -> str:
        parts = [self.last_name, self.first_name, self.patronymic]
        return " ".join(p for p in parts if p)


#    Видео или ссылка
class Video(Base):
    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    participant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("participants.id"), unique=True)

    # Один из двух вариантов: файл или ссылка
    file_id: Mapped[str] = mapped_column(
        String(200), nullable=True)   # Telegram file_id
    drive_url: Mapped[str] = mapped_column(
        Text, nullable=True)          # URL на Google Drive
    external_link: Mapped[str] = mapped_column(
        Text, nullable=True)          # Ссылка Instagram/TikTok/YouTube

    duration_seconds: Mapped[int] = mapped_column(
        Integer, nullable=True)       # Длина видео
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=True)

    submitted_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now())

    participant: Mapped["Participant"] = relationship(
        "Participant", back_populates="video")


#    Лог действий (для аудита)
class ActionLog(Base):
    __tablename__ = "action_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now())


#    Инициализация таблиц
async def init_db():
    """Создаёт все таблицы при первом запуске."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncSession:
    """Dependency для получения сессии БД."""
    async with AsyncSessionLocal() as session:
        yield session

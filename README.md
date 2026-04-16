# KNUS Grant Bot

Telegram-бот для сбора заявок участников 2 этапа гранта KNUS.
Участники регистрируются, заполняют анкету и отправляют видео-визитку.

## Стек

- Python 3.12 + aiogram 3
- PostgreSQL (через Supabase или локально)
- Google Sheets API
- Docker + Docker Compose (опционально)

 

## Быстрый старт

### 1. Клонировать репозиторий
 
git clone <ссылка>
cd knus_bot
 

### 2. Создать виртуальное окружение и установить зависимости
 
python -m venv venv

# Windows
venv\Scripts\activate

# Linux / Mac
source venv/bin/activate

pip install -r requirements.txt
 

### 3. Создать .env файл

Скопировать `.env.example` в `.env` и заполнить значения:

 
cp .env.example .env
 

### 4. Положить credentials.json

Файл сервисного аккаунта Google (`credentials.json`) должен лежать рядом с `main.py`.
Получить у владельца бота.

### 5. Запустить
 
python main.py
 

 

## Переменные окружения (.env)

| Переменная | Пример | Описание |
| | | |
| `BOT_TOKEN` | `123456:ABC...` | Токен от @BotFather |
| `ADMIN_IDS` | `[123456789]` | Telegram ID администратора |
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@host:5432/db` | Строка подключения к PostgreSQL |
| `GOOGLE_CREDENTIALS_FILE` | `credentials.json` | Имя файла сервисного аккаунта Google |
| `GOOGLE_SHEET_ID` | `13Ck4JIBfo...` | ID таблицы из URL Google Sheets |
| `TELEGRAM_CHANNEL_ID` | `-1001234567890` | ID канала куда пересылаются видео |
| `DEADLINE_DATE` | `2026-05-01` | Дата дедлайна (YYYY-MM-DD) |
| `REMINDER_DAYS_BEFORE` | `3` | За сколько дней до дедлайна слать напоминания |

### База данных

**Вариант А — Supabase** (уже настроен, ничего менять не нужно):
просто вставить строку подключения от Supabase в `DATABASE_URL`.

**Вариант Б — Docker Compose** (поднимает PostgreSQL автоматически):
 
DATABASE_URL=postgresql+asyncpg://knus_user:ПАРОЛЬ@db:5432/knus_bot
POSTGRES_PASSWORD=ПАРОЛЬ
 
Запустить: `docker-compose up -d`

**Вариант В — свой PostgreSQL на сервере:**
просто указать свою строку подключения в `DATABASE_URL`.

 

## Деплой через Docker

docker-compose up -d        # запустить
docker-compose down         # остановить
docker-compose up -d --build  # пересобрать после изменений
docker logs knus_bot -f     # смотреть логи
 

При первом запуске таблицы создаются автоматически.

 

## Управление белым списком телефонов

Только номера из белого списка могут пройти регистрацию в боте.

**Добавить номера — через бота** (рекомендуется):
Написать боту `/admin` → "Загрузить телефоны" → отправить CSV файл:

phone,full_name
+77001234567,Иванов Иван Иванович
+77009876543,Петрова Анна

Поле `full_name` необязательное — можно слать только номера:
 
phone
+77001234567
+77009876543

## Команды администратора

Написать боту `/admin` — откроется панель с кнопками:

- **Статистика** — сколько участников, по статусам, конверсия
- **Экспорт в Sheets** — выгрузить всех участников в Google таблицу
- **Список без видео** — кто зарегистрировался но не прислал видео
- **Загрузить телефоны** — загрузить CSV с номерами прямо в чате
- **Разослать напоминание** — отправить напоминания вручную

Автоматические напоминания отправляются каждый день в **10:00 и 18:00** по Алмате
участникам которые не отправили видео (если до дедлайна остались дни).

## Структура проекта

knus_bot/
├── handlers/
│   ├── admin.py          # Команды администратора
│   ├── common.py         # /start и общие команды
│   ├── registration.py   # Регистрация участника
│   └── video.py          # Приём видео и ссылок
├── keyboards/
│   └── keyboards.py      # Кнопки и меню
├── middlewares/
│   └── auth.py           # Проверка доступа
├── services/
│   ├── database.py       # Модели и подключение к БД
│   ├── google_sheets.py  # Синхронизация с Google Sheets
│   └── scheduler.py      # Автоматические напоминания
├── main.py               # Точка входа
├── config.py             # Настройки из .env
├── add_phones.py         # Скрипт добавления телефонов
├── remove_phones.py      # Скрипт удаления телефонов
├── clear_data.py         # Скрипт очистки участников
├── .env                  # Секреты
├── .env.example          # Шаблон .env
├── credentials.json      # Ключ Google
├── Dockerfile
└── docker-compose.yml
 
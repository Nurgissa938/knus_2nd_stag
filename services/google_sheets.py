"""
Сервис Google Sheets.
Сохраняет и обновляет данные участников в таблице.
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import List

import gspread
from gspread.exceptions import SpreadsheetNotFound
from google.oauth2.service_account import Credentials

from config import settings

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# Заголовки таблицы
HEADERS = [
    "Telegram ID", "Username", "Фамилия", "Имя", "Отчество",
    "Телефон", "Город", "Возраст", "Статус",
    "Видео (файл/ссылка)", "Drive URL", "Дата регистрации", "Дата видео"
]

TZ_ALMATY = timezone(timedelta(hours=5))


def fmt_dt(dt):
    if not dt:
        return ""
    return dt.replace(tzinfo=timezone.utc).astimezone(TZ_ALMATY).strftime("%d.%m.%Y %H:%M")


class GoogleSheetsService:
    def __init__(self):
        self._client = None
        self._sheet = None

    def _get_client(self):
        if self._client is None:
            creds = Credentials.from_service_account_file(
                settings.GOOGLE_CREDENTIALS_FILE,
                scopes=SCOPES
            )
            self._client = gspread.authorize(creds)
        return self._client

    def _get_sheet(self):
        if self._sheet is None:
            client = self._get_client()
            spreadsheet = client.open_by_key(settings.GOOGLE_SHEET_ID)

            # Берём первый лист или создаём "Участники"
            try:
                self._sheet = spreadsheet.worksheet("Участники")
            except Exception:
                self._sheet = spreadsheet.add_worksheet(
                    "Участники", rows=2000, cols=15)
                self._sheet.append_row(HEADERS)
                # Жирные заголовки
                self._sheet.format("A1:M1", {"textFormat": {"bold": True}})

        return self._sheet

    async def update_participant(self, participant, video=None):
        """Обновляет или добавляет строку участника."""
        try:
            sheet = self._get_sheet()

            video_link = ""
            drive_url = ""
            video_date = ""

            if video:
                if video.external_link:
                    video_link = video.external_link
                elif video.drive_url:
                    drive_url = video.drive_url
                    video_link = "Файл загружен"
                video_date = fmt_dt(video.submitted_at)

            row_data = [
                str(participant.telegram_id),
                participant.telegram_username or "",
                participant.last_name or "",
                participant.first_name or "",
                participant.patronymic or "",
                participant.phone or "",
                participant.city or "",
                str(participant.age) if participant.age else "",
                participant.status.value,
                video_link,
                drive_url,
                fmt_dt(participant.created_at),
                video_date,
            ]

            # Ищем существующую строку по Telegram ID
            try:
                cell = sheet.find(str(participant.telegram_id), in_column=1)
                # Обновляем строку
                row_num = cell.row
                sheet.update(f"A{row_num}:M{row_num}", [row_data])
            except Exception:
                # Не нашли — добавляем новую строку
                sheet.append_row(row_data)

            logger.info(f"Sheets updated for {participant.telegram_id}")

        except Exception as e:
            logger.error(f"Sheets error: {e}")
            raise

    async def export_all(self, participants: list) -> str:
        """Полная перезапись листа с текущими данными. Возвращает URL таблицы."""
        try:
            sheet = self._get_sheet()

            # Очищаем и пишем заново
            sheet.clear()
            all_rows = [HEADERS]

            for p in participants:
                video = p.video
                video_link = ""
                drive_url = ""
                video_date = ""

                if video:
                    if video.external_link:
                        video_link = video.external_link
                    elif video.drive_url:
                        drive_url = video.drive_url
                        video_link = "Файл загружен"
                    video_date = fmt_dt(video.submitted_at)

                all_rows.append([
                    str(p.telegram_id),
                    p.telegram_username or "",
                    p.last_name or "",
                    p.first_name or "",
                    p.patronymic or "",
                    p.phone or "",
                    p.city or "",
                    str(p.age) if p.age else "",
                    p.status.value,
                    video_link,
                    drive_url,
                    fmt_dt(p.created_at),
                    video_date,
                ])

            # Пакетная запись — быстрее чем построчно
            sheet.update("A1", all_rows)
            sheet.format("A1:M1", {"textFormat": {"bold": True}})

            spreadsheet = self._get_client().open_by_key(settings.GOOGLE_SHEET_ID)
            return f"https://docs.google.com/spreadsheets/d/{settings.GOOGLE_SHEET_ID}"

        except Exception as e:
            logger.error(f"Export error: {e}")
            raise


sheets_service = GoogleSheetsService()

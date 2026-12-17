"""Google Sheets through a service account."""
import json
import logging
import re
from typing import Protocol

import gspread
import gspread_asyncio
from google.oauth2.service_account import Credentials

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
HEADER = ["Дата", "Наименование", "Количество", "Цвет"]

_URL = re.compile(r"/spreadsheets/d/([a-zA-Z0-9_-]+)")


def spreadsheet_id_from(text: str) -> str | None:
    """Spreadsheet ID from a link (or the bare ID)."""
    text = text.strip()
    if match := _URL.search(text):
        return match.group(1)
    if re.fullmatch(r"[a-zA-Z0-9_-]{20,}", text):
        return text
    return None


class SheetError(Exception):
    """Something the admin has to fix: no access, wrong spreadsheet or sheet."""


class Sheets(Protocol):
    @property
    def account_email(self) -> str: ...

    async def check(self, spreadsheet_id: str, worksheet: str = "") -> None: ...

    async def append(self, spreadsheet_id: str, worksheet: str, values: list[str]) -> None: ...


class GoogleSheets:
    def __init__(self, credentials_path: str):
        self.credentials_path = credentials_path
        with open(credentials_path, encoding="utf-8") as file:
            self._email = json.load(file).get("client_email", "")
        self._manager = gspread_asyncio.AsyncioGspreadClientManager(self._credentials)

    def _credentials(self) -> Credentials:
        return Credentials.from_service_account_file(self.credentials_path, scopes=SCOPES)

    @property
    def account_email(self) -> str:
        return self._email

    async def _worksheet(self, spreadsheet_id: str, worksheet: str):
        client = await self._manager.authorize()
        try:
            spreadsheet = await client.open_by_key(spreadsheet_id)
            return await (spreadsheet.worksheet(worksheet) if worksheet else spreadsheet.get_worksheet(0))
        except gspread.exceptions.WorksheetNotFound as error:
            raise SheetError(f"В таблице нет листа «{worksheet}».") from error
        except (gspread.exceptions.SpreadsheetNotFound, gspread.exceptions.APIError) as error:
            log.warning("cannot open spreadsheet %s: %s", spreadsheet_id, error)
            raise SheetError(
                f"Не получается открыть таблицу. Проверьте ссылку и дайте доступ редактора для {self._email}."
            ) from error

    async def check(self, spreadsheet_id: str, worksheet: str = "") -> None:
        ws = await self._worksheet(spreadsheet_id, worksheet)
        if not await ws.row_values(1):
            await ws.append_row(HEADER)

    async def append(self, spreadsheet_id: str, worksheet: str, values: list[str]) -> None:
        ws = await self._worksheet(spreadsheet_id, worksheet)
        try:
            # RAW: "1/2" or "+7..." stay text instead of turning into dates and formulas
            await ws.append_row(values, value_input_option="RAW")
        except gspread.exceptions.APIError as error:
            log.warning("cannot append to %s: %s", spreadsheet_id, error)
            raise SheetError(f"Google не дал записать строку. Проверьте, что у {self._email} есть права редактора.") from error

import os

import pytest
from aiogram.fsm.storage.memory import MemoryStorage

os.environ.update({"BOT_TOKEN": "123456:TEST", "OWNER_ID": "1", "GROUP_ID": "-100500", "TIMEZONE": "UTC"})

from paint_bot.__main__ import build_dispatcher  # noqa: E402
from paint_bot.sheets import SheetError  # noqa: E402
from paint_bot.storage import Storage  # noqa: E402
from tests.fakes import Telegram  # noqa: E402


class FakeSheets:
    account_email = "bot@project.iam.gserviceaccount.com"

    def __init__(self):
        self.rows: dict[tuple[str, str], list[list[str]]] = {}
        self.known = {"good-spreadsheet-id-1234567890": {"", "Заказы"}}
        self.broken = False

    async def check(self, spreadsheet_id: str, worksheet: str = "") -> None:
        if spreadsheet_id not in self.known:
            raise SheetError("Не получается открыть таблицу.")
        if worksheet not in self.known[spreadsheet_id]:
            raise SheetError(f"В таблице нет листа «{worksheet}».")

    async def append(self, spreadsheet_id: str, worksheet: str, values: list[str]) -> None:
        if self.broken:
            raise SheetError("Нет доступа.")
        await self.check(spreadsheet_id, worksheet)
        self.rows.setdefault((spreadsheet_id, worksheet), []).append(values)


# aiogram routers can be attached to one dispatcher only: build it once, swap its dependencies
_DP = build_dispatcher(storage=None, sheets=None)


@pytest.fixture
def storage(tmp_path) -> Storage:
    return Storage(tmp_path / "settings.json")


@pytest.fixture
def sheets() -> FakeSheets:
    return FakeSheets()


@pytest.fixture
def tg(storage, sheets) -> Telegram:
    _DP["storage"] = storage
    _DP["sheets"] = sheets
    _DP.fsm.storage = MemoryStorage()
    return Telegram(_DP)


@pytest.fixture(autouse=True)
def no_swallowed_errors(caplog):
    yield
    errors = [r for r in caplog.records if r.name == "paint_bot.handlers" and r.levelname == "ERROR"]
    assert not errors, errors[0].exc_info

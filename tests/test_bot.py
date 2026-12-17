import json

from aiogram.methods import SendPhoto
from aiogram.types import Chat

from paint_bot.keyboards import MenuCb, StaffCb, StatusCb
from paint_bot.sheets import spreadsheet_id_from
from paint_bot.storage import Storage

OWNER, CLERK, STRANGER = 1, 10, 99
SHEET_ID = "good-spreadsheet-id-1234567890"
GROUP = Chat(id=-100500, type="supergroup")


def test_spreadsheet_id_from_links():
    assert spreadsheet_id_from(f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit#gid=0") == SHEET_ID
    assert spreadsheet_id_from(f"https://docs.google.com/spreadsheets/d/{SHEET_ID}") == SHEET_ID
    assert spreadsheet_id_from(SHEET_ID) == SHEET_ID
    assert spreadsheet_id_from("https://example.com") is None


async def test_storage_reads_the_old_format_and_survives_restart(tmp_path):
    path = tmp_path / "bot_datas.json"
    path.write_text(json.dumps({"users": [[10, "Аня"]], "table_id": "abc", "list": "Лист1"}), encoding="utf-8-sig")
    storage = Storage(path)
    assert storage.is_staff(10) and storage.state.spreadsheet_id == "abc" and storage.state.worksheet == "Лист1"

    assert await storage.add_staff(11, "Боря")
    assert not await storage.add_staff(11, "Боря")
    assert (await storage.remove_staff(10)).name == "Аня"
    reloaded = Storage(path)
    assert [s.id for s in reloaded.state.staff] == [11]


async def test_strangers_get_their_id_and_nothing_else(tg, storage):
    stranger = tg.user(STRANGER)
    await stranger.send("/start")
    assert "<code>99</code>" in stranger.texts()[-1]
    await stranger.press(MenuCb(action="staff_add").pack())
    assert "недоступна" in stranger.alert()


async def test_owner_manages_staff(tg, storage):
    owner = tg.user(OWNER)
    await owner.press(MenuCb(action="staff_add").pack())
    await owner.send("Аня")
    await owner.send("abc")
    assert "число" in owner.texts()[-1]
    await owner.send(str(CLERK))
    assert storage.is_staff(CLERK)

    clerk = tg.user(CLERK)
    await clerk.send("/start")
    assert "Заказы" in clerk.texts()[-1]
    await clerk.press(MenuCb(action="staff").pack())  # staff can't manage staff
    assert "недоступна" in clerk.alert()

    await owner.press(StaffCb(user_id=CLERK).pack())
    assert not storage.is_staff(CLERK)


async def test_connect_spreadsheet(tg, storage, sheets):
    owner = tg.user(OWNER)
    await owner.press(MenuCb(action="table_set").pack())
    await owner.send("https://example.com")
    assert "не похоже" in owner.texts()[-1]
    await owner.send("https://docs.google.com/spreadsheets/d/unknown-spreadsheet-000000000/edit")
    assert "Не получается" in owner.texts()[-1]
    await owner.send(f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit#gid=0")
    assert storage.state.spreadsheet_id == SHEET_ID
    assert sheets.account_email in owner.texts()[-1]

    await owner.press(MenuCb(action="sheet_set").pack())
    await owner.send("Нет такого")
    assert "нет листа" in owner.texts()[-1]
    await owner.send("Заказы")
    assert storage.state.worksheet == "Заказы"


async def fill_order(user, photo=True):
    await user.press(MenuCb(action="new").pack())
    await user.press(MenuCb(action="today").pack())
    for answer in ("Иванов Иван", "+7 700 000 00 00", "Краска <белая>", "3", "RAL 9010"):
        await user.send(answer)
    if photo:
        await user.send_photo("")


async def test_order_goes_to_sheet_and_group(tg, storage, sheets):
    await storage.set_spreadsheet(SHEET_ID)
    await storage.add_staff(CLERK, "Аня")
    clerk = tg.user(CLERK)

    await fill_order(clerk, photo=False)
    await clerk.send("не фото")
    assert "фотографию" in clerk.texts()[-1]
    await clerk.send_photo("")
    await clerk.press(MenuCb(action="save").pack())

    assert sheets.rows[(SHEET_ID, "")] == [[sheets_today(), "Краска <белая>", "3", "RAL 9010"]]
    card = [r for r in tg.session.of(SendPhoto) if r.chat_id == GROUP.id][-1]
    assert "Краска &lt;белая&gt;" in card.caption and "+7 700 000 00 00" in card.caption
    assert "записан в таблицу и отправлен" in clerk.texts()[-1]

    # status buttons work for staff only
    await clerk.press(StatusCb(value="paid").pack(), chat=GROUP)
    assert "Оплачен" in clerk.alert()
    await tg.user(STRANGER).press(StatusCb(value="paid").pack(), chat=GROUP)
    assert "недоступна" in tg.session.alerts()[-1]


def sheets_today() -> str:
    from datetime import UTC, datetime
    return datetime.now(UTC).strftime("%d.%m.%Y")


async def test_order_needs_a_spreadsheet_and_is_kept_on_errors(tg, storage, sheets):
    owner = tg.user(OWNER)
    await owner.press(MenuCb(action="new").pack())
    assert "подключите Google-таблицу" in owner.texts()[-1]

    await storage.set_spreadsheet(SHEET_ID)
    await fill_order(owner)
    sheets.broken = True
    await owner.press(MenuCb(action="save").pack())
    assert "не сохранён" in owner.texts()[-1]
    sheets.broken = False
    await owner.press(MenuCb(action="save").pack())  # the order was kept, retry works
    assert len(sheets.rows[(SHEET_ID, "")]) == 1

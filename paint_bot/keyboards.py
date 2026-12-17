from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton as Button
from aiogram.types import InlineKeyboardMarkup


class MenuCb(CallbackData, prefix="m"):
    # menu | new | today | save | staff | staff_add | staff_remove | table | table_set | sheet_set
    action: str


class StaffCb(CallbackData, prefix="sf"):
    user_id: int


class StatusCb(CallbackData, prefix="st"):
    # choose | unpaid | paid
    value: str


STATUSES = {"unpaid": "🔴 Не оплачен", "paid": "🟢 Оплачен"}


def _markup(rows: list[list[Button]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _btn(text: str, action: str) -> Button:
    return Button(text=text, callback_data=MenuCb(action=action).pack())


def main_menu(is_owner: bool) -> InlineKeyboardMarkup:
    rows = [[_btn("📦 Новый заказ", "new")], [_btn("🗂 Таблица", "table")]]
    if is_owner:
        rows.append([_btn("👤 Сотрудники", "staff")])
    return _markup(rows)


def cancel() -> InlineKeyboardMarkup:
    return _markup([[_btn("✖️ Отменить", "menu")]])


def date_step(today: str) -> InlineKeyboardMarkup:
    return _markup([[_btn(f"📅 Сегодня, {today}", "today")], [_btn("✖️ Отменить", "menu")]])


def confirm_order() -> InlineKeyboardMarkup:
    return _markup([[_btn("✅ Сохранить", "save"), _btn("✖️ Отменить", "menu")]])


def back() -> InlineKeyboardMarkup:
    return _markup([[_btn("🏠 В меню", "menu")]])


def staff_menu(staff: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    rows = [
        [Button(text=f"✖️ {name} ({user_id})", callback_data=StaffCb(user_id=user_id).pack())]
        for user_id, name in staff
    ]
    rows.append([_btn("➕ Добавить сотрудника", "staff_add")])
    rows.append([_btn("🏠 В меню", "menu")])
    return _markup(rows)


def table_menu(has_table: bool) -> InlineKeyboardMarkup:
    rows = [[_btn("🔗 Сменить таблицу" if has_table else "🔗 Подключить таблицу", "table_set")]]
    if has_table:
        rows.append([_btn("📄 Выбрать лист", "sheet_set")])
    rows.append([_btn("🏠 В меню", "menu")])
    return _markup(rows)


def status(value: str = "") -> InlineKeyboardMarkup:
    label = STATUSES.get(value, "не указан")
    return _markup([[Button(text=f"Статус: {label}", callback_data=StatusCb(value="choose").pack())]])


def status_choice() -> InlineKeyboardMarkup:
    return _markup([[Button(text=text, callback_data=StatusCb(value=value).pack()) for value, text in STATUSES.items()]])

import contextlib
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart, Filter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, ErrorEvent, InlineKeyboardMarkup, Message, TelegramObject

from paint_bot import keyboards as kb
from paint_bot.config import get_config
from paint_bot.keyboards import MenuCb, StaffCb, StatusCb
from paint_bot.sheets import SheetError, Sheets, spreadsheet_id_from
from paint_bot.storage import Storage

log = logging.getLogger(__name__)

MAX_FIELD = 200


class OrderForm(StatesGroup):
    date = State()
    customer = State()
    phone = State()
    product = State()
    quantity = State()
    color = State()
    photo = State()
    confirm = State()


class StaffForm(StatesGroup):
    name = State()
    user_id = State()


class TableForm(StatesGroup):
    url = State()
    worksheet = State()


# --- access ---

def is_owner(user_id: int) -> bool:
    return user_id == get_config().owner_id


class IsOwner(Filter):
    async def __call__(self, event: TelegramObject) -> bool:
        user = getattr(event, "from_user", None)
        return user is not None and is_owner(user.id)


class IsStaff(Filter):
    """The owner or anyone on the staff list."""

    async def __call__(self, event: TelegramObject, storage: Storage) -> bool:
        user = getattr(event, "from_user", None)
        return user is not None and (is_owner(user.id) or storage.is_staff(user.id))


def esc(text: object) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def show(event: Message | CallbackQuery, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
    if isinstance(event, CallbackQuery):
        with contextlib.suppress(TelegramBadRequest):
            await event.answer()
        try:
            await event.message.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest as error:
            if "message is not modified" in str(error):
                return
        await event.message.answer(text, reply_markup=markup)
        return
    await event.answer(text, reply_markup=markup)


def today() -> str:
    tz = ZoneInfo(get_config().timezone)
    return datetime.now(tz).strftime("%d.%m.%Y")


router = Router()
private = Router()
private.message.filter(F.chat.type == "private", IsStaff())
private.callback_query.filter(F.message.chat.type == "private", IsStaff())
owner = Router()
owner.message.filter(F.chat.type == "private", IsOwner())
owner.callback_query.filter(F.message.chat.type == "private", IsOwner())
group = Router()
group.callback_query.filter(IsStaff())


@router.errors()
async def on_error(event: ErrorEvent) -> bool:
    log.exception("error while handling update %s", event.update.update_id, exc_info=event.exception)
    with contextlib.suppress(Exception):
        if query := event.update.callback_query:
            await query.answer("❌ Что-то пошло не так. Попробуйте ещё раз.", show_alert=True)
        elif message := event.update.message:
            await message.answer("❌ Что-то пошло не так. Попробуйте ещё раз: /start")
    return True


# --- menu ---

MENU = "🎨 <b>Заказы</b>\n\nДобавьте новый заказ — он запишется в Google-таблицу и появится в группе."


@private.message(CommandStart())
@private.message(Command("menu", "cancel"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(MENU, reply_markup=kb.main_menu(is_owner(message.from_user.id)))


@private.callback_query(MenuCb.filter(F.action == "menu"))
async def open_menu(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show(query, MENU, kb.main_menu(is_owner(query.from_user.id)))


# --- new order ---

STEPS = {
    OrderForm.customer: ("customer", OrderForm.phone, "📱 Номер телефона клиента:"),
    OrderForm.phone: ("phone", OrderForm.product, "📦 Наименование товара:"),
    OrderForm.product: ("product", OrderForm.quantity, "🔢 Количество:"),
    OrderForm.quantity: ("quantity", OrderForm.color, "🎨 Цвет:"),
    OrderForm.color: ("color", OrderForm.photo, "📷 Фото товара:"),
}


def order_card(data: dict) -> str:
    return (
        f"📅 Дата: <code>{esc(data['date'])}</code>\n"
        f"👤 ФИО: <code>{esc(data['customer'])}</code>\n"
        f"📱 Телефон: <code>{esc(data['phone'])}</code>\n\n"
        f"📦 Товар: <code>{esc(data['product'])}</code>\n"
        f"🔢 Количество: <code>{esc(data['quantity'])}</code>\n"
        f"🎨 Цвет: <code>{esc(data['color'])}</code>"
    )


@private.message(Command("new"))
@private.callback_query(MenuCb.filter(F.action == "new"))
async def new_order(event: Message | CallbackQuery, state: FSMContext, storage: Storage) -> None:
    await state.clear()
    if not storage.state.spreadsheet_id:
        text = "Сначала подключите Google-таблицу: 🗂 Таблица."
        await show(event, text, kb.main_menu(is_owner(event.from_user.id)))
        return
    await state.set_state(OrderForm.date)
    await show(event, "📅 Дата заказа — напишите или нажмите «Сегодня»:", kb.date_step(today()))


@private.callback_query(OrderForm.date, MenuCb.filter(F.action == "today"))
async def order_today(query: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(date=today())
    await state.set_state(OrderForm.customer)
    await show(query, "👤 ФИО клиента:", kb.cancel())


@private.message(OrderForm.date, F.text)
async def order_date(message: Message, state: FSMContext) -> None:
    await state.update_data(date=message.text.strip()[:MAX_FIELD])
    await state.set_state(OrderForm.customer)
    await message.answer("👤 ФИО клиента:", reply_markup=kb.cancel())


@private.message(F.text, OrderForm.customer)
@private.message(F.text, OrderForm.phone)
@private.message(F.text, OrderForm.product)
@private.message(F.text, OrderForm.quantity)
@private.message(F.text, OrderForm.color)
async def order_field(message: Message, state: FSMContext) -> None:
    key, next_state, prompt = STEPS[await state.get_state()]
    await state.update_data({key: message.text.strip()[:MAX_FIELD]})
    await state.set_state(next_state)
    await message.answer(prompt, reply_markup=kb.cancel())


@private.message(OrderForm.photo, F.photo)
async def order_photo(message: Message, state: FSMContext) -> None:
    await state.update_data(photo=message.photo[-1].file_id)  # the largest size
    await state.set_state(OrderForm.confirm)
    data = await state.get_data()
    await message.answer_photo(data["photo"], caption=order_card(data))
    await message.answer("Всё верно? Заказ запишется в таблицу и появится в группе.", reply_markup=kb.confirm_order())


@private.message(OrderForm.photo)
async def order_not_photo(message: Message) -> None:
    await message.answer("Пришлите фотографию товара (как фото, не файлом).", reply_markup=kb.cancel())


@private.message(OrderForm.date)
@private.message(OrderForm.customer)
@private.message(OrderForm.phone)
@private.message(OrderForm.product)
@private.message(OrderForm.quantity)
@private.message(OrderForm.color)
async def order_not_text(message: Message) -> None:
    await message.answer("Напишите ответ текстом.", reply_markup=kb.cancel())


@private.callback_query(OrderForm.confirm, MenuCb.filter(F.action == "save"))
async def order_save(query: CallbackQuery, state: FSMContext, storage: Storage, sheets: Sheets, bot: Bot) -> None:
    data = await state.get_data()
    menu = kb.main_menu(is_owner(query.from_user.id))
    try:
        await sheets.append(
            storage.state.spreadsheet_id, storage.state.worksheet,
            [data["date"], data["product"], data["quantity"], data["color"]],
        )
    except SheetError as error:
        await show(query, f"⚠️ Заказ не сохранён. {esc(error)}\n\nИсправьте в 🗂 Таблица и нажмите «Сохранить» ещё раз.",
                   kb.confirm_order())
        return

    await state.clear()
    log.info("user %s added an order: %s", query.from_user.id, data["product"])
    try:
        await bot.send_photo(get_config().group_id, data["photo"], caption=order_card(data), reply_markup=kb.status())
    except TelegramBadRequest as error:
        log.warning("cannot post to the group: %s", error)
        await show(query, "✅ Заказ записан в таблицу, но в группу отправить не получилось — "
                          "проверьте, что бот в группе и GROUP_ID указан верно.", menu)
        return
    await show(query, "✅ Заказ записан в таблицу и отправлен в группу.", menu)


# --- order status in the group ---

@group.callback_query(StatusCb.filter(F.value == "choose"))
async def status_choose(query: CallbackQuery) -> None:
    await query.message.edit_reply_markup(reply_markup=kb.status_choice())
    await query.answer()


@group.callback_query(StatusCb.filter(F.value.in_(kb.STATUSES)))
async def status_set(query: CallbackQuery, callback_data: StatusCb) -> None:
    await query.message.edit_reply_markup(reply_markup=kb.status(callback_data.value))
    await query.answer(kb.STATUSES[callback_data.value])
    log.info("user %s set order %s to %s", query.from_user.id, query.message.message_id, callback_data.value)


# --- spreadsheet ---

def table_text(storage: Storage, sheets: Sheets) -> str:
    state = storage.state
    if not state.spreadsheet_id:
        text = "🗂 Таблица не подключена."
    else:
        text = (
            f"🗂 <b>Таблица</b>\n{esc(state.spreadsheet_url)}\n\n"
            f"Лист: <b>{esc(state.worksheet) if state.worksheet else 'первый в таблице'}</b>"
        )
    return text + (
        f"\n\nЧтобы бот мог писать в таблицу, откройте «Настройки доступа» в ней и добавьте редактором "
        f"<code>{esc(sheets.account_email)}</code>."
    )


@private.message(Command("table"))
@private.callback_query(MenuCb.filter(F.action == "table"))
async def table(event: Message | CallbackQuery, state: FSMContext, storage: Storage, sheets: Sheets) -> None:
    await state.clear()
    await show(event, table_text(storage, sheets), kb.table_menu(bool(storage.state.spreadsheet_id)))


@private.callback_query(MenuCb.filter(F.action == "table_set"))
async def table_set(query: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(TableForm.url)
    await show(query, "🔗 Пришлите ссылку на Google-таблицу.", kb.cancel())


@private.message(TableForm.url, F.text)
async def table_url(message: Message, state: FSMContext, storage: Storage, sheets: Sheets) -> None:
    spreadsheet_id = spreadsheet_id_from(message.text)
    if spreadsheet_id is None:
        await message.answer("Это не похоже на ссылку на Google-таблицу. Она выглядит так:\n"
                             "https://docs.google.com/spreadsheets/d/…/edit", reply_markup=kb.cancel())
        return
    try:
        await sheets.check(spreadsheet_id)
    except SheetError as error:
        await message.answer(f"⚠️ {esc(error)}", reply_markup=kb.cancel())
        return
    await storage.set_spreadsheet(spreadsheet_id)
    await state.clear()
    log.info("user %s connected spreadsheet %s", message.from_user.id, spreadsheet_id)
    await message.answer("✅ Таблица подключена.\n\n" + table_text(storage, sheets), reply_markup=kb.table_menu(True))


@private.callback_query(MenuCb.filter(F.action == "sheet_set"))
async def sheet_set(query: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(TableForm.worksheet)
    await show(query, "📄 Напишите название листа, например <code>Лист1</code>.\n"
                      "Отправьте <code>-</code>, чтобы писать в первый лист.", kb.cancel())


@private.message(TableForm.worksheet, F.text)
async def sheet_name(message: Message, state: FSMContext, storage: Storage, sheets: Sheets) -> None:
    worksheet = "" if message.text.strip() == "-" else message.text.strip()
    try:
        await sheets.check(storage.state.spreadsheet_id, worksheet)
    except SheetError as error:
        await message.answer(f"⚠️ {esc(error)}", reply_markup=kb.cancel())
        return
    await storage.set_worksheet(worksheet)
    await state.clear()
    await message.answer("✅ Лист выбран.\n\n" + table_text(storage, sheets), reply_markup=kb.table_menu(True))


# --- staff (owner only) ---

def staff_text(storage: Storage) -> str:
    if not storage.state.staff:
        return "👤 Сейчас доступ к боту есть только у вас."
    lines = [f"{i}. {esc(s.name)} — <code>{s.id}</code>" for i, s in enumerate(storage.state.staff, start=1)]
    return "👤 <b>Сотрудники с доступом к боту</b>\n\n" + "\n".join(lines) + "\n\nНажмите на сотрудника, чтобы убрать доступ."


@owner.message(Command("users", "staff"))
@owner.callback_query(MenuCb.filter(F.action == "staff"))
async def staff(event: Message | CallbackQuery, state: FSMContext, storage: Storage) -> None:
    await state.clear()
    await show(event, staff_text(storage), kb.staff_menu([(s.id, s.name) for s in storage.state.staff]))


@owner.callback_query(StaffCb.filter())
async def staff_remove(query: CallbackQuery, callback_data: StaffCb, storage: Storage) -> None:
    removed = await storage.remove_staff(callback_data.user_id)
    if removed:
        log.info("owner removed staff %s", removed.id)
    await show(query, staff_text(storage), kb.staff_menu([(s.id, s.name) for s in storage.state.staff]))


@owner.callback_query(MenuCb.filter(F.action == "staff_add"))
async def staff_add(query: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(StaffForm.name)
    await show(query, "Как зовут сотрудника?", kb.cancel())


@owner.message(StaffForm.name, F.text)
async def staff_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text.strip()[:64])
    await state.set_state(StaffForm.user_id)
    await message.answer("Теперь его Telegram ID — числом. Сотрудник может узнать свой ID, написав этому боту — бот ответит им.",
                         reply_markup=kb.cancel())


@owner.message(StaffForm.user_id, F.text)
async def staff_id(message: Message, state: FSMContext, storage: Storage) -> None:
    text = message.text.strip()
    if not text.isdigit():
        await message.answer("ID — это число, например <code>123456789</code>.", reply_markup=kb.cancel())
        return
    name = (await state.get_data())["name"]
    await state.clear()
    added = await storage.add_staff(int(text), name)
    note = f"✅ {esc(name)} получил доступ к боту." if added else "Этот сотрудник уже в списке."
    await message.answer(note + "\n\n" + staff_text(storage),
                         reply_markup=kb.staff_menu([(s.id, s.name) for s in storage.state.staff]))


strangers = Router()


@strangers.message(F.chat.type == "private")
async def no_access(message: Message) -> None:
    await message.answer(
        f"У вас нет доступа к этому боту. Передайте владельцу ваш ID: <code>{message.from_user.id}</code>"
    )


@strangers.callback_query()
async def stale(query: CallbackQuery) -> None:
    await query.answer("Эта кнопка недоступна. Откройте меню: /start", show_alert=True)


router.include_routers(owner, private, group, strangers)

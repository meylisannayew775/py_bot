
import asyncio
import html
import io
import logging
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, CallbackQuery
from aiogram.exceptions import TelegramBadRequest

import config
import analytics
import keyboards
from session import load_session, save_session, all_sessions

# --- Логирование в файл ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(config.LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("py_bot")

# --- Инициализация бота ---
bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())


# --- FSM: состояния бота ---
class BotState(StatesGroup):
    MENU = State()
    UPLOAD = State()
    WAIT_NAME = State()
    BROADCAST = State()


# --- Экраны правятся через edit_text (анти-флуд) ---
async def show_screen(chat_id: int, user_id: int, text: str, keyboard) -> None:
    session = load_session(user_id)
    screen_id = session.get("screen_message_id")
    screen_chat = session.get("screen_chat_id")
    if screen_id and screen_chat == chat_id:
        try:
            await bot.edit_message_text(
                text=text, chat_id=chat_id, message_id=screen_id, reply_markup=keyboard
            )
            return
        except TelegramBadRequest as e:
            if "message is not modified" in str(e):
                return  # текст не изменился — это нормально
            logger.info("Экран %s недоступен (%s), отправляем новый", screen_id, e)
        except Exception as e:
            logger.info("Не удалось отредактировать экран %s: %s", screen_id, e)
    msg = await bot.send_message(chat_id, text, reply_markup=keyboard)
    session["screen_message_id"] = msg.message_id
    session["screen_chat_id"] = chat_id
    save_session(user_id, session)


def menu_text(session: dict) -> str:
    name = html.escape(session.get("name") or "—")
    sub = "✅" if session.get("subscribed") else "❌"
    return (
        "🕵️ <b>Sound Spy — сервис-аналитик</b>\n\n"
        f"Игрок: <code>{name}</code>\n"
        f"Подписка на уведомления: {sub}\n\n"
        "Выберите действие:"
    )


# --- Команды (без StateFilter, работают из любого состояния) ---
@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    session = load_session(message.from_user.id)
    save_session(message.from_user.id, session)
    await show_screen(message.chat.id, message.from_user.id,
                      menu_text(session), keyboards.menu_keyboard())
    logger.info("Команда /start от user_id=%s", message.from_user.id)


@dp.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "ℹ️ <b>Как пользоваться</b>\n"
        "1. «Загрузить результаты» — пришлите CSV из игры.\n"
        "2. «Топ игроков» — таблица лидеров.\n"
        "3. «Моя статистика» — введите имя игрока.\n"
        "4. «Подписка» — уведомления о новых результатах."
    )


# --- Callback-кнопки ---
@dp.callback_query(F.data == "back")
async def cb_back(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BotState.MENU)
    session = load_session(callback.from_user.id)
    await show_screen(callback.message.chat.id, callback.from_user.id,
                      menu_text(session), keyboards.menu_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "top")
async def cb_top(callback: CallbackQuery) -> None:
    records = analytics.load_records()
    if not records:
        text = "📭 Пока нет данных. Загрузите файл результатов."
    else:
        session = load_session(callback.from_user.id)
        text = "🏆 <b>Таблица лидеров</b>\n<pre>" + html.escape(
            analytics.format_leaderboard(records, session.get("name"))) + "</pre>"
    await show_screen(callback.message.chat.id, callback.from_user.id,
                      text, keyboards.back_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "stats")
async def cb_stats(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BotState.WAIT_NAME)
    await callback.message.answer("Введите имя игрока:")
    await callback.answer()


@dp.message(StateFilter(BotState.WAIT_NAME), F.text)
async def handle_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()[:30]
    session = load_session(message.from_user.id)
    session["name"] = name
    save_session(message.from_user.id, session)
    await state.set_state(BotState.MENU)
    records = analytics.load_records()
    stats = analytics.player_stats(records, name)
    if not stats:
        text = f"👤 <b>{html.escape(name)}</b> — данных пока нет."
    else:
        best = f"{stats['best_time']:.1f}s" if stats["best_time"] is not None else "—"
        text = (
            f"👤 <b>Статистика: {html.escape(name)}</b>\n"
            f"Игр: {stats['games']}\nПобед: {stats['wins']}\n"
            f"Лучшее время: {best}\n"
            f"Среднее число тревог: {stats['avg_alerts']:.1f}"
        )
    await show_screen(message.chat.id, message.from_user.id,
                      text, keyboards.back_keyboard())


@dp.callback_query(F.data == "achievements")
async def cb_achievements(callback: CallbackQuery) -> None:
    session = load_session(callback.from_user.id)
    name = session.get("name")
    if not name:
        await callback.answer("Сначала введите имя в «Моя статистика»", show_alert=True)
        return
    achs = analytics.achievements(analytics.load_records(), name)
    lines = ["🏅 <b>Достижения</b>"]
    for a in achs:
        icon = "✅" if a.unlocked else "🔒"
        lines.append(f"{icon} <b>{a.title}</b> — {a.desc}")
    await show_screen(callback.message.chat.id, callback.from_user.id,
                      "\n".join(lines), keyboards.back_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "upload")
async def cb_upload(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BotState.UPLOAD)
    await callback.message.answer("Пришлите файл с результатами (CSV). Отмена — /start")
    await callback.answer()


@dp.callback_query(F.data == "subscribe")
async def cb_subscribe(callback: CallbackQuery) -> None:
    session = load_session(callback.from_user.id)
    session["subscribed"] = not session.get("subscribed", False)
    save_session(callback.from_user.id, session)
    await callback.answer("Подписка обновлена")
    await show_screen(callback.message.chat.id, callback.from_user.id,
                      menu_text(session), keyboards.menu_keyboard())


# --- Приём и разбор файла из чата ---
@dp.message(StateFilter(BotState.UPLOAD), F.document)
async def handle_upload(message: Message, state: FSMContext) -> None:
    user_id = message.from_user.id
    doc = message.document
    if doc.file_size and doc.file_size > 5 * 1024 * 1024:
        await message.answer("⚠️ Файл слишком большой (макс. 5 МБ)")
        return
    buffer = io.BytesIO()
    await bot.download(doc, destination=buffer)
    text = buffer.getvalue().decode("utf-8-sig", errors="replace")
    records, errors = analytics.parse_scores_text(text)
    added = analytics.append_records(records)
    await state.set_state(BotState.MENU)
    report = (f"📥 <b>Загрузка завершена</b>\n"
              f"Добавлено записей: {added}\nОтклонено строк: {len(errors)}")
    if errors:
        report += "\n<pre>" + html.escape("\n".join(errors[:5])) + "</pre>"
    await show_screen(message.chat.id, user_id, report, keyboards.menu_keyboard())
    logger.info("Загрузка user_id=%s: +%d записей, %d ошибок", user_id, added, len(errors))
    # Уведомления подписчикам
    for sub_id, sub in all_sessions():
        if sub.get("subscribed") and sub_id != user_id:
            try:
                await bot.send_message(sub_id, f"🔔 Новые результаты в базе! (+{added})")
            except Exception:
                pass


# --- Админ-команды ---
@dp.message(Command("broadcast"))
async def cmd_broadcast(message: Message, state: FSMContext) -> None:
    if message.from_user.id != config.ADMIN_ID:
        await message.answer("⛔ Только для администратора")
        return
    await state.set_state(BotState.BROADCAST)
    await message.answer("Введите текст рассылки:")


@dp.message(StateFilter(BotState.BROADCAST), F.text)
async def handle_broadcast(message: Message, state: FSMContext) -> None:
    sent = 0
    for user_id, sub in all_sessions():
        if sub.get("subscribed"):
            try:
                await bot.send_message(user_id, f"📢 {message.text}")
                sent += 1
            except Exception:
                pass
    await state.clear()
    await message.answer(f"✅ Рассылка отправлена: {sent} подписчикам")


# --- Глобальный обработчик ошибок ---
@dp.errors()
async def on_error(event) -> bool:
    logger.error("Ошибка апдейта: %s", event.exception, exc_info=True)
    if event.update.message:
        try:
            await bot.send_message(event.update.message.chat.id,
                                   "⚠️ Временный сбой. Попробуйте /start")
        except Exception:
            pass
    return True


async def main() -> None:
    logger.info("Бот запущен %s", datetime.now())
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
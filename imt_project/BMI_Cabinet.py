import asyncio
import sqlite3
from datetime import datetime, timedelta
from werkzeug.security import check_password_hash

from aiogram import Bot, Dispatcher, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import Command

API_TOKEN = "8004314552:AAHowRUno0NyqggHzei-_xFL5ekLM4AiTIE"

bot = Bot(token=API_TOKEN)
dp = Dispatcher()

# --- БД нагадувань ---
conn = sqlite3.connect("reminders.db")
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    text TEXT NOT NULL,
    time TEXT NOT NULL,
    status TEXT DEFAULT 'active'
)
""")
conn.commit()

# --- БД користувачів ---
user_conn = sqlite3.connect("instance/site.db")
user_cur = user_conn.cursor()

# --- Головне меню ---
main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="➕ Створити нагадування")],
        [KeyboardButton(text="📋 Мої нагадування")],
        [KeyboardButton(text="⚖️ Розрахувати ІМТ")],
        [KeyboardButton(text="🎵 Мої плейлісти")],
        [KeyboardButton(text="🚪 Вийти з акаунту")]
    ],
    resize_keyboard=True
)

# --- Стан користувача ---
user_states = {}          # user_id: {"state": str, "data": {}, "site_user_id": int}
authorized_users = set()  # хто авторизувався


# --- Очистка "done" ---
def cleanup_done_reminders():
    cursor.execute("DELETE FROM reminders WHERE status = 'done'")
    conn.commit()
    cursor.execute("VACUUM")  # скидання AUTOINCREMENT
    conn.commit()


# --- Авторизація ---
@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    if message.from_user.id in authorized_users:
        await message.answer("✅ Ви вже авторизовані!", reply_markup=main_kb)
    else:
        user_states[message.from_user.id] = {"state": "waiting_login"}
        await message.answer("🔑 Введіть свій логін (username):")


@dp.message(lambda msg: user_states.get(msg.from_user.id, {}).get("state") == "waiting_login")
async def auth_login(message: types.Message):
    username = message.text.strip()
    user_states[message.from_user.id] = {"state": "waiting_password", "data": {"username": username}}
    await message.answer("🔒 Введіть пароль:")


@dp.message(lambda msg: user_states.get(msg.from_user.id, {}).get("state") == "waiting_password")
async def auth_password(message: types.Message):
    username = user_states[message.from_user.id]["data"]["username"]
    password = message.text.strip()

    user_cur.execute("SELECT id, password_hash FROM user WHERE username = ?", (username,))
    row = user_cur.fetchone()

    if row and check_password_hash(row[1], password):
        authorized_users.add(message.from_user.id)

        # 🔑 зберігаємо site_user_id
        user_states[message.from_user.id] = {"site_user_id": row[0]}

        await message.answer("✅ Авторизація успішна!", reply_markup=main_kb)
    else:
        await message.answer("❌ Невірний логін або пароль. Спробуйте ще раз /start")
        user_states.pop(message.from_user.id, None)


# --- Перевірка доступу ---
def check_auth(message: types.Message):
    return message.from_user.id in authorized_users


# --- Вихід ---
@dp.message(F.text == "🚪 Вийти з акаунту")
async def logout(message: types.Message):
    if message.from_user.id in authorized_users:
        authorized_users.remove(message.from_user.id)
        user_states.pop(message.from_user.id, None)
        await message.answer("🚪 Ви вийшли з акаунту.\nЩоб увійти знову — /start", reply_markup=types.ReplyKeyboardRemove())
    else:
        await message.answer("❌ Ви не авторизовані.")


# --- Створення нагадування ---
@dp.message(F.text == "➕ Створити нагадування")
async def create_reminder(message: types.Message):
    if not check_auth(message):
        await message.answer("🚫 Спочатку авторизуйтесь через /start")
        return
    user_states[message.from_user.id]["state"] = "waiting_time"
    user_states[message.from_user.id]["data"] = {}
    await message.answer("⏰ Введіть час у форматі HH:MM")


@dp.message(lambda msg: user_states.get(msg.from_user.id, {}).get("state") == "waiting_time")
async def reminder_time(message: types.Message):
    try:
        remind_time = datetime.strptime(message.text, "%H:%M").replace(
            year=datetime.now().year,
            month=datetime.now().month,
            day=datetime.now().day
        )
        if remind_time < datetime.now():
            remind_time += timedelta(days=1)

        user_states[message.from_user.id]["data"]["time"] = remind_time
        user_states[message.from_user.id]["state"] = "waiting_text"
        await message.answer("✍️ Введіть текст нагадування")
    except:
        await message.answer("❌ Невірний формат. Спробуйте ще раз (HH:MM)")


@dp.message(lambda msg: user_states.get(msg.from_user.id, {}).get("state") == "waiting_text")
async def reminder_text(message: types.Message):
    data = user_states[message.from_user.id]["data"]
    remind_time = data["time"]
    text = message.text

    cursor.execute("INSERT INTO reminders (user_id, text, time) VALUES (?, ?, ?)",
                   (message.from_user.id, text, remind_time.isoformat()))
    conn.commit()

    user_states[message.from_user.id].pop("state", None)
    user_states[message.from_user.id].pop("data", None)

    await message.answer(f"✅ Нагадування додано на {remind_time.strftime('%H:%M')}:\n{text}", reply_markup=main_kb)


# --- Перегляд нагадувань ---
@dp.message(F.text == "📋 Мої нагадування")
async def list_cmd(message: types.Message):
    if not check_auth(message):
        await message.answer("🚫 Спочатку авторизуйтесь через /start")
        return
    cursor.execute("SELECT id, text, time FROM reminders WHERE user_id = ? AND status = 'active'",
                   (message.from_user.id,))
    reminders = cursor.fetchall()

    if not reminders:
        await message.answer("У вас немає активних нагадувань ✅", reply_markup=main_kb)
        return

    for r in reminders:
        reminder_id, text, time_str = r
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🗑️ Видалити", callback_data=f"delete:{reminder_id}")]
        ])
        await message.answer(f"🆔 {reminder_id} | {time_str[11:16]} | {text}", reply_markup=kb)


@dp.callback_query(F.data.startswith("delete:"))
async def delete_callback(callback: types.CallbackQuery):
    reminder_id = int(callback.data.split(":")[1])
    cursor.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
    conn.commit()
    cleanup_done_reminders()
    await callback.message.edit_text("🗑️ Нагадування видалено")
    await callback.answer("Видалено")


# --- ІМТ ---
@dp.message(F.text == "⚖️ Розрахувати ІМТ")
async def bmi_start(message: types.Message):
    if not check_auth(message):
        await message.answer("🚫 Спочатку авторизуйтесь через /start")
        return
    user_states[message.from_user.id]["state"] = "waiting_weight"
    await message.answer("⚖️ Введіть свою вагу (кг)")


@dp.message(lambda msg: user_states.get(msg.from_user.id, {}).get("state") == "waiting_weight")
async def bmi_weight(message: types.Message):
    try:
        weight = float(message.text)
        user_states[message.from_user.id]["state"] = "waiting_height"
        user_states[message.from_user.id]["data"] = {"weight": weight}
        await message.answer("📏 Введіть свій зріст (см)")
    except:
        await message.answer("❌ Введіть число (вага у кг)")


@dp.message(lambda msg: user_states.get(msg.from_user.id, {}).get("state") == "waiting_height")
async def bmi_height(message: types.Message):
    try:
        height = float(message.text) / 100
        weight = user_states[message.from_user.id]["data"]["weight"]
        bmi = round(weight / (height ** 2), 2)

        if bmi < 18.5:
            status = "Недостатня вага ⚠️"
        elif 18.5 <= bmi < 25:
            status = "Норма ✅"
        elif 25 <= bmi < 30:
            status = "Надмірна вага ⚠️"
        else:
            status = "Ожиріння 🚨"

        user_states[message.from_user.id].pop("state", None)
        user_states[message.from_user.id].pop("data", None)

        await message.answer(f"📊 Ваш ІМТ: {bmi}\nСтатус: {status}", reply_markup=main_kb)
    except:
        await message.answer("❌ Введіть число (зріст у см)")


# --- Перегляд плейлістів ---
@dp.message(F.text == "🎵 Мої плейлісти")
async def my_playlists(message: types.Message):
    if not check_auth(message):
        await message.answer("🚫 Спочатку авторизуйтесь через /start")
        return

    site_user_id = user_states.get(message.from_user.id, {}).get("site_user_id")
    if not site_user_id:
        await message.answer("❌ Ваш профіль не знайдено у базі користувачів.")
        return

    user_cur.execute("SELECT id, link, date_added FROM playlist WHERE user_id = ?", (site_user_id,))
    playlists = user_cur.fetchall()

    if not playlists:
        await message.answer("🎵 У вас ще немає збережених плейлістів.")
        return

    for pl in playlists:
        pl_id, link, date_added = pl
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🗑️ Видалити", callback_data=f"del_playlist:{pl_id}")]
        ])
        await message.answer(f"🆔 {pl_id} | 📅 {date_added}\n🔗 {link}", reply_markup=kb, disable_web_page_preview=True)


@dp.callback_query(F.data.startswith("del_playlist:"))
async def delete_playlist(callback: types.CallbackQuery):
    pl_id = int(callback.data.split(":")[1])
    user_cur.execute("DELETE FROM playlist WHERE id = ?", (pl_id,))
    user_conn.commit()
    await callback.message.edit_text("🗑️ Плейліст видалено")
    await callback.answer("Видалено")


# --- Перевірка нагадувань ---
async def reminder_checker():
    while True:
        now = datetime.now()
        cursor.execute("SELECT id, user_id, text, time FROM reminders WHERE status = 'active'")
        reminders = cursor.fetchall()

        for r in reminders:
            reminder_id, user_id, text, time_str = r
            remind_time = datetime.fromisoformat(time_str)

            if remind_time <= now:
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="🔄 Відкласти на 10 хв", callback_data=f"postpone:{reminder_id}"),
                        InlineKeyboardButton(text="✅ Прийняти", callback_data=f"done:{reminder_id}")
                    ]
                ])
                await bot.send_message(user_id, f"🔔 Нагадування: {text}", reply_markup=kb)
                cursor.execute("UPDATE reminders SET time = ? WHERE id = ?",
                               ((now + timedelta(seconds=30)).isoformat(), reminder_id))
                conn.commit()

        cleanup_done_reminders()
        await asyncio.sleep(30)


@dp.callback_query(F.data.startswith("postpone:"))
async def postpone_callback(callback: types.CallbackQuery):
    reminder_id = int(callback.data.split(":")[1])
    new_time = datetime.now() + timedelta(minutes=10)
    cursor.execute("UPDATE reminders SET time = ? WHERE id = ?", (new_time.isoformat(), reminder_id))
    conn.commit()
    await callback.message.edit_text(f"⏸ Нагадування відкладено до {new_time.strftime('%H:%M')}")
    await callback.answer("Відкладено ⏸")


@dp.callback_query(F.data.startswith("done:"))
async def done_callback(callback: types.CallbackQuery):
    reminder_id = int(callback.data.split(":")[1])
    cursor.execute("UPDATE reminders SET status = 'done' WHERE id = ?", (reminder_id,))
    conn.commit()
    cleanup_done_reminders()
    await callback.message.edit_text("✅ Нагадування виконано")
    await callback.answer("Виконано ✅")


# --- Запуск ---
async def main():
    asyncio.create_task(reminder_checker())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

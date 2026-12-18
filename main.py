import asyncio
import os
import sqlite3
from datetime import datetime
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder

# === НАСТРОЙКИ ===
BOT_TOKEN = "8922612043:AAE3gM04I82I50vQQbLp8c4ECsGyPBcaTm4"
ADMIN_ID = 8516318391  # <-- ЗАМЕНИ НА СВОЙ ID

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# === БАЗА ДАННЫХ ===
conn = sqlite3.connect("shop.db")
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    price INTEGER,
    description TEXT,
    photo TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    product_name TEXT,
    price INTEGER,
    created_at TEXT
)
""")
conn.commit()

cur.execute("SELECT COUNT(*) FROM products")
if cur.fetchone()[0] == 0:
    product_desc = (
        "Cp company dd shell👽\n\n"
        "▪️ Качественная фурнитура YKK, cp company\n"
        "▪️ Бирки без проблем проходят Legit Check и Artcheck\n"
        "▪️ CLG пробивается (но может быстро слететь)\n\n"
        "Размер: L (по факту М)\n"
        "Рекомендуемый рост: 160-180\n"
        "💰 Цена: 14 990₽ (только для тгк)\n\n"
        "По всем вопросам и для покупки:\n"
        "@fomik7\n\n"
        "#наличие"
    )
    cur.execute(
        "INSERT INTO products (name, price, description, photo) VALUES (?, ?, ?, ?)",
        ("Cp company dd shell👽", 14990, product_desc, "cp.jpg")
    )
    conn.commit()


def main_menu():
    kb = ReplyKeyboardBuilder()
    kb.button(text="🛍 Каталог товаров")
    kb.button(text="🛒 Заказать")
    kb.button(text="📦 Мои заказы")
    kb.adjust(1)
    return kb.as_markup(resize_keyboard=True)


@dp.message(Command("start"))
async def start(message: Message):
    await message.answer("Привет! Выбери действие в меню ниже:", reply_markup=main_menu())


@dp.message(F.text == "🛍 Каталог товаров")
async def catalog(message: Message):
    cur.execute("SELECT id, name, price, description, photo FROM products ORDER BY id")
    products = cur.fetchall()
    if not products:
        await message.answer("Каталог пока пуст.")
        return

    for p_id, name, price, desc, photo in products:
        caption = f"<b>{name}</b>\n\n{desc}"
        found_photo = None
        if photo:
            if os.path.exists(photo):
                found_photo = photo
            else:
                base = os.path.splitext(photo)[0]
                for f in os.listdir("."):
                    if f.lower().startswith(base.lower()) and f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                        found_photo = f
                        break
        if found_photo:
            await message.answer_photo(photo=FSInputFile(found_photo), caption=caption, parse_mode="HTML")
        else:
            await message.answer(caption + "\n\n⚠️ (Фото не найдено)", parse_mode="HTML")


@dp.message(F.text == "🛒 Заказать")
async def order_menu(message: Message):
    cur.execute("SELECT id, name, price FROM products ORDER BY id")
    products = cur.fetchall()
    if not products:
        await message.answer("Нет товаров для заказа.")
        return

    kb = InlineKeyboardBuilder()
    for p_id, name, price in products:
        kb.button(text=f"{name} — {price} ₽", callback_data=f"order:{p_id}")
    kb.adjust(1)
    await message.answer("Выбери товар:", reply_markup=kb.as_markup())


@dp.callback_query(F.data.startswith("order:"))
async def process_order(call: CallbackQuery):
    p_id = int(call.data.split(":")[1])
    cur.execute("SELECT name, price FROM products WHERE id = ?", (p_id,))
    product = cur.fetchone()
    if not product:
        await call.answer("Товар не найден", show_alert=True)
        return

    name, price = product
    username = call.from_user.username or "без_ника"
    now = datetime.now().strftime("%d.%m.%Y %H:%M")

    cur.execute(
        "INSERT INTO orders (user_id, username, product_name, price, created_at) VALUES (?, ?, ?, ?, ?)",
        (call.from_user.id, username, name, price, now)
    )
    conn.commit()

    # Дублируем заказ админу в лс, чтобы не потерялся при сбросе базы
    try:
        await bot.send_message(
            ADMIN_ID,
            f"🔔 <b>Новый заказ!</b>\n\n"
            f"Товар: {name}\nЦена: {price} ₽\n"
            f"Покупатель: @{username} (ID: {call.from_user.id})\nВремя: {now}",
            parse_mode="HTML"
        )
    except Exception:
        pass

    await call.message.edit_text(
        f"✅ <b>Заявка оформлена!</b>\n\nТовар: {name}\nЦена: {price} ₽\nДля связи: @fomik7\nДата: {now}",
        parse_mode="HTML"
    )
    await call.answer("Готово!")


@dp.message(F.text == "📦 Мои заказы")
async def my_orders(message: Message):
    cur.execute("SELECT product_name, price, created_at FROM orders WHERE user_id = ? ORDER BY id DESC", (message.from_user.id,))
    orders = cur.fetchall()
    if not orders:
        await message.answer("У тебя пока нет заказов.")
        return

    text = "📦 <b>Твои заказы:</b>\n\n"
    for name, price, created_at in orders:
        text += f"• {name} — {price} ₽ ({created_at})\n"
    await message.answer(text, parse_mode="HTML")


# === ВЕБ-СЕРВЕР ДЛЯ RENDER ===
async def handle(request):
    return web.Response(text="Bot is running")


async def start_web():
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()


async def main():
    asyncio.create_task(start_web())
    print("Бот запущен...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
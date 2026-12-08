import asyncio
import logging
import os
from pathlib import Path
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
import aiosqlite

# ==================== تنظیمات ====================
# Set these values in Railway > Service > Variables.
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is missing. Add it in Railway Variables.")

ADMIN_IDS = [
    int(value.strip())
    for value in os.getenv("ADMIN_IDS", "").split(",")
    if value.strip()
]

CARD_NUMBER = os.getenv("CARD_NUMBER", "").strip()
CARD_OWNER = os.getenv("CARD_OWNER", "").strip()

DATABASE_PATH = os.getenv("DATABASE_PATH", "lotus_vpn.db")
Path(DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

# ==================== States ====================
class BuyVPN(StatesGroup):
    waiting_for_receipt = State()

class AddPlan(StatesGroup):
    waiting_name = State()
    waiting_price = State()
    waiting_duration = State()
    waiting_description = State()

# ==================== Database ====================
async def init_db():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                joined_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS plans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price INTEGER NOT NULL,
                duration_days INTEGER NOT NULL,
                description TEXT,
                is_active INTEGER DEFAULT 1
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                plan_id INTEGER,
                status TEXT DEFAULT 'pending',
                created_at TEXT,
                paid_at TEXT
            )
        """)
        await db.commit()

        cursor = await db.execute("SELECT COUNT(*) FROM plans")
        count = (await cursor.fetchone())[0]
        if count == 0:
            initial_plans = [
                ("۱۰ گیگ یک ماهه", 100000, 30, "۱۰ گیگ حجم"),
                ("۲۰ گیگ یک ماهه", 200000, 30, "۲۰ گیگ حجم"),
                ("۳۰ گیگ یک ماهه", 300000, 30, "۳۰ گیگ حجم"),
                ("۵۰ گیگ یک ماهه", 500000, 30, "۵۰ گیگ حجم"),
                ("۱۰ گیگ دو ماهه", 150000, 60, "۱۰ گیگ حجم"),
                ("۲۰ گیگ دو ماهه", 250000, 60, "۲۰ گیگ حجم"),
                ("۳۰ گیگ دو ماهه", 350000, 60, "۳۰ گیگ حجم"),
                ("۵۰ گیگ دو ماهه", 550000, 60, "۵۰ گیگ حجم"),
            ]
            for p in initial_plans:
                await db.execute(
                    "INSERT INTO plans (name, price, duration_days, description) VALUES (?, ?, ?, ?)", p
                )
            await db.commit()

async def add_user(user_id, username, full_name):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, full_name, joined_at) VALUES (?, ?, ?, ?)",
            (user_id, username, full_name, datetime.now().isoformat())
        )
        await db.commit()

async def get_active_plans():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT * FROM plans WHERE is_active = 1 ORDER BY price") as cursor:
            return await cursor.fetchall()

async def get_all_plans():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT * FROM plans ORDER BY id") as cursor:
            return await cursor.fetchall()

async def get_plan(plan_id):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)) as cursor:
            return await cursor.fetchone()

async def create_order(user_id, plan_id):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO orders (user_id, plan_id, status, created_at) VALUES (?, ?, 'pending', ?)",
            (user_id, plan_id, datetime.now().isoformat())
        )
        await db.commit()
        return cursor.lastrowid

async def update_order_status(order_id, status):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE orders SET status = ?, paid_at = ? WHERE id = ?",
            (status, datetime.now().isoformat(), order_id)
        )
        await db.commit()

async def get_order(order_id):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)) as cursor:
            return await cursor.fetchone()

async def add_plan(name, price, duration, description):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO plans (name, price, duration_days, description) VALUES (?, ?, ?, ?)",
            (name, price, duration, description)
        )
        await db.commit()

async def delete_plan(plan_id):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("UPDATE plans SET is_active = 0 WHERE id = ?", (plan_id,))
        await db.commit()

# ==================== Keyboards ====================
def main_menu_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛒 خرید VPN")],
            [KeyboardButton(text="📦 سفارش‌های من"), KeyboardButton(text="ℹ️ راهنما")],
        ],
        resize_keyboard=True
    )

def plans_kb(plans):
    builder = InlineKeyboardBuilder()
    for plan in plans:
        builder.button(
            text=f"{plan[1]} — {plan[2]:,} تومان",
            callback_data=f"plan_{plan[0]}"
        )
    builder.adjust(1)
    return builder.as_markup()

def admin_order_kb(order_id):
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ تایید پرداخت", callback_data=f"approve_{order_id}")
    builder.button(text="❌ رد کردن", callback_data=f"reject_{order_id}")
    builder.adjust(1)
    return builder.as_markup()

def admin_plans_kb(plans):
    builder = InlineKeyboardBuilder()
    for plan in plans:
        status = "✅" if plan[5] == 1 else "❌"
        builder.button(
            text=f"{status} {plan[1]} | {plan[2]:,} ت",
            callback_data=f"delplan_{plan[0]}"
        )
    builder.adjust(1)
    return builder.as_markup()

# ==================== User Handlers ====================
@router.message(CommandStart())
async def cmd_start(message: Message):
    await add_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    await message.answer(
        f"سلام {message.from_user.first_name} 👋\n\n"
        "به ربات <b>موبایل لوتوس</b> خوش اومدی.\n"
        "از منوی زیر می‌تونی پلن مورد نظرت رو انتخاب کنی.",
        reply_markup=main_menu_kb(),
        parse_mode="HTML"
    )

@router.message(F.text == "🛒 خرید VPN")
async def show_plans(message: Message):
    plans = await get_active_plans()
    if not plans:
        await message.answer("در حال حاضر پلنی فعال نیست.")
        return
    await message.answer("پلن مورد نظرت رو انتخاب کن:", reply_markup=plans_kb(plans))

@router.callback_query(F.data.startswith("plan_"))
async def select_plan(callback: CallbackQuery, state: FSMContext):
    plan_id = int(callback.data.split("_")[1])
    plan = await get_plan(plan_id)
    if not plan or plan[5] == 0:
        await callback.answer("این پلن موجود نیست", show_alert=True)
        return

    order_id = await create_order(callback.from_user.id, plan_id)

    text = (
        f"📦 <b>{plan[1]}</b>\n"
        f"💰 قیمت: <b>{plan[2]:,} تومان</b>\n"
        f"⏳ مدت: {plan[3]} روز\n"
        f"📝 {plan[4]}\n\n"
        f"🔢 شماره سفارش: <code>{order_id}</code>\n\n"
        f"لطفاً مبلغ رو به کارت زیر واریز کن و <b>عکس رسید</b> رو ارسال کن:\n\n"
        f"<code>{CARD_NUMBER}</code>\n"
        f"به نام: {CARD_OWNER}"
    )
    await callback.message.edit_text(text, parse_mode="HTML")
    await state.set_state(BuyVPN.waiting_for_receipt)
    await state.update_data(order_id=order_id, plan_name=plan[1], price=plan[2])
    await callback.answer()

@router.message(BuyVPN.waiting_for_receipt, F.photo)
async def receive_receipt(message: Message, state: FSMContext):
    data = await state.get_data()
    order_id = data["order_id"]

    caption = (
        f"🧾 <b>رسید جدید - موبایل لوتوس</b>\n\n"
        f"کاربر: {message.from_user.full_name}\n"
        f"یوزرنیم: @{message.from_user.username or 'ندارد'}\n"
        f"آیدی: <code>{message.from_user.id}</code>\n"
        f"سفارش: <code>{order_id}</code>\n"
        f"پلن: {data['plan_name']}\n"
        f"مبلغ: {data['price']:,} تومان"
    )

    for admin_id in ADMIN_IDS:
        try:
            await bot.send_photo(
                admin_id,
                photo=message.photo[-1].file_id,
                caption=caption,
                parse_mode="HTML",
                reply_markup=admin_order_kb(order_id)
            )
        except Exception as e:
            logger.error(f"Error sending to admin: {e}")

    await message.answer(
        "✅ رسیدت دریافت شد.\nبعد از تایید ادمین، کانفیگ به صورت دستی برات ارسال می‌شه.",
        reply_markup=main_menu_kb()
    )
    await state.clear()

@router.message(BuyVPN.waiting_for_receipt)
async def wrong_receipt(message: Message):
    await message.answer("لطفاً فقط عکس رسید بانکی رو ارسال کن.")

@router.message(F.text == "ℹ️ راهنما")
async def help_msg(message: Message):
    await message.answer(
        "📖 <b>راهنمای موبایل لوتوس</b>\n\n"
        "۱. از بخش «خرید VPN» پلن مورد نظرت رو انتخاب کن\n"
        "۲. مبلغ رو به کارت واریز کن و عکس رسید رو بفرست\n"
        "۳. بعد از تایید ادمین، کانفیگ به صورت دستی برات ارسال می‌شه",
        parse_mode="HTML"
    )

@router.message(F.text == "📦 سفارش‌های من")
async def my_orders(message: Message):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute("""
            SELECT o.id, o.status, p.name 
            FROM orders o 
            JOIN plans p ON o.plan_id = p.id 
            WHERE o.user_id = ? 
            ORDER BY o.id DESC LIMIT 10
        """, (message.from_user.id,)) as cursor:
            orders = await cursor.fetchall()

    if not orders:
        await message.answer("هنوز سفارشی ثبت نکردی.")
        return

    status_map = {
        "pending": "⏳ در انتظار تایید",
        "paid": "✅ پرداخت شده (در انتظار کانفیگ)",
        "cancelled": "❌ لغو شده"
    }
    text = "📦 <b>سفارش‌های شما:</b>\n\n"
    for o in orders:
        text += f"#{o[0]} | {o[2]} | {status_map.get(o[1], o[1])}\n"
    await message.answer(text, parse_mode="HTML")

# ==================== Admin Handlers ====================
@router.message(Command("plans"))
async def admin_list_plans(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    plans = await get_all_plans()
    if not plans:
        await message.answer("هیچ پلنی وجود ندارد.")
        return
    await message.answer("📋 لیست پلن‌ها (برای حذف روی آن کلیک کنید):", reply_markup=admin_plans_kb(plans))

@router.callback_query(F.data.startswith("delplan_"))
async def admin_delete_plan(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("دسترسی نداری", show_alert=True)
        return
    plan_id = int(callback.data.split("_")[1])
    await delete_plan(plan_id)
    await callback.answer("پلن غیرفعال شد")
    plans = await get_all_plans()
    await callback.message.edit_text("📋 لیست پلن‌ها:", reply_markup=admin_plans_kb(plans))

@router.message(Command("addplan"))
async def admin_add_plan_start(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    await message.answer("نام پلن را وارد کنید (مثال: ۱۵ گیگ یک ماهه):")
    await state.set_state(AddPlan.waiting_name)

@router.message(AddPlan.waiting_name)
async def admin_add_plan_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("قیمت را به تومان وارد کنید (فقط عدد، مثال: ۱۸۰۰۰۰):")
    await state.set_state(AddPlan.waiting_price)

@router.message(AddPlan.waiting_price)
async def admin_add_plan_price(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("لطفاً فقط عدد وارد کنید.")
        return
    await state.update_data(price=int(message.text))
    await message.answer("مدت اعتبار را به روز وارد کنید (مثال: ۳۰ یا ۶۰):")
    await state.set_state(AddPlan.waiting_duration)

@router.message(AddPlan.waiting_duration)
async def admin_add_plan_duration(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("لطفاً فقط عدد وارد کنید.")
        return
    await state.update_data(duration=int(message.text))
    await message.answer("توضیحات پلن را وارد کنید (مثال: ۱۵ گیگ حجم):")
    await state.set_state(AddPlan.waiting_description)

@router.message(AddPlan.waiting_description)
async def admin_add_plan_description(message: Message, state: FSMContext):
    data = await state.get_data()
    await add_plan(data["name"], data["price"], data["duration"], message.text)
    await message.answer(f"✅ پلن «{data['name']}» با موفقیت اضافه شد.")
    await state.clear()

@router.callback_query(F.data.startswith("approve_"))
async def approve_order(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("دسترسی نداری", show_alert=True)
        return

    order_id = int(callback.data.split("_")[1])
    order = await get_order(order_id)
    if not order or order[3] != "pending":
        await callback.answer("این سفارش قابل تایید نیست", show_alert=True)
        return

    await update_order_status(order_id, "paid")

    try:
        await bot.send_message(
            order[1],
            f"✅ پرداخت شما در <b>موبایل لوتوس</b> تایید شد.\n\n"
            f"شماره سفارش: <code>{order_id}</code>\n\n"
            f"کانفیگ به زودی توسط ادمین به صورت دستی براتون ارسال می‌شه.",
            parse_mode="HTML"
        )
    except:
        pass

    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n✅ <b>پرداخت تایید شد</b>",
        parse_mode="HTML"
    )
    await callback.answer("تایید شد")

@router.callback_query(F.data.startswith("reject_"))
async def reject_order(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    order_id = int(callback.data.split("_")[1])
    await update_order_status(order_id, "cancelled")
    order = await get_order(order_id)
    try:
        await bot.send_message(order[1], f"❌ سفارش #{order_id} رد شد.")
    except:
        pass
    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n❌ <b>رد شد</b>",
        parse_mode="HTML"
    )
    await callback.answer("رد شد")

@router.message(Command("admin"))
async def admin_help(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    await message.answer(
        "🛠 <b>دستورات ادمین موبایل لوتوس</b>\n\n"
        "/plans - مشاهده و حذف پلن‌ها\n"
        "/addplan - افزودن پلن جدید\n"
        "/admin - نمایش این راهنما",
        parse_mode="HTML"
    )

# ==================== Main ====================
async def main():
    await init_db()
    logger.info("ربات موبایل لوتوس شروع به کار کرد...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

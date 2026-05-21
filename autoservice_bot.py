import logging
import json
import os
import asyncio
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters, ConversationHandler

# ─── Настройки ────────────────────────────────────────────────────────────────
TOKEN = "8228348816:AAHSeL4ChgnF7muZcSrT87bI40cG0g_yEAA"
ADMIN_ID = 614193389
DB_FILE = "bookings.json"

# Шаги диалога — клиент
NAME, CAR, GOV_NUMBER, SERVICE, DATE, TIME = range(6)

# Шаги диалога — администратор
ADMIN_NAME, ADMIN_CAR, ADMIN_GOV, ADMIN_SERVICE, ADMIN_DATE, ADMIN_TIME = range(6, 12)

# Временные слоты
TIME_SLOTS = ["9:00", "10:00", "11:00", "12:00", "14:00", "15:00", "16:00"]

logging.basicConfig(level=logging.INFO)

# ─── База данных ──────────────────────────────────────────────────────────────

def load_bookings():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_bookings(bookings):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(bookings, f, ensure_ascii=False, indent=2)

def add_booking(booking_id, data):
    bookings = load_bookings()
    bookings[booking_id] = data
    save_bookings(bookings)

def update_booking(booking_id, data):
    bookings = load_bookings()
    if booking_id in bookings:
        bookings[booking_id].update(data)
        save_bookings(bookings)

# ─── Генерация дат ────────────────────────────────────────────────────────────

def get_available_dates():
    dates = []
    day = datetime.now()
    while len(dates) < 7:
        day += timedelta(days=1)
        if day.weekday() < 6:
            dates.append(day)
    return dates

DAYS_RU = {"Mon": "Пн", "Tue": "Вт", "Wed": "Ср", "Thu": "Чт", "Fri": "Пт", "Sat": "Сб", "Sun": "Вс"}

def format_date_label(d):
    label = d.strftime("%d.%m (%a)")
    for en, ru in DAYS_RU.items():
        label = label.replace(en, ru)
    return label

def dates_keyboard():
    dates = get_available_dates()
    buttons = [[InlineKeyboardButton(format_date_label(d), callback_data=f"date_{d.strftime('%d.%m.%Y')}")] for d in dates]
    return InlineKeyboardMarkup(buttons)

def times_keyboard():
    buttons = []
    row = []
    for t in TIME_SLOTS:
        row.append(InlineKeyboardButton(t, callback_data=f"time_{t}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)

def reschedule_dates_keyboard(booking_id):
    dates = get_available_dates()
    buttons = [[InlineKeyboardButton(format_date_label(d), callback_data=f"newdate_{d.strftime('%d.%m.%Y')}_{booking_id}")] for d in dates]
    return InlineKeyboardMarkup(buttons)

def reschedule_times_keyboard(booking_id):
    buttons = []
    row = []
    for t in TIME_SLOTS:
        row.append(InlineKeyboardButton(t, callback_data=f"newtime_{t}_{booking_id}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)

# ─── Напоминания через asyncio ────────────────────────────────────────────────

async def reminder_task(bot, user_id, name, car, service, date, time_str, hours_before, delay_seconds):
    await asyncio.sleep(delay_seconds)
    if hours_before == 24:
        text = (
            f"🔔 Напоминание!\n\n"
            f"Завтра вы записаны в автосервис:\n"
            f"📅 {date} в {time_str}\n"
            f"🚗 {car}\n🔧 {service}\n\nЖдём вас! 🙏"
        )
    else:
        text = (
            f"🔔 Напоминание!\n\n"
            f"Через 2 часа вы записаны в автосервис:\n"
            f"📅 Сегодня в {time_str}\n"
            f"🚗 {car}\n🔧 {service}\n\nВыезжайте заранее! 🚗"
        )
    try:
        await bot.send_message(chat_id=user_id, text=text)
    except Exception as e:
        logging.error(f"Ошибка напоминания: {e}")

def schedule_reminders(bot, user_id, name, car, service, date_str, time_str):
    try:
        dt = datetime.strptime(f"{date_str} {time_str}", "%d.%m.%Y %H:%M")
        now = datetime.now()
        for hours in [24, 2]:
            remind_at = dt - timedelta(hours=hours)
            delay = (remind_at - now).total_seconds()
            if delay > 0:
                asyncio.create_task(reminder_task(bot, user_id, name, car, service, date_str, time_str, hours, delay))
    except Exception as e:
        logging.error(f"Ошибка планирования: {e}")

# ─── КЛИЕНТ: Запись ───────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Добро пожаловать в автосервис на ул. Крайняя!\n\n"
        "Я помогу записать вас на обслуживание.\n"
        "Это займёт всего минуту 🚗\n\n"
        "Как вас зовут? 👇"
    )
    return NAME

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["name"] = update.message.text
    await update.message.reply_text(
        f"Приятно познакомиться, {update.message.text}! 😊\n\n"
        "Укажите марку и модель автомобиля:\n_(например: Toyota Camry)_",
        parse_mode="Markdown"
    )
    return CAR

async def get_car(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["car"] = update.message.text
    await update.message.reply_text(
        "Укажите государственный регистрационный знак:\n_(например: А123БВ 123)_",
        parse_mode="Markdown"
    )
    return GOV_NUMBER

async def get_gov_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["gov_number"] = update.message.text.upper()
    await update.message.reply_text(
        "Опишите услугу:\n_(например: замена масла, диагностика, шиномонтаж)_",
        parse_mode="Markdown"
    )
    return SERVICE

async def get_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["service"] = update.message.text
    await update.message.reply_text("Выберите удобную дату 📅", reply_markup=dates_keyboard())
    return DATE

async def get_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data["date"] = query.data.replace("date_", "")
    await query.edit_message_text(
        f"Дата: {context.user_data['date']} ✅\n\nВыберите удобное время ⏰",
        reply_markup=times_keyboard()
    )
    return TIME

async def get_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    name = context.user_data["name"]
    car = context.user_data["car"]
    gov_number = context.user_data["gov_number"]
    service = context.user_data["service"]
    date = context.user_data["date"]
    time = query.data.replace("time_", "")
    user = query.from_user
    booking_id = f"{user.id}_{date}_{time}".replace(".", "").replace(":", "")

    booking = {
        "booking_id": booking_id,
        "user_id": user.id,
        "username": user.username or "нет",
        "name": name, "car": car,
        "gov_number": gov_number,
        "service": service,
        "date": date, "time": time,
        "status": "active"
    }
    add_booking(booking_id, booking)
    schedule_reminders(context.bot, user.id, name, car, service, date, time)

    await query.edit_message_text(
        "✅ Вы успешно записаны!\n\n"
        f"👤 {name}\n🚗 {car}\n🔢 {gov_number}\n"
        f"🔧 {service}\n📅 {date} в {time}\n\n"
        "Вы получите напоминание за 1 день и за 2 часа. Ждём вас! 🙏"
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Подтвердить", callback_data=f"confirm_{booking_id}")],
        [InlineKeyboardButton("📅 Перенести", callback_data=f"reschedule_{booking_id}")],
        [InlineKeyboardButton("❌ Отменить", callback_data=f"cancel_{booking_id}")]
    ])

    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=(
            f"🔔 НОВАЯ ЗАПИСЬ!\n\n"
            f"👤 {name}\n🚗 {car} | 🔢 {gov_number}\n"
            f"🔧 {service}\n📅 {date} в {time}\n"
            f"💬 @{user.username or 'нет'} | 🆔 {user.id}"
        ),
        reply_markup=keyboard
    )
    return ConversationHandler.END

# ─── АДМИНИСТРАТОР: Создание записи ──────────────────────────────────────────

async def admin_new_booking(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return ConversationHandler.END
    await update.message.reply_text("📋 Создание новой записи\n\nВведите имя клиента:")
    return ADMIN_NAME

async def admin_get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["admin_name"] = update.message.text
    await update.message.reply_text("Марка и модель автомобиля:")
    return ADMIN_CAR

async def admin_get_car(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["admin_car"] = update.message.text
    await update.message.reply_text("Государственный регистрационный знак:")
    return ADMIN_GOV

async def admin_get_gov(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["admin_gov"] = update.message.text.upper()
    await update.message.reply_text("Услуга:")
    return ADMIN_SERVICE

async def admin_get_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["admin_service"] = update.message.text
    await update.message.reply_text("Выберите дату 📅", reply_markup=dates_keyboard())
    return ADMIN_DATE

async def admin_get_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data["admin_date"] = query.data.replace("date_", "")
    await query.edit_message_text(
        f"Дата: {context.user_data['admin_date']} ✅\n\nВыберите время ⏰",
        reply_markup=times_keyboard()
    )
    return ADMIN_TIME

async def admin_get_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    name = context.user_data["admin_name"]
    car = context.user_data["admin_car"]
    gov = context.user_data["admin_gov"]
    service = context.user_data["admin_service"]
    date = context.user_data["admin_date"]
    time = query.data.replace("time_", "")
    booking_id = f"admin_{date}_{time}".replace(".", "").replace(":", "")

    booking = {
        "booking_id": booking_id,
        "user_id": ADMIN_ID,
        "username": "admin",
        "name": name, "car": car,
        "gov_number": gov,
        "service": service,
        "date": date, "time": time,
        "status": "confirmed"
    }
    add_booking(booking_id, booking)

    await query.edit_message_text(
        "✅ Запись создана!\n\n"
        f"👤 {name}\n🚗 {car} | 🔢 {gov}\n"
        f"🔧 {service}\n📅 {date} в {time}\n"
        f"☑️ Статус: подтверждена"
    )
    return ConversationHandler.END

# ─── АДМИНИСТРАТОР: Управление записями ──────────────────────────────────────

async def admin_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    booking_id = "_".join(data.split("_")[1:])
    bookings = load_bookings()
    booking = bookings.get(booking_id)

    if data.startswith("confirm_"):
        update_booking(booking_id, {"status": "confirmed"})
        await query.edit_message_text(query.message.text + "\n\n☑️ Подтверждена", reply_markup=None)

    elif data.startswith("cancel_"):
        if booking:
            update_booking(booking_id, {"status": "cancelled"})
            try:
                await context.bot.send_message(
                    chat_id=booking["user_id"],
                    text=(
                        "❌ Ваша запись отменена.\n\n"
                        f"📅 {booking['date']} в {booking['time']}\n"
                        f"🔧 {booking['service']}\n\n"
                        "Для новой записи напишите /start"
                    )
                )
            except Exception as e:
                logging.error(f"Ошибка уведомления: {e}")
            await query.edit_message_text(query.message.text + "\n\n❌ Отменена, клиент уведомлён", reply_markup=None)

    elif data.startswith("reschedule_"):
        await query.edit_message_text(
            query.message.text + "\n\n📅 Выберите новую дату:",
            reply_markup=reschedule_dates_keyboard(booking_id)
        )

    elif data.startswith("newdate_"):
        parts = data.split("_")
        new_date = parts[1]
        b_id = "_".join(parts[2:])
        context.user_data[f"newdate_{b_id}"] = new_date
        await query.edit_message_text(
            f"Новая дата: {new_date}\nВыберите время:",
            reply_markup=reschedule_times_keyboard(b_id)
        )

    elif data.startswith("newtime_"):
        parts = data.split("_")
        new_time = parts[1]
        b_id = "_".join(parts[2:])
        new_date = context.user_data.get(f"newdate_{b_id}")
        booking = bookings.get(b_id)

        if booking and new_date:
            update_booking(b_id, {"date": new_date, "time": new_time})
            schedule_reminders(context.bot, booking["user_id"], booking["name"], booking["car"], booking["service"], new_date, new_time)
            try:
                await context.bot.send_message(
                    chat_id=booking["user_id"],
                    text=(
                        "📅 Ваша запись перенесена!\n\n"
                        f"🚗 {booking['car']}\n🔧 {booking['service']}\n"
                        f"📅 Новая дата: {new_date} в {new_time}\n\n"
                        "Напоминания обновлены. Ждём вас! 🙏"
                    )
                )
            except Exception as e:
                logging.error(f"Ошибка уведомления: {e}")
            await query.edit_message_text(
                f"✅ Перенесено на {new_date} в {new_time}. Клиент уведомлён.",
                reply_markup=None
            )

# ─── АДМИНИСТРАТОР: Расписание ────────────────────────────────────────────────

async def schedule_today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    bookings = load_bookings()
    today = datetime.now().strftime("%d.%m.%Y")
    today_bookings = sorted(
        [b for b in bookings.values() if b["date"] == today and b["status"] != "cancelled"],
        key=lambda x: x["time"]
    )
    if not today_bookings:
        await update.message.reply_text("📅 На сегодня записей нет.")
        return
    text = f"📅 Расписание на сегодня ({today}):\n\n"
    for b in today_bookings:
        icon = "☑️" if b["status"] == "confirmed" else "🔔"
        text += f"{icon} {b['time']} — {b['name']}\n🚗 {b['car']} | {b['gov_number']}\n🔧 {b['service']}\n\n"
    await update.message.reply_text(text)

async def schedule_week(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    bookings = load_bookings()
    text = "📅 Расписание на неделю вперёд:\n\n"
    has_any = False
    for d in get_available_dates():
        date_str = d.strftime("%d.%m.%Y")
        day_bookings = sorted(
            [b for b in bookings.values() if b["date"] == date_str and b["status"] != "cancelled"],
            key=lambda x: x["time"]
        )
        if day_bookings:
            has_any = True
            text += f"📆 {date_str}:\n"
            for b in day_bookings:
                icon = "☑️" if b["status"] == "confirmed" else "🔔"
                text += f"  {icon} {b['time']} — {b['name']} | {b['car']} | {b['service']}\n"
            text += "\n"
    if not has_any:
        text = "📅 На ближайшую неделю записей нет."
    await update.message.reply_text(text)

async def cancel_conv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Отменено. Для записи напишите /start 🙂")
    return ConversationHandler.END

# ─── Запуск ───────────────────────────────────────────────────────────────────

def main():
    app = Application.builder().token(TOKEN).build()

    client_conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            CAR: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_car)],
            GOV_NUMBER: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_gov_number)],
            SERVICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_service)],
            DATE: [CallbackQueryHandler(get_date, pattern="^date_")],
            TIME: [CallbackQueryHandler(get_time, pattern="^time_")],
        },
        fallbacks=[CommandHandler("cancel", cancel_conv)],
    )

    admin_conv = ConversationHandler(
        entry_points=[CommandHandler("newbooking", admin_new_booking)],
        states={
            ADMIN_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_get_name)],
            ADMIN_CAR: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_get_car)],
            ADMIN_GOV: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_get_gov)],
            ADMIN_SERVICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_get_service)],
            ADMIN_DATE: [CallbackQueryHandler(admin_get_date, pattern="^date_")],
            ADMIN_TIME: [CallbackQueryHandler(admin_get_time, pattern="^time_")],
        },
        fallbacks=[CommandHandler("cancel", cancel_conv)],
    )

    app.add_handler(client_conv)
    app.add_handler(admin_conv)
    app.add_handler(CommandHandler("today", schedule_today))
    app.add_handler(CommandHandler("week", schedule_week))
    app.add_handler(CallbackQueryHandler(admin_button_handler, pattern="^(confirm_|cancel_|reschedule_|newdate_|newtime_)"))

    print("✅ Бот автосервиса запущен!")
    print("📋 Команды администратора:")
    print("  /newbooking — создать запись вручную")
    print("  /today      — расписание на сегодня")
    print("  /week       — расписание на неделю")
    app.run_polling()

if __name__ == "__main__":
    main()

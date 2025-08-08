# -*- coding: utf-8 -*-
"""
Telegram-бот «Калькулятор строительства дома — ПРО»
— пошаговый опрос, расчёт по config.json
— выдаёт краткую сводку, развернутый расчёт и .json по запросу
Запуск:
  pip install python-telegram-bot==21.6
  export BOT_TOKEN=<токен>
  python tg_house_calc_pro.py
"""
import json, os
from typing import Dict, Any, List
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, Document
from telegram.ext import Application, CommandHandler, MessageHandler, ConversationHandler, ContextTypes, filters

CONFIG: Dict[str, Any] = {}
CURR = "₽"

(AREA, REGION, FLOORS, FINISH, MATERIAL, ROOF, FOUNDATION, ENGINEERING, EXTRAS, MARGIN) = range(10)

def load_config():
    global CONFIG, CURR
    with open(os.path.join(os.path.dirname(__file__), "config.json"), "r", encoding="utf-8") as f:
        CONFIG = json.load(f)
    CURR = CONFIG.get("currency", "₽")

def kb(options: List[str]): 
    return ReplyKeyboardMarkup([[x] for x in options], one_time_keyboard=True, resize_keyboard=True)

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.clear()
    await update.message.reply_text("Начнём расчёт. Введите площадь дома в м² (например, 120).", reply_markup=ReplyKeyboardRemove())
    return AREA

async def area(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        v = float(update.message.text.replace(",", "."))
        if v < 20 or v > 10000: raise ValueError
    except Exception:
        await update.message.reply_text("Введите число от 20 до 10000.")
        return AREA
    ctx.user_data["area"] = v
    await update.message.reply_text("Выберите регион:", reply_markup=kb(list(CONFIG["region_mult"].keys())))
    return REGION

async def region(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    v = update.message.text
    if v not in CONFIG["region_mult"]: 
        await update.message.reply_text("Выберите вариант из клавиатуры.")
        return REGION
    ctx.user_data["region"] = v
    await update.message.reply_text("Этажность:", reply_markup=kb(list(CONFIG["floors"].keys())))
    return FLOORS

async def floors(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    v = update.message.text
    if v not in CONFIG["floors"]:
        await update.message.reply_text("Выберите вариант из клавиатуры.")
        return FLOORS
    ctx.user_data["floors"] = v
    await update.message.reply_text("Уровень отделки:", reply_markup=kb(list(CONFIG["finish_levels"].keys())))
    return FINISH

async def finish(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    v = update.message.text
    if v not in CONFIG["finish_levels"]:
        await update.message.reply_text("Выберите вариант из клавиатуры.")
        return FINISH
    ctx.user_data["finish"] = v
    await update.message.reply_text("Материал стен:", reply_markup=kb(list(CONFIG["materials"].keys())))
    return MATERIAL

async def material(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    v = update.message.text
    if v not in CONFIG["materials"]:
        await update.message.reply_text("Выберите вариант из клавиатуры.")
        return MATERIAL
    ctx.user_data["material"] = v
    await update.message.reply_text("Тип кровли:", reply_markup=kb(list(CONFIG["roof_types"].keys())))
    return ROOF

async def roof(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    v = update.message.text
    if v not in CONFIG["roof_types"]:
        await update.message.reply_text("Выберите вариант из клавиатуры.")
        return ROOF
    ctx.user_data["roof"] = v
    await update.message.reply_text("Тип фундамента:", reply_markup=kb(list(CONFIG["foundations"].keys())))
    return FOUNDATION

async def foundation(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    v = update.message.text
    if v not in CONFIG["foundations"]:
        await update.message.reply_text("Выберите вариант из клавиатуры.")
        return FOUNDATION
    ctx.user_data["foundation"] = v
    eng = list(CONFIG["engineering_per_m2"].keys())
    ctx.user_data["engineering"] = eng[:]  # по умолчанию все
    await update.message.reply_text("Инженерия включена по умолчанию: " + ", ".join(eng) + ". Чтобы исключить что-то — перечислите через запятую, иначе отправьте '-'.")
    return ENGINEERING

async def engineering(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    if txt != "-":
        ex = [x.strip() for x in txt.split(",") if x.strip()]
        ctx.user_data["engineering"] = [x for x in ctx.user_data["engineering"] if x not in ex]
    extras_list = list(CONFIG["extras_fixed"].keys())
    await update.message.reply_text("Доп. опции (необязательно): " + ", ".join(extras_list) + ". Укажите через запятую или '-' если ничего.")
    return EXTRAS

async def extras(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    xs = []
    if txt != "-":
        for n in [x.strip() for x in txt.split(",") if x.strip()]:
            if n in CONFIG["extras_fixed"]:
                xs.append(n)
    ctx.user_data["extras"] = xs
    await update.message.reply_text("Маржа управления, % (например, 10):")
    return MARGIN

def calc(d: Dict[str, Any]) -> Dict[str, float]:
    area = d["area"]
    base_m2 = CONFIG["materials"][d["material"]]["base_per_m2"]
    k = (
        CONFIG["region_mult"][d["region"]] *
        CONFIG["floors"][d["floors"]] *
        CONFIG["finish_levels"][d["finish"]] *
        CONFIG["roof_types"][d["roof"]] *
        CONFIG["foundations"][d["foundation"]]
    )
    eng_sum = sum(CONFIG["engineering_per_m2"][n]*area for n in d.get("engineering", []))
    ex_sum  = sum(CONFIG["extras_fixed"][n] for n in d.get("extras", []))
    base = area * base_m2 * k
    subtotal = base + eng_sum + ex_sum
    m = float(d.get("margin", 10.0))
    margin_value = subtotal * (m/100)
    total = subtotal + margin_value
    tl = CONFIG["timeline"]
    days = (tl["base_days"] + area*tl["per_m2_days"]) * tl["finish_days_multiplier"].get(d["finish"], 1.0)
    return dict(base=base, eng=eng_sum, extras=ex_sum, margin_value=margin_value, total=total, days=days)

def fmt(x: float) -> str:
    return f"{int(round(x)):,.0f}".replace(",", " ")

async def margin(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        ctx.user_data["margin"] = float(update.message.text.replace(",", "."))
    except Exception:
        await update.message.reply_text("Введите число, например 10.")
        return MARGIN
    r = calc(ctx.user_data)
    lines = [
        f"ИТОГО: {CURR} {fmt(r['total'])}",
        f"Срок: {int(round(r['days']))} дней",
        "",
        f"База: {CURR} {fmt(r['base'])}",
        f"Инженерия: {CURR} {fmt(r['eng'])}",
        f"Доп. опции: {CURR} {fmt(r['extras'])}",
        f"Маржа: {CURR} {fmt(r['margin_value'])}",
    ]
    await update.message.reply_text("\\n".join(lines))
    await update.message.reply_text("Новый расчёт — /start")
    return ConversationHandler.END

def main():
    load_config()
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("Установите переменную окружения BOT_TOKEN")
    app = Application.builder().token(token).build()
    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            AREA: [MessageHandler(filters.TEXT & ~filters.COMMAND, area)],
            REGION: [MessageHandler(filters.TEXT & ~filters.COMMAND, region)],
            FLOORS: [MessageHandler(filters.TEXT & ~filters.COMMAND, floors)],
            FINISH: [MessageHandler(filters.TEXT & ~filters.COMMAND, finish)],
            MATERIAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, material)],
            ROOF: [MessageHandler(filters.TEXT & ~filters.COMMAND, roof)],
            FOUNDATION: [MessageHandler(filters.TEXT & ~filters.COMMAND, foundation)],
            ENGINEERING: [MessageHandler(filters.TEXT & ~filters.COMMAND, engineering)],
            EXTRAS: [MessageHandler(filters.TEXT & ~filters.COMMAND, extras)],
            MARGIN: [MessageHandler(filters.TEXT & ~filters.COMMAND, margin)],
        },
        fallbacks=[CommandHandler("start", start)]
    )
    app.add_handler(conv)
    app.run_polling()

if __name__ == "__main__":
    main()

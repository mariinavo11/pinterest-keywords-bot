import os
import asyncio
import pandas as pd
from typing import Dict, List, Tuple
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from fastapi import FastAPI, Request
from aiogram.client.session.aiohttp import AiohttpSession

TOKEN = os.getenv("BOT_TOKEN")
WEBHOOK_HOST = os.getenv("WEBHOOK_HOST")  # e.g. https://your-service.onrender.com
WEBHOOK_PATH = f"/webhook/{TOKEN}"
WEBHOOK_URL = WEBHOOK_HOST + WEBHOOK_PATH if WEBHOOK_HOST else None
PORT = int(os.getenv("PORT", "8080"))
PAGE_SIZE = 10

# Load CSV
DATA_PATH = os.getenv("DATA_PATH", "data.csv")
df = pd.read_csv(DATA_PATH)

# Build nested structure: niche -> sub -> [(group, [keywords])]
data: Dict[str, Dict[str, List[Tuple[str, List[str]]]]] = {}
for _, row in df.iterrows():
    niche = row["Ниша"]
    sub = row["Подтема"]
    group = row["Название группы ключей"]
    keywords = [k.strip() for k in str(row["Ключи через запятую"]).split(",")]
    data.setdefault(niche, {}).setdefault(sub, []).append((group, keywords))

# Order niches similar-by-theme manually (the order in CSV is preserved)
niches_order = list(dict.fromkeys(df["Ниша"].tolist()))

# State dicts (simple in-memory state)
user_state = {}  # user_id -> {"niche": str, "sub": str, "page": int}

# UI helpers
def paginated_niches(page: int = 0):
    start = page * PAGE_SIZE
    end = start + PAGE_SIZE
    items = niches_order[start:end]
    kb = InlineKeyboardBuilder()
    for n in items:
        kb.button(text=n, callback_data=f"niche|{n}|{page}")
    kb.adjust(1)
    nav = InlineKeyboardBuilder()
    if page > 0:
        nav.button(text="⬅️ Назад", callback_data=f"nav|{page-1}")
    if end < len(niches_order):
        nav.button(text="Вперёд ➡️", callback_data=f"nav|{page+1}")
    nav.adjust(2)
    return kb.as_markup(), nav.as_markup()

def subtopics_keyboard(niche: str):
    kb = InlineKeyboardBuilder()
    for s in data[niche].keys():
        kb.button(text=s, callback_data=f"sub|{niche}|{s}")
    kb.adjust(1)
    # Back to niches
    back = InlineKeyboardBuilder()
    back.button(text="🔙 Выбрать нишу", callback_data="back|niche")
    return kb.as_markup(), back.as_markup()

def groups_keyboard(niche: str, sub: str):
    kb = InlineKeyboardBuilder()
    for g, _ in data[niche][sub]:
        kb.button(text=g, callback_data=f"group|{niche}|{sub}|{g}")
    kb.adjust(1)
    # Nav buttons under keywords
    nav = InlineKeyboardBuilder()
    nav.button(text="📂 Выбрать подтему", callback_data=f"back|sub|{niche}")
    nav.button(text="🏷️ Выбрать нишу", callback_data="back|niche")
    nav.adjust(1)
    return kb.as_markup(), nav.as_markup()

# Bot & App
session = AiohttpSession()
bot = Bot(token=TOKEN, session=session, parse_mode="HTML")
dp = Dispatcher()
app = FastAPI()

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_state[message.from_user.id] = {"page": 0}
    kb, nav = paginated_niches(0)
    await message.answer("Выберите нишу:", reply_markup=kb)
    await message.answer("Навигация по нишам:", reply_markup=nav)

@dp.callback_query(F.data.startswith("nav|"))
async def on_nav(call: CallbackQuery):
    _, page = call.data.split("|")
    page = int(page)
    user_state[call.from_user.id] = {"page": page}
    kb, nav = paginated_niches(page)
    await call.message.edit_text("Выберите нишу:")
    await call.message.edit_reply_markup(reply_markup=kb)
    await bot.send_message(call.from_user.id, "Навигация по нишам:", reply_markup=nav)
    await call.answer()

@dp.callback_query(F.data.startswith("niche|"))
async def on_niche(call: CallbackQuery):
    _, niche, page = call.data.split("|")
    user_state[call.from_user.id] = {"niche": niche, "page": int(page)}
    kb, back = subtopics_keyboard(niche)
    await call.message.edit_text(f"Ниша: <b>{niche}</b>\nВыберите подтему:")
    await call.message.edit_reply_markup(reply_markup=kb)
    await bot.send_message(call.from_user.id, "Вернуться к нишам:", reply_markup=back)
    await call.answer()

@dp.callback_query(F.data.startswith("sub|"))
async def on_sub(call: CallbackQuery):
    _, niche, sub = call.data.split("|", maxsplit=2)
    user_state[call.from_user.id]["niche"] = niche
    user_state[call.from_user.id]["sub"] = sub
    groups_kb, _ = groups_keyboard(niche, sub)
    msg = (
        "Вот группы ключевых слов. Не используйте одну и ту же группу "
        "для большого количества пинов — лучше комбинируйте ключи из разных "
        "групп в зависимости от темы пина или доски."
    )
    await call.message.edit_text(f"Подтема: <b>{sub}</b>\n{msg}")
    await call.message.edit_reply_markup(reply_markup=groups_kb)
    await call.answer()

@dp.callback_query(F.data.startswith("group|"))
async def on_group(call: CallbackQuery):
    _, niche, sub, group = call.data.split("|", maxsplit=3)
    # Find keywords
    items = data[niche][sub]
    kw_list = None
    for g, kws in items:
        if g == group:
            kw_list = kws
            break
    if not kw_list:
        await call.answer("Группа не найдена", show_alert=True)
        return
    text = ", ".join(kw_list)
    await call.message.edit_text(text)
    # Underneath, show nav buttons
    _, nav = groups_keyboard(niche, sub)
    await call.message.edit_reply_markup(reply_markup=nav)
    await call.answer()

@dp.callback_query(F.data.startswith("back|niche"))
async def back_to_niche(call: CallbackQuery):
    page = user_state.get(call.from_user.id, {}).get("page", 0)
    kb, nav = paginated_niches(page)
    await call.message.edit_text("Выберите нишу:")
    await call.message.edit_reply_markup(reply_markup=kb)
    await bot.send_message(call.from_user.id, "Навигация по нишам:", reply_markup=nav)
    await call.answer()

@dp.callback_query(F.data.startswith("back|sub|"))
async def back_to_sub(call: CallbackQuery):
    _, _, niche = call.data.split("|")
    kb, back = subtopics_keyboard(niche)
    await call.message.edit_text(f"Ниша: <b>{niche}</b>\nВыберите подтему:")
    await call.message.edit_reply_markup(reply_markup=kb)
    await call.answer()

# FastAPI webhook endpoint
@app.post(WEBHOOK_PATH)
async def webhook(request: Request):
    update = await request.json()
    await dp.feed_webhook_update(bot, update)
    return {"ok": True}

@app.get("/healthz")
async def healthz():
    return {"status": "ok"}

async def on_startup():
    if WEBHOOK_URL:
        await bot.set_webhook(WEBHOOK_URL, drop_pending_updates=True)

def main():
    import uvicorn
    loop = asyncio.get_event_loop()
    loop.run_until_complete(on_startup())
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))

if __name__ == "__main__":
    main()
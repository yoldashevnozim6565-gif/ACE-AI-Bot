import asyncio
import base64
import hashlib
import hmac
import json
import os
import sqlite3
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import (
    BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo,
)
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
START_CREDITS = int(os.getenv("START_CREDITS", "20"))
COST_PER_IMAGE = int(os.getenv("COST_PER_IMAGE", "5"))

BASE = Path(__file__).parent
GEN_DIR = BASE / "generated"
GEN_DIR.mkdir(exist_ok=True)

TEMPLATES = [
    {"id": "winter", "title": "Qishki ertak", "prompt": "cinematic portrait in a snowy winter city at night, warm lights, bokeh, ultra realistic"},
    {"id": "anime", "title": "Anime uslubi", "prompt": "anime style illustration, vibrant colors, studio ghibli inspired"},
    {"id": "cyber", "title": "Kiberpank", "prompt": "cyberpunk neon city, rain, reflections, futuristic, cinematic"},
    {"id": "luxury", "title": "Hashamatli foto", "prompt": "luxury fashion editorial photo, golden hour, high detail"},
]

db = sqlite3.connect(BASE / "app.db", check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, credits INTEGER);
CREATE TABLE IF NOT EXISTS gens(
  id TEXT PRIMARY KEY, user_id INTEGER, prompt TEXT, file TEXT,
  created TEXT DEFAULT CURRENT_TIMESTAMP);
""")


def get_user(uid: int, name: str = "") -> sqlite3.Row:
    row = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not row:
        db.execute("INSERT INTO users VALUES(?,?,?)", (uid, name, START_CREDITS))
        db.commit()
        row = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return row


def check_init_data(init_data: str) -> dict:
    try:
        parsed = dict(parse_qsl(init_data, strict_parsing=True))
        received = parsed.pop("hash")
        dcs = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, dcs.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, received):
            raise ValueError("bad hash")
        return json.loads(parsed["user"])
    except Exception:
        raise HTTPException(401, "Telegram orqali oching")


async def generate_image(prompt: str) -> bytes:
    if not GEMINI_API_KEY:
        raise HTTPException(500, "GEMINI_API_KEY kiritilmagan")
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           "gemini-2.5-flash-image:generateContent")
    body = {"contents": [{"parts": [{"text": prompt}]}]}
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post(url, json=body, headers={"x-goog-api-key": GEMINI_API_KEY})
    if r.status_code != 200:
        raise HTTPException(502, f"AI xatosi: {r.text[:200]}")
    for part in r.json()["candidates"][0]["content"]["parts"]:
        inline = part.get("inlineData") or part.get("inline_data")
        if inline:
            return base64.b64decode(inline["data"])
    raise HTTPException(502, "AI rasm qaytarmadi")


bot = Bot(BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()


@dp.message(CommandStart())
async def start(m: Message):
    get_user(m.from_user.id, m.from_user.full_name)
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🎨 Ilovani ochish", web_app=WebAppInfo(url=WEBAPP_URL))
    ]])
    await m.answer(
        "Salom! Men AI orqali rasm yaratib beraman.\n\n"
        "— Trend shablonlar\n— O'z matningiz bo'yicha rasm\n— Hammasi bitta joyda\n\n"
        f"Sizga {START_CREDITS} ta bepul kredit berildi.",
        reply_markup=kb,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(dp.start_polling(bot)) if bot else None
    yield
    if task:
        task.cancel()


app = FastAPI(lifespan=lifespan)
app.mount("/generated", StaticFiles(directory=GEN_DIR), name="generated")


class GenReq(BaseModel):
    prompt: str


@app.get("/")
async def index():
    return FileResponse(BASE / "webapp" / "index.html")


@app.get("/api/me")
async def me(x_init_data: str = Header("")):
    u = check_init_data(x_init_data)
    row = get_user(u["id"], u.get("first_name", ""))
    hist = db.execute(
        "SELECT id,prompt,file FROM gens WHERE user_id=? ORDER BY created DESC LIMIT 30",
        (u["id"],)).fetchall()
    return {
        "name": row["name"], "credits": row["credits"], "cost": COST_PER_IMAGE,
        "templates": TEMPLATES, "history": [dict(h) for h in hist],
    }


@app.post("/api/generate")
async def generate(req: GenReq, x_init_data: str = Header("")):
    u = check_init_data(x_init_data)
    row = get_user(u["id"])
    prompt = req.prompt.strip()
    if not prompt:
        raise HTTPException(400, "Matn bo'sh")
    if row["credits"] < COST_PER_IMAGE:
        raise HTTPException(402, "Kredit yetarli emas")

    img = await generate_image(prompt)
    gid = uuid.uuid4().hex
    (GEN_DIR / f"{gid}.png").write_bytes(img)
    db.execute("UPDATE users SET credits=credits-? WHERE id=?", (COST_PER_IMAGE, u["id"]))
    db.execute("INSERT INTO gens(id,user_id,prompt,file) VALUES(?,?,?,?)",
               (gid, u["id"], prompt, f"/generated/{gid}.png"))
    db.commit()
    if bot:
        await bot.send_photo(u["id"], BufferedInputFile(img, "result.png"), caption=prompt[:200])
    return {"file": f"/generated/{gid}.png", "credits": row["credits"] - COST_PER_IMAGE}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))

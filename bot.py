#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
بوت فحص أرقام تلجرام
  🔐 مسجّل   ✅ نظيف/غير مسجّل   ❌ محظور/محذوف
"""

import asyncio
import io
import logging
import os
import re
import sqlite3
import time
from pathlib import Path

from telethon import TelegramClient, events

from checker import Account, CheckerPool, normalize_phone, REG, CLEAN, BAD

BASE = Path(__file__).resolve().parent


# ─────────────────────────── إعدادات ───────────────────────────
def load_env(path: Path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env(BASE / ".env")

API_ID = int(os.environ.get("API_ID", "0") or 0)
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
DEFAULT_CC = os.environ.get("DEFAULT_COUNTRY_CODE", "20")
MIN_INTERVAL = float(os.environ.get("MIN_INTERVAL", "1.5"))
DAILY_CAP = int(os.environ.get("DAILY_CAP", "700"))
ADMIN_IDS = {int(x) for x in re.split(r"[,\s]+", os.environ.get("ADMIN_IDS", ""))
             if x.strip().lstrip("-").isdigit()}

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")


# ─────────────────────────── كاش ───────────────────────────
class Cache:
    def __init__(self, path: Path):
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS checks("
            "phone TEXT PRIMARY KEY, result TEXT, ts INTEGER)")
        self.conn.commit()
        self.lock = asyncio.Lock()

    async def get(self, phone: str, ttl: int = 86400 * 3):
        async with self.lock:
            row = self.conn.execute(
                "SELECT result, ts FROM checks WHERE phone=?", (phone,)).fetchone()
        if row and time.time() - row[1] < ttl:
            return row[0]
        return None

    async def put(self, phone: str, result: str):
        async with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO checks(phone,result,ts) VALUES(?,?,?)",
                (phone, result, int(time.time())))
            self.conn.commit()

    async def clear(self):
        async with self.lock:
            self.conn.execute("DELETE FROM checks")
            self.conn.commit()


cache = Cache(BASE / "data" / "cache.sqlite")

PHONE_RX = re.compile(r"(?:\+|00)?\d[\d \t\-()]{5,18}\d")

HELP = """**بوت فحص أرقام تلجرام** 🛡

ابعت الرقم وأنا أرد عليك بالنتيجة:
🔐 = الرقم مسجّل على تلجرام
✅ = الرقم غير مسجّل ونظيف
❌ = الرقم محظور / حساب محذوف

تقدر تبعت أكثر من رقم في رسالة واحدة، كل رقم في سطر.
📎 أو ابعت ملف `.txt` / `.csv` فيه الأرقام (كل رقم في سطر) وهيطلعلك تقرير كامل.

الأوامر:
/stats — حالة الحسابات الفاحصة
/clear — مسح الكاش (أدمن فقط)
/help — المساعدة"""


# ─────────────────────────── تشغيل الحسابات ───────────────────────────
async def check_one(pool: CheckerPool, phone: str) -> str:
    cached = await cache.get(phone)
    if cached:
        return cached
    res = await pool.check(phone)
    await cache.put(phone, res)
    return res


def extract_numbers(text: str) -> list[str]:
    """يلقط الأرقام من نص حر — سطر لسطر، ويتعامل مع «+20 122 862 2987»."""
    out, seen = [], set()

    def add(tok: str):
        p = normalize_phone(tok, DEFAULT_CC)
        if p and p not in seen:
            seen.add(p)
            out.append(p)

    for chunk in re.split(r"[\n\r,;،]+", text or ""):
        tokens = [t for t in re.sub(r"[^\d]+", " ", chunk).split() if t]
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if len(tok) >= 8:                      # رقم كامل في توكة واحدة
                add(tok)
                i += 1
                continue
            run = []                               # أرقام متقطعة بمسافات
            while i < len(tokens) and len(tokens[i]) <= 5:
                run.append(tokens[i])
                i += 1
            merged = "".join(run)
            if 8 <= len(merged) <= 15:
                add(merged)
            if not run:                            # حماية من اللوب اللانهائي
                i += 1
    return out


def display(num_with_plus: str) -> str:
    """يعرض الرقم بدون + زي الفورمات اللي طلبه العميل."""
    return num_with_plus.lstrip("+")


# ─────────────────────────── main ───────────────────────────
async def main():
    if not (API_ID and API_HASH and BOT_TOKEN):
        raise SystemExit("لازم تحدد API_ID و API_HASH و BOT_TOKEN في ملف .env")

    bot = TelegramClient(str(BASE / "sessions" / "bot"), API_ID, API_HASH)
    await bot.start(bot_token=BOT_TOKEN)
    sess_dir = BASE / "sessions"
    accs: list[Account] = []
    for f in sorted(sess_dir.glob("acc*.session")):
        name = f.stem
        client = TelegramClient(str(sess_dir / name), API_ID, API_HASH)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                log.warning("الحساب %s مش مسجّل دخول — تجاهلته", name)
                await client.disconnect()
                continue
            me = await client.get_me()
            log.info("حساب فاحص جاهز: %s (%s)", name, me.id)
            accs.append(Account(name, client, MIN_INTERVAL, DAILY_CAP))
        except Exception as e:  # noqa: BLE001
            log.warning("فشل تحميل الحساب %s: %s", name, e)
    pool = CheckerPool(accs)

    bot_me = await bot.get_me()
    log.info("البوت شغّال: @%s — حسابات فاحية: %d", bot_me.username, len(accs))
    if not accs:
        log.warning("⚠️ مفيش حسابات فاحصة! شغّل: python3 login_checker.py")

    # ── /start /help
    @bot.on(events.NewMessage(pattern=r"^/(start|help)$"))
    async def _help(event):
        await event.reply(HELP)

    # ── /stats
    @bot.on(events.NewMessage(pattern=r"^/stats$"))
    async def _stats(event):
        await event.reply("**حالة الحسابات الفاحصة:**\n" + pool.stats())

    # ── /clear
    @bot.on(events.NewMessage(pattern=r"^/clear$"))
    async def _clear(event):
        uid = event.sender_id
        if ADMIN_IDS and uid not in ADMIN_IDS:
            return
        await cache.clear()
        await event.reply("تم مسح الكاش ✅")

    # ── ملف أرقام
    @bot.on(events.NewMessage(func=lambda e: e.file is not None))
    async def _file(event):
        if not event.is_private:
            return
        name = (event.file.name or "file.txt").lower()
        if not name.endswith((".txt", ".csv")):
            return
        status = await event.reply("Please Wait 🕐")
        raw = await event.download_media(bytes)
        text = raw.decode("utf-8", "ignore")
        nums = extract_numbers(text)
        if not nums:
            await status.edit("الملف مفيهوش أرقام صالحة ❌")
            return
        await status.edit(f"جاري فحص {len(nums)} رقم… 🕐")
        lines = []
        for i, n in enumerate(nums, 1):
            r = await check_one(pool, n)
            lines.append(f"{display(n)} {r}")
            if i % 10 == 0:
                await status.edit(f"جاري الفحص… {i}/{len(nums)} 🕐")
        report = "\n".join(lines)
        f = io.BytesIO(report.encode("utf-8"))
        f.name = "results.txt"
        await event.reply(f"تم فحص {len(nums)} رقم ✅", file=f)

    # ── رسالة فيها أرقام
    @bot.on(events.NewMessage(incoming=True,
                              func=lambda e: e.is_private and e.raw_text
                              and not e.raw_text.startswith("/")))
    async def _msg(event):
        nums = extract_numbers(event.raw_text)
        if not nums:
            return
        if not pool.alive:
            await event.reply("الحسابات الفاحصة مش متظبطة على السيرفر ⚠️ كلم الأدمن.")
            return

        for n in nums:
            msg = await event.reply(f"{display(n)}\nPlease Wait 🕐")
            try:
                r = await check_one(pool, n)
            except Exception as e:  # noqa: BLE001
                log.exception("check failed")
                r = BAD
            await msg.edit(f"{display(n)} {r}")

    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())

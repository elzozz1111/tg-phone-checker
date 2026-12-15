#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
تسجيل دخول حساب فاحص (مرة واحدة بس).
شغّله على جهازك أو على السيرفر بشكل تفاعلي:

    python3 login_checker.py

هيطلب منك:
  1) اسم الحساب (acc1 / acc2 / acc3 …)
  2) رقم الحساب بالصيغة الدولية (+20xxxxxxxxxx)
  3) كود التليجرام اللي هيوصلك
  4) باسورد التحقق بخطوتين لو مفعّل

بعد كده بيتحفظ ملف sessions/acc1.session والبوت بيستخدمه أوتوماتيك.
"""

import asyncio
import getpass
import os
import sys
from pathlib import Path

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

BASE = Path(__file__).resolve().parent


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


async def main():
    if not (API_ID and API_HASH):
        print("❌ حدد API_ID و API_HASH في ملف .env الأول")
        sys.exit(1)

    (BASE / "sessions").mkdir(exist_ok=True)

    name = input("اسم الحساب الفاحص (acc1/acc2/acc3…): ").strip() or "acc1"
    if not name.startswith("acc"):
        print("⚠️ لازم يبدأ بـ acc عشان البوت يلقطه")
    phone = input("رقم الحساب بالصيغة الدولية (+20xxxxxxxxxx): ").strip()
    if not phone.startswith("+"):
        phone = "+" + phone.lstrip("+")

    client = TelegramClient(str(BASE / "sessions" / name), API_ID, API_HASH)
    await client.connect()

    if await client.is_user_authorized():
        me = await client.get_me()
        print(f"✅ الحساب مسجّل دخول أصلاً: {me.first_name} ({me.id})")
        await client.disconnect()
        return

    sent = await client.send_code_request(phone)
    code = input("اكتب كود التليجرام اللي وصلك: ").strip()

    try:
        await client.sign_in(phone=phone, code=code, phone_code_hash=sent.phone_code_hash)
    except SessionPasswordNeededError:
        pwd = getpass.getpass("الحساب فيه تحقق بخطوتين — اكتب الباسورد: ")
        await client.sign_in(password=pwd)

    me = await client.get_me()
    print(f"✅ تم — الحساب {name} جاهز: {me.first_name} ({me.id})")
    print(f"   الملف: sessions/{name}.session")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
تسجيل دخول الحساب الفاحص من جوّه GitHub Actions.
الطريقة: تشغّل الـ workflow «login» مرتين:

  1) step = phone  → بيبعت كود الدخول على الحساب
  2) step = code   → تدخل بالكود (+ باسورد التحقق بخطوتين لو مفعّل)

بعدها بيتحفظ ملف الجلسة مشفّر في sessions/acc1.session.enc
والبوت بيقراه أوتوماتيك.
"""

import asyncio
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

from cryptography.fernet import Fernet
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
SESS = BASE / "sessions"
LOGIN_STATE = DATA / "login_state.json"


def env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def fernet(key: str) -> Fernet:
    digest = hashlib.sha256(key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


async def main() -> None:
    api_id = int(env("API_ID") or 0)
    api_hash = env("API_HASH")
    key = env("SESSION_KEY")
    step = env("STEP").lower()
    name = env("ACCOUNT") or "acc1"
    phone = env("PHONE")
    code = env("CODE")
    password = os.environ.get("PASSWORD") or ""

    if not (api_id and api_hash):
        sys.exit("❌ ضيف Secret باسم API_ID و API_HASH الأول (Settings → Secrets → Actions)")
    if not key:
        sys.exit("❌ ضيف Secret باسم SESSION_KEY — أي نص طويل عشوائي (40 حرف مثلًا)")

    if name.isdigit():
        name = "acc" + name
    if not name.startswith("acc"):
        name = "acc" + name.lstrip("_")

    DATA.mkdir(exist_ok=True)
    SESS.mkdir(exist_ok=True)

    # ── 1) طلب الكود
    if step == "phone":
        if not phone:
            sys.exit("❌ اكتب رقم الحساب بالصيغة الدولية في خانة phone (مثال +201012345678)")
        if not phone.startswith("+"):
            phone = "+" + phone.lstrip("+")

        client = TelegramClient(StringSession(), api_id, api_hash)
        await client.connect()
        sent = await client.send_code_request(phone)
        payload = json.dumps({
            "phone": phone,
            "hash": sent.phone_code_hash,
            "account": name,
            "session": client.session.save(),
        })
        # الحالة فيها سترينج الجلسة — بتتحفظ مشفّرة بـ SESSION_KEY عشان ما تتقريش من الريبو
        LOGIN_STATE.write_text(fernet(key).encrypt(payload.encode()).decode(),
                               encoding="utf-8")
        await client.disconnect()
        shown = "*" * max(0, len(phone) - 3) + phone[-3:]
        print(f"✅ بعتنا كود الدخول على {shown}")
        print("   بص على تلجرام (رسالة من «Telegram») وشغّل الـ workflow تاني بـ step = code")
        return

    # ── 2) الدخول بالكود
    if step != "code":
        sys.exit("❌ خانة step لازم تكون phone أو code")

    if not LOGIN_STATE.exists():
        sys.exit("❌ مفيش طلب كود محفوظ — شغّل الـ workflow الأول بـ step = phone")
    raw_state = LOGIN_STATE.read_text(encoding="utf-8").strip()
    try:
        st = json.loads(fernet(key).decrypt(raw_state.encode()).decode())
    except Exception:  # noqa: BLE001
        sys.exit("❌ ملف حالة الدخول مش بيتفتح بالمفتاح الحالي — "
                 "اتأكد إن SESSION_KEY هو نفسه اللي استخدمته في step = phone، "
                 "أو شغّل step = phone تاني")

    if not code:
        sys.exit("❌ اكتب الكود اللي وصلك في خانة code")

    client = TelegramClient(StringSession(st["session"]), api_id, api_hash)
    await client.connect()
    try:
        await client.sign_in(phone=st["phone"], code=code,
                             phone_code_hash=st["hash"])
    except SessionPasswordNeededError:
        if not password:
            await client.disconnect()
            sys.exit("❌ الحساب فيه تحقق بخطوتين — شغّل تاني ونزّل الباسورد في خانة password")
        await client.sign_in(password=password)

    me = await client.get_me()
    raw = client.session.save()
    enc = fernet(key).encrypt(raw.encode()).decode()
    out = SESS / f"{st.get('account') or name}.session.enc"
    out.write_text(enc, encoding="utf-8")
    await client.disconnect()
    try:
        LOGIN_STATE.unlink()
    except FileNotFoundError:
        pass

    print(f"✅ تم — الحساب {out.name.split('.')[0]} جاهز: {me.first_name} ({me.id})")
    print("   الجلسة اتحفظت مشفّرة. شغّل الـ workflow «bot» دلوقتي.")


if __name__ == "__main__":
    asyncio.run(main())

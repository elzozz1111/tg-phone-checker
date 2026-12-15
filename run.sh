#!/usr/bin/env bash
# تشغيل البوت
cd "$(dirname "$0")" || exit 1
[ -f .env ] || { echo "❌ مفيش .env — اعمل: cp .env.example .env واملأه"; exit 1; }
command -v python3 >/dev/null || { echo "❌ python3 مش متسطّب"; exit 1; }
python3 -c "import telethon" 2>/dev/null || pip install -r requirements.txt
exec python3 bot.py

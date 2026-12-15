# بوت فحص أرقام تلجرام

بوت يفحص رقم تليجرام ويقولك حالته:

| النتيجة | المعنى |
|---|---|
| 🔐 | الرقم **مسجّل** على تلجرام |
| ✅ | الرقم **غير مسجّل** ونظيف |
| ❌ | الرقم **محظور** / حساب محذوف |

شكل الرد (زي ما طلبت بالظبط):

```
201228622987
Please Wait 🕐
201228622987 🔐
```

---

## ١) التجهيز (مرة واحدة)

### أ) api_id و api_hash
ادخل على <https://my.telegram.org> → API development tools → اعمل تطبيق → هات `api_id` و `api_hash`.

### ب) توكن البوت
كلم [@BotFather](https://t.me/BotFather) → `/newbot` → هات التوكن.

### ج) الملفات
```bash
cp .env.example .env
nano .env        # حط API_ID و API_HASH و BOT_TOKEN
pip install -r requirements.txt
```

### د) حساب فاحص (مهم)
الفحص محتاج **حساب تليجرام عادي** (مش البوت) عشان يسأل تلجرام عن الأرقام:

```bash
python3 login_checker.py
```

- اسم الحساب: `acc1`
- الرقم بالصيغة الدولية: `+2010xxxxxxxx`
- الكود اللي هيوصلك على تلجرام
- الباسورد لو مفعّل التحقق بخطوتين

عايز تسرّع؟ كرر نفس الخطوة بـ `acc2`, `acc3` — البوت بيوزع الشغل عليهم أوتوماتيك.

> الحساب الواحد بيتقفل تقريبًا بعد **٥٠٠–١٠٠٠** فحص في اليوم، عشان كده فيه `DAILY_CAP` و `MIN_INTERVAL` في `.env`.

---

## ٢) التشغيل

```bash
python3 bot.py
```

بعد كده كلم البوت في الخاص:

- ابعت الرقم → النتيجة
- ابعت كذا رقم → يفحصهم واحد ورا التاني
- ابعت ملف `.txt` أو `.csv` → يرجعلك تقرير بالنتايج
- `/stats` حالة الحسابات الفاحصة
- `/clear` مسح الكاش (أدمن)

---

## ملاحظات تقنية (اقرأها)

- **المسار المستخدم:** `contacts.ImportContacts` ثم `contacts.ResolvePhone`. ده المسار الوحيد الرسمي اللي بيقولك هل الرقم مسجّل ولا لأ.
- **❌ المحظور:** تلجرام مش بيقول صريح «الرقم ده محظور»؛ البوت بيستنتجها من `PHONE_NUMBER_BANNED` + الحسابات المحذوفة (`deleted`). يعني ❌ = إشارة قوية، مش شهادة رسمية.
- **مفيش ربط بجيميل:** جوجل ما بتعرضش أي API بيربط رقم بـ جيميل. أي حد يقولك غير كده بيبيع وهم. خليت 🔐 = مسجّل على تلجرام بس.
- **الكاش:** كل رقم بيتحفظ ٣ أيام في `data/cache.sqlite` عشان ما تحرقش ليمت الحساب على أرقام مكررة.

---

## الاستضافة ٢٤ ساعة

على أي VPS:

```bash
# تشغيل دائم
nohup python3 bot.py >> bot.log 2>&1 &
```

أو بـ systemd (مستحسن):

```ini
# /etc/systemd/system/tgphone.service
[Unit]
Description=TG Phone Checker Bot
After=network.target

[Service]
WorkingDirectory=/opt/tg-phone-checker
ExecStart=/usr/bin/python3 bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
systemctl enable --now tgphone
```

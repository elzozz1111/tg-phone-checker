#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
محرّك الفحص — Telethon user accounts + ImportContacts / ResolvePhone

النتائج:
  🔐  الرقم مسجّل على تلجرام (يوزر موجود / متاح)
  ✅  الرقم غير مسجّل وغير محظور
  ❌  الرقم محظور / حساب محذوف / الرقم محجوب على تلجرام
"""

import asyncio
import logging
import re
from typing import Optional

from telethon import TelegramClient, functions, errors
from telethon.tl.types import InputPhoneContact

log = logging.getLogger("checker")

REG = "🔐"
CLEAN = "✅"
BAD = "❌"

_CLEAN_RX = re.compile(r"[^\d+]")


def normalize_phone(raw: str, default_cc: str = "") -> Optional[str]:
    """يرجّع الرقم بصيغة +XXXXXXXXXXX أو None لو الرقم مش صالح."""
    if not raw:
        return None
    s = raw.strip()
    s = _CLEAN_RX.sub("", s)          # يشيل أي حرف غير الأرقام و +
    s = s.replace("+", "")
    if not s.isdigit():
        return None
    if s.startswith("00"):            # 0020... -> 20...
        s = s[2:]
    if len(s) < 8 or len(s) > 15:
        return None
    if default_cc and not s.startswith(default_cc) and len(s) <= 11:
        # رقم محلي بدون كود دولة
        s = default_cc + s.lstrip("0")
    return "+" + s


class Account:
    """حساب فاحص واحد + ليمتاته."""

    def __init__(self, name: str, client: TelegramClient,
                 min_interval: float = 1.5, daily_cap: int = 700):
        self.name = name
        self.client = client
        self.min_interval = min_interval
        self.daily_cap = daily_cap
        self.used = 0
        self.ok = 0
        self.fail = 0
        self.last_ts = 0.0
        self._lock = asyncio.Lock()

    @property
    def exhausted(self) -> bool:
        return self.used >= self.daily_cap

    async def _throttle(self):
        loop = asyncio.get_event_loop()
        wait = self.last_ts + self.min_interval - loop.time()
        if wait > 0:
            await asyncio.sleep(wait)
        self.last_ts = loop.time()

    async def check(self, phone: str) -> str:
        """يرجّع واحدة من REG / CLEAN / BAD."""
        async with self._lock:
            for attempt in range(3):
                await self._throttle()
                try:
                    return await self._check_once(phone)
                except errors.FloodWaitError as e:
                    wait = min(getattr(e, "seconds", 60), 900)
                    log.warning("[%s] flood wait %ss", self.name, wait)
                    await asyncio.sleep(wait + 2)
                except errors.rpcerrorlist.AuthKeyUnregisteredError:
                    raise
                except Exception as e:  # noqa: BLE001
                    log.warning("[%s] error %s: %s", self.name, phone, e)
                    if attempt == 2:
                        return BAD
                    await asyncio.sleep(1.5)
            return BAD

    async def _check_once(self, phone: str) -> str:
        self.used += 1

        # 1) محاولة استيراد الرقم كـ contact — أسرع وأدق مسار
        try:
            res = await self.client(functions.contacts.ImportContactsRequest(
                contacts=[InputPhoneContact(client_id=0, phone=phone,
                                            first_name=".", last_name="")]
            ))
        except errors.rpcerrorlist.PhoneNumberBannedError:
            self.ok += 1
            return BAD
        except errors.rpcerrorlist.PhoneNumberInvalidError:
            self.fail += 1
            return BAD

        users = list(getattr(res, "users", []) or [])
        if users:
            user = users[0]
            self.ok += 1
            try:  # نظّف الـ contact اللي اتضاف
                await self.client(functions.contacts.DeleteContactsRequest(id=[user.id]))
            except Exception:  # noqa: BLE001
                pass
            if getattr(user, "deleted", False):
                return BAD
            if getattr(user, "restricted", False) and not getattr(user, "verified", False):
                # حساب مقيّد بشدة — عمليًا مش متاح
                return BAD
            return REG

        # 2) مفيش user رجع — نشوف هل الرقم أصلاً مسجّل (ممكن مستخبي/مش قابل للاستيراد)
        try:
            await self.client(functions.contacts.ResolvePhoneRequest(phone=phone))
            self.ok += 1
            return REG
        except errors.rpcerrorlist.PhoneNotOccupiedError:
            self.ok += 1
            return CLEAN
        except errors.rpcerrorlist.PhoneNumberBannedError:
            self.ok += 1
            return BAD
        except Exception as e:  # noqa: BLE001
            log.debug("[%s] resolve fail %s: %s", self.name, phone, e)
            self.ok += 1
            return CLEAN


class CheckerPool:
    """مجموعة الحسابات + توزيع الشغل عليهم."""

    def __init__(self, accounts: list[Account]):
        self.accounts = accounts
        self.rr = 0

    @property
    def alive(self) -> bool:
        return bool(self.accounts)

    def pick(self) -> Optional[Account]:
        live = [a for a in self.accounts if not a.exhausted]
        if not live:
            return None
        self.rr = (self.rr + 1) % len(live)
        return live[self.rr]

    async def check(self, phone: str) -> str:
        acct = self.pick()
        if acct is None:
            return BAD
        return await acct.check(phone)

    def stats(self) -> str:
        if not self.accounts:
            return "لا يوجد أي حساب فاحص متاح."
        lines = []
        for a in self.accounts:
            lines.append(f"• {a.name}: {a.used}/{a.daily_cap} — نجح {a.ok}")
        return "\n".join(lines)

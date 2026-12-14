"""The public demo: each visitor gets their own made-up patient, so nobody sees what someone else said.

"Try the demo" on the website (`POST /api/auth/demo`) saves a patient with two weeks of history and a family
contact, marks it with `Patient.demo_until`, and signs the visitor in as them. They can switch between the
patient's and the family's page. The copy is deleted LIFETIME after it was made, or when they sign out.

A copy can't have a login or a paired phone, isn't called at dose time, isn't listed on the staff screens, and
never brings in a doctor. Calls cost money, so they are limited per visitor and for everyone together (the
DEMO_* settings in .env.example). The counts live in Mongo (`demo_usage`), so a restart doesn't reset them.
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from backend import db
from backend.insights import now_local
from backend.models import Caregiver, Patient
from backend.sample_data import SUNITA, add_person

log = logging.getLogger(__name__)

LIFETIME = timedelta(hours=2)
CLEANUP_SECONDS = 5 * 60
MAX_REPLY_CHARS = 300  # a typed reply in a demo chat

_DEFAULTS = {
    "DEMO_VISITORS_PER_HOUR": 30,
    "DEMO_CALL_MINUTES": 5,
    "DEMO_CALLS_PER_VISITOR": 2,
    "DEMO_CALLS_PER_DAY": 20,
    "DEMO_MESSAGES_PER_VISITOR": 40,
    "DEMO_MESSAGES_PER_DAY": 600,
}

# Shown in the chat itself when its messages run out (the page doesn't translate what the server sends).
CHAT_OVER = "This is as far as the demo chat goes. · डेमो की बातचीत यहीं तक है।"


class LimitReached(Exception):
    """`str(e)` is a code the website turns into words: demo_visitor_limit, demo_day_limit or demo_busy."""


def enabled() -> bool:
    return os.environ.get("DEMO_ENABLED", "true").strip().lower() != "false"


def _setting(name: str) -> int:
    return int(os.environ.get(name) or _DEFAULTS[name])


def call_seconds() -> float:
    return _setting("DEMO_CALL_MINUTES") * 60


# --- copies ---------------------------------------------------------------------------------

async def start() -> tuple[Patient, Caregiver]:
    """A new copy. Raises LimitReached when too many were made this hour."""
    now = now_local()
    if not await _take(f"hour:{now:%Y-%m-%dT%H}", "visitors", _setting("DEMO_VISITORS_PER_HOUR")):
        raise LimitReached("demo_busy")
    # One medicine is due right now, so a call always has a dose to ask about.
    due = f"{now.hour:02d}:{now.minute // 30 * 30:02d}"
    name, dose, _ = SUNITA.meds[1]
    person = replace(SUNITA, meds=[SUNITA.meds[0], (name, dose, [due])], takes=lambda days_ago: 0.85)
    return await add_person(person, rng=random.Random(7), demo_until=datetime.utcnow() + LIFETIME)


async def until(patient_id: str) -> datetime | None:
    """When this patient's copy ends (naive UTC), or None for a real patient."""
    doc = await db.patients_col().find_one({"_id": patient_id}, {"demo_until": 1})
    value = doc.get("demo_until") if doc else None
    return datetime.fromisoformat(value) if value else None


async def delete_copy(patient_id: str) -> None:
    """End any call the copy is on, then delete everything about it. Leaves a real patient alone."""
    from backend import live_calls  # imported here: live_calls asks this module about limits

    patient = await db.patients_col().find_one({"_id": patient_id}, {"demo_until": 1, "caregiver_id": 1})
    if patient is None or not patient.get("demo_until"):
        return
    await db.web_sessions_col().delete_many({"subject_id": {"$in": [patient_id, patient.get("caregiver_id")]}})
    await live_calls.forget(patient_id)
    for col in (db.caregivers_col, db.prescriptions_col, db.dose_events_col, db.calls_col, db.daily_logs_col,
                db.reminders_col, db.caregiver_notifications_col, db.escalations_col):
        await col().delete_many({"patient_id": patient_id})
    await db.patients_col().delete_one({"_id": patient_id})  # last, so a failure above is tried again


async def delete_expired() -> int:
    now = datetime.utcnow().isoformat()  # stored as ISO strings, so this is a string comparison
    expired = [d["_id"] async for d in db.patients_col().find({"demo_until": {"$ne": None, "$lte": now}}, {"_id": 1})]
    for patient_id in expired:
        await delete_copy(patient_id)
    return len(expired)


async def cleanup_loop() -> None:
    while True:
        try:
            if count := await delete_expired():
                log.info("deleted %d finished demo(s)", count)
        except Exception:
            log.exception("could not delete finished demos; trying again later")
        await asyncio.sleep(CLEANUP_SECONDS)


# --- limits ---------------------------------------------------------------------------------

async def _take(key: str, field: str, limit: int) -> bool:
    """Count one use of `field` under `key`; False when `limit` is already used up."""
    if limit <= 0:
        return False
    try:
        await db.demo_usage_col().update_one(
            {"_id": key, field: {"$not": {"$gte": limit}}},
            # A real date, which drives the TTL index: no count is needed for longer than its day.
            {"$inc": {field: 1}, "$setOnInsert": {"expires_at": datetime.now(timezone.utc) + timedelta(days=2)}},
            upsert=True)
    except DuplicateKeyError:  # the count exists but is at its limit, so the filter didn't match it
        return False
    return True


async def _take_both(patient_id: str, field: str, per_visitor: str, per_day: str) -> None:
    mine, day = f"visitor:{patient_id}", f"day:{now_local():%Y-%m-%d}"
    if not await _take(mine, field, _setting(per_visitor)):
        raise LimitReached("demo_visitor_limit")
    if not await _take(day, field, _setting(per_day)):
        await db.demo_usage_col().update_one({"_id": mine}, {"$inc": {field: -1}})
        raise LimitReached("demo_day_limit")


async def take_call(patient_id: str) -> None:
    """Count one voice call, or raise LimitReached."""
    await _take_both(patient_id, "calls", "DEMO_CALLS_PER_VISITOR", "DEMO_CALLS_PER_DAY")


async def take_message(patient_id: str) -> None:
    """Count one typed message (each costs an answer from the language model), or raise LimitReached."""
    await _take_both(patient_id, "messages", "DEMO_MESSAGES_PER_VISITOR", "DEMO_MESSAGES_PER_DAY")

"""Fill a database with sample data: a doctor and five made-up patients in very different situations, with two
weeks of history (backend/sample_data.py) -- enough to see every state the screens show.

    MONGODB_DB_NAME=voicemitra_demo python -m backend.seed_demo

WIPES the database it points at, so it refuses to run against the default `voicemitra` database unless the
name contains "demo". Point the backend at the same name to see it:
    MONGODB_DB_NAME=voicemitra_demo uvicorn backend.main:app

It also makes sign-in logins -- staff `demo`, each patient and family contact by first name -- with fresh
random passwords, printed at the end (they change on every run).
"""

from __future__ import annotations

import asyncio
import os
import random
import secrets
import sys

from dotenv import load_dotenv

load_dotenv()

from backend import db, logins  # noqa: E402
from backend.models import Doctor, LoginRole, new_id  # noqa: E402
from backend.sample_data import PEOPLE, add_person  # noqa: E402


async def seed() -> None:
    name = os.environ.get("MONGODB_DB_NAME", "voicemitra")
    if "demo" not in name and "--force" not in sys.argv:
        raise SystemExit(f"Refusing to wipe database '{name}'. Use MONGODB_DB_NAME=voicemitra_demo "
                         "(or pass --force if you really mean it).")
    await db.ensure_indexes()
    for col in (db.patients_col, db.caregivers_col, db.prescriptions_col, db.dose_events_col, db.doctors_col,
                db.calls_col, db.daily_logs_col, db.escalations_col, db.reminders_col,
                db.caregiver_notifications_col, db.logins_col, db.web_sessions_col):
        await col().delete_many({})
    made: list[tuple[str, str, str]] = []  # (who, username, password)

    async def login(role: LoginRole, subject_id: str, who: str, username: str) -> None:
        password = secrets.token_urlsafe(9)
        await logins.set_login(role, subject_id, username, password)
        made.append((who, username, password))

    await login(LoginRole.staff, new_id(), "staff", "demo")

    doctor = Doctor(name="Dr. Mehta", age=45, description="General physician, Delhi", phone_number="+910000000009",
                    address="Delhi")
    rng = random.Random(7)  # the same data every time
    for person in PEOPLE:
        patient, caregiver = await add_person(person, rng=rng, doctor_id=doctor.id)
        doctor.patient_ids.append(patient.id)
        await login(LoginRole.patient, patient.id, f"patient {patient.name}", patient.name.split()[0].lower())
        if caregiver:
            await login(LoginRole.caregiver, caregiver.id, f"family of {patient.name}",
                        caregiver.name.split()[0].lower() + "-family")
        print(f"seeded {patient.name} ({patient.id})")

    await db.doctors_col().insert_one(db.model_to_doc(doctor))
    print(f"seeded {doctor.name} ({doctor.id}) in database '{name}'")
    print("\nSign-in logins (new passwords every run):")
    for who, username, password in made:
        print(f"  {who:32} {username:20} {password}")


if __name__ == "__main__":
    asyncio.run(seed())

"""The contact form and "Request access" on the public homepage, feedback from inside the app, and the
operator's inbox for all of them.

Anyone can send a message or request access (no sign-in; stored as the `waitlist`), so both are guarded three ways: field lengths
are capped, a hidden "website" field catches simple bots (a person never fills it), and both pause after
MAX_MESSAGES in WINDOW_SECONDS (one shared count, feedback included). Nothing is emailed: operators read
everything at /operator/messages (staff only). Requesting access twice with the same address keeps one row.
"""

from __future__ import annotations

import re
import time
from collections import deque
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from backend.access import Principal, require_staff, signed_in
from backend.db import contact_messages_col, doc_to_model, model_to_doc, waitlist_col
from backend.models import ContactMessage, ContactTopic, LoginRole, WaitlistEntry
from backend.routers.auth import whoami

router = APIRouter(tags=["contact"])

MAX_MESSAGES = 30
WINDOW_SECONDS = 10 * 60
_recent: deque[float] = deque()

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ContactRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    organisation: str | None = Field(default=None, max_length=150)
    topic: ContactTopic = ContactTopic.demo
    message: str = Field(min_length=1, max_length=4000)
    website: str | None = Field(default=None, max_length=200)  # honeypot: hidden on the form

    @field_validator("name", "email", "message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        if not EMAIL.match(value):
            raise ValueError("not an email address")
        return value

    @field_validator("phone", "organisation")
    @classmethod
    def _optional(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class FeedbackRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    email: str | None = Field(default=None, max_length=200)  # only if they'd like an answer

    @field_validator("message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        if value and not EMAIL.match(value):
            raise ValueError("not an email address")
        return value or None


class ContactReceipt(BaseModel):
    id: str


class ContactMessageView(BaseModel):
    """A message as the operator's inbox shows it (plain `id`, never Mongo's `_id`)."""

    id: str
    name: str
    email: str | None
    sender: str | None
    phone: str | None
    organisation: str | None
    topic: ContactTopic
    message: str
    handled: bool
    created_at: datetime


class HandledRequest(BaseModel):
    handled: bool


class WaitlistRequest(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    website: str | None = Field(default=None, max_length=200)  # honeypot: hidden on the form

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = value.strip()
        if not EMAIL.match(value):
            raise ValueError("not an email address")
        return value


class WaitlistEntryView(BaseModel):
    id: str
    email: str
    created_at: datetime


def _too_many() -> bool:
    cutoff = time.monotonic() - WINDOW_SECONDS
    while _recent and _recent[0] < cutoff:
        _recent.popleft()
    return len(_recent) >= MAX_MESSAGES


def _count_or_pause() -> None:
    if _too_many():
        raise HTTPException(status_code=429, detail="too many messages right now, try again in a few minutes")
    _recent.append(time.monotonic())


@router.post("/api/contact", response_model=ContactReceipt, status_code=201,
             responses={429: {"description": "too many messages lately, paused"}})
async def send_message(body: ContactRequest) -> ContactReceipt:
    _count_or_pause()
    message = ContactMessage(**body.model_dump(exclude={"website"}))
    if not body.website:  # a bot filled the hidden field: answer as usual, keep nothing
        await contact_messages_col().insert_one(model_to_doc(message))
    return ContactReceipt(id=message.id)


_SENDERS = {LoginRole.patient: "Patient", LoginRole.caregiver: "Family", LoginRole.staff: "Staff"}


@router.post("/api/feedback", status_code=204, responses={429: {"description": "too many messages lately, paused"}})
async def send_feedback(body: FeedbackRequest, p: Principal = Depends(signed_in)) -> None:
    """From someone signed in, the demo included. Who sent it comes from their sign-in, not from the page."""
    me = await whoami(p)
    if me is None:
        raise HTTPException(status_code=401, detail="sign in first")
    _count_or_pause()
    demo = me.demo_until is not None
    message = ContactMessage(topic=ContactTopic.feedback, message=body.message, email=body.email,
                             name="Demo visitor" if demo else me.name, sender="Demo" if demo else _SENDERS[me.role])
    await contact_messages_col().insert_one(model_to_doc(message))


@router.get("/api/contact", response_model=list[ContactMessageView], dependencies=[Depends(require_staff)])
async def list_messages() -> list[ContactMessageView]:
    """Newest first (the last 200)."""
    cursor = contact_messages_col().find().sort("created_at", -1).limit(200)
    return [ContactMessageView(**doc_to_model(ContactMessage, doc).model_dump()) async for doc in cursor]


@router.put("/api/contact/{message_id}/handled", status_code=204, responses={404: {"description": "no such message"}},
            dependencies=[Depends(require_staff)])
async def set_handled(message_id: str, body: HandledRequest) -> None:
    result = await contact_messages_col().update_one({"_id": message_id}, {"$set": {"handled": body.handled}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="message not found")


@router.post("/api/waitlist", status_code=204, responses={429: {"description": "too many sign-ups lately, paused"}})
async def join_waitlist(body: WaitlistRequest) -> None:
    """Already on the list answers the same as joining (nothing tells a stranger which emails are on it)."""
    _count_or_pause()
    if body.website:  # a bot filled the hidden field: answer as usual, keep nothing
        return
    entry = WaitlistEntry(email=body.email, email_key=body.email.lower())
    doc = model_to_doc(entry)
    await waitlist_col().update_one({"email_key": entry.email_key}, {"$setOnInsert": doc}, upsert=True)


@router.get("/api/waitlist", response_model=list[WaitlistEntryView], dependencies=[Depends(require_staff)])
async def list_waitlist() -> list[WaitlistEntryView]:
    """Newest first (the last 1000)."""
    cursor = waitlist_col().find().sort("created_at", -1).limit(1000)
    return [WaitlistEntryView(**doc_to_model(WaitlistEntry, doc).model_dump()) async for doc in cursor]

"""Signing in: the website (a session cookie) and the phone apps (a device token), plus setting logins.

Website  POST /api/auth/session {username, password} -> sets the `vm_session` cookie; GET /api/auth/me;
         DELETE /api/auth/session signs out; POST /api/auth/ws-ticket -> a ticket for opening a socket.
Demo     POST /api/auth/demo -> a made-up patient of the visitor's own, signed in (backend/demo.py);
         POST /api/auth/demo/view switches between that patient's page and their family's.
Apps     POST /api/auth/login -> the same device id + token as pairing (docs/mobile-api.md, "Identity: login").
         Patients and their family contacts (a caregiver phone, `role` caregiver); a staff login gets 403.
Logins   PUT/GET /api/patients/{id}/login and /api/caregivers/{id}/login (staff, or that person changing
         their own); DELETE is staff only. Staff logins come from `python -m backend.create_staff`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend import access, demo, logins
from backend.access import Principal, require_caregiver, require_patient, require_staff, signed_in
from backend.db import caregivers_col, doc_to_model, patients_col
from backend.models import Caregiver, DevicePlatform, LoginRole, Patient
from backend.routers.devices import PairResponse, create_device

router = APIRouter(tags=["auth"])


class SetLoginRequest(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=200)


class LoginView(BaseModel):
    username: str


async def _view(subject_id: str) -> LoginView:
    login = await logins.get(subject_id)
    if login is None:
        raise HTTPException(status_code=404, detail="no login set")
    return LoginView(username=login.username)


def _keep(p: Principal, subject_id: str) -> str | None:
    """Changing your own password keeps the session you changed it from."""
    return p.session_hash if p.id == subject_id else None


# --- patients' logins (website + phone apps) -------------------------------------------------

async def _require_real_patient(patient_id: str) -> None:
    """The patient exists and isn't a demo copy, which can't have a login."""
    patient = await patients_col().find_one({"_id": patient_id}, {"demo_until": 1})
    if patient is None:
        raise HTTPException(status_code=404, detail="patient not found")
    if patient.get("demo_until"):
        raise HTTPException(status_code=403, detail="not available in the demo")


@router.put("/api/patients/{patient_id}/login", status_code=204,
            responses={400: {"description": "username or password too short/long"},
                       409: {"description": "username taken by someone else"}})
async def set_patient_login(patient_id: str, body: SetLoginRequest,
                            p: Principal = Depends(require_patient)) -> None:
    await _require_real_patient(patient_id)
    await logins.set_login(LoginRole.patient, patient_id, body.username, body.password, _keep(p, patient_id))


@router.get("/api/patients/{patient_id}/login", response_model=LoginView,
            responses={404: {"description": "no login set"}}, dependencies=[Depends(require_patient)])
async def get_patient_login(patient_id: str) -> LoginView:
    return await _view(patient_id)


@router.delete("/api/patients/{patient_id}/login", status_code=204, dependencies=[Depends(require_staff)])
async def delete_patient_login(patient_id: str) -> None:
    """Signs them out of the website; phones already signed in stay connected (unpair them separately)."""
    await logins.delete(patient_id)


# --- caregivers' logins (website and phone apps) -----------------------------------------------

async def _require_real_caregiver(caregiver_id: str) -> None:
    caregiver = await caregivers_col().find_one({"_id": caregiver_id}, {"patient_id": 1})
    if caregiver is None:
        raise HTTPException(status_code=404, detail="caregiver not found")
    if await demo.until(caregiver["patient_id"]) is not None:
        raise HTTPException(status_code=403, detail="not available in the demo")


@router.put("/api/caregivers/{caregiver_id}/login", status_code=204,
            responses={400: {"description": "username or password too short/long"},
                       409: {"description": "username taken by someone else"}})
async def set_caregiver_login(caregiver_id: str, body: SetLoginRequest,
                              p: Principal = Depends(require_caregiver)) -> None:
    await _require_real_caregiver(caregiver_id)
    await logins.set_login(LoginRole.caregiver, caregiver_id, body.username, body.password, _keep(p, caregiver_id))


@router.get("/api/caregivers/{caregiver_id}/login", response_model=LoginView,
            responses={404: {"description": "no login set"}}, dependencies=[Depends(require_caregiver)])
async def get_caregiver_login(caregiver_id: str) -> LoginView:
    return await _view(caregiver_id)


@router.delete("/api/caregivers/{caregiver_id}/login", status_code=204, dependencies=[Depends(require_staff)])
async def delete_caregiver_login(caregiver_id: str) -> None:
    """Signs them out of the website; phones already signed in stay connected, as for patients (removing
    the family contact signs those out too)."""
    await logins.delete(caregiver_id)


# --- the phone apps ---------------------------------------------------------------------------

class LoginRequest(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=200)
    platform: DevicePlatform
    push_token: str | None = Field(default=None, max_length=4096)
    name: str | None = Field(default=None, max_length=100)


@router.post("/api/auth/login", response_model=PairResponse,
             responses={401: {"description": "wrong username or password"},
                        403: {"description": "`staff_login`: right password, but staff logins are for the "
                                             "website, not the phone app"},
                        429: {"description": "too many failed logins, paused"}})
async def login(body: LoginRequest) -> PairResponse:
    """A patient's login -> a patient phone; a family contact's -> a caregiver phone (`role` caregiver)."""
    record = await logins.check(body.username, body.password)
    if record is not None and record.role == LoginRole.staff:
        # Only said once the password is right, so it tells a guesser nothing.
        raise HTTPException(status_code=403, detail="staff_login")
    patient = caregiver = None
    if record is not None and record.role == LoginRole.patient:
        patient = doc_to_model(Patient, await patients_col().find_one({"_id": record.id}))
    elif record is not None and record.role == LoginRole.caregiver:
        caregiver = doc_to_model(Caregiver, await caregivers_col().find_one({"_id": record.id}))
        if caregiver is not None:
            patient = doc_to_model(Patient, await patients_col().find_one({"_id": caregiver.patient_id}))
            if patient is not None and patient.caregiver_id != caregiver.id:
                patient = None  # no longer their family contact
    if patient is None:
        raise HTTPException(status_code=401, detail="wrong username or password")
    return await create_device(patient, body.platform, body.push_token, body.name, caregiver)


# --- the website ------------------------------------------------------------------------------

class SessionRequest(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=200)


class Me(BaseModel):
    """Who is signed in. `patient_id`: the patient's own id, or (a caregiver) the patient they look after.
    `demo_until`: only for a visitor of the public demo, when their made-up patient is deleted."""
    role: LoginRole
    id: str
    name: str
    patient_id: str | None = None
    demo_until: datetime | None = None


def _zoned(naive_utc: datetime | None) -> datetime | None:
    return naive_utc.replace(tzinfo=timezone.utc) if naive_utc else None


async def whoami(p: Principal) -> Me | None:
    """None when the person no longer exists (e.g. a family contact who was removed)."""
    if p.role == LoginRole.patient:
        patient = doc_to_model(Patient, await patients_col().find_one({"_id": p.id}))
        if patient is None:
            return None
        return Me(role=p.role, id=p.id, name=patient.name, patient_id=p.id, demo_until=_zoned(patient.demo_until))
    if p.role == LoginRole.caregiver:
        caregiver = doc_to_model(Caregiver, await caregivers_col().find_one({"_id": p.id}))
        if caregiver is None:
            return None
        return Me(role=p.role, id=p.id, name=caregiver.name, patient_id=caregiver.patient_id,
                  demo_until=_zoned(await demo.until(caregiver.patient_id)))
    login = await logins.get(p.id)
    return Me(role=p.role, id=p.id, name=login.username) if login else None


def _set_cookie(response: Response, token: str, max_age: int) -> None:
    response.set_cookie(access.SESSION_COOKIE, token, max_age=max_age, path="/", secure=access.cookie_secure(),
                        httponly=True, samesite="lax")


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(access.SESSION_COOKIE, path="/", secure=access.cookie_secure(), httponly=True,
                           samesite="lax")


@router.post("/api/auth/session", response_model=Me,
             responses={401: {"description": "wrong username or password"},
                        429: {"description": "too many failed logins, paused"}})
async def start_session(body: SessionRequest, response: Response) -> Me:
    record = await logins.check(body.username, body.password)
    me = await whoami(Principal(role=record.role, id=record.id)) if record is not None else None
    if record is None or me is None:
        raise HTTPException(status_code=401, detail="wrong username or password")
    _set_cookie(response, *await access.create_session(record))
    return me


@router.get("/api/auth/me", response_model=Me, responses={401: {"description": "not signed in"}})
async def me(request: Request, response: Response, p: Principal = Depends(signed_in)) -> Me:
    found = await whoami(p)
    if found is None:
        token = request.cookies.get(access.SESSION_COOKIE)
        if token and p.session_hash:
            await access.end_session(token)
            _clear_cookie(response)
        raise HTTPException(status_code=401, detail="sign in first")
    return found


@router.delete("/api/auth/session", status_code=204)
async def end_session(request: Request, response: Response) -> None:
    """Sign out (always succeeds, signed in or not). Leaving the demo deletes its made-up patient too."""
    token = request.cookies.get(access.SESSION_COOKIE)
    if token:
        p = await access.principal(request)
        me = await whoami(p) if p is not None and p.session_hash else None
        await access.end_session(token)
        if me is not None and me.demo_until is not None:
            await demo.delete_copy(me.patient_id)
    _clear_cookie(response)


# --- the public demo --------------------------------------------------------------------------

@router.post("/api/auth/demo", response_model=Me,
             responses={404: {"description": "the demo is switched off"},
                        409: {"description": "already signed in with a real account"},
                        429: {"description": "too many demos started this hour"}})
async def start_demo(request: Request, response: Response) -> Me:
    """Make a patient for this visitor and sign them in as that patient. A visitor whose demo is still
    running gets the same one back."""
    if not demo.enabled():
        raise HTTPException(status_code=404, detail="the demo is switched off")
    p = await access.principal(request)
    current = await whoami(p) if p is not None else None
    if current is not None:
        if current.demo_until is None:
            raise HTTPException(status_code=409, detail="sign out first")
        return current
    try:
        patient, _ = await demo.start()
    except demo.LimitReached as e:
        raise HTTPException(status_code=429, detail=str(e))
    _set_cookie(response, *await access.open_session(LoginRole.patient, patient.id, demo.LIFETIME))
    return await whoami(Principal(role=LoginRole.patient, id=patient.id))


class DemoView(BaseModel):
    role: Literal["patient", "caregiver"]


@router.post("/api/auth/demo/view", response_model=Me, responses={403: {"description": "only in the demo"}})
async def switch_demo_view(body: DemoView, response: Response, p: Principal = Depends(signed_in)) -> Me:
    """See the same made-up patient as themself, or as their family does."""
    me = await whoami(p)
    if me is None or me.demo_until is None or p.session_hash is None:
        raise HTTPException(status_code=403, detail="only in the demo")
    if me.role == body.role:
        return me
    if body.role == "patient":
        target = Principal(role=LoginRole.patient, id=me.patient_id)
    else:
        patient = await patients_col().find_one({"_id": me.patient_id}, {"caregiver_id": 1})
        target = Principal(role=LoginRole.caregiver, id=patient["caregiver_id"])
    left = me.demo_until - datetime.now(timezone.utc)
    _set_cookie(response, *await access.open_session(target.role, target.id, left))
    await access.end_session_hash(p.session_hash)
    return await whoami(target)


class WsTicket(BaseModel):
    ticket: str
    expires_in: int


@router.post("/api/auth/ws-ticket", response_model=WsTicket)
async def ws_ticket(p: Principal = Depends(signed_in)) -> WsTicket:
    """Open a socket with `?ticket=` within `expires_in` seconds; each ticket opens one socket."""
    return WsTicket(ticket=access.issue_ticket(p), expires_in=access.TICKET_SECONDS)

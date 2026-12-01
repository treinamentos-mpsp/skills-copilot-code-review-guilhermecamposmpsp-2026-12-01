"""Cookie sessions and authentication for teacher accounts."""

from datetime import datetime, timedelta, timezone
import hashlib
import logging
import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ..database import sessions_collection, teachers_collection, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)
COOKIE_NAME = "school_session"
COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "true").lower() == "true"
SESSION_HOURS = int(os.getenv("SESSION_HOURS", "8"))


class LoginInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=1024)


def deny(status: int):
    logger.warning("Authentication request rejected (%s)", status)
    raise HTTPException(status_code=status, detail=None)


def public_user(teacher):
    return {key: teacher[key] for key in ("username", "display_name", "role")}


def require_session(request: Request):
    token = request.cookies.get(COOKIE_NAME, "")
    if not token:
        deny(401)
    session = sessions_collection.find_one({
        "_id": hashlib.sha256(token.encode()).hexdigest(),
        "expires_at": {"$gt": datetime.now(timezone.utc)}
    })
    if not session:
        deny(401)
    teacher = teachers_collection.find_one({"_id": session["username"]})
    if not teacher:
        deny(401)
    session["user"] = public_user(teacher)
    return session


def require_csrf(request: Request, session=Depends(require_session)):
    token = request.headers.get("X-CSRF-Token", "")
    if not secrets.compare_digest(token.encode(), session["csrf_token"].encode()):
        deny(403)
    return session


@router.post("/login")
def login(credentials: LoginInput, request: Request, response: Response):
    if request.headers.get("sec-fetch-site") == "cross-site":
        deny(403)
    teacher = teachers_collection.find_one({"_id": credentials.username})
    if not teacher or not verify_password(teacher.get("password", ""), credentials.password):
        deny(401)
    previous = request.cookies.get(COOKIE_NAME)
    if previous:
        sessions_collection.delete_one({"_id": hashlib.sha256(previous.encode()).hexdigest()})
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    sessions_collection.insert_one({
        "_id": hashlib.sha256(token.encode()).hexdigest(),
        "username": teacher["_id"],
        "csrf_token": csrf_token,
        "expires_at": datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)
    })
    response.set_cookie(COOKIE_NAME, token, httponly=True, secure=COOKIE_SECURE,
                        samesite="strict", max_age=SESSION_HOURS * 3600, path="/")
    response.headers["Cache-Control"] = "no-store"
    return {**public_user(teacher), "csrf_token": csrf_token}


@router.get("/check-session")
def check_session(response: Response, session=Depends(require_session)):
    response.headers["Cache-Control"] = "no-store"
    return {**session["user"], "csrf_token": session["csrf_token"]}


@router.post("/logout", status_code=204)
def logout(response: Response, session=Depends(require_csrf)):
    sessions_collection.delete_one({"_id": session["_id"]})
    response.delete_cookie(COOKIE_NAME, secure=COOKIE_SECURE, httponly=True,
                           samesite="strict", path="/")

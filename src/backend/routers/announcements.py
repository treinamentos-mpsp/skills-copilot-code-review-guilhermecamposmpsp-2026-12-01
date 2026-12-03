"""Public announcements and authenticated announcement management."""

from datetime import datetime, timezone
import logging
import os
from zoneinfo import ZoneInfo

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..database import announcements_collection
from .auth import require_csrf, require_session

router = APIRouter(prefix="/announcements", tags=["announcements"])
logger = logging.getLogger(__name__)
ANNOUNCEMENT_TIMEZONE = os.getenv("ANNOUNCEMENT_TIMEZONE", "America/Sao_Paulo")
school_timezone = ZoneInfo(ANNOUNCEMENT_TIMEZONE)


class AnnouncementInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=2000)
    starts_at: datetime | None = None
    expires_at: datetime

    @field_validator("message")
    @classmethod
    def clean_message(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Empty announcement")
        return value

    @field_validator("starts_at", "expires_at", mode="before")
    @classmethod
    def require_date_string(cls, value):
        if value is not None and not isinstance(value, str):
            raise ValueError("Use ISO 8601 dates")
        return value

    @field_validator("starts_at", "expires_at")
    @classmethod
    def normalize_date(cls, value):
        if value is None:
            return None
        if value.tzinfo is None:
            local = value.replace(tzinfo=school_timezone)
            if (local.astimezone(timezone.utc).astimezone(school_timezone).replace(tzinfo=None) != value
                    or local.utcoffset() != local.replace(fold=1).utcoffset()):
                raise ValueError("Ambiguous or nonexistent local time")
            value = local
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_period(self):
        if self.expires_at <= datetime.now(timezone.utc):
            raise ValueError("Expiration must be in the future")
        if self.starts_at is not None and self.starts_at >= self.expires_at:
            raise ValueError("Expiration must follow start")
        return self


def announcement_id(value: str):
    if not ObjectId.is_valid(value):
        logger.warning("Invalid announcement identifier")
        raise HTTPException(status_code=404, detail=None)
    return ObjectId(value)


def serialize(document, now):
    start = document.get("starts_at")
    status = "expired" if document["expires_at"] <= now else (
        "scheduled" if start and start > now else "active")
    return {"id": str(document["_id"]), "message": document["message"],
            "starts_at": start, "expires_at": document["expires_at"], "status": status}


@router.get("")
def list_announcements(response: Response):
    now = datetime.now(timezone.utc)
    query = {"expires_at": {"$gt": now}, "$or": [
        {"starts_at": None}, {"starts_at": {"$lte": now}}]}
    response.headers["Cache-Control"] = "no-store"
    return {"timezone": ANNOUNCEMENT_TIMEZONE, "announcements": [
        serialize(document, now) for document in announcements_collection.find(query).sort(
            [("expires_at", 1), ("_id", 1)])]}


@router.get("/manage", dependencies=[Depends(require_session)])
def manage_announcements(response: Response):
    now = datetime.now(timezone.utc)
    response.headers["Cache-Control"] = "no-store"
    return {"timezone": ANNOUNCEMENT_TIMEZONE, "announcements": [
        serialize(document, now) for document in announcements_collection.find().sort(
            [("expires_at", -1), ("_id", -1)])]}


@router.post("", status_code=201, dependencies=[Depends(require_csrf)])
def create_announcement(announcement: AnnouncementInput):
    document = announcement.model_dump()
    document["_id"] = announcements_collection.insert_one(document).inserted_id
    return serialize(document, datetime.now(timezone.utc))


@router.put("/{identifier}", dependencies=[Depends(require_csrf)])
def update_announcement(identifier: str, announcement: AnnouncementInput):
    document_id = announcement_id(identifier)
    document = announcement.model_dump()
    result = announcements_collection.update_one({"_id": document_id}, {"$set": document})
    if not result.matched_count:
        logger.warning("Announcement to update was not found")
        raise HTTPException(status_code=404, detail=None)
    return serialize({"_id": document_id, **document}, datetime.now(timezone.utc))


@router.delete("/{identifier}", status_code=204, dependencies=[Depends(require_csrf)])
def delete_announcement(identifier: str):
    result = announcements_collection.delete_one({"_id": announcement_id(identifier)})
    if not result.deleted_count:
        logger.warning("Announcement to delete was not found")
        raise HTTPException(status_code=404, detail=None)
"""Organisation-owned provider preparation. Saving settings never sends a message."""

import os
from typing import Literal

from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from db import connect
from governance import Strict, audit, require, verify_admin
from providers import Twilio
from settings import live_channel

EVENTS = (
    "choice",
    "reminder",
    "confirmed",
    "released",
    "pack",
    "dispatch",
    "retry",
    "move",
    "delay",
    "fail",
    "partial",
    "deliver",
    "cancel",
    "verify",
    "payment",
    "refund",
)


class Template(Strict):
    channel: Literal["sms", "whatsapp"]
    language: Literal["English", "Kannada"]
    event: str = Field(min_length=2, max_length=20)
    content_sid: str = Field(pattern=r"^HX[0-9a-fA-F]{32}$")


class Configuration(Strict):
    revision: int = Field(strict=True, ge=0)
    account_sid: str = Field(default="", pattern=r"^(AC[0-9a-fA-F]{32})?$")
    messaging_service: str = Field(default="", pattern=r"^(MG[0-9a-fA-F]{32})?$")
    templates: list[Template] = Field(default_factory=list, max_length=len(EVENTS) * 4)

    @model_validator(mode="after")
    def complete(self):
        keys = [(row.channel, row.language, row.event) for row in self.templates]
        if (
            len(set(keys)) != len(keys)
            or any(key[2] not in EVENTS for key in keys)
            or bool(self.account_sid) != bool(self.messaging_service)
            or self.templates
            and not self.account_sid
        ):
            raise ValueError(
                "Use an account, messaging service and unique supported template mappings."
            )
        return self


def prepared_adapter(c, tenant):
    """Load the saved template contract. Transport activation remains separate."""
    row = c.execute("select * from communication_profiles where tenant=%s", (tenant,)).fetchone()
    require(
        row and row["account_sid"] and row["templates"], 409, "Configure provider templates first."
    )
    return Twilio(
        row["account_sid"],
        row["messaging_service"],
        {
            (item["channel"], item["language"], item["event"]): item["content_sid"]
            for item in row["templates"]
        },
    )


def routes(user):
    router = APIRouter(prefix="/api/organisation/communications")

    @router.get("")
    def configuration(u=Depends(user)):
        with connect() as c:
            verify_admin(c, u)
            require(u["role"] == "org_admin")
            row = c.execute(
                "select account_sid,messaging_service,templates,revision from communication_profiles where tenant=%s",
                (u["tenant"],),
            ).fetchone()
            return dict(
                row or dict(account_sid="", messaging_service="", templates=[], revision=0),
                events=EVENTS,
                external_delivery="approved"
                if any(live_channel(ch) for ch in ("sms", "whatsapp"))
                else "disabled",
                approved_channels=[ch for ch in ("sms", "whatsapp") if live_channel(ch)],
                email_configured=os.getenv("ACCOUNT_EMAIL") == "smtp",
            )

    @router.post("")
    def save(body: Configuration, u=Depends(user)):
        with connect() as c:
            verify_admin(c, u)
            require(u["role"] == "org_admin")
            c.execute("select pg_advisory_xact_lock(hashtextextended(%s,22))", (u["tenant"],))
            current = c.execute(
                "select revision from communication_profiles where tenant=%s for update",
                (u["tenant"],),
            ).fetchone()
            require(
                (current["revision"] if current else 0) == body.revision,
                409,
                "Communication settings changed. Reload before saving.",
            )
            c.execute(
                """insert into communication_profiles(tenant,account_sid,messaging_service,templates,changed_by)
                values(%s,%s,%s,%s,%s) on conflict(tenant) do update set account_sid=excluded.account_sid,
                messaging_service=excluded.messaging_service,templates=excluded.templates,revision=communication_profiles.revision+1,
                changed_by=excluded.changed_by,changed_at=clock_timestamp()""",
                (
                    u["tenant"],
                    body.account_sid,
                    body.messaging_service,
                    Jsonb([row.model_dump() for row in body.templates]),
                    u["login"],
                ),
            )
            audit(
                c, u["tenant"], u["login"], "communication templates configured", body.revision + 1
            )
            return {
                "message": "Communication settings saved. No message sent."
                if any(live_channel(ch) for ch in ("sms", "whatsapp"))
                else "Communication settings saved. External delivery remains disabled.",
                "revision": body.revision + 1,
            }

    return router

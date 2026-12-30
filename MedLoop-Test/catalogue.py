"""Tenant-scoped product setup with versioned prices and unchanged order snapshots."""

from fastapi import APIRouter, Depends
from pydantic import Field

from db import connect
from governance import Strict, audit, require
from inventory import home

SKU = r"^[A-Z0-9][A-Z0-9_-]{1,31}$"


class Medicine(Strict):
    sku: str = Field(pattern=SKU)
    name: str = Field(min_length=2, max_length=140)
    pack_size: int = Field(strict=True, ge=1, le=10000)
    unit: str = Field(min_length=1, max_length=40)
    price: int = Field(strict=True, ge=1, le=1000000)
    active: bool = True
    revision: int = Field(strict=True, ge=0)


def routes(user):
    router = APIRouter(prefix="/api/catalogue")

    @router.post("")
    def save(body: Medicine, u=Depends(user)):
        require(u["role"] == "pharmacy")
        with connect() as c:
            c.execute(
                "select pg_advisory_xact_lock(hashtextextended(%s,4))",
                (home(u) + ":" + body.sku,),
            )
            stock = c.execute(
                "select * from stock where tenant=%s and sku=%s for update", (home(u), body.sku)
            ).fetchone()
            current = c.execute(
                "select revision,pack_size,unit from medicine_catalogue where tenant=%s and sku=%s",
                (home(u), body.sku),
            ).fetchone()
            require(
                body.revision == (current["revision"] if current else 0),
                409,
                "Medicine changed. Refresh before saving.",
            )
            if current and (body.pack_size != current["pack_size"] or body.unit != current["unit"]):
                require(
                    not c.execute(
                        "select 1 from stock_lots where tenant=%s and sku=%s", (home(u), body.sku)
                    ).fetchone(),
                    409,
                    "Create a new stock code for a different pack size or unit.",
                )
            if not stock:
                c.execute("insert into stock values(%s,%s,0,%s)", (home(u), body.sku, body.price))
            else:
                c.execute(
                    "update stock set price=%s where tenant=%s and sku=%s",
                    (body.price, home(u), body.sku),
                )
            c.execute(
                """insert into medicine_catalogue(tenant,sku,name,pack_size,unit,active,changed_by)
                   values(%s,%s,%s,%s,%s,%s,%s)
                   on conflict(tenant,sku) do update set name=excluded.name,pack_size=excluded.pack_size,
                   unit=excluded.unit,active=excluded.active,changed_by=excluded.changed_by,
                   revision=medicine_catalogue.revision+1,updated=now()""",
                (
                    home(u),
                    body.sku,
                    body.name,
                    body.pack_size,
                    body.unit,
                    body.active,
                    u["login"],
                ),
            )
            audit(c, home(u), u["login"], "medicine configured", body.sku)
        return True

    return router

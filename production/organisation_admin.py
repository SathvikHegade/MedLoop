"""Organisation profile and patient-team administration."""

from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb
from pydantic import Field, field_validator

from db import connect
from governance import Strict, audit, require, verify_admin


class Profile(Strict):
    revision: int = Field(gt=0)
    representative: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=5, max_length=250)
    mobile: str = Field(pattern=r"^\+[1-9][0-9]{7,14}$")
    service_location: str = Field(min_length=2, max_length=100)
    service_areas: list[str] = Field(min_length=1, max_length=20)

    @field_validator("service_areas")
    @classmethod
    def areas(cls, value):
        if len(set(value)) != len(value) or any(
            not 2 <= len(area) <= 100 or not area.isprintable() for area in value
        ):
            raise ValueError("Use unique coarse service area names.")
        return value


class Assignment(Strict):
    patient: int = Field(gt=0)
    clinic: str = Field(min_length=1, max_length=100)
    pharmacy: str = Field(min_length=1, max_length=100)
    desk: str = Field(min_length=1, max_length=100)


def routes(user):
    router = APIRouter(prefix="/api/organisation")

    @router.get("/profile")
    def profile(u=Depends(user)):
        with connect() as c:
            verify_admin(c, u)
            row = c.execute(
                """select name,kind,contact,contact_verified,legal_status,representative,address,
                   mobile,service_location,service_areas,revision from organisations where name=%s""",
                (u["tenant"],),
            ).fetchone()
            require(row, 404, "This account has no registered organisation profile.")
            return row

    @router.post("/profile")
    def update(body: Profile, u=Depends(user)):
        with connect() as c:
            verify_admin(c, u)
            require(
                c.execute(
                    """update organisations set representative=%s,address=%s,mobile=%s,service_location=%s,service_areas=%s,
                   revision=revision+1,updated=now() where name=%s and revision=%s returning name""",
                    (
                        body.representative,
                        body.address,
                        body.mobile,
                        body.service_location,
                        Jsonb(body.service_areas),
                        u["tenant"],
                        body.revision,
                    ),
                ).fetchone(),
                409,
                "The profile changed. Refresh and try again.",
            )
            audit(c, u["tenant"], u["login"], "organisation profile updated", body.revision)
            return True

    @router.get("/assignments")
    def assignments(u=Depends(user), offset: int = 0, q: str = ""):
        with connect() as c:
            verify_admin(c, u)
            require(0 <= offset <= 100000 and len(q) <= 100, 422)
            people = c.execute(
                """select s.login,s.role from staff s join care_memberships m on m.login=s.login and m.role=s.role where m.tenant=%s and m.active and s.enabled and not s.offboarded
                   and s.role in ('clinic','pharmacy','ops') order by s.role,s.login""",
                (u["tenant"],),
            ).fetchall()
            patients = c.execute(
                """select p.id,p.name,a.login clinic,b.login pharmacy,d.login desk
                   from patients p left join assignments a on a.patient=p.id and a.role='clinic'
                   left join assignments b on b.patient=p.id and b.role='pharmacy'
                   left join assignments d on d.patient=p.id and d.role='ops'
                   where p.tenant=%s and (strpos(lower(p.name),lower(%s))>0 or p.id::text=%s)
                   order by p.id desc limit 50 offset %s""",
                (u["tenant"], q, q, offset),
            ).fetchall()
            return dict(members=people, patients=patients)

    @router.post("/assignments")
    def reassign(body: Assignment, u=Depends(user)):
        with connect() as c:
            verify_admin(c, u)
            patient = c.execute(
                "select * from patients where tenant=%s and id=%s for update",
                (u["tenant"], body.patient),
            ).fetchone()
            require(patient, 404)
            current = {
                row["role"]: row["login"]
                for row in c.execute(
                    "select role,login from assignments where patient=%s for update",
                    (body.patient,),
                ).fetchall()
            }
            previous_supplier = c.execute(
                "select tenant from staff where login=%s", (current.get("pharmacy"),)
            ).fetchone()
            changed_supply = (
                current.get("pharmacy") != body.pharmacy or current.get("ops") != body.desk
            )
            if changed_supply:
                require(
                    not c.execute(
                        """select 1 from orders o join items i on i.id=o.item where i.patient=%s
                       and o.status in ('Reserved','Packed','In transit','Failed','On hold')""",
                        (body.patient,),
                    ).fetchone(),
                    409,
                    "Finish or reconcile open orders before changing the supply team.",
                )
            require(
                c.execute(
                    "select 1 from delivery_partners where tenant=%s and pharmacy=%s and desk=%s and active for share",
                    (u["tenant"], body.pharmacy, body.desk),
                ).fetchone(),
                409,
                "Choose an active pharmacy and delivery team.",
            )
            for role, login in (
                ("clinic", body.clinic),
                ("pharmacy", body.pharmacy),
                ("ops", body.desk),
            ):
                require(
                    c.execute(
                        """select 1 from staff s join care_memberships m on m.login=s.login and m.role=s.role where s.login=%s and m.tenant=%s and s.role=%s and m.active and s.enabled and not s.offboarded for share""",
                        (login, u["tenant"], role),
                    ).fetchone(),
                    404,
                    "Choose an active authorised staff member.",
                )
                c.execute(
                    """insert into assignments(tenant,patient,login,role,granted_by) values(%s,%s,%s,%s,%s)
                       on conflict(patient,role) do update set login=excluded.login,
                       granted_by=excluded.granted_by,granted_at=now()""",
                    (u["tenant"], body.patient, login, role, u["login"]),
                )
            new_supplier = c.execute(
                "select tenant from staff where login=%s", (body.pharmacy,)
            ).fetchone()
            if previous_supplier and previous_supplier["tenant"] != new_supplier["tenant"]:
                c.execute("update items set status='Closed' where patient=%s", (body.patient,))
                c.execute(
                    "update patients set review='Needs upload',callback=true where id=%s",
                    (body.patient,),
                )
            if changed_supply:
                c.execute(
                    "update items set cycle=cycle+1 where patient=%s and status='Offered'",
                    (body.patient,),
                )
                c.execute(
                    "update outbox set state='suppressed' where patient=%s and state in ('queued','retry','leased')",
                    (body.patient,),
                )
            c.execute("delete from image_grants where patient=%s", (body.patient,))
            audit(c, u["tenant"], u["login"], "patient team reassigned", body.patient)
            return True

    return router

"""M13. Creates new randomly named local databases. No DROP or overwrite."""

import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

root = Path(__file__).resolve().parents[2] / "production"
base = conninfo_to_dict(os.environ["DRILL_ADMIN"])
if base.get("host") not in ("127.0.0.1", "localhost") or os.getenv("MEDLOOP_MODE") != "training":
    sys.exit("Local training administrator required")
env = dict(
    os.environ,
    PGHOST=base["host"],
    PGUSER=base["user"],
    PGPORT=base.get("port", "5432"),
    PGPASSWORD=base.get("password", ""),
)


def fresh():
    name = "drill_" + secrets.token_hex(8)
    with psycopg.connect(**base, autocommit=True) as c:
        c.execute("create database " + name)
    return name


def conn(name):
    return make_conninfo(**{**base, "dbname": name})


def snapshot(name):
    with psycopg.connect(conn(name)) as c:
        return [
            c.execute("select count(*) from " + table).fetchone()[0]
            for table in ("patients", "documents", "items", "orders", "outbox")
        ] + [
            c.execute(query).fetchall()
            for query in (
                "select tenant,version,review,consent from patients order by id",
                "select version,encode(sha256(image),'hex') from documents order by patient,version",
                "select sku,qty,price from stock order by tenant,sku",
                "select status,count(*) from orders group by status order by status",
                "select count(*) from outbox where sent is null",
            )
        ]


def restore(archive):
    dest = fresh()
    container = os.getenv("PG_CLIENT_CONTAINER")
    if container:
        with archive.open("rb") as source:
            subprocess.run(
                client("pg_restore", "-x", "-O", "-e", "-d", dest),
                stdin=source, env=env, check=True,
            )
    else:
        subprocess.run(["pg_restore", "-x", "-O", "-e", "-d", dest, str(archive)], env=env, check=True)
    return dest


def client(program, *arguments):
    return [
        os.getenv("DOCKER_EXECUTABLE", "docker"), "exec", "-i",
        "-e", "PGHOST=127.0.0.1", "-e", "PGPORT=5432",
        "-e", "PGUSER", "-e", "PGPASSWORD", os.environ["PG_CLIENT_CONTAINER"],
        program, *arguments,
    ]


def backup(src, path):
    if os.getenv("PG_CLIENT_CONTAINER"):
        with path.open("xb") as target:
            subprocess.run(client("pg_dump", "-Fc", src), stdout=target, env=env, check=True)
    else:
        subprocess.run(["pg_dump", "-Fc", "-f", str(path), src], env=env, check=True)


source = fresh()
with psycopg.connect(conn(source)) as c:
    c.execute((root / "schema.sql").read_text())
    c.execute("""insert into patients(tenant,name,language,access_hash,version,consent,review)
      values('Fixture','Synthetic','English','disabled',1,'Active','Verified');
      insert into documents(patient,version,image,extracted,expires)
      values(1,1,'synthetic-bytes','fixture',current_date+10);
      insert into stock values('Fixture','ML-001',9,120);
      insert into items(patient,version,sku,days,depletion,status) values(1,1,'ML-001',30,current_date,'Ordered');
      insert into orders(item,cycle,amount,status) values(1,1,120,'On hold');
      insert into outbox(patient,body) values(1,'queued');
      insert into patients(tenant,name,language,access_hash,version,consent,review)
      values('Other Fixture','Synthetic','Kannada','disabled-other',1,'Active','Verified');
      insert into documents(patient,version,image,extracted,expires)
      values(2,1,'different-synthetic','fixture',current_date+20);
      insert into stock values('Other Fixture','ML-001',3,85);
      insert into items(patient,version,sku,days,depletion,status) values(2,1,'ML-001',10,current_date,'Ordered');
      insert into orders(item,cycle,amount,status) values(2,1,85,'Reserved');""")
with tempfile.TemporaryDirectory() as temp:
    old, new = Path(temp) / "old.dump", Path(temp) / "new.dump"
    before = snapshot(source)
    backup(source, old)
    for _ in range(2):
        subprocess.run(
            [sys.executable, "db.py"],
            env=dict(os.environ, DATABASE_URL=conn(source)),
            cwd=root,
            check=True,
        )
    assert snapshot(source) == before
    backup(source, new)
    start = time.monotonic()
    restored = restore(new)
    assert snapshot(restored) == before
    with psycopg.connect(conn(restored)) as c:
        assert c.execute("select count(*) from migrations").fetchone()[0] >= 8
        assert c.execute("select owner from orders where id=1").fetchone() == ("Pharmacy",)
        assert c.execute("select state from outbox").fetchone() == ("queued",)
        assert c.execute("select count(*) from order_history").fetchone() == (2,)
        assert (
            c.execute("""select p.tenant,o.state from order_history o join orders a on a.id=o.order_id
            join items i on i.id=a.item join patients p on p.id=i.patient order by a.id""").fetchall()
            == [("Fixture", "On hold"), ("Other Fixture", "Reserved")]
        )
    print("Upgrade twice, restore and verify in %.2fs" % (time.monotonic() - start))
    start = time.monotonic()
    rollback = restore(old)
    assert snapshot(rollback) == before
    with psycopg.connect(conn(rollback)) as c:
        assert c.execute("select to_regclass('migrations')").fetchone() == (None,)
    print(
        "Legacy rollback %.2fs; counts" % (time.monotonic() - start),
        before[:5],
        "stock, version, image SHA-256, hold and pending work matched",
    )

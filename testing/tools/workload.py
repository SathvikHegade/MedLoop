"""Synthetic workload on a dedicated empty test DB."""

import os
import platform
import sys
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter, process_time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "production"))
from secrets import token_urlsafe

from app import work
from db import connect
from seed import seed
from service import tick

if os.getenv("TEST_EMPTY_DB") != "yes" or os.getenv("MEDLOOP_MODE") != "training":
    sys.exit("Requires a clean training DB")
with connect() as c:
    assert not c.execute("select 1 from pg_tables where schemaname='public'").fetchone()
seed(token_urlsafe(32))
with connect() as c:
    c.execute("""insert into patients(tenant,name,language,access_hash,messaging,consent)
        select 'Indiranagar','Test '||n,'English','disabled-'||n,true,'Active' from generate_series(1,1000) n""")
    c.execute("""insert into assignments(tenant,patient,role,login,granted_by)
        select tenant,id,'clinic','clinic','clinic' from patients where id>8""")
    c.execute(
        "insert into outbox(patient,body) select id,'test' from patients where id>8 limit 100"
    )


def directory(n):
    page = work(
        dict(tenant="Indiranagar", role="clinic", login="clinic", patient=None),
        before=1009 - 100 * (n % 10),
    )
    assert len(page["patients"]) == 100


print(platform.system(), platform.machine(), "logical cores", os.cpu_count())
for func, n, workers in [(directory, 80, 4), (lambda _: tick(), 8, 2)]:
    start = perf_counter()
    cpu = process_time()

    def timed(index):
        started = perf_counter()
        func(index)
        return (perf_counter() - started) * 1000

    with ThreadPoolExecutor(workers) as pool:
        durations = sorted(pool.map(timed, range(n)))
    elapsed = perf_counter() - start
    print(
        func.__name__,
        n,
        "concurrency",
        workers,
        "seconds",
        round(elapsed, 3),
        "median/p95/p99 ms",
        *(
            round(d, 2)
            for d in (
                median(durations),
                durations[ceil(n * 0.95) - 1],
                durations[ceil(n * 0.99) - 1],
            )
        ),
        "Python CPU seconds",
        round(process_time() - cpu, 3),
        "errors 0",
    )
with connect() as c:
    assert (
        c.execute("select count(*) n from outbox where state='simulated' and patient>8").fetchone()[
            "n"
        ]
        == 100
    )
print("1000 added records; 100 messages simulated once")

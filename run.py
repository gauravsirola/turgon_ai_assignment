import hashlib
import os
import sys

import psycopg
import yaml

URL = os.environ.get(
    "DB_URL", "postgresql://postgres:postgres@localhost/postgres")
RAW = sys.argv[1] if len(sys.argv) > 1 else "raw_data/Raw Ticket AI.csv"
con = psycopg.connect(URL, autocommit=True, options="-c timezone=UTC")
cur = con.cursor()
contract = yaml.safe_load(open("silver/contract.yaml"))


def run(path):
    cur.execute(open(path).read())


def one(sql, args=None):
    return cur.execute(sql, args).fetchone()[0]


def bronze():
    run("ops/ops.sql")
    run("bronze/bronze.sql")
    h = hashlib.sha256()
    with open(RAW, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    sha = h.hexdigest()
    if one("select count(*) from ops.loads where file_sha256 = %s", [sha]):
        print("bronze: file already loaded, 0 rows")
        return
    head = open(RAW, encoding="utf-8").readline().strip().split(",")
    with con.transaction():
        cur.execute("create temp table stg (_row_no serial) on commit drop")
        for c in head:
            cur.execute(f'alter table stg add column "{c}" text')
        copy = (f"copy stg ({','.join(head)}) from stdin "
                "with (format csv, header true, null '__NULL__')")
        with cur.copy(copy) as cp:
            with open(RAW, "rb") as f:
                while chunk := f.read(65536):
                    cp.write(chunk)
        total = one("select count(*) from stg")
        cur.execute(open("bronze/load.sql").read(), [RAW, sha])
        n = cur.rowcount
        cur.execute("insert into ops.loads (file_sha256, source_file, "
                    "row_count, rows_new) values (%s, %s, %s, %s)",
                    [sha, RAW, total, n])
    print(f"bronze: {total} rows in file, {n} new, {total - n} already seen")


def silver():
    for s in ("silver_next", "gold_next"):
        cur.execute(f"drop schema if exists {s} cascade")
        cur.execute(f"create schema {s}")
    cur.execute("create table silver_next.crosswalk (field text, "
                "raw_value text, value text, why text, "
                "primary key (field, raw_value))")
    with cur.copy("copy silver_next.crosswalk from stdin "
                  "with (format csv, header true)") as cp:
        cp.write(open("silver/crosswalk.csv", "rb").read())
    cur.execute("create table silver_next.quarantine "
                "(_id bigint, ticket_id text, reason text)")
    for q in contract["quarantine"]:
        cur.execute("insert into silver_next.quarantine "
                    f"select _id, ticket_id, %s from bronze.tickets_raw "
                    f"where ({q['where']}) and _id not in "
                    "(select _id from silver_next.quarantine)", [q["reason"]])
        print("silver: quarantined", cur.rowcount, q["reason"])
    run("silver/tickets_typed.sql")
    print("silver:", one("select count(*) from silver_next.tickets"), "rows")


def gold():
    run("gold/gold.sql")
    print("gold:", one("select count(*) from gold_next.fact_ticket"), "facts")


def check(stage):
    if stage == "gold":
        items = [(c, "gold", None) for c in contract["gold_checks"]]
    else:
        found = [(c, "table") for c in contract["table_checks"]]
        for col, spec in contract["columns"].items():
            found += [(c, col) for c in spec.get("checks", [])]
        found += [(c, "cross") for c in contract["cross_column"]]
        items = [(c, scope, None) for c, scope in found]
        for col, spec in contract["columns"].items():
            if "allowed" in spec:
                sql = (f"select count(*) from silver_next.tickets where "
                       f"{col} is not null and {col}::text <> all(%s::text[])")
                allowed = {"name": f"allowed_{col}", "severity": "error",
                           "sql": sql}
                items.append((allowed, col,
                              [[str(v) for v in spec["allowed"]]]))
    failed = 0
    for c, scope, args in items:
        n = one(c["sql"], args)
        cur.execute("insert into ops.checks values (now(), %s, %s, %s, %s)",
                    [stage, c["name"], c["severity"], n])
        print(f"{stage} check [{scope}] {c['name']}: {n}",
              "ok" if n == 0 else c["severity"])
        failed += n > 0 and c["severity"] == "error"
    return failed


bronze()
silver()
if check("silver"):
    sys.exit("silver error checks failed, nothing swapped")
gold()
if check("gold"):
    sys.exit("gold error checks failed, nothing swapped")
with con.transaction():
    run("ops/swap.sql")
run("ops/grants.sql")
print("swapped in:",
      one("select count(*) from bronze.tickets_raw"), "bronze,",
      one("select count(*) from silver.quarantine"), "quarantined,",
      one("select count(*) from silver.tickets"), "silver")

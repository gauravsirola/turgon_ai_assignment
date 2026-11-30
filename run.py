import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import psycopg
import yaml

# Settings: database address and the input file (or the path given as an arg)
URL = os.environ.get(
    "DB_URL", "postgresql://postgres:postgres@localhost/postgres")
RAW = sys.argv[1] if len(sys.argv) > 1 else "raw_data/Raw Ticket AI.csv"
# Rule files whose hashes are recorded with every run
RULES = ["bronze/dml_load_tickets_raw.sql", "silver/tickets_crosswalk.csv",
         "silver/contract.yaml", "silver/ddl_tickets_typed.sql",
         "gold/ddl_gold_star.sql", "gold/contract.yaml"]
# One connection for the whole run, autocommit, timestamps in UTC
con = psycopg.connect(URL, autocommit=True, options="-c timezone=UTC")
cur = con.cursor()
# Quarantine rules and silver checks, and the gold checks
contract = yaml.safe_load(open("silver/contract.yaml"))
gold_contract = yaml.safe_load(open("gold/contract.yaml"))


# Run a whole SQL file
def run(path):
    cur.execute(open(path).read())


# Run a query and return its first value
def one(sql, args=None):
    return cur.execute(sql, args).fetchone()[0]


# Fingerprint a file, reading 1 MB at a time
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


# Step 0: create the run row, hash the rule files, set the run id
def start():
    run("meta/ddl_meta.sql")
    rules = json.dumps({p: sha256(p) for p in RULES})
    rid = one("insert into meta.runs (input_file, input_sha256, rule_hashes) "
              "values (%s, %s, %s::jsonb) returning run_id",
              [RAW, SHA, rules])
    cur.execute("select set_config('meta.run_id', %s, false)", [str(rid)])
    print("run", rid)
    return rid


# Current UTC time, for lineage timestamps
def now():
    return datetime.now(timezone.utc)


# Record one transformation: source, target, rule file, rows in and out
def lineage(step, source, target, transform, rows_in, rows_out, t0,
            note=None):
    cur.execute("insert into meta.lineage (run_id, step, source, target, "
                "transform, transform_sha256, rows_in, rows_out, note, "
                "started_at) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [RUN_ID, step, source, target, transform, sha256(transform),
                 rows_in, rows_out, note, t0])


# Update columns on this run's row in meta.runs
def update(**cols):
    sets = ", ".join(f"{k} = %s" for k in cols)
    cur.execute(f"update meta.runs set {sets} where run_id = %s",
                [*cols.values(), RUN_ID])


# Close the run with a final status, and exit with a message if given
def finish(status, message=None):
    update(status=status)
    cur.execute("update meta.runs set finished_at = now() where run_id = %s",
                [RUN_ID])
    if message:
        sys.exit(message)


# Step 1: load the CSV into bronze, skipping a file or rows seen before
def bronze():
    t0 = now()
    load = "bronze/dml_load_tickets_raw.sql"
    run("bronze/ddl_tickets_raw.sql")
    # Same file already loaded: record that and stop
    if one("select count(*) from meta.loads where file_sha256 = %s", [SHA]):
        print("bronze: file already loaded, 0 rows")
        update(rows_new=0)
        seen = one("select row_count from meta.loads where file_sha256 = %s",
                   [SHA])
        lineage("bronze_load", RAW, "bronze.tickets_raw", load, seen, 0, t0,
                "file already loaded")
        return
    # Schema-on-read: the column names come from the CSV header
    head = open(RAW, encoding="utf-8").readline().strip().split(",")
    # One transaction: stage the file, insert new rows, record the load
    with con.transaction():
        cur.execute("create temp table stg (_row_no serial) on commit drop")
        for c in head:
            cur.execute(f'alter table stg add column "{c}" text')
        copy = (f"copy stg ({','.join(head)}) from stdin "
                "with (format csv, header true, null '__NULL__')")
        # Stream the file into the staging table in 64 KB chunks
        with cur.copy(copy) as cp:
            with open(RAW, "rb") as f:
                while chunk := f.read(65536):
                    cp.write(chunk)
        total = one("select count(*) from stg")
        # Insert only rows whose hash is not already in bronze
        cur.execute(open(load).read(), [RAW, SHA])
        n = cur.rowcount
        cur.execute("insert into meta.loads (file_sha256, source_file, "
                    "row_count, rows_new, run_id) values (%s, %s, %s, %s, %s)",
                    [SHA, RAW, total, n, RUN_ID])
    update(rows_new=n)
    lineage("bronze_load", RAW, "bronze.tickets_raw", load, total, n, t0)
    print(f"bronze: {total} rows in file, {n} new, {total - n} already seen")


# Step 2: build silver in silver_next: crosswalk, quarantine, typed table
def silver():
    t0 = now()
    # Fresh *_next schemas for this run
    for s in ("silver_next", "gold_next"):
        cur.execute(f"drop schema if exists {s} cascade")
        cur.execute(f"create schema {s}")
    # Load the crosswalk CSV into a table the typed SQL can join
    cur.execute("create table silver_next.tickets_crosswalk (field text, "
                "raw_value text, value text, why text, "
                "primary key (field, raw_value))")
    with cur.copy("copy silver_next.tickets_crosswalk from stdin "
                  "with (format csv, header true)") as cp:
        cp.write(open("silver/tickets_crosswalk.csv", "rb").read())
    # Quarantine rows matching each contract rule, first matching rule wins
    cur.execute("create table silver_next.quarantine (_id bigint, "
                "ticket_id text, reason text, _run_id bigint default "
                "current_setting('meta.run_id')::bigint)")
    for q in contract["quarantine"]:
        cur.execute("insert into silver_next.quarantine "
                    f"select _id, ticket_id, %s from bronze.tickets_raw "
                    f"where ({q['where']}) and _id not in "
                    "(select _id from silver_next.quarantine)", [q["reason"]])
        print("silver: quarantined", cur.rowcount, q["reason"])
    bronze_rows = one("select count(*) from bronze.tickets_raw")
    quarantined = one("select count(*) from silver_next.quarantine")
    lineage("silver_quarantine", "bronze.tickets_raw", "silver.quarantine",
            "silver/contract.yaml", bronze_rows, quarantined, t0)
    t1 = now()
    # Build the typed table from the rows that were not quarantined
    run("silver/ddl_tickets_typed.sql")
    kept = one("select count(*) from silver_next.tickets")
    update(rows_quarantine=quarantined, rows_silver=kept)
    lineage("silver_typed", "bronze.tickets_raw + silver.tickets_crosswalk",
            "silver.tickets", "silver/ddl_tickets_typed.sql",
            bronze_rows - quarantined, kept, t1)
    print("silver:", kept, "rows")


# Step 4: build the star schema and aggregates in gold_next
def gold():
    t0 = now()
    run("gold/ddl_gold_star.sql")
    facts = one("select count(*) from gold_next.fact_ticket")
    update(rows_fact=facts)
    lineage("gold_star", "silver.tickets", "gold.fact_ticket",
            "gold/ddl_gold_star.sql",
            one("select count(*) from silver_next.tickets"), facts, t0)
    print("gold:", facts, "facts")


# Steps 3 and 4: run the contract's checks, store results, count the errors
def check(stage):
    if stage == "gold":
        items = [(c, "gold", None) for c in gold_contract["checks"]]
    else:
        # Table, column and cross-column checks written in the contract
        found = [(c, "table") for c in contract["table_checks"]]
        for col, spec in contract["columns"].items():
            found += [(c, col) for c in spec.get("checks", [])]
        found += [(c, "cross") for c in contract["cross_column"]]
        items = [(c, scope, None) for c, scope in found]
        # Allowed-value checks generated from each column's allowed list
        for col, spec in contract["columns"].items():
            if "allowed" in spec:
                sql = (f"select count(*) from silver_next.tickets where "
                       f"{col} is not null and {col}::text <> all(%s::text[])")
                allowed = {"name": f"allowed_{col}", "severity": "error",
                           "sql": sql}
                items.append((allowed, col,
                              [[str(v) for v in spec["allowed"]]]))
    failed = 0
    # Run each check, store its violation count, count failed error checks
    for c, scope, args in items:
        n = one(c["sql"], args)
        cur.execute("insert into meta.checks "
                    "values (%s, now(), %s, %s, %s, %s)",
                    [RUN_ID, stage, c["name"], c["severity"], n])
        print(f"{stage} check [{scope}] {c['name']}: {n}",
              "ok" if n == 0 else c["severity"])
        failed += n > 0 and c["severity"] == "error"
    return failed


# The run: hash the input, open a run row, then the steps in order
SHA = sha256(RAW)
RUN_ID = start()
try:
    bronze()
    update(rows_bronze=one("select count(*) from bronze.tickets_raw"))
    # Steps 2 and 3: silver, then its checks (an error stops the run)
    silver()
    if check("silver"):
        finish("blocked_silver", "silver error checks failed, nothing swapped")
    # Step 4: gold, then its checks (an error stops the run)
    gold()
    if check("gold"):
        finish("blocked_gold", "gold error checks failed, nothing swapped")
    # Step 5: swap *_next into place, set grants, mark the run finished
    with con.transaction():
        run("meta/ddl_swap.sql")
    run("meta/dcl_grants.sql")
    finish("swapped")
    print("swapped in:",
          one("select count(*) from bronze.tickets_raw"), "bronze,",
          one("select count(*) from silver.quarantine"), "quarantined,",
          one("select count(*) from silver.tickets"), "silver")
# Any crash is recorded as failed, then raised again
except Exception:
    finish("failed")
    raise

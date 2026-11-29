# Support-ticket medallion pipeline

## Architecture

```
raw_data/Raw Ticket AI.csv  (never modified)
        |  sha256 in 1 MB chunks -> file seen before? stop
        |  COPY (streamed) to a temp table, then insert only rows whose
        |  _row_hash is not already in bronze
        v
 bronze.tickets_raw        text columns + _source_file, _file_sha256,
        |                  _row_no, _ingested_at, _row_hash
        |  silver_next: quarantine -> crosswalk join -> typed SQL
        v
 silver.tickets            typed, 1 row per ticket_id, flag_* columns
 silver.quarantine         30 rows with a reason
 silver.crosswalk          field, raw_value, value, why
        |  gold_next: star schema (columnar fact) + 3 aggregates
        v
 gold.fact_ticket + dim_category/building/assignee/date
 gold.agg_monthly | agg_sla_assignee | agg_cost_vendor

 ops.loads (file hash, load once)   ops.checks (every check, every run)
 *_next built first; checks pass -> one transaction swaps *_next in,
 old copy kept as silver_prev / gold_prev.

 agents/ (propose only, read-only role, never called by run.py)
   contract_agent -> agents/runs/<time>_<table>/  (typed SQL, contract,
   crosswalk, questions, transcript, summary) -> classify_agent
   (sub-agent, cached in agents/cache.json, batched)
```

Python (`run.py`) only orders steps; every transform is SQL.
Rules live in files: `silver/crosswalk.csv`, `silver/contract.yaml`,
`silver/tickets_typed.sql`, `ops/ops.sql` (`ops.nul`, `ops.ts`). The
reasoning behind each is in `notebooks/notebook_eda.ipynb`, one
**Rule:** line per column.

Check on the supplied file: 10,280 rows in, 30 quarantined (26 bad ids,
4 test rows), 10,250 in silver. A re-run loads 0 rows.

Gold choices:
- Star schema with a columnar fact: tickets are append-heavy and are read
  by a few columns, which is what columnar storage is good at.
- `agg_monthly`: volume, backlog and critical tickets by month and
  category. This is the metric the data supports best.
- `agg_cost_vendor`: spend by vendor and category. Negative costs are
  excluded and counted.
- `agg_sla_assignee`: breach rate by assignee. **Do not trust it on this
  file.** 33% of resolved dates are before the created date, so breach
  rates come out near 99%. The signal check `signal_resolved_order_sane`
  warns about exactly this. I kept the table so the warning has
  something to point at.

Silver flags contradictions and does not fix them: resolved before created
(1,866), status vs resolved_at (2,227), negative cost (192).

## Agent assessment

Both agents only propose. Model `claude-sonnet-5-5`. Limits: 20 turns,
300 s, $1 per run. DB access is a read-only role: `SELECT` grants only,
`default_transaction_read_only` on, 5 s statement timeout. Tested: insert,
update, delete, truncate, drop and create are all refused, including after
switching the session to read-write (permission denied).
Prompt caching is on (top-level `cache_control`).

**contract agent** (`agents/contract_agent.py`)
- Input: `bronze.tickets_raw`. It runs SQL to profile, calls the classifier,
  and submits four files.
- Output, first run: 11 turns, 102 s, $0.54, about 30 profiling queries.
  Its questions found what I had found by hand: junk ids, the four test
  rows by content, sentinels in cost and sla_hours, MM/DD dates,
  contradictions, and the category/description swap. Sample question:
  "About 50 rows have free text in category ... Should I swap these when
  description is a known category spelling?"
- Later runs use a generic prompt that asks for column contracts, then
  cross-column contracts, and have caching: 7 to 12 turns, $0.18 to $0.25.
  They found the date ordering, status-vs-date and vendor-vs-category
  contradictions, but **missed the category/description swap** in all three
  runs after the first. I did not add a hint for it. Treat it as a gap:
  that check lives only in my hand-built contract.
- Honest take: **it saved the profiling pass** and was a good second
  opinion. I did not time a manual run, so I won't claim hours. It did
  not save the writing. Its typed SQL was bare expressions I had to rework
  (I used a helper for dates, kept the swap logic, wrote the submitter
  crosswalk); its contract used Title Case values and the literal string
  `NULL` as a value; it did not map submitters and did not do the swap
  (it asked instead, which is the right call). I used it to check my
  work, not to copy.

**classification sub-agent** (`agents/classify_agent.py`)
- Input: field, targets, `{raw_value: count}`. Output: JSON rows
  `raw_value, value, why, confidence`, schema-constrained, targets as an
  enum plus `unknown`.
- Result: 69 category values and 22 priority values for $0.04. On the 46
  category spellings that exist in both, it agreed with my hand crosswalk
  on all 46. It flagged the right ones as `medium` or `low` confidence
  (`Normal`, `ASAP`, `Housekeeping`).
- Honest take: **good value for category, little for priority.** Priority
  is a 10-line lookup I would write faster than review. It sent case
  variants (`LOW`, `low`) as separate values; lowercasing before the call
  would cut the cost roughly in half.

Not built: schema-drift detection and a gold design agent. A gold agent
would add little on one table with a known business question.

When I would trust it: profiling facts and mappings with `high`
confidence. When I would override it: anything about identity (submitters),
taxonomy choices, imputation, and any rule that deletes rows.

## What changes at 100x

- **Incremental loads.** Built for one node: a file already loaded is
  skipped by hash, and in a new file only rows with an unseen `_row_hash`
  are inserted. Bronze keeps every version; silver takes the latest per
  `ticket_id` by load time. Not built: a source `updated_at`, so a late
  file carrying an older version of a ticket would win. At scale, partition
  bronze by load date so the `_row_hash` lookup stays an index probe.
- **Rebuild and swap.** Rebuilding silver and gold fully per run stops
  being feasible. Rebuild only the affected months (partition by month)
  and swap partitions. Keep the error-check gate.
- **Citus.** Here it runs as one node. At scale, distribute bronze and
  silver by `ticket_id`, make the dimensions reference tables, and keep
  the fact columnar and partitioned by month.
- **Quarantine and checks.** Keep the same rules but alert on rates
  (quarantined share, null share deltas) instead of printing counts.
- **Agents.** Run the contract agent only when the schema or the profile
  drifts, not per load. Classify only new distinct values. 10M rows is
  still about a hundred distinct categories, so the cache makes that
  nearly free. Free-text description classification is the only per-row
  cost; batch it (Message Batches, 50% cheaper) and classify only new rows.
- **Not agent work.** The pipeline never calls an LLM, so an API outage
  cannot stop a load.

## How to run

```
docker compose up --build pipeline
```

Prints row counts and every check, and swaps in only if no error check
fails. Run it again to see `bronze: file already loaded, 0 rows`. Another
file: `docker compose run --rm pipeline python run.py path/to/file.csv`
prints how many of its rows are new and how many were already seen.

Agents (needs `API` in `.env`, mapped to `ANTHROPIC_API_KEY`):

```
docker compose --profile agents run --rm agent \
  python agents/contract_agent.py bronze.tickets_raw
```

Each run writes `agents/runs/<time>_<table>/` with the four proposal
files, `transcript.jsonl` (every tool call and result) and `summary.json`
(turns, seconds, cost). Review it and copy what you want into `silver/`.
Open `agents/runs/index.html` to browse runs; each run's `report.html` shows
the steps and the output. `python agents/report.py` rebuilds the pages.

Query it: `docker compose exec db psql -U postgres`.
The EDA notebook needs `pandas` and `jupyter`; run it from `notebooks/`.

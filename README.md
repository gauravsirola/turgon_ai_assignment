# Support-ticket medallion pipeline

- ~10k messy support tickets through bronze → silver → gold; Postgres + Citus in Docker
- All transforms are SQL; Python (`run.py`) only orders the steps
- A contract agent, with its `classify` LLM-call tool, proposes the silver rules; a human reviews and copies
- The pipeline itself never calls an LLM

| On the supplied file | |
|---|---|
| Rows in | **10,280** |
| Quarantined | **30** (26 bad ids, 4 test rows) |
| In silver | **10,250** |
| Second run | loads **0** rows |

## 1. Architecture

```mermaid
flowchart LR
  raw[("<b>Raw data</b><br/>CSV, never modified")]
  bronze["<b>bronze</b><br/>tickets_raw<br/>all text, as received"]
  silver["<b>silver</b><br/>tickets, quarantine<br/>tickets_crosswalk"]
  gold["<b>gold</b><br/>fact_ticket<br/>4 dimensions, 3 aggregates"]
  meta[("<b>meta</b><br/>runs, lineage<br/>loads, checks")]
  raw -->|"load once, skip rows already seen"| bronze
  bronze -->|"quarantine, crosswalk, type, flag"| silver
  silver -->|"star schema, aggregates"| gold
  raw -.->|"file hash, start run"| meta
  bronze -.->|"loads, lineage"| meta
  silver -.->|"checks, lineage"| meta
  gold -.->|"checks, lineage"| meta
```

- Solid arrows: data. Dotted arrows: what each layer records in `meta`

| Step | What happens |
|---|---|
| 0. Start | New row in `meta.runs`; hash the input file and the 6 rule files |
| 1. Bronze | File hash: load once; row hash: skip rows already seen; all text + lineage columns |
| 2. Silver | Quarantine bad ids and test rows, crosswalk spellings, type columns, flag contradictions, set `is_clean` |
| 3. Silver checks | Column, cross-column, table checks; an error stops the run |
| 4. Gold | Star schema with columnar fact, 3 aggregates, signal checks; an error stops the run |
| 5. Swap and finish | Built in `*_next` schemas; rename to live, keep old copy as `*_prev`, mark run `swapped` |

- Layer details: [bronze](docs/bronze.md), [silver](docs/silver.md), [gold](docs/gold.md), [runs and lineage](docs/lineage.md)
- Repo layout and rule-file locations: [docs/](docs/README.md)

## 2. Agent assessment

- Contract agent: profiles a bronze table, proposes column contracts, cross-column contracts, typed SQL, crosswalk, questions
- Model `claude-sonnet-5-5`; only proposes, a human reviews every file

```mermaid
sequenceDiagram
  participant H as Human
  participant A as Contract agent
  participant D as Database (read-only)
  participant C as classify (one LLM call)
  H->>A: table name
  A->>D: read column names, types, distinct counts
  loop up to 20 turns
    A->>D: run_sql
    A->>C: classify(column)
    C->>D: read the column's distinct values
    C-->>A: summary (crosswalk file written)
  end
  A->>H: agents/runs/time_table/ + report.html
  H->>H: review, copy into silver/
```

### Contract agent

**Input**
- System prompt: a working method, no list of things to find
- First message: table, row count, per column type + distinct count + distinct share of rows; names the silver and crosswalk tables to write against
- Tools: `run_sql` (read-only, ≤50 rows per query), `classify`, `submit` (typed SQL, contract YAML, questions)

**Output** (one folder per run: `agents/runs/<time>_<table>/`)

| File | What it holds |
|---|---|
| `tickets_typed.sql` | One SQL expression per silver column |
| `contract.yaml` | Column contracts, cross-column contracts, quarantine rules |
| `tickets_crosswalk.csv` | Spelling → value mappings, written by `classify` |
| `questions.md` | Decisions only a human can make |
| `transcript.jsonl`, `summary.json`, `config.json`, `report.html` | Every step; cost and tokens; exact inputs sent; page to read it all |

**`classify`: one of its tools**
- Has its own prompt but is an LLM call, not an agent: no loop, no tools
- Code: reads every distinct value + row count for the column; >300 distinct → refused
- LLM: proposes clean target values, skipped if the agent passes them
- LLM: maps values to targets, 50 per call; output limited to a target or `unknown`
- Code: writes mappings to the run's `tickets_crosswalk.csv` (`unknown` excluded)
- Returns a summary: targets, rows per target, coverage, unknown and low-confidence values
- Cache `agents/classify_cache.json`: target list saved per column (stable names across runs); mapping key = table + column + value + target-list hash, so a value is classified once

**Sample input**: the first message

```
Table bronze.tickets_raw: 10280 rows. Columns, in order, with the distinct
count and its share of rows.
- ticket_id (text): 10261 distinct, 99.8% of rows
- category (text): 115 distinct, 1.1% of rows
- description (text): 4616 distinct, 44.9% of rows
...
```

**Sample output**: a `classify` summary and a crosswalk row

```json
{"column": "priority", "distinct_values": 13, "values_mapped": 13,
 "rows_covered_pct": 100.0, "targets": ["low", "medium", "high", "critical"],
 "unknown": [{"value": "???", "rows": 6}, {"value": "null", "rows": 4}],
 "low_confidence": [{"value": "asap", "target": "high", "rows": 8}]}
```

```
category,vertical transport,elevator,Vertical transport means elevators
```

### Guardrails

- Read-only database role (`SELECT` only, 5 s timeout)
- Limits per run: 20 turns, 300 s, $1
- Prompt caching
- `classify` refuses columns with >300 distinct values
- Every `classify` answer limited to the targets or `unknown`
- Every run keeps prompt, tools, transcript, outputs

### Prompt design

- Mental-mode guide, not an instruction book
- Sets how to think: columns untrusted until tested, hypothesis → query, repair only when certain, least destructive option, claims backed by counts, ask a human when unsure
- Never lists what to find; table specifics arrive only through the first message
- Only fixed text is pipeline convention: helper names, crosswalk columns, contract layout, submit fields

### Honest take

**Contract agent: saved the profiling pass, not the writing**
- ~30 SQL queries, ~2 min, ~$0.25–0.30 per run; writing and running them by hand would take at least ~2 hours (my estimate, not timed)
- Typed SQL and contract still need rework and decisions; I check my work against it, not copy
- Cross-column coverage varies from run to run

**`classify`: good value for categorical columns**
- Reads every value, so nothing is dropped; coverage reported (100% on 4 columns, latest run)
- Proposes its own targets, which need review: kept `Test Building` as a building; Title Case status vs our lowercase with underscores

**Trust or override**
- Trust: profiling facts, high-confidence mappings
- Override: identity (submitters), choice of categories, imputation, rules that delete rows

## 3. Agent eval harness: ideas

- **Goal:** rerun the same checks on every agent run and compare against a baseline before promoting a prompt or tool change
- **Fixed test set:** a few tables with known problems, plus a golden answer (our hand-built crosswalk and contract)
- **Run metrics** from `transcript.jsonl` and `summary.json`: turns, seconds (tool vs LLM), cost, cache-read share, tool calls and calls per turn, tool errors
- **SQL the agent wrote:** collect every `run_sql` query and assess it with a standard SQL tool: Postgres `EXPLAIN` (valid? planner cost?) or a parser/linter (`sqlglot`, `sqlfluff`); count errors, duplicates, non-SELECT attempts, results cut at the 50-row cap
- **Output format:** `contract.yaml` parses; every column declared; each check has name, severity, SQL; typed SQL runs over real rows
- **Output accuracy:** crosswalk vs golden (coverage, same-group agreement); known-issue recall by keyword rubric or an LLM judge
- **Repeatability:** run each case several times and compare mean and spread, since agent runs vary; promote a change only if it beats the baseline on cost and recall with no more errors
- **Gates:** fail a change on an unparseable contract, any non-SELECT query, or recall below baseline

## 4. How to run

```
docker compose up --build
```

- Starts Postgres + Citus (stays up until Ctrl+C), runs the pipeline once
- Prints row counts and every check; swaps in only if no error check fails
- Rerun prints `bronze: file already loaded, 0 rows`
- Pipeline only: `docker compose up --build pipeline`
- Another file: `docker compose run --rm pipeline python run.py path/to/file.csv` → prints rows new vs already seen

**Agent** (needs `API` in `.env`, mapped to `ANTHROPIC_API_KEY`)

```
docker compose --profile agents run --rm agent python agents/contract_agent.py bronze.tickets_raw
```

- Each run writes `agents/runs/<time>_<table>/`: proposal files, `config.json`, `transcript.jsonl`, `summary.json`, `report.html`
- Review, copy what you want into `silver/`
- `agents/runs/index.html` lists runs; `python agents/report.py` rebuilds the pages

**Look around**
- `docker compose exec db psql -U postgres`
- EDA notebook needs `pandas` + `jupyter`; run from `notebooks/`

# Runs and lineage

Every pipeline run gets a row in `meta.runs`. Every transformation in a run gets
a row in `meta.lineage`. Silver and gold rows carry `_bronze_id` and `_run_id`,
so any gold row traces back to the file, the row and the run that built it.

```mermaid
erDiagram
  RUNS ||--o{ LINEAGE : run_id
  RUNS ||--o{ CHECKS : run_id
  RUNS ||--o{ LOADS : run_id
  RUNS {
    bigint run_id PK
    text status
    text input_sha256
    jsonb rule_hashes
    int rows_bronze
    int rows_quarantine
    int rows_silver
    int rows_fact
  }
  LINEAGE {
    text step
    text source
    text target
    text transform
    text transform_sha256
    bigint rows_in
    bigint rows_out
  }
```

```mermaid
flowchart LR
  f["gold.fact_ticket<br/>_bronze_id, _run_id"] -->|_bronze_id| s["silver.tickets<br/>_bronze_id, _run_id"]
  s -->|"_bronze_id = _id"| b["bronze.tickets_raw<br/>_source_file, _file_sha256<br/>_row_no, _row_hash"]
  f -.->|_run_id| r[("meta.runs")]
  s -.->|_run_id| r
```

| Table | Answers | Key columns |
|---|---|---|
| `meta.runs` | What ran, on which file, with which rules, and how did it end? | `status` (`swapped`, `blocked_silver`, `blocked_gold`, `failed`), `input_sha256`, `rule_hashes` (sha256 of the crosswalk, contract and SQL files), row counts per layer, start and finish times |
| `meta.lineage` | Who produced what, from where, how many rows, and when? | `step`, `source`, `target`, `transform` and its sha256, `rows_in`, `rows_out`, `started_at`, `finished_at` |
| `meta.loads` | Which files are already loaded? | `file_sha256`, `rows_new`, `run_id` |
| `meta.checks` | What did each check find, in each run? | `run_id`, `stage`, `name`, `severity`, `violations` |

Lineage steps per run: `bronze_load` (file → bronze), `silver_quarantine`
(bronze → quarantine), `silver_typed` (bronze + crosswalk → silver) and
`gold_star` (silver → gold). A run that finds the file already loaded still
records its steps, with `rows_out = 0` and the note `file already loaded`.

Where did this gold row come from, and which run built it?

```sql
select f.ticket_id, f._run_id, b._source_file, b._row_no, r.status, r.rule_hashes
from gold.fact_ticket f
join bronze.tickets_raw b on b._id = f._bronze_id
join meta.runs r on r.run_id = f._run_id
where f.ticket_id = 'TKT-1000';
```

Agent runs are not in the database. They live in `agents/runs/`.

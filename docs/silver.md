# Silver

Silver is one typed row per ticket, plus a quarantine table. It is built in
`silver_next` and swapped in only if every error check passes.

## Files and the order they are used

| Order | File | What it does |
|---|---|---|
| 1 | `silver/tickets_crosswalk.csv` | Maps raw spellings to clean values for category, priority, status and submitter (91 rows, each with a `why`). Loaded into `silver_next.tickets_crosswalk` |
| 2 | `silver/contract.yaml`, `quarantine` | Two rules, `bad_id` and `test_row`, decide which bronze rows cannot be real records. Copied into `silver_next.quarantine` (30 rows) |
| 3 | `silver/ddl_tickets_typed.sql` | Builds `silver_next.tickets`: skips quarantined rows, keeps the latest per `ticket_id`, joins the crosswalk, types each column (one expression per column), sets the flags and `is_clean` |
| 4 | `silver/contract.yaml`, checks | Column, cross-column and table checks against the finished table. An error stops the run |

The helper functions `meta.nul()` (placeholder text to null) and `meta.ts()`
(date parsing) live in `meta/ddl_meta.sql`. The reasoning behind every rule is
in [the EDA notebook](../notebooks/notebook_eda.ipynb), one section per column,
then cross-column checks, each ending in a **Rule:** line that names the file.

## Quarantine

Rows that cannot be a real record. Each is kept with its bronze `_id` and the
reason.

| Rule | Matches | Rows |
|---|---|---|
| `bad_id` | `ticket_id` is not `TKT-<digits>` | 26 |
| `test_row` | submitter is test, admin or system, or building is `test building` | 4 |

## Flags and `is_clean`

Contradictions are flagged, never fixed.

| Flag | Meaning | Rows |
|---|---|---|
| `flag_resolved_before_created` | resolved_at is earlier than created_at | 1,866 |
| `flag_status_vs_resolved_at` | a closed status with no resolved date, or an open one with a date | 2,227 |
| `flag_category_swapped` | category and description were swapped; silver un-swaps them | 50 |
| `flag_negative_cost` | cost is negative | 192 |

`is_clean` is true when no flag is set (a NULL flag counts as not set). On this
file 7,064 rows are clean and 3,186 are not. Flagged rows stay in silver
because they are real tickets.

## Duplicate ticket ids

| Case | Bronze | Silver |
|---|---|---|
| Exact copy of a row | Skipped (same hash) | One row |
| Same id, different content | Both versions stored | The latest is kept: most recent load, and within a load the later row |
| Junk ids (blank, `N/A`, `NULL`) | Stored | Quarantined, not deduped |

No valid id is duplicated in this file. There is no source `updated_at`, so
"latest" means latest load, not latest by business time.

## Contract

| Contract part | What it covers | Result on this file |
|---|---|---|
| quarantine | `bad_id` (not `TKT-<digits>`), `test_row` (submitter test/admin/system, or `test building`) | 26 + 4 rows |
| column checks | allowed values for category, priority, status, building, `sla_hours`; missing created_at, unmapped category and submitter, negative cost | 0 violations, 192 negative costs (warn) |
| cross-column | resolved before created, status vs resolved_at, category swapped with description | 1,866, 2,227 and 50 rows (warn) |
| table checks | row balance (bronze = quarantine + silver + superseded versions), key unique, rows not clean | 0 (error if not), 3,186 not clean (warn) |

Flags are warnings because a contradiction in the data is a finding, not a
reason to stop a load. Only errors block the swap.

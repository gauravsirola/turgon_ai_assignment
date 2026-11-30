# Gold

Built by `gold/ddl_gold_star.sql` from `silver.tickets`. Eight tables: one fact,
four dimensions and three aggregates.

## Star schema

The fact is one row per ticket and stores short keys. The dimensions give the
keys their names.

| Table | Rows | What it means |
|---|---|---|
| `fact_ticket` | 10,250 | One row per ticket: `date_key`, `category_key`, `building_key`, `assignee_key`, `priority`, `status`, `cost`, `sla_hours`, `resolution_hours`, `sla_breached`, `is_clean`, plus `_bronze_id` and `_run_id` for lineage. The only columnar table |
| `dim_category` | 11 | The trades: electrical, plumbing, hvac and so on |
| `dim_building` | 17 | The buildings |
| `dim_assignee` | 7 | Who the work went to |
| `dim_date` | 547 | One row per calendar day, with month, year and weekday |

`fact_ticket` is columnar because tickets are append-heavy and queries read a
few columns over many rows. The dimensions are small, so they stay as normal
tables. A fact row with no matching dimension value keeps a null key and is
not dropped.

## Aggregates and `is_clean`

| Table | Rows | Question | `is_clean` |
|---|---|---|---|
| `agg_monthly` | 200 | Tickets, backlog and critical tickets by month and category | All rows counted, with a `clean_tickets` column next to `tickets` |
| `agg_sla_assignee` | 8 | Breach rate by assignee | Clean rows only, with `excluded_unclean` |
| `agg_cost_vendor` | 88 | Spend by assignee and category | Clean rows only, with `excluded_unclean` |

On this file 7,064 of 10,250 tickets are clean.

## Why these aggregates

| Table | Why |
|---|---|
| Star schema, columnar `fact_ticket` | Tickets are append-heavy and read by a few columns, which is what columnar storage is good at |
| `agg_monthly` | Volume, backlog and critical tickets by month and category, over all rows, with a `clean_tickets` column next to `tickets`. The metric this data supports best |
| `agg_cost_vendor` | Spend by vendor and category, on clean rows only. `excluded_unclean` counts the rest, so nothing disappears silently |
| `agg_sla_assignee` | Breach rate by assignee, on clean rows only, with `excluded_unclean`. **Do not trust it on this file.** 33% of resolved dates are before the created date, so breach rates come out near 99%. The check `signal_resolved_order_sane` warns about exactly this. I kept the table so the warning has something to point at |

## Gold checks

Defined in `gold/contract.yaml`.

Signal checks that the inputs behind the metrics are known (SLA, resolved
date, cost), plus reconciliation: the fact has the same row count as silver,
the monthly aggregate sums to the fact, and in the SLA and cost aggregates
`tickets + excluded_unclean` equals the fact. Errors block the swap.

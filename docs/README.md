# Docs

Layer-level detail behind the [main README](../README.md). The agent assessment, eval harness ideas and how to run are in the README itself.

| Doc | What it covers |
|---|---|
| [bronze.md](bronze.md) | The raw table, lineage columns, how a load decides what to insert |
| [silver.md](silver.md) | The three silver files and their order, quarantine, flags, `is_clean`, the contract |
| [gold.md](gold.md) | The star schema, the aggregates, how `is_clean` is used |
| [lineage.md](lineage.md) | `meta.runs`, `meta.lineage`, how to trace a gold row back to its source |

## Where the rules live

| Layer | Files |
|---|---|
| bronze | `bronze/ddl_tickets_raw.sql`, `bronze/dml_load_tickets_raw.sql` |
| silver | `silver/ddl_tickets_typed.sql`, `silver/tickets_crosswalk.csv`, `silver/contract.yaml`, `meta/ddl_meta.sql` (`meta.nul`, `meta.ts`) |
| gold | `gold/ddl_gold_star.sql`, `gold/contract.yaml` |

The reasoning behind every silver rule is in
[the EDA notebook](../notebooks/notebook_eda.ipynb).

## Repo layout

```
run.py                     orders the steps, runs the checks
raw_data/                  the input file
meta/                      ddl_meta, ddl_swap, dcl_grants   (plumbing)
bronze/                    ddl_tickets_raw, dml_load_tickets_raw
silver/                    ddl_tickets_typed, tickets_crosswalk.csv, contract.yaml
gold/                      ddl_gold_star
notebooks/                 notebook_eda.ipynb
agents/                    contract_agent, classify_agent, report, runs/
db/init.sql                creates the read-only agent role
```

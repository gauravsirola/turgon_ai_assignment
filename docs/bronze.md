# Bronze

One table, `bronze.tickets_raw`: the 13 source columns as text, exactly as
received, plus lineage columns. Nothing is cleaned or dropped here.

Files: `bronze/ddl_tickets_raw.sql` (the table) and
`bronze/dml_load_tickets_raw.sql` (the insert).

| Column | Meaning |
|---|---|
| `_id` | Identity primary key |
| `_row_no` | Position of the row in its source file |
| `_source_file`, `_file_sha256` | Which file the row came from |
| `_ingested_at` | When it was loaded |
| `_row_hash` | md5 of the row's contents |

## How a load works

```mermaid
flowchart TD
  A["New file"] --> B{"sha256 already<br/>in meta.loads?"}
  B -- yes --> C["Stop: 0 rows loaded"]
  B -- no --> D["Stream into a temp table<br/>(64 KB chunks)"]
  D --> E{"Row hash already<br/>in bronze?"}
  E -- yes --> F["Skip the row"]
  E -- no --> G["Insert with lineage<br/>file, row no, hash, time"]
```

1. Create the table if it does not exist.
2. Check the file's sha256 against `meta.loads`. If it is there, record a
   lineage row with the note `file already loaded` and stop. The file is hashed
   in 1 MB chunks, so it never has to fit in memory.
3. Read the header line for the column names (schema-on-read).
4. In one transaction, create the temp table `stg` with `_row_no` and one text
   column per header name.
5. Stream the file into `stg` with `COPY` in 64 KB chunks. The null marker is an
   unusual string, so blank cells stay as empty strings and are not turned into
   NULL.
6. Insert into `bronze.tickets_raw`: compute the `_row_hash`, keep one row per
   hash within the file, skip hashes already in bronze, and add the lineage
   columns.
7. Record the file in `meta.loads`, commit (which drops `stg`), then write the
   run's `rows_new` and a `bronze_load` lineage row.

If anything fails before the commit, the whole transaction rolls back,
including the `meta.loads` row, so a retry loads the file again.

## Notes

- Bronze is append-only. A changed version of a ticket is a new row, and silver
  decides which one wins.
- `_id` follows hash order, not file order. Use `_row_no` for file position.
- Second source files would get their own table here, with their own load SQL.

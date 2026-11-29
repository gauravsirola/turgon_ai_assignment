create schema if not exists bronze;

create table if not exists bronze.tickets_raw (
  _id bigint generated always as identity primary key,
  ticket_id text, created_at text, resolved_at text, category text,
  priority text, status text, building text, description text,
  submitted_by text, assigned_to text, resolution_notes text,
  cost text, sla_hours text,
  _row_no int,
  _source_file text,
  _file_sha256 text,
  _ingested_at timestamptz default now(),
  _row_hash text,
  unique (_file_sha256, _row_no)
);

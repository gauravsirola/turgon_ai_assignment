insert into bronze.tickets_raw (
  ticket_id, created_at, resolved_at, category, priority, status, building,
  description, submitted_by, assigned_to, resolution_notes, cost, sla_hours,
  _row_no, _source_file, _file_sha256, _row_hash)
select distinct on (h)
  ticket_id, created_at, resolved_at, category, priority, status, building,
  description, submitted_by, assigned_to, resolution_notes, cost, sla_hours,
  _row_no, %s, %s, h
from (
  select s.*, md5((to_jsonb(s) - '_row_no')::text) as h from stg s
) t
where not exists (select 1 from bronze.tickets_raw b where b._row_hash = t.h)
order by h, _row_no

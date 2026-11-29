-- one expression per silver column; b = bronze.tickets_raw
ticket_id        := nullif(trim(b.ticket_id), '')
created_at       := case when b.created_at ~ '^00/' then null else ops.ts(trim(b.created_at)) end   -- MM/DD and MM-DD confirmed (day values reach 31 in 2nd position); 'asap','TBD','not a date','00/00/0000' -> null
resolved_at      := case when b.resolved_at ~ '^00/' then null else ops.ts(trim(b.resolved_at)) end -- '???','never','pending' -> null
category         := (select cw.value from silver_next.crosswalk cw where cw.field='category' and cw.raw_value=lower(trim(b.category)))
priority         := (select cw.value from silver_next.crosswalk cw where cw.field='priority' and cw.raw_value=lower(trim(b.priority)))
status           := (select cw.value from silver_next.crosswalk cw where cw.field='status'   and cw.raw_value=lower(trim(b.status)))
building         := case when lower(trim(b.building)) = 'test building' then null else ops.nul(b.building) end
description      := ops.nul(b.description)
submitted_by     := ops.nul(b.submitted_by)
assigned_to      := ops.nul(b.assigned_to)
resolution_notes := ops.nul(b.resolution_notes)
cost             := case when ops.nul(b.cost) ~ '^\$?-?[0-9]+(\.[0-9]+)?$' then replace(ops.nul(b.cost), '$', '')::numeric(12,2) end  -- negatives kept as-is, flagged by check
sla_hours        := case when ops.nul(b.sla_hours) ~ '^-?[0-9]+$' then ops.nul(b.sla_hours)::int end  -- 0/999/-1 kept as-is, see questions
_source_file     := b._source_file
_row_no          := b._row_no
_row_hash        := b._row_hash
-- one expression per silver column; alias b = bronze.tickets_raw
ticket_id        := upper(trim(b.ticket_id))
created_at       := ops.ts(case when ops.nul(b.created_at) ~ '^00' then null else ops.nul(b.created_at) end)
resolved_at      := ops.ts(case when ops.nul(b.resolved_at) ~ '^00' then null else ops.nul(b.resolved_at) end)
category         := (select c.value from silver_next.crosswalk c where c.field='category' and c.raw_value=lower(trim(b.category)) and c.value <> '')
priority         := (select c.value from silver_next.crosswalk c where c.field='priority' and c.raw_value=lower(trim(b.priority)) and c.value <> '')
status           := (select c.value from silver_next.crosswalk c where c.field='status' and c.raw_value=lower(trim(b.status)) and c.value <> '')
building         := ops.nul(b.building)
description      := ops.nul(b.description)
submitted_by     := ops.nul(b.submitted_by)
assigned_to      := ops.nul(b.assigned_to)
resolution_notes := ops.nul(b.resolution_notes)
cost             := case when ops.nul(b.cost) ~ '^-?\$?[0-9]+(\.[0-9]+)?$' then replace(ops.nul(b.cost),'$','')::numeric(12,2) end
sla_hours        := case when ops.nul(b.sla_hours) ~ '^-?[0-9]+$' then ops.nul(b.sla_hours)::int end
_row_no          := b._row_no
_source_file     := b._source_file
_row_hash        := b._row_hash
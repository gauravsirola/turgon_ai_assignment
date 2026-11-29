ticket_id: case when b.ticket_id ~ '^TKT-[0-9]+$' then upper(trim(b.ticket_id)) end
created_at: case when b.created_at ~ '^[0-9]' and b.created_at !~ '^00/' then ops.ts(b.created_at) end
resolved_at: case when b.resolved_at ~ '^[0-9]' and b.resolved_at !~ '^00/' then ops.ts(b.resolved_at) end
category: coalesce((select c.value from silver_next.crosswalk c where c.field='category' and c.raw_value=lower(trim(b.category))), (select c.value from silver_next.crosswalk c where c.field='category' and c.raw_value=lower(trim(b.description))))
priority: (select c.value from silver_next.crosswalk c where c.field='priority' and c.raw_value=lower(trim(b.priority)))
status: (select c.value from silver_next.crosswalk c where c.field='status' and c.raw_value=lower(trim(b.status)))
building: case when lower(trim(b.building))='test building' then null else ops.nul(trim(b.building)) end
description: ops.nul(case when exists(select 1 from silver_next.crosswalk c where c.field='category' and c.raw_value=lower(trim(b.description))) and not exists(select 1 from silver_next.crosswalk c where c.field='category' and c.raw_value=lower(trim(b.category))) then trim(b.category) else trim(b.description) end)
submitted_by: ops.nul(trim(b.submitted_by))
assigned_to: ops.nul(trim(b.assigned_to))
resolution_notes: case when trim(b.resolution_notes)='.' then null else ops.nul(trim(b.resolution_notes)) end
cost: case when trim(b.cost) ~ '^\$?-?[0-9]+(\.[0-9]+)?$' then replace(trim(b.cost),'$','')::numeric(12,2) end
sla_hours: case when trim(b.sla_hours) ~ '^-?[0-9]+$' then trim(b.sla_hours)::int end
_id: b._id
_row_no: b._row_no
_source_file: b._source_file
_row_hash: b._row_hash
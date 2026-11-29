ticket_id: b.ticket_id
created_at: case when b.created_at ~ '^(\d{4}-|\d\d/|\d\d-|\d{10}$)' and b.created_at !~ '^00/' then ops.ts(b.created_at) end
resolved_at: case when b.resolved_at ~ '^(\d{4}-|\d\d/|\d\d-|\d{10}$)' and b.resolved_at !~ '^00/' then ops.ts(b.resolved_at) end
category: (select c.value from silver_next.crosswalk c where c.field='category' and c.raw_value=lower(trim(b.category)))
priority: (select c.value from silver_next.crosswalk c where c.field='priority' and c.raw_value=lower(trim(b.priority)))
status: case when trim(b.status) in ('Open','In Progress','Pending Vendor','Escalated','Resolved','Closed') then trim(b.status) end
building: case when lower(trim(b.building)) in ('','???','unknown','test building','null','n/a') then null else trim(b.building) end
description: case when trim(coalesce(ops.nul(b.description),'')) in ('','.') then null else trim(b.description) end
submitted_by: (select c.value from silver_next.crosswalk c where c.field='submitted_by' and c.raw_value=lower(trim(b.submitted_by)))
assigned_to: nullif(trim(ops.nul(b.assigned_to)),'')
resolution_notes: nullif(trim(ops.nul(b.resolution_notes)),'')
cost: case when lower(trim(b.cost)) in ('','n/a','tbd','error','null') or b.cost ~ '^-' then null else replace(trim(b.cost),'$','')::numeric(12,2) end
sla_hours: case when trim(b.sla_hours) in ('4','8','24','48','72') then trim(b.sla_hours)::int end
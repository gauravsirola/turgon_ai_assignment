-- ticket_id: only well-formed ids kept; others are quarantined (see contract)
ticket_id := case when upper(trim(b.ticket_id)) ~ '^TKT-[0-9]+$' then upper(trim(b.ticket_id)) end
created_at := case when trim(b.created_at) ~ '^([0-9]{10}|[0-9]{4}-[0-9]{2}-[0-9]{2}([ T][0-9]{2}:[0-9]{2}:[0-9]{2})?|(0[1-9]|1[0-2])/(0[1-9]|[12][0-9]|3[01])/[0-9]{4}( [0-9]{2}:[0-9]{2} [AP]M)?|(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])-[0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2}|[0-9]{2}-[A-Za-z]{3}-[0-9]{4} [0-9]{2}:[0-9]{2})$' then meta.ts(trim(b.created_at)) end
resolved_at := case when trim(b.resolved_at) ~ '^([0-9]{10}|[0-9]{4}-[0-9]{2}-[0-9]{2}([ T][0-9]{2}:[0-9]{2}:[0-9]{2})?|(0[1-9]|1[0-2])/(0[1-9]|[12][0-9]|3[01])/[0-9]{4}( [0-9]{2}:[0-9]{2} [AP]M)?|(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])-[0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2}|[0-9]{2}-[A-Za-z]{3}-[0-9]{4} [0-9]{2}:[0-9]{2})$' then meta.ts(trim(b.resolved_at)) end
category := nullif((select x.value from silver_next.tickets_crosswalk x where x.field='category' and x.raw_value=lower(trim(b.category))),'unknown')
priority := nullif((select x.value from silver_next.tickets_crosswalk x where x.field='priority' and x.raw_value=lower(trim(b.priority))),'unknown')
status := nullif((select x.value from silver_next.tickets_crosswalk x where x.field='status' and x.raw_value=lower(trim(b.status))),'unknown')
building := nullif((select x.value from silver_next.tickets_crosswalk x where x.field='building' and x.raw_value=lower(trim(b.building))),'unknown')
description := meta.nul(trim(b.description))
submitted_by := nullif((select x.value from silver_next.tickets_crosswalk x where x.field='submitted_by' and x.raw_value=lower(trim(b.submitted_by))),'unknown')
assigned_to := meta.nul(trim(b.assigned_to))
resolution_notes := meta.nul(trim(b.resolution_notes))
cost := case when replace(trim(b.cost),'$','') ~ '^[0-9]+(\.[0-9]+)?$' then replace(trim(b.cost),'$','')::numeric(12,2) end
sla_hours := case when trim(b.sla_hours) in ('4','8','24','48','72') then trim(b.sla_hours)::int end
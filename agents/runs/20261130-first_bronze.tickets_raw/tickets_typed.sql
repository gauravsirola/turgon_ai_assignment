upper(trim(b.ticket_id)) AS ticket_id
ops.ts(ops.nul(b.created_at)) AS created_at
ops.ts(ops.nul(b.resolved_at)) AS resolved_at
(select c.value from silver_next.crosswalk c where c.field='category' and c.raw_value=lower(trim(b.category))) AS category
(select c.value from silver_next.crosswalk c where c.field='priority' and c.raw_value=lower(trim(b.priority))) AS priority
(select c.value from silver_next.crosswalk c where c.field='status' and c.raw_value=lower(trim(b.status))) AS status
case when lower(trim(b.building)) = 'test building' then null else ops.nul(b.building) end AS building
ops.nul(b.description) AS description
case when lower(trim(b.submitted_by)) in ('test','admin','system') then null else ops.nul(b.submitted_by) end AS submitted_by
ops.nul(b.assigned_to) AS assigned_to
ops.nul(b.resolution_notes) AS resolution_notes
case when ops.nul(replace(b.cost,'$','')) ~ '^-?[0-9]+(\.[0-9]+)?$' then ops.nul(replace(b.cost,'$',''))::numeric(12,2) end AS cost
case when ops.nul(b.sla_hours) ~ '^-?[0-9]+$' then ops.nul(b.sla_hours)::int end AS sla_hours
b._source_file AS _source_file
b._row_no AS _row_no
b._ingested_at AS _ingested_at
b._row_hash AS _row_hash
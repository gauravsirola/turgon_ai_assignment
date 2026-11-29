-- one expression per silver column, reading from bronze alias b (rows matching the quarantine rule are excluded upstream)
trim(b.ticket_id) AS ticket_id,
CASE WHEN b.created_at ~ '[0-9]' AND b.created_at <> '00/00/0000' THEN ops.ts(b.created_at) END AS created_at,
CASE WHEN b.resolved_at ~ '[0-9]' AND b.resolved_at <> '00/00/0000' THEN ops.ts(b.resolved_at) END AS resolved_at,
(select c.value from silver_next.crosswalk c where c.field='category' and c.raw_value=lower(trim(b.category))) AS category,
(select c.value from silver_next.crosswalk c where c.field='priority' and c.raw_value=lower(trim(b.priority))) AS priority,
(select c.value from silver_next.crosswalk c where c.field='status' and c.raw_value=lower(trim(b.status))) AS status,
CASE WHEN lower(trim(b.building)) IN ('','???','unknown','test building','null','n/a') THEN NULL ELSE trim(b.building) END AS building,
CASE WHEN lower(trim(b.description)) IN ('','.','null','n/a','???','ignore this row','duplicate entry please delete','asdfasdfasdf') THEN NULL ELSE trim(b.description) END AS description,
CASE WHEN lower(trim(b.submitted_by)) IN ('','null','n/a','test','admin','system') THEN NULL ELSE trim(b.submitted_by) END AS submitted_by,
ops.nul(trim(b.assigned_to)) AS assigned_to,
ops.nul(trim(b.resolution_notes)) AS resolution_notes,
CASE WHEN replace(trim(b.cost),'$','') ~ '^[0-9]+(\.[0-9]+)?$' THEN replace(trim(b.cost),'$','')::numeric(12,2) END AS cost,
CASE WHEN trim(b.sla_hours) IN ('4','8','24','48','72') THEN trim(b.sla_hours)::int END AS sla_hours
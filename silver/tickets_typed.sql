create table silver_next.tickets as
with b as (
  select distinct on (ticket_id) *
  from bronze.tickets_raw
  where _id not in (select _id from silver_next.quarantine)
  order by ticket_id, _ingested_at desc, _row_no desc
),
t as (
  select b.*, ops.ts(created_at) as c_at, ops.ts(resolved_at) as r_at,
    x1.value as cat1, x2.value as cat2
  from b
  left join silver_next.crosswalk x1 on x1.field = 'category'
    and x1.raw_value = lower(trim(b.category))
  left join silver_next.crosswalk x2 on x2.field = 'category'
    and x2.raw_value = lower(trim(b.description))
)
select
  t.ticket_id,
  t.c_at as created_at,
  t.r_at as resolved_at,
  coalesce(t.cat1, t.cat2) as category,
  (select value from silver_next.crosswalk where field = 'priority'
    and raw_value = lower(trim(t.priority))) as priority,
  (select value from silver_next.crosswalk where field = 'status'
    and raw_value = lower(trim(t.status))) as status,
  ops.nul(t.building) as building,
  ops.nul(case when t.cat1 is null and t.cat2 is not null
    then t.category else t.description end) as description,
  (select value from silver_next.crosswalk where field = 'submitted_by'
    and raw_value = lower(trim(t.submitted_by))) as submitted_by,
  ops.nul(t.assigned_to) as assigned_to,
  ops.nul(t.resolution_notes) as resolution_notes,
  case when trim(t.cost) ~ '^\$?-?\d+(\.\d+)?$'
    then replace(trim(t.cost), '$', '')::numeric(12, 2) end as cost,
  case when trim(t.sla_hours) in ('4', '8', '24', '48', '72')
    then trim(t.sla_hours)::int end as sla_hours,
  (t.cat1 is null and t.cat2 is not null) as flag_category_swapped,
  (t.r_at < t.c_at) as flag_resolved_before_created,
  ((lower(trim(t.status)) in ('resolved', 'closed')) <> (t.r_at is not null))
    as flag_status_vs_resolved_at,
  (trim(t.cost) ~ '^\$?-\d') as flag_negative_cost,
  t._id as _bronze_id,
  t._row_hash,
  t._source_file,
  now() as _built_at
from t

create table silver_next.tickets as
with b as (
  select distinct on (ticket_id) *
  from bronze.tickets_raw
  where _id not in (select _id from silver_next.quarantine)
  order by ticket_id, _ingested_at desc, _row_no desc
),
p as (
  select b.*, meta.ts(created_at) as c_at, meta.ts(resolved_at) as r_at,
    x1.value as cat1, x2.value as cat2
  from b
  left join silver_next.tickets_crosswalk x1 on x1.field = 'category'
    and x1.raw_value = lower(trim(b.category))
  left join silver_next.tickets_crosswalk x2 on x2.field = 'category'
    and x2.raw_value = lower(trim(b.description))
),
t as (
  select p.*,
    (p.cat1 is null and p.cat2 is not null) as flag_category_swapped,
    (p.r_at < p.c_at) as flag_resolved_before_created,
    ((lower(trim(p.status)) in ('resolved', 'closed')) <> (p.r_at is not null))
      as flag_status_vs_resolved_at,
    (trim(p.cost) ~ '^\$?-\d') as flag_negative_cost
  from p
)
select
  t.ticket_id,
  t.c_at as created_at,
  t.r_at as resolved_at,
  coalesce(t.cat1, t.cat2) as category,
  (select value from silver_next.tickets_crosswalk where field = 'priority'
    and raw_value = lower(trim(t.priority))) as priority,
  (select value from silver_next.tickets_crosswalk where field = 'status'
    and raw_value = lower(trim(t.status))) as status,
  meta.nul(t.building) as building,
  meta.nul(case when t.cat1 is null and t.cat2 is not null
    then t.category else t.description end) as description,
  (select value from silver_next.tickets_crosswalk where field = 'submitted_by'
    and raw_value = lower(trim(t.submitted_by))) as submitted_by,
  meta.nul(t.assigned_to) as assigned_to,
  meta.nul(t.resolution_notes) as resolution_notes,
  case when trim(t.cost) ~ '^\$?-?\d+(\.\d+)?$'
    then replace(trim(t.cost), '$', '')::numeric(12, 2) end as cost,
  case when trim(t.sla_hours) in ('4', '8', '24', '48', '72')
    then trim(t.sla_hours)::int end as sla_hours,
  t.flag_category_swapped,
  t.flag_resolved_before_created,
  t.flag_status_vs_resolved_at,
  t.flag_negative_cost,
  not (coalesce(t.flag_category_swapped, false)
    or coalesce(t.flag_resolved_before_created, false)
    or coalesce(t.flag_status_vs_resolved_at, false)
    or coalesce(t.flag_negative_cost, false)) as is_clean,
  t._id as _bronze_id,
  current_setting('meta.run_id')::bigint as _run_id,
  t._row_hash,
  t._source_file,
  now() as _built_at
from t

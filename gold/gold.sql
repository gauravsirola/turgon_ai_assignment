create table gold_next.dim_category as
select row_number() over (order by category)::int as category_key, category
from (select distinct category from silver_next.tickets
  where category is not null) d;

create table gold_next.dim_building as
select row_number() over (order by building)::int as building_key, building
from (select distinct building from silver_next.tickets
  where building is not null) d;

create table gold_next.dim_assignee as
select row_number() over (order by assigned_to)::int as assignee_key,
  assigned_to as assignee
from (select distinct assigned_to from silver_next.tickets
  where assigned_to is not null) d;

create table gold_next.dim_date as
select d::date as date_key, to_char(d, 'YYYY-MM') as month,
  extract(year from d)::int as year, extract(isodow from d)::int as weekday
from generate_series(
  (select min(created_at)::date from silver_next.tickets),
  (select max(created_at)::date from silver_next.tickets),
  interval '1 day') d;

create table gold_next.fact_ticket using columnar as
with t as (
  select s.*, case when resolved_at >= created_at
    then extract(epoch from resolved_at - created_at) / 3600 end as hrs
  from silver_next.tickets s
)
select
  t.ticket_id,
  t.created_at::date as date_key,
  c.category_key,
  b.building_key,
  a.assignee_key,
  t.priority,
  t.status,
  t.cost,
  t.sla_hours,
  round(t.hrs::numeric, 2) as resolution_hours,
  (t.hrs > t.sla_hours) as sla_breached
from t
left join gold_next.dim_category c on c.category = t.category
left join gold_next.dim_building b on b.building = t.building
left join gold_next.dim_assignee a on a.assignee = t.assigned_to;

create table gold_next.agg_monthly as
select date_trunc('month', f.date_key)::date as month, c.category,
  count(*) as tickets,
  count(*) filter (where f.status in
    ('open', 'in_progress', 'pending_vendor', 'escalated')) as open_tickets,
  count(*) filter (where f.priority = 'critical') as critical_tickets
from gold_next.fact_ticket f
left join gold_next.dim_category c using (category_key)
group by 1, 2;

create table gold_next.agg_sla_assignee as
select a.assignee,
  count(*) as tickets,
  count(f.sla_breached) as measurable,
  count(*) filter (where f.sla_breached) as breached,
  round(100.0 * count(*) filter (where f.sla_breached)
    / nullif(count(f.sla_breached), 0), 1) as breach_pct
from gold_next.fact_ticket f
left join gold_next.dim_assignee a using (assignee_key)
group by 1;

create table gold_next.agg_cost_vendor as
select a.assignee, c.category,
  count(*) as tickets,
  count(f.cost) filter (where f.cost >= 0) as costed,
  sum(f.cost) filter (where f.cost >= 0) as total_cost,
  round(avg(f.cost) filter (where f.cost >= 0), 2) as avg_cost
from gold_next.fact_ticket f
left join gold_next.dim_assignee a using (assignee_key)
left join gold_next.dim_category c using (category_key)
group by 1, 2;

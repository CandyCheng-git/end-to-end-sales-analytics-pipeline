{{ config(tags=['olist_targets']) }}

with targets as (select * from {{ ref('seed_olist_sales_targets') }}),
months as (select * from {{ ref('seed_olist_snapshot_months') }}),
periods as (
    select min(month_start) as first_month, max(month_start) as last_month,
        min(month_start) filter(where period_role='evaluation') as evaluation_start,
        max(month_start) filter(where period_role='baseline') as baseline_end,
        count(*) as n, count(distinct month_start) as unique_n,
        count(*) filter(where period_role='baseline') as baseline_n,
        count(*) filter(where period_role='evaluation') as evaluation_n,
        count(distinct snapshot_id) as snapshots, count(distinct target_version) as versions
    from months
)
select 'periods' as issue, 'bundle' as key from periods
where n<>6 or unique_n<>6 or baseline_n<>3 or evaluation_n<>3 or snapshots<>1 or versions<>1
    or date_diff('month',first_month,last_month)<>5
    or date_diff('month',first_month,baseline_end)<>2
    or date_diff('month',first_month,evaluation_start)<>3
union all
select 'empty_targets','bundle' where not exists (select 1 from targets)
union all
select 'month_metadata',cast(month_start as varchar) from months
where month_start is null or month_start<>date_trunc('month',month_start)
    or period_role is null or period_role not in ('baseline','evaluation')
    or snapshot_month_available is distinct from true or source_coverage_confirmed is distinct from false
    or nullif(trim(snapshot_id),'') is null or nullif(trim(target_version),'') is null
union all
select 'target_metadata', coalesce(category_key,'NULL') from targets t
left join months m on t.month_start=m.month_start and m.period_role='evaluation'
cross join periods p
where m.month_start is null or t.target_gmv_brl is null or t.target_gmv_brl<0
    or nullif(trim(t.category_key),'') is null or t.is_simulated is distinct from true
    or t.snapshot_id is distinct from m.snapshot_id or t.target_version is distinct from m.target_version
    or t.baseline_start is distinct from p.first_month
    or t.baseline_end is distinct from last_day(p.baseline_end)
    or t.growth_factor is distinct from 1.05 or t.method is distinct from 'baseline_3_month_mean_x_1.05_half_up'
union all
select 'target_duplicate', category_key from targets group by month_start,category_key having count(*)<>1
union all
select 'target_calendar', cast(d as varchar) from months,
    lateral generate_series(month_start,last_day(month_start),interval 1 day) dates(d)
where period_role='evaluation' and cast(d as date) not in (select date_day from {{ ref('dim_olist_date') }})

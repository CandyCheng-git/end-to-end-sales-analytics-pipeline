{{ config(tags=['olist_targets']) }}

with performance as (select * from {{ ref('mart_olist_monthly_category_performance') }}),
keys as (
    select a.month_start,a.category_key from {{ ref('mart_olist_monthly_category_actuals') }} a
    join {{ ref('seed_olist_snapshot_months') }} m using(month_start) where m.period_role='evaluation'
    union select month_start,category_key from {{ ref('seed_olist_sales_targets') }}
), difference as (
    (select * from keys except select month_start,category_key from performance)
    union all (select month_start,category_key from performance except select * from keys)
)
select 'key_union' as issue,category_key as key from difference
union all
select 'grain',category_key from performance group by month_start,category_key having count(*)<>1
union all
select 'amount_or_flag',p.category_key from performance p
left join {{ ref('mart_olist_monthly_category_actuals') }} a using(month_start,category_key)
left join {{ ref('seed_olist_sales_targets') }} t using(month_start,category_key)
where p.observed_actual_gmv_brl is distinct from a.actual_gmv_brl
    or p.target_gmv_brl is distinct from t.target_gmv_brl
    or p.actual_gmv_brl is distinct from (case when p.snapshot_month_available then coalesce(a.actual_gmv_brl,0) end)
    or p.has_actual_row is distinct from (a.category_key is not null)
    or p.has_target is distinct from (t.category_key is not null)
    or p.source_coverage_confirmed is distinct from false or p.is_simulated is distinct from true
    or p.comparison_eligible is distinct from (p.has_target and p.snapshot_month_available and p.target_identity_matches)
    or p.gap_brl is distinct from (case when p.comparison_eligible then p.actual_gmv_brl-t.target_gmv_brl end)
    or p.achievement_ratio is distinct from (case when p.comparison_eligible and t.target_gmv_brl>0 then p.actual_gmv_brl/t.target_gmv_brl end)
    or p.shortfall_brl is distinct from (case when p.comparison_eligible then greatest(t.target_gmv_brl-p.actual_gmv_brl,0) end)
    or p.positive_offset_brl is distinct from (case when p.comparison_eligible then greatest(p.actual_gmv_brl-t.target_gmv_brl,0) end)

{{ config(tags=['olist_targets']) }}

with months as (
    select * from {{ ref('seed_olist_snapshot_months') }}
    where period_role = 'evaluation'
), actuals as (
    select a.* from {{ ref('mart_olist_monthly_category_actuals') }} a
    inner join months m using (month_start)
), combined as (
    select
        coalesce(a.month_start, t.month_start) as month_start,
        coalesce(a.category_key, t.category_key) as category_key,
        a.actual_gmv_brl as observed_actual_gmv_brl,
        t.target_gmv_brl,
        a.category_key is not null as has_actual_row,
        t.category_key is not null as has_target,
        m.snapshot_id,
        m.target_version,
        coalesce(m.snapshot_month_available, false) as snapshot_month_available,
        coalesce(m.source_coverage_confirmed, false) as source_coverage_confirmed,
        coalesce(t.is_simulated, true) as is_simulated,
        coalesce(t.snapshot_id = m.snapshot_id and t.target_version = m.target_version, false) as target_identity_matches
    from actuals a
    full outer join {{ ref('seed_olist_sales_targets') }} t using (month_start, category_key)
    left join months m on m.month_start = coalesce(a.month_start, t.month_start)
), amounts as (
    select *,
        case when snapshot_month_available then coalesce(observed_actual_gmv_brl, 0) end as actual_gmv_brl,
        has_target and snapshot_month_available and target_identity_matches as comparison_eligible
    from combined
), gaps as (
    select *, case when comparison_eligible then actual_gmv_brl - target_gmv_brl end as gap_brl
    from amounts
)
select *,
    case when comparison_eligible and target_gmv_brl > 0 then actual_gmv_brl / target_gmv_brl end as achievement_ratio,
    case when comparison_eligible then greatest(-gap_brl, 0) end as shortfall_brl,
    case when comparison_eligible then greatest(gap_brl, 0) end as positive_offset_brl
from gaps

{{ config(tags=['olist_targets']) }}

-- One row for the declared evaluation scope. Filter before aggregating in BI.
with totals as (
    select
        count(*) as category_month_count,
        count(*) filter(where has_target and not comparison_eligible) as unavailable_target_count,
        coalesce(sum(actual_gmv_brl),0) as headline_actual_gmv_brl,
        coalesce(sum(target_gmv_brl),0) as target_gmv_brl,
        coalesce(sum(actual_gmv_brl) filter(where comparison_eligible),0) as matched_actual_gmv_brl,
        coalesce(sum(target_gmv_brl) filter(where comparison_eligible),0) as matched_target_gmv_brl,
        coalesce(sum(actual_gmv_brl) filter(where not has_target),0) as untargeted_gmv_brl,
        count(distinct category_key) filter(where not has_target) as untargeted_category_count,
        coalesce(sum(shortfall_brl),0) as comparable_shortfall_brl,
        coalesce(sum(positive_offset_brl),0) as comparable_positive_offset_brl
    from {{ ref('mart_olist_monthly_category_performance') }}
)
select *,
    case when unavailable_target_count=0 then matched_actual_gmv_brl-matched_target_gmv_brl end as gap_brl,
    case when unavailable_target_count=0 and matched_target_gmv_brl>0
        then matched_actual_gmv_brl/matched_target_gmv_brl end as achievement_ratio,
    false as source_coverage_confirmed,
    true as is_simulated
from totals

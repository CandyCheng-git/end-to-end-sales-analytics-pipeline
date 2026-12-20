{{ config(tags=['olist_core']) }}

with date_gaps as (
    select date_day, lag(date_day) over (order by date_day) as previous_date
    from {{ ref('dim_olist_date') }}
), monthly_duplicates as (
    select month_start, category_key
    from {{ ref('mart_olist_monthly_category_actuals') }}
    group by 1, 2 having count(*) > 1
)
select 'calendar_gap' as issue, cast(date_day as varchar) as key
from date_gaps where date_day - previous_date <> 1
union all
select 'monthly_grain', cast(month_start as varchar) || '|' || category_key
from monthly_duplicates
union all
select 'category_key', product_id from {{ ref('dim_olist_products') }}
where category_key is distinct from coalesce(product_category_name, '__missing_category__')
union all
select 'item_attribution', i.order_item_key
from {{ ref('fct_olist_order_items') }} i
join {{ ref('stg_olist_orders') }} o using (order_id)
where i.purchase_date is distinct from cast(o.order_purchase_timestamp as date)
    or i.month_start is distinct from cast(date_trunc('month', o.order_purchase_timestamp) as date)
    or i.order_status is distinct from o.order_status
union all
select 'audit_arithmetic', order_id from {{ ref('audit_olist_order_reconciliation') }}
where difference_brl is distinct from payment_brl - (item_gmv_brl + freight_brl)
    or expected_total_brl is distinct from item_gmv_brl + freight_brl
    or absolute_difference_brl is distinct from abs(difference_brl)
    or is_orphan is distinct from not has_order

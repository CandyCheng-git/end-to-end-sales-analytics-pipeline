{{ config(tags=['olist_core']) }}

select
    month_start,
    category_key,
    sum(item_gmv_brl) as actual_gmv_brl,
    sum(freight_brl) as freight_brl,
    count(*) as item_count,
    count(distinct order_id) as category_order_count
from {{ ref('fct_olist_order_items') }}
where order_status = 'delivered'
group by month_start, category_key

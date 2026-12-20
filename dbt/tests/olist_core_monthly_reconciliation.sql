{{ config(tags=['olist_core']) }}

with expected as (
    select cast(date_trunc('month', o.order_purchase_timestamp) as date) as month_start,
        coalesce(p.product_category_name, '__missing_category__') as category_key,
        sum(i.price) as actual_gmv_brl, sum(i.freight_value) as freight_brl,
        count(*) as item_count, count(distinct i.order_id) as category_order_count
    from {{ ref('stg_olist_order_items') }} i
    join {{ ref('stg_olist_orders') }} o using (order_id)
    join {{ ref('stg_olist_products') }} p using (product_id)
    where o.order_status = 'delivered'
    group by 1, 2
)
(select * from expected except all
 select * from {{ ref('mart_olist_monthly_category_actuals') }})
union all
(select * from {{ ref('mart_olist_monthly_category_actuals') }} except all
 select * from expected)

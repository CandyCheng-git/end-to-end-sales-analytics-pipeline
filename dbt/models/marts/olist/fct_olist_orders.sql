{{ config(tags=['olist_core']) }}

select
    o.order_id,
    o.customer_id,
    c.customer_unique_id,
    o.order_status,
    o.order_purchase_timestamp,
    cast(o.order_purchase_timestamp as date) as purchase_date,
    cast(date_trunc('month', o.order_purchase_timestamp) as date) as month_start,
    coalesce(i.item_count, 0) as item_count,
    coalesce(p.payment_count, 0) as payment_count,
    i.order_id is not null as has_items,
    p.order_id is not null as has_payments,
    i.item_gmv_brl,
    i.freight_brl,
    p.payment_brl
from {{ ref('stg_olist_orders') }} o
left join {{ ref('stg_olist_customers') }} c using (customer_id)
left join {{ ref('int_olist_order_items_by_order') }} i using (order_id)
left join {{ ref('int_olist_payments_by_order') }} p using (order_id)

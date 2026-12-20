{{ config(tags=['olist_core']) }}

select
    i.order_item_key,
    i.order_id,
    i.order_item_id,
    i.product_id,
    i.seller_id,
    o.order_status,
    cast(o.order_purchase_timestamp as date) as purchase_date,
    cast(date_trunc('month', o.order_purchase_timestamp) as date) as month_start,
    p.category_key,
    p.product_category_name,
    p.product_category_name_english,
    p.category_mapping_status,
    i.price as item_gmv_brl,
    i.freight_value as freight_brl
from {{ ref('stg_olist_order_items') }} i
left join {{ ref('stg_olist_orders') }} o using (order_id)
left join {{ ref('dim_olist_products') }} p using (product_id)

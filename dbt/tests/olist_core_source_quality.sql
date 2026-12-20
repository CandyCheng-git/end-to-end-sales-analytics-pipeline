{{ config(tags=['olist_core']) }}

-- Required input fields/amounts must fail rather than disappear in aggregates.
select 'order' as source_kind, order_id as source_key
from {{ ref('stg_olist_orders') }}
where order_purchase_timestamp is null
union all
select 'item', order_item_key
from {{ ref('stg_olist_order_items') }}
where price is null or price < 0 or freight_value is null or freight_value < 0
    or product_id is null or seller_id is null or order_item_id < 1
union all
select 'payment', order_payment_key
from {{ ref('stg_olist_order_payments') }}
where payment_value is null or payment_value < 0 or payment_sequential < 1
union all
select 'category_collision', product_id
from {{ ref('stg_olist_products') }}
where product_category_name = '__missing_category__'

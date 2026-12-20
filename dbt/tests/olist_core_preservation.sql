{{ config(tags=['olist_core']) }}

-- EXCEPT ALL checks multiplicity as well as both directions of preservation.
with silver_items as (
    select order_item_key, order_id, order_item_id, product_id, seller_id,
        price, freight_value
    from {{ ref('stg_olist_order_items') }}
), gold_items as (
    select order_item_key, order_id, order_item_id, product_id, seller_id,
        item_gmv_brl as price, freight_brl as freight_value
    from {{ ref('fct_olist_order_items') }}
), item_diff as (
    (select * from silver_items except all select * from gold_items)
    union all
    (select * from gold_items except all select * from silver_items)
), order_diff as (
    (select order_id, customer_id, order_status, order_purchase_timestamp
     from {{ ref('stg_olist_orders') }}
     except all
     select order_id, customer_id, order_status, order_purchase_timestamp
     from {{ ref('fct_olist_orders') }})
    union all
    (select order_id, customer_id, order_status, order_purchase_timestamp
     from {{ ref('fct_olist_orders') }}
     except all
     select order_id, customer_id, order_status, order_purchase_timestamp
     from {{ ref('stg_olist_orders') }})
), product_diff as (
    (select product_id, product_category_name, product_category_name_english,
        category_mapping_status from {{ ref('int_olist_products_enriched') }}
     except all
     select product_id, product_category_name, product_category_name_english,
        category_mapping_status from {{ ref('dim_olist_products') }})
    union all
    (select product_id, product_category_name, product_category_name_english,
        category_mapping_status from {{ ref('dim_olist_products') }}
     except all
     select product_id, product_category_name, product_category_name_english,
        category_mapping_status from {{ ref('int_olist_products_enriched') }})
)
select 'item' as entity, order_item_key as key from item_diff
union all select 'order', order_id from order_diff
union all select 'product', product_id from product_diff

{{ config(materialized='table', tags=['olist_core']) }}

select
    order_id,
    count(*) as item_count,
    case when count(price) = count(*) then sum(price) end as item_gmv_brl,
    case when count(freight_value) = count(*) then sum(freight_value) end as freight_brl
from {{ ref('stg_olist_order_items') }}
group by order_id

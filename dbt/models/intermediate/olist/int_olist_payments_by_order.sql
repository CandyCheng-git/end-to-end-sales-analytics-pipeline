{{ config(materialized='table', tags=['olist_core']) }}

select
    order_id,
    count(*) as payment_count,
    case when count(payment_value) = count(*) then sum(payment_value) end as payment_brl
from {{ ref('stg_olist_order_payments') }}
group by order_id

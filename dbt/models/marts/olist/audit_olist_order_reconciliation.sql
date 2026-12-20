{{ config(tags=['olist_core']) }}

with keys as (
    select order_id from {{ ref('stg_olist_orders') }}
    union
    select order_id from {{ ref('int_olist_order_items_by_order') }}
    union
    select order_id from {{ ref('int_olist_payments_by_order') }}
), sides as (
    select
        k.order_id,
        o.order_status,
        o.order_id is not null as has_order,
        i.order_id is not null as has_items,
        p.order_id is not null as has_payments,
        o.order_id is null as is_orphan,
        coalesce(i.item_count, 0) as item_count,
        coalesce(p.payment_count, 0) as payment_count,
        i.item_gmv_brl,
        i.freight_brl,
        p.payment_brl,
        i.item_gmv_brl + i.freight_brl as expected_total_brl,
        p.payment_brl - (i.item_gmv_brl + i.freight_brl) as difference_brl
    from keys k
    left join {{ ref('stg_olist_orders') }} o using (order_id)
    left join {{ ref('int_olist_order_items_by_order') }} i using (order_id)
    left join {{ ref('int_olist_payments_by_order') }} p using (order_id)
)
select
    *,
    abs(difference_brl) as absolute_difference_brl,
    case
        when not has_items and not has_payments then 'missing_both'
        when not has_items then 'missing_items'
        when not has_payments then 'missing_payments'
        when difference_brl is null then 'invalid_amount'
        when difference_brl = 0 then 'balanced'
        else 'nonzero_difference'
    end as reconciliation_status
from sides

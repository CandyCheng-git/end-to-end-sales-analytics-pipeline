{{ config(tags=['olist_core']) }}

-- Independently aggregate each Silver side; never join raw children together.
with orders as (
    select order_id, order_status, cast(order_purchase_timestamp as date) as purchase_date
    from {{ ref('stg_olist_orders') }}
), items as (
    select order_id, count(*) as n, sum(price) as gmv, sum(freight_value) as freight
    from {{ ref('stg_olist_order_items') }} group by order_id
), payments as (
    select order_id, count(*) as n, sum(payment_value) as amount
    from {{ ref('stg_olist_order_payments') }} group by order_id
), keys as (
    select order_id from orders union select order_id from items
    union select order_id from payments
), expected as (
    select k.order_id, o.order_status, o.order_id is not null as has_order,
        i.order_id is not null as has_items, p.order_id is not null as has_payments,
        coalesce(i.n, 0) as item_count, coalesce(p.n, 0) as payment_count,
        i.gmv, i.freight, p.amount
    from keys k left join orders o using (order_id)
    left join items i using (order_id) left join payments p using (order_id)
), audit_diff as (
    (select * from expected except all
     select order_id, order_status, has_order, has_items, has_payments,
         item_count, payment_count, item_gmv_brl, freight_brl, payment_brl
     from {{ ref('audit_olist_order_reconciliation') }})
    union all
    (select order_id, order_status, has_order, has_items, has_payments,
         item_count, payment_count, item_gmv_brl, freight_brl, payment_brl
     from {{ ref('audit_olist_order_reconciliation') }} except all select * from expected)
), fact_diff as (
    (select e.order_id, o.purchase_date, e.has_items, e.has_payments,
        e.item_count, e.payment_count, e.gmv, e.freight, e.amount
     from expected e join orders o using (order_id)
     except all
     select order_id, purchase_date, has_items, has_payments, item_count,
         payment_count, item_gmv_brl, freight_brl, payment_brl
     from {{ ref('fct_olist_orders') }})
    union all
    (select order_id, purchase_date, has_items, has_payments, item_count,
         payment_count, item_gmv_brl, freight_brl, payment_brl
     from {{ ref('fct_olist_orders') }} except all
     select e.order_id, o.purchase_date, e.has_items, e.has_payments,
         e.item_count, e.payment_count, e.gmv, e.freight, e.amount
     from expected e join orders o using (order_id))
)
select 'audit' as entity, order_id from audit_diff
union all select 'order_fact', order_id from fact_diff

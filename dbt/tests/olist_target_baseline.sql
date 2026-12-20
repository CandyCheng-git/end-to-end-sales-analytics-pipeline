{{ config(tags=['olist_targets']) }}

-- Recompute from Silver items, independently of the generator and monthly mart.
with baseline as (
    select coalesce(p.product_category_name, '__missing_category__') as category_key,
        cast(sum(i.price)*100 as hugeint) as cents
    from {{ ref('stg_olist_order_items') }} i
    join {{ ref('stg_olist_orders') }} o using(order_id)
    join {{ ref('stg_olist_products') }} p using(product_id)
    join {{ ref('seed_olist_snapshot_months') }} m
        on date_trunc('month',o.order_purchase_timestamp)=m.month_start and m.period_role='baseline'
    where o.order_status='delivered'
    group by 1
), expected as (
    select m.month_start,b.category_key, (b.cents*105+150)//300 as target_cents
    from baseline b cross join {{ ref('seed_olist_snapshot_months') }} m
    where m.period_role='evaluation'
)
select coalesce(e.month_start,t.month_start) as month_start, coalesce(e.category_key,t.category_key) as category_key
from expected e full outer join {{ ref('seed_olist_sales_targets') }} t using(month_start,category_key)
where e.target_cents is distinct from cast(t.target_gmv_brl*100 as hugeint)

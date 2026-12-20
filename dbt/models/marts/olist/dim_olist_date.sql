{{ config(tags=['olist_core']) }}

-- Source calendar dates only. Official target-month extension is deferred.
with bounds as (
    select
        min(cast(order_purchase_timestamp as date)) as first_date,
        max(cast(order_purchase_timestamp as date)) as last_date
    from {{ ref('stg_olist_orders') }}
)
select
    cast(d as date) as date_day,
    cast(date_trunc('month', d) as date) as month_start,
    cast(year(d) as integer) as year_number,
    cast(month(d) as integer) as month_number,
    cast(day(d) as integer) as day_number
from bounds,
    lateral generate_series(first_date, last_date, interval 1 day) as dates(d)

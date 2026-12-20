{{ config(tags=['olist_core']) }}

-- The optional end date extends the source calendar through target-month days.
with bounds as (
    select
        min(cast(order_purchase_timestamp as date)) as first_date,
        {% if var('olist_date_end', none) %}
        greatest(max(cast(order_purchase_timestamp as date)),
                 cast('{{ var("olist_date_end") }}' as date)) as last_date
        {% else %}
        max(cast(order_purchase_timestamp as date)) as last_date
        {% endif %}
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

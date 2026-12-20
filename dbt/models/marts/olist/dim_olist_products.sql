{{ config(tags=['olist_core']) }}

select
    *,
    coalesce(product_category_name, '__missing_category__') as category_key
from {{ ref('int_olist_products_enriched') }}

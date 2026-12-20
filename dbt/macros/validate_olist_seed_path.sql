{% macro validate_olist_seed_path() %}
    {% set path = env_var('DBT_OLIST_SEED_DIR', 'seeds') %}
    {% if path.startswith('/') or path.startswith('\\') or ':' in path %}
        {{ exceptions.raise_compiler_error('DBT_OLIST_SEED_DIR must be relative to dbt/, for example ../data/processed/olist/targets. Absolute seed paths can be overwritten by dbt compiled output.') }}
    {% endif %}
    {{ return('select 1') }}
{% endmacro %}

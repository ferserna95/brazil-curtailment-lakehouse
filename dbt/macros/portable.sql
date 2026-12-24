{# The two engines differ only here: DuckDB for local runs and CI, Athena in production. #}

{% macro iso_weekday(date) %}{{ return(adapter.dispatch('iso_weekday')(date)) }}{% endmacro %}
{% macro default__iso_weekday(date) %}day_of_week({{ date }}){% endmacro %}
{% macro duckdb__iso_weekday(date) %}isodow({{ date }}){% endmacro %}

{# yyyymmdd as an integer #}
{% macro date_key(date) %}(year({{ date }}) * 10000 + month({{ date }}) * 100 + day({{ date }})){% endmacro %}

{# half-hour of the day, 0 to 47 #}
{% macro half_hour(timestamp) %}cast(hour({{ timestamp }}) * 2 + floor(minute({{ timestamp }}) / 30.0) as integer){% endmacro %}

{% macro partition_by_year(column) %}
  {{ return(["year(" ~ column ~ ")"] if target.type == 'athena' else none) }}
{% endmacro %}

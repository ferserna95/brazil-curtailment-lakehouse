-- No reading is lost or repeated by the joins, in the half-hourly and in the daily fact.
with silver as (
    select count(*) as n, sum(coalesce(curtailed_mw, 0)) / 2 as mwh from {{ source('silver', 'curtailment_halfhour') }}
),
halfhour as (select count(*) as n, sum(curtailed_mwh) as mwh from {{ ref('fact_curtailment_halfhour') }}),
daily as (select sum(halfhours) as n, sum(curtailed_mwh) as mwh from {{ ref('fact_curtailment_daily') }})

select silver.n, halfhour.n as halfhour_n, daily.n as daily_n
from silver cross join halfhour cross join daily
where silver.n <> halfhour.n
    or silver.n <> daily.n
    or abs(silver.mwh - halfhour.mwh) > 1
    or abs(silver.mwh - daily.mwh) > 1

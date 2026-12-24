-- The "now" side of the revision table must be the same energy that the facts report.
with revision as (select sum(current_curtailed_mwh) as mwh from {{ ref('fact_data_revision') }}),
facts as (
    select sum(curtailed_mwh) as mwh from {{ ref('fact_curtailment_daily') }}
    where reference_month < date '2026-12-01'
)

select revision.mwh, facts.mwh as facts_mwh
from revision cross join facts
where abs(revision.mwh - facts.mwh) > 1

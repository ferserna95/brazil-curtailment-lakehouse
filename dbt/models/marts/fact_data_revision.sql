-- One row per plant and month: what ONS reported on 2026-12-22 and what it reports now.
-- Stops at November 2026, because December was still being filled on that day.
with before as (
    select source, plant_id, reference_month, sum(curtailed_mwh) as curtailed_mwh, count(*) as halfhours
    from {{ ref('stg_curtailment_20261222') }}
    group by source, plant_id, reference_month
),

now as (
    select source, plant_id, reference_month, sum(curtailed_mwh) as curtailed_mwh, count(*) as halfhours
    from {{ ref('stg_curtailment') }}
    group by source, plant_id, reference_month
)

select
    coalesce(now.source, before.source) as source,
    coalesce(now.plant_id, before.plant_id) as plant_id,
    coalesce(now.reference_month, before.reference_month) as reference_month,
    coalesce(before.curtailed_mwh, 0) as previous_curtailed_mwh,
    coalesce(now.curtailed_mwh, 0) as current_curtailed_mwh,
    coalesce(now.curtailed_mwh, 0) - coalesce(before.curtailed_mwh, 0) as revision_mwh,
    case
        when before.plant_id is null then 'added'
        when now.plant_id is null then 'removed'
        when now.halfhours <> before.halfhours or abs(now.curtailed_mwh - before.curtailed_mwh) >= 0.001 then 'changed'
        else 'unchanged'
    end as revision
from now
full outer join before
    on before.source = now.source
    and before.plant_id = now.plant_id
    and before.reference_month = now.reference_month
where coalesce(now.reference_month, before.reference_month) < date '2026-12-01'

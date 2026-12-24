-- One row per plant version and day. This is what the dashboard reads.
select
    plant_key,
    date_key,
    location_key,
    source,
    reference_month,
    sum(generation_mwh) as generation_mwh,
    sum(curtailed_mwh) as curtailed_mwh,
    sum(final_curtailed_mwh) as final_curtailed_mwh,
    sum(case when reason_key like 'REL-%' then curtailed_mwh else 0 end) as curtailed_rel_mwh,
    sum(case when reason_key like 'CNF-%' then curtailed_mwh else 0 end) as curtailed_cnf_mwh,
    sum(case when reason_key like 'ENE-%' then curtailed_mwh else 0 end) as curtailed_ene_mwh,
    sum(case when is_limited then 1 else 0 end) as limited_halfhours,
    count(*) as halfhours
from {{ ref('fact_curtailment_halfhour') }}
group by plant_key, date_key, location_key, source, reference_month

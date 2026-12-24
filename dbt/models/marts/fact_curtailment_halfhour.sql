{{ config(partitioned_by=partition_by_year('reference_month')) }}

-- One row per plant and half-hour.
select
    plants.plant_key,
    {{ date_key('readings.measured_date') }} as date_key,
    {{ half_hour('readings.measured_at') }} as time_key,
    readings.location_key,
    readings.reason_key,
    readings.source,
    readings.reference_month,
    readings.measured_at,
    readings.generation_mwh,
    readings.reference_mwh,
    readings.limit_mw,
    readings.is_limited,
    readings.curtailed_mwh,
    readings.final_curtailed_mwh
from {{ ref('stg_curtailment') }} as readings
inner join {{ ref('dim_plant') }} as plants
    on plants.source = readings.source
    and plants.plant_id = readings.plant_id
    and readings.measured_at >= plants.valid_from
    and (plants.valid_to is null or readings.measured_at < plants.valid_to)

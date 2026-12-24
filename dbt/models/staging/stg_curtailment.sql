-- Energy instead of average power: MWh = average MW over half an hour / 2.
select
    source,
    reference_month,
    plant_id,
    plant_name,
    operator_name,
    connection_point_id,
    connection_point_name,
    state_id || '-' || subsystem_id as location_key,
    state_id,
    subsystem_id,
    measured_at,
    cast(measured_at as date) as measured_date,
    generation_mw / 2 as generation_mwh,
    reference_mw / 2 as reference_mwh,
    limit_mw,
    limit_mw is not null as is_limited,
    coalesce(curtailed_mw, 0) / 2 as curtailed_mwh,
    coalesce(final_curtailed_mw, 0) / 2 as final_curtailed_mwh,
    case
        when limit_mw is null then 'NONE'
        when reason_code is null then 'UNKNOWN'
        else reason_code || '-' || coalesce(origin_code, 'UNKNOWN')
    end as reason_key,
    reason_code,
    origin_code
from {{ source('silver', 'curtailment_halfhour') }}

-- Type 2 on the operator: a sale starts a new version, so old energy stays with the old operator.
-- Type 1 on names: ONS only changes their spelling, so every version shows the latest one.
with readings as (
    select
        source, plant_id, measured_at, operator_name,
        lag(operator_name) over (partition by source, plant_id order by measured_at) as previous_operator,
        row_number() over (partition by source, plant_id order by measured_at) as position
    from {{ ref('stg_curtailment') }}
),

versions as (
    select source, plant_id, operator_name, measured_at as valid_from
    from readings
    where position = 1 or operator_name is distinct from previous_operator
),

latest as (
    select
        source,
        plant_id,
        max_by(plant_name, measured_at) as plant_name,
        max_by(connection_point_id, measured_at) as connection_point_id,
        max_by(connection_point_name, measured_at) as connection_point_name
    from {{ ref('stg_curtailment') }}
    group by source, plant_id
),

numbered as (
    select
        *,
        row_number() over (partition by source, plant_id order by valid_from) as version,
        lead(valid_from) over (partition by source, plant_id order by valid_from) as valid_to
    from versions
)

select
    numbered.source || '-' || numbered.plant_id || '-' || cast(numbered.version as varchar) as plant_key,
    numbered.plant_id,
    numbered.source,
    latest.plant_name,
    numbered.operator_name,
    latest.connection_point_id,
    latest.connection_point_name,
    numbered.version,
    numbered.valid_from,
    numbered.valid_to, -- exclusive; null for the current version
    numbered.valid_to is null as is_current
from numbered
inner join latest on latest.source = numbered.source and latest.plant_id = numbered.plant_id

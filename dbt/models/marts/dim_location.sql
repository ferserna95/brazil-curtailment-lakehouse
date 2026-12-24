with used as (
    select distinct location_key, state_id, subsystem_id from {{ ref('stg_curtailment') }}
)

select
    used.location_key,
    used.state_id,
    states.state_name,
    states.region,
    used.subsystem_id,
    case used.subsystem_id
        when 'N' then 'North'
        when 'NE' then 'Northeast'
        when 'S' then 'South'
        when 'SE' then 'Southeast/Central-West'
    end as subsystem_name
from used
left join {{ ref('brazilian_states') }} as states on states.state_id = used.state_id

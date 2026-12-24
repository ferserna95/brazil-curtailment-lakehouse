with slots as (
    select distinct hour(measured_at) as hour, minute(measured_at) as minute, {{ half_hour('measured_at') }} as time_key
    from {{ ref('stg_curtailment') }}
)

-- Brasilia wall-clock time, as published by ONS.
select
    time_key,
    hour,
    minute,
    lpad(cast(hour as varchar), 2, '0') || ':' || lpad(cast(minute as varchar), 2, '0') as starts_at,
    case
        when hour < 6 then 'night'
        when hour < 12 then 'morning'
        when hour < 18 then 'afternoon'
        else 'evening'
    end as day_period
from slots

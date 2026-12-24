with used as (
    select distinct reason_key, reason_code, origin_code
    from {{ ref('stg_curtailment') }}
    where reason_key not in ('NONE', 'UNKNOWN')
)

select
    used.reason_key,
    used.reason_code,
    reasons.reason_name,
    reasons.reason_name_pt,
    reasons.description,
    case used.origin_code when 'LOC' then 'Local' when 'SIS' then 'System-wide' end as origin_name
from used
left join {{ ref('restriction_reasons') }} as reasons on reasons.reason_code = used.reason_code

union all
select 'NONE', null, 'Not limited', 'Sem limitação', 'ONS did not limit the plant', null
union all
select 'UNKNOWN', null, 'Not informed', 'Não informada', 'The plant was limited but ONS gave no reason', null

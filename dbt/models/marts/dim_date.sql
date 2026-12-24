with days as (
    select distinct measured_date as calendar_date from {{ ref('stg_curtailment') }}
)

select
    {{ date_key('calendar_date') }} as date_key,
    calendar_date,
    year(calendar_date) as year,
    quarter(calendar_date) as quarter,
    month(calendar_date) as month,
    cast(date_trunc('month', calendar_date) as date) as first_day_of_month,
    {{ iso_weekday('calendar_date') }} as iso_weekday,
    {{ iso_weekday('calendar_date') }} >= 6 as is_weekend
from days

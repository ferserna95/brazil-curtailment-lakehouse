select plant_key, date_key, time_key
from {{ ref('fact_curtailment_halfhour') }}
group by plant_key, date_key, time_key
having count(*) > 1

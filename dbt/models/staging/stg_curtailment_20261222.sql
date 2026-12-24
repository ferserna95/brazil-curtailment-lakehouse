{% for technology in ['wind', 'solar'] %}
select
    '{{ technology }}' as source,
    trim(id_ons) as plant_id,
    cast(date_trunc('month', din_instante) as date) as reference_month,
    coalesce(val_geracaonaorealizadaapurada, 0) / 2 as curtailed_mwh
from {{ source('ons_20261222', technology) }}
{% if not loop.last %}union all{% endif %}
{% endfor %}

"""What each bronze dataset becomes in silver."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Dataset:
    name: str  # bronze dataset
    source: str  # wind | solar
    table: str  # silver table
    columns: dict[str, str]  # ONS column -> silver column
    max_generation_mw: float  # above this a reading is physically impossible


_GROUP = {
    "id_ons": "plant_id",
    "nom_usina": "plant_name",
    "ceg": "ceg",
    "id_subsistema": "subsystem_id",
    "id_estado": "state_id",
    "id_pontoconexao": "connection_point_id",
    "nom_pontoconexao": "connection_point_name",
    "nom_agenteoperador": "operator_name",
    "din_instante": "measured_at",
    "val_geracao": "generation_mw",
    "val_geracaolimitada": "limit_mw",
    "val_disponibilidade": "availability_mw",
    "val_geracaoreferencia": "reference_mw",
    "val_geracaoreferenciafinal": "final_reference_mw",
    "val_geracaonaorealizadaapurada": "curtailed_mw",
    "cod_razaorestricao": "reason_code",
    "cod_origemrestricao": "origin_code",
    "num_minutos_rel": "minutes_rel",
    "num_minutos_cnf": "minutes_cnf",
    "num_minutos_ene": "minutes_ene",
    "num_minutos_restricao": "minutes_restricted",
}


def _unit(resource: str, resource_flag: str) -> dict[str, str]:
    return {
        "id_ons": "plant_id",
        "nom_usina": "plant_name",
        "ceg": "ceg",
        "id_ons_conjuntousina": "group_id",
        "nom_conjuntousina": "group_name",
        "nom_modalidadeoperacao": "operation_mode",
        "id_subsistema": "subsystem_id",
        "id_estado": "state_id",
        "din_instante": "measured_at",
        resource: "resource_value",  # wind speed in m/s or irradiance in W/m2
        resource_flag: "resource_invalid_flag",
        "val_geracaoestimada": "estimated_mw",
        "val_geracaoverificada": "generation_mw",
        "val_geracaoreferenciafinal": "final_reference_mw",
        "nom_origemgeracaoreferencia": "reference_origin",
        "flg_geracaorestrita": "restricted_flag",
    }


DATASETS = {
    d.name: d
    for d in (
        Dataset("restricao_coff_eolica_tm", "wind", "curtailment_halfhour", _GROUP, 2500),
        Dataset("restricao_coff_fotovoltaica_tm", "solar", "curtailment_halfhour", _GROUP, 2500),
        Dataset(
            "restricao_coff_eolica_detail_tm",
            "wind",
            "plant_generation_halfhour",
            _unit("val_ventoverificado", "flg_dadoventoinvalido"),
            1000,
        ),
        Dataset(
            "restricao_coff_fotovoltaica_detail_tm",
            "solar",
            "plant_generation_halfhour",
            _unit("val_irradianciaverificado", "flg_dadoirradianciainvalido"),
            1000,
        ),
    )
}

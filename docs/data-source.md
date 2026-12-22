# Source: ONS open data

Surveyed on 2026-12-22 from the public bucket `ons-aws-prod-opendata` (Creative Commons Attribution).

| Dataset prefix (`dataset/...`) | Months | Parquet files | Rows | Size |
|---|---|---|---|---|
| `restricao_coff_eolica_tm` | 2021-10 to 2026-12 | 63 | 13.7 M | 205 MB |
| `restricao_coff_eolica_detail_tm` | 2021-10 to 2026-12 | 63 | 84.5 M | 647 MB |
| `restricao_coff_fotovoltaica_tm` | 2024-04 to 2026-12 | 33 | 3.3 M | 38 MB |
| `restricao_coff_fotovoltaica_detail_tm` | 2024-04 to 2026-12 | 33 | 22.1 M | 155 MB |
| `usina_conjunto`, `capacidade-geracao` | current snapshot only | 1 each | | < 1 MB |

## Behaviour
- No missing months. Column names and types are the same in every file of each dataset.
- A month is one file that is rewritten in place. On 2026-12-22 the last 30 days showed changes to
  October, November and December 2026. Older months can change too.
- The bucket allows anonymous listing, which returns name, size and ETag in one request per 1,000 objects.
- Large files have multipart ETags. An ETag identifies a version, but it is not always the MD5 of the content.

## Plant-level wind, sampled months (2021-10, 2024-10, 2026-11)
- No duplicated `(id_ons, din_instante)`, no null or negative generation.
- `val_geracaonaorealizadaapurada` is filled exactly on the rows where `val_geracaolimitada` is set.
  The dictionary defines it as reference minus verified generation, floored at zero.
- Half-hours with a limit grew from 1% (2021-10) to 33% (2024-10) and 41% (2026-11).
- Reason codes: `REL` external unavailability, `CNF` reliability, `ENE` energy surplus,
  `PAR` access-opinion restriction (in the dictionary, not seen in the sample).
  Origin codes: `LOC` local, `SIS` system-wide.

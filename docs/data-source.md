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
- On 2026-12-24 the daily update arrived between 12:01 and 12:16, São Paulo time. The first scheduled run, at 12:00,
  found nothing new, so the schedule moved to 15:00.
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

## Full profile (all 192 monthly files, version of 2026-12-22)
| Check | Group level (`_tm`) | Unit level (`_detail_tm`) |
|---|---|---|
| Rows outside the month of the file, off the half-hour grid, or without key | 0 | 0 |
| Repeated `(id_ons, din_instante)` | 0 | 37,106 extra rows in 22 files |
| Limit set without curtailed energy, or the opposite | 0 | not applicable |
| Limit set without a reason code | 62 (solar) | not applicable |
| Negative generation | 46, lowest -1.54 MW | 1,756, lowest -0.88 MW |
| Missing generation | 0 | 74,256 (wind) |
| Impossible generation | 1 (5,378 MW, 2021-12) | up to 27,156 MW, in 5 files |

Repeated rows are of two kinds: identical copies, and copies that disagree in generation or in the group
they belong to. Silver keeps one of the identical copies and quarantines the ones that disagree.

Curtailed energy in the source, in GWh (the sum of average MW, divided by two):

| Year | Wind | Solar |
|---|---|---|
| 2021 (from October) | 27 | |
| 2022 | 400 | |
| 2023 | 3,409 | |
| 2024 (solar from April) | 9,548 | 3,254 |
| 2025 | 26,217 | 11,000 |
| 2026 (to 22 December) | 25,462 | 12,942 |

## The republication of 2026-12-23
On 2026-12-23 ONS replaced all 192 monthly files, back to 2021, with new values and a new schema:
- Unit level: `val_geracaoestimada` became `val_geracaoreferencia`, and availability columns were added.
- Group level: `val_geracaonaorealizadaapuradafinal` (GNRaf) was added. It is the final reference generation
  minus the verified generation. ONS sends that final reference to CCEE to settle constrained-off charges.

Silver loads both versions. The column check stopped the first load of the new files before any write.

The new version has 123,709,924 rows. None was duplicated or quarantined: ONS removed the problems listed
above. Curtailed energy in GWh:

| Year | Wind, 22 Dec version | Wind | Wind, final | Solar, 22 Dec version | Solar | Solar, final |
|---|---|---|---|---|---|---|
| 2021 (from October) | 27 | 23 | 13 | | | |
| 2022 | 400 | 303 | 165 | | | |
| 2023 | 3,409 | 2,816 | 1,654 | | | |
| 2024 (solar from April) | 9,548 | 8,041 | 5,292 | 3,254 | 2,031 | 1,448 |
| 2025 | 26,217 | 22,506 | 18,380 | 11,000 | 6,016 | 5,158 |
| 2026 (December incomplete) | 25,462 | 22,754 | 19,756 | 12,942 | 9,602 | 8,969 |

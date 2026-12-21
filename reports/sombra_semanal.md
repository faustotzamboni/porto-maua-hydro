<!-- gerado_em: 2026-12-21T12:00Z -->
# Sombra: relatório semanal

Gerado em 2026-12-21 12:00 UTC por `python -m src.product.sombra_semanal`, no Actions (`.github/workflows/sombra_semanal.yml`). Não vai ao painel.

Entradas: 215 linhas de `data/archive/log/sombra.jsonl` (branch `archive`) e 275 emissões do livro (`data/product/ledger.jsonl`, branch `previsao`). Última cota observada no livro: 2026-12-21 10:00 UTC.

MAE em cm, sobre os prazos que já venceram e têm cota observada na hora cheia. Em 48 e 72 h, sombra, M1 e persistência são medidos nas mesmas emissões (as que têm M1 no livro). Em 96 e 120 h não há M1: a referência é a persistência. "gfs do cache" são as emissões em que o GFS não atualizou e a sombra usou o cache (idade acima de 1,5 h, ou motivo "sem atualização" nas linhas sem idade). "M1 em reserva" conta as emissões em que o painel publicou uma reserva.

## Últimos 7 dias (hora alvo desde 2026-12-14 12:00 UTC)

| modelo | prazo | n | sombra | viés da sombra | M1 | persistência | M1 em reserva |
|---|---:|---:|---:|---:|---:|---:|---:|
| ecmwf | 48 h | 138 | 215 | -66 | 242 | 303 | 20 |
| ecmwf | 72 h | 143 | 197 | -53 | 253 | 348 | 19 |
| ecmwf | 96 h | 140 | 144 | -26 | sem M1 | 371 | 0 |
| ecmwf | 120 h | 120 | 93 | +28 | sem M1 | 313 | 0 |
| gfs | 48 h | 138 | 196 | -29 | 242 | 303 | 20 |
| gfs | 72 h | 143 | 139 | +68 | 253 | 348 | 19 |
| gfs atualizado | 48 h | 130 | 199 | -27 | 245 | 300 | 20 |
| gfs atualizado | 72 h | 134 | 144 | +68 | 263 | 354 | 18 |
| gfs do cache | 48 h | 8 | 143 | -67 | 194 | 353 | 0 |
| gfs do cache | 72 h | 9 | 77 | +71 | 106 | 258 | 1 |

## Desde a primeira emissão da sombra (2026-12-10 16:00 UTC)

| modelo | prazo | n | sombra | viés da sombra | M1 | persistência | M1 em reserva |
|---|---:|---:|---:|---:|---:|---:|---:|
| ecmwf | 48 h | 178 | 192 | -33 | 204 | 246 | 23 |
| ecmwf | 72 h | 163 | 186 | -34 | 233 | 316 | 21 |
| ecmwf | 96 h | 140 | 144 | -26 | sem M1 | 371 | 0 |
| ecmwf | 120 h | 120 | 93 | +28 | sem M1 | 313 | 0 |
| gfs | 48 h | 178 | 192 | +13 | 204 | 246 | 23 |
| gfs | 72 h | 163 | 154 | +89 | 233 | 316 | 21 |
| gfs atualizado | 48 h | 165 | 197 | +15 | 209 | 248 | 21 |
| gfs atualizado | 72 h | 149 | 159 | +89 | 245 | 329 | 18 |
| gfs do cache | 48 h | 13 | 129 | -10 | 143 | 221 | 2 |
| gfs do cache | 72 h | 14 | 109 | +82 | 97 | 181 | 3 |

## Faixa 600–1000 cm (observada, cota da emissão ou M1), desde o início

| modelo | prazo | n | sombra | viés da sombra | M1 | persistência | M1 em reserva |
|---|---:|---:|---:|---:|---:|---:|---:|
| ecmwf | 48 h | 104 | 251 | -57 | 281 | 350 | 18 |
| ecmwf | 72 h | 121 | 206 | -37 | 273 | 380 | 19 |
| ecmwf | 96 h | 107 | 161 | -35 | sem M1 | 406 | 0 |
| ecmwf | 120 h | 67 | 130 | +25 | sem M1 | 418 | 0 |
| gfs | 48 h | 104 | 225 | -21 | 281 | 350 | 18 |
| gfs | 72 h | 121 | 156 | +89 | 273 | 380 | 19 |
| gfs atualizado | 48 h | 98 | 232 | -20 | 288 | 350 | 18 |
| gfs atualizado | 72 h | 113 | 161 | +89 | 284 | 387 | 18 |
| gfs do cache | 48 h | 6 | 116 | -36 | 165 | 348 | 0 |
| gfs do cache | 72 h | 8 | 85 | +81 | 113 | 288 | 1 |

Amostra pequena e rio baixo não dizem nada sobre a faixa de decisão. A sombra só entra no painel com backtest e decisão registrada no `docs/STATUS.md`.

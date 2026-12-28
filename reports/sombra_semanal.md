<!-- gerado_em: 2026-12-28T12:00Z -->
# Sombra: relatório semanal

Gerado em 2026-12-28 12:00 UTC por `python -m src.product.sombra_semanal`, no Actions (`.github/workflows/sombra_semanal.yml`). Não vai ao painel.

Entradas: 344 linhas de `data/archive/log/sombra.jsonl` (branch `archive`) e 437 emissões do livro (`data/product/ledger.jsonl`, branch `previsao`). Última cota observada no livro: 2026-12-28 10:00 UTC.

MAE em cm, sobre os prazos que já venceram e têm cota observada na hora cheia. Em 48 e 72 h, sombra, M1 e persistência são medidos nas mesmas emissões (as que têm M1 no livro). Em 96 e 120 h não há M1: a referência é a persistência. "gfs do cache" são as emissões em que o GFS não atualizou e a sombra usou o cache (idade acima de 1,5 h, ou motivo "sem atualização" nas linhas sem idade). "M1 em reserva" conta as emissões em que o painel publicou uma reserva.

## Últimos 7 dias (hora alvo desde 2026-12-21 12:00 UTC)

| modelo | prazo | n | sombra | viés da sombra | M1 | persistência | M1 em reserva |
|---|---:|---:|---:|---:|---:|---:|---:|
| ecmwf | 48 h | 120 | 23 | +8 | 30 | 53 | 24 |
| ecmwf | 72 h | 115 | 41 | +25 | 39 | 71 | 22 |
| ecmwf | 96 h | 116 | 55 | +41 | sem M1 | 97 | 0 |
| ecmwf | 120 h | 118 | 75 | +67 | sem M1 | 147 | 0 |
| gfs | 48 h | 122 | 26 | +9 | 30 | 55 | 26 |
| gfs | 72 h | 117 | 37 | +15 | 39 | 73 | 24 |
| gfs atualizado | 48 h | 112 | 27 | +11 | 31 | 52 | 21 |
| gfs atualizado | 72 h | 108 | 38 | +17 | 41 | 70 | 19 |
| gfs do cache | 48 h | 10 | 21 | -11 | 21 | 88 | 5 |
| gfs do cache | 72 h | 9 | 25 | -15 | 16 | 112 | 5 |

## Desde a primeira emissão da sombra (2026-12-10 16:00 UTC)

| modelo | prazo | n | sombra | viés da sombra | M1 | persistência | M1 em reserva |
|---|---:|---:|---:|---:|---:|---:|---:|
| ecmwf | 48 h | 299 | 124 | -16 | 134 | 168 | 48 |
| ecmwf | 72 h | 280 | 125 | -10 | 152 | 213 | 43 |
| ecmwf | 96 h | 258 | 104 | +5 | sem M1 | 246 | 0 |
| ecmwf | 120 h | 240 | 85 | +48 | sem M1 | 232 | 0 |
| gfs | 48 h | 301 | 124 | +11 | 133 | 168 | 50 |
| gfs | 72 h | 282 | 105 | +57 | 151 | 213 | 45 |
| gfs atualizado | 48 h | 278 | 128 | +13 | 137 | 168 | 43 |
| gfs atualizado | 72 h | 259 | 107 | +58 | 158 | 218 | 37 |
| gfs do cache | 48 h | 23 | 82 | -11 | 90 | 163 | 7 |
| gfs do cache | 72 h | 23 | 76 | +44 | 65 | 154 | 8 |

## Faixa 600–1000 cm (observada, cota da emissão ou M1), desde o início

| modelo | prazo | n | sombra | viés da sombra | M1 | persistência | M1 em reserva |
|---|---:|---:|---:|---:|---:|---:|---:|
| ecmwf | 48 h | 104 | 251 | -57 | 281 | 350 | 18 |
| ecmwf | 72 h | 123 | 206 | -33 | 272 | 375 | 19 |
| ecmwf | 96 h | 110 | 159 | -32 | sem M1 | 398 | 0 |
| ecmwf | 120 h | 89 | 128 | +49 | sem M1 | 382 | 0 |
| gfs | 48 h | 104 | 225 | -21 | 281 | 350 | 18 |
| gfs | 72 h | 123 | 155 | +90 | 272 | 375 | 19 |
| gfs atualizado | 48 h | 98 | 232 | -20 | 288 | 350 | 18 |
| gfs atualizado | 72 h | 115 | 160 | +90 | 283 | 381 | 18 |
| gfs do cache | 48 h | 6 | 116 | -36 | 165 | 348 | 0 |
| gfs do cache | 72 h | 8 | 85 | +81 | 113 | 288 | 1 |

Amostra pequena e rio baixo não dizem nada sobre a faixa de decisão. A sombra só entra no painel com backtest e decisão registrada no `docs/STATUS.md`.

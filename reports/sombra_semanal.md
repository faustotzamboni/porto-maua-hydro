<!-- gerado_em: 2026-12-14T12:00Z -->
# Sombra: relatório semanal

Gerado em 2026-12-14 12:00 UTC por `python -m src.product.sombra_semanal`, no Actions (`.github/workflows/sombra_semanal.yml`). Não vai ao painel.

Entradas: 85 linhas de `data/archive/log/sombra.jsonl` (branch `archive`) e 115 emissões do livro (`data/product/ledger.jsonl`, branch `previsao`). Última cota observada no livro: 2026-12-14 10:00 UTC.

MAE em cm, sobre os prazos que já venceram e têm cota observada na hora cheia. Em 48 e 72 h, sombra, M1 e persistência são medidos nas mesmas emissões (as que têm M1 no livro). Em 96 e 120 h não há M1: a referência é a persistência. "gfs do cache" são as emissões em que o GFS não atualizou e a sombra usou o cache (idade acima de 1,5 h, ou motivo "sem atualização" nas linhas sem idade). "M1 em reserva" conta as emissões em que o painel publicou uma reserva.

## Últimos 7 dias (hora alvo desde 2026-12-07 12:00 UTC)

| modelo | prazo | n | sombra | viés da sombra | M1 | persistência | M1 em reserva |
|---|---:|---:|---:|---:|---:|---:|---:|
| ecmwf | 48 h | 38 | 108 | +91 | 67 | 39 | 3 |
| ecmwf | 72 h | 18 | 121 | +105 | 81 | 71 | 2 |
| gfs | 48 h | 38 | 184 | +174 | 67 | 39 | 3 |
| gfs | 72 h | 18 | 256 | +229 | 81 | 71 | 2 |
| gfs atualizado | 48 h | 33 | 195 | +188 | 68 | 43 | 1 |
| gfs atualizado | 72 h | 13 | 290 | +277 | 82 | 82 | 0 |
| gfs do cache | 48 h | 5 | 106 | +80 | 62 | 10 | 2 |
| gfs do cache | 72 h | 5 | 168 | +101 | 80 | 42 | 2 |

## Desde a primeira emissão da sombra (2026-12-10 16:00 UTC)

| modelo | prazo | n | sombra | viés da sombra | M1 | persistência | M1 em reserva |
|---|---:|---:|---:|---:|---:|---:|---:|
| ecmwf | 48 h | 38 | 108 | +91 | 67 | 39 | 3 |
| ecmwf | 72 h | 18 | 121 | +105 | 81 | 71 | 2 |
| gfs | 48 h | 38 | 184 | +174 | 67 | 39 | 3 |
| gfs | 72 h | 18 | 256 | +229 | 81 | 71 | 2 |
| gfs atualizado | 48 h | 33 | 195 | +188 | 68 | 43 | 1 |
| gfs atualizado | 72 h | 13 | 290 | +277 | 82 | 82 | 0 |
| gfs do cache | 48 h | 5 | 106 | +80 | 62 | 10 | 2 |
| gfs do cache | 72 h | 5 | 168 | +101 | 80 | 42 | 2 |

## Faixa 600–1000 cm (observada, cota da emissão ou M1), desde o início

Nenhum par na faixa até agora: o rio ficou abaixo de 600 cm.

Amostra pequena e rio baixo não dizem nada sobre a faixa de decisão. A sombra só entra no painel com backtest e decisão registrada no `docs/STATUS.md`.

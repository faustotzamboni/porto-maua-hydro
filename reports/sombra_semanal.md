<!-- gerado_em: 2026-12-10T18:15Z -->
# Sombra: relatório semanal

Gerado em 2026-12-10 18:15 UTC por `python -m src.product.sombra_semanal`, no Actions (`.github/workflows/sombra_semanal.yml`). Não vai ao painel.

Entradas: 4 linhas de `data/archive/log/sombra.jsonl` (branch `archive`) e 27 emissões do livro (`data/product/ledger.jsonl`, branch `previsao`). Última cota observada no livro: 2026-12-10 17:00 UTC.

MAE em cm, sobre os prazos que já venceram e têm cota observada na hora cheia. Em 48 e 72 h, sombra, M1 e persistência são medidos nas mesmas emissões (as que têm M1 no livro). Em 96 e 120 h não há M1: a referência é a persistência. "gfs do cache" são as emissões em que o GFS não atualizou e a sombra usou o cache (idade acima de 1,5 h, ou motivo "sem atualização" nas linhas sem idade). "M1 em reserva" conta as emissões em que o painel publicou uma reserva.

Nenhum prazo vencido com cota observada ainda.

# Auditoria de 06/12/2026 (Claude)

Hindcast do modelo legado contra baselines nas 3 janelas com régua (mai/2024, set/2026, out–nov/2026).

- `hindcast.py`: persistência, tendência amortecida e o legado, com e sem chuva. Rode a partir desta pasta: `python hindcast.py`.
- `regress.py`: regressão linear, deixando uma cheia de fora. Rode a partir desta pasta: `python regress.py`.
- `rain_w*.json`: chuva horária do Open-Meteo Archive nos pontos de `BASIN_SAMPLE_POINTS` e em Itá.

Os resultados estão resumidos em `docs/STATUS.md`. Use-os como prova de sanidade do backtest da Fase 2.

# Isotônica de P(H ≥ 800) nos folds

Comando: `python -m src.backtest.isotonica`. Emissões com fold até 2025-12-06 23:00 UTC; o holdout não entra. Critério na docstring de `src/backtest/isotonica.py`, commitado antes desta rodada.

Base: P(H ≥ 800) da faixa_conhecida. Candidata: isotônica por prazo, ajustada nos pares aninhados do fold.

| | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Brier faixa_conhecida | 0.0003 | 0.0004 | 0.0006 | 0.0012 | 0.0022 | 0.0034 | 0.0054 | 0.0067 | 0.0082 | 0.0091 |
| Brier isotônica | 0.0003 | 0.0004 | 0.0007 | 0.0013 | 0.0022 | 0.0034 | 0.0054 | 0.0071 | 0.0087 | 0.0099 |
| confiabilidade | 0.000 | 0.105 | 0.076 | 0.076 | 0.114 | 0.131 | 0.074 | 0.145 | 0.187 | 0.299 |
| confiabilidade isotônica | 0.079 | 0.054 | 0.089 | 0.073 | 0.115 | 0.116 | 0.065 | 0.204 | 0.270 | 0.331 |
| eventos | 777 | 771 | 765 | 759 | 758 | 758 | 773 | 111 | 111 | 111 |

Aceite: confiabilidade em 24 h até 0,10 e Brier não pior em cada prazo. Resultado: não passa.

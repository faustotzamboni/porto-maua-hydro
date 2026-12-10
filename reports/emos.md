# EMOS contra a faixa_conhecida

Comando: `python -m src.backtest.emos`. Holdout não aberto. Critério, escrito antes de rodar: cobertura 77-83 nas 10 antecedências, CRPS no máximo 2% pior e confiabilidade em 24 e 48 h não pior.

Não passa.

## Cobertura P10–P90 (%), faixa conhecida na emissão

| | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| faixa_conhecida | 79.4 | 79.2 | 79.6 | 79.3 | 79.2 | 78.3 | 77.3 | 75.9 | 75.3 | 79.2 |
| EMOS | 92.8 | 89.8 | 85.8 | 81.4 | 78.1 | 76.3 | 74.7 | 77.0 | 80.8 | 85.1 |

## CRPS (cm), faixa de decisão

| | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| faixa_conhecida | 1.57 | 3.02 | 5.57 | 11.24 | 20.45 | 32.76 | 64.89 | 79.52 | 90.38 | 94.34 |
| EMOS | 1.74 | 3.30 | 5.82 | 11.46 | 20.74 | 33.22 | 65.68 | 79.43 | 91.65 | 95.03 |

## Confiabilidade de P(H ≥ 800)

| | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| faixa_conhecida | 0.000 | 0.105 | 0.076 | 0.076 | 0.114 | 0.131 | 0.074 | 0.145 | 0.187 | 0.299 |
| EMOS | 0.145 | 0.143 | 0.129 | 0.114 | 0.150 | 0.144 | 0.074 | 0.142 | 0.238 | 0.247 |

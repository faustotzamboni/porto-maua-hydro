# Calibração das faixas nos folds

Comando: `python -m src.backtest.calibracao`. Emissões com fold até 2025-12-06 23:00 UTC; o holdout não entra. Números em `reports/calibracao_numeros.json`. Critério e candidatas: docstring de `src/backtest/calibracao.py`.

Produto: M1 de 1 a 36 h (todas as emissões com fold) e M1 + ECMWF de 48 a 72 h (desde 2024-02-06). Agregado sem a cheia de mai/2024.

Sanidade: a candidata `atual` refaz os quantis gravados pela escada (`data/processed/backtest/fase4`). Maior diferença, em cm: 1 h 0.0, 3 h 0.0, 6 h 0.0, 12 h 0.0, 18 h 0.0, 24 h 0.0, 36 h 0.0, 48 h 0.0, 60 h 0.0, 72 h 0.0.

## Cobertura P10–P90 (%), faixa conhecida na emissão (alvo do aceite: 77–83)

| candidata | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| atual | 79.5 | 79.4 | 79.4 | 78.3 | 78.8 | 77.7 | 76.8 | 72.4 | 77.6 | 82.0 |
| faixa_cota | 79.1 | 78.0 | 77.9 | 78.4 | 77.6 | 76.3 | 76.0 | 70.2 | 80.0 | 82.7 |
| faixa_conhecida | 79.4 | 79.2 | 79.6 | 79.3 | 79.2 | 78.3 | 77.3 | 75.9 | 75.3 | 79.2 |

n da faixa conhecida (atual): 1 h 2046, 3 h 2104, 6 h 2184, 12 h 2362, 18 h 2530, 24 h 2635, 36 h 2742, 48 h 1021, 60 h 998, 72 h 908.

## P5–P95 (%), faixa conhecida na emissão

| candidata | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| atual | 90.3 | 90.4 | 90.5 | 90.0 | 89.0 | 89.0 | 87.8 | 83.8 | 86.5 | 86.5 |
| faixa_cota | 89.7 | 89.5 | 89.5 | 88.5 | 87.8 | 88.1 | 88.4 | 81.2 | 88.4 | 87.4 |
| faixa_conhecida | 90.5 | 90.3 | 90.8 | 90.0 | 90.1 | 89.1 | 86.9 | 89.0 | 89.2 | 89.2 |

## Cobertura P10–P90 (%), faixa do scorecard (inclui as emissões que só a cota observada pôs na faixa)

| candidata | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| atual | 79.2 | 79.0 | 78.5 | 76.8 | 76.3 | 74.6 | 71.0 | 64.6 | 66.5 | 68.6 |
| faixa_cota | 78.9 | 77.6 | 77.1 | 76.9 | 75.3 | 73.1 | 70.4 | 63.3 | 70.0 | 70.2 |
| faixa_conhecida | 79.2 | 78.7 | 78.7 | 77.8 | 76.6 | 75.1 | 71.4 | 67.4 | 65.1 | 66.6 |

## CRPS (cm), faixa de decisão

| candidata | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| atual | 1.6 | 3.0 | 5.6 | 11.4 | 20.6 | 32.6 | 64.1 | 80.1 | 89.2 | 93.4 |
| faixa_cota | 1.6 | 3.0 | 5.6 | 11.4 | 20.6 | 32.7 | 63.7 | 81.0 | 87.7 | 93.3 |
| faixa_conhecida | 1.6 | 3.0 | 5.6 | 11.2 | 20.4 | 32.8 | 64.9 | 79.5 | 90.4 | 94.3 |

## Confiabilidade de P(H ≥ 800): média de |freq. observada − prob. média|, bins com n ≥ 10 fora do 0,0–0,1

| candidata | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| atual | 0.000 | 0.111 | 0.065 | 0.095 | 0.123 | 0.148 | 0.056 | 0.196 | 0.178 | 0.388 |
| faixa_cota | 0.000 | 0.111 | 0.065 | 0.074 | 0.129 | 0.128 | 0.054 | 0.198 | 0.161 | 0.389 |
| faixa_conhecida | 0.000 | 0.105 | 0.076 | 0.076 | 0.114 | 0.131 | 0.074 | 0.145 | 0.187 | 0.299 |

## Cobertura P10–P90 (%) na cheia de mai/2024, relatada à parte

| candidata | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| atual | 86.4 | 91.0 | 91.9 | 93.4 | 90.2 | 92.4 | 92.5 | 84.9 | 75.3 | 71.4 |
| faixa_cota | 86.9 | 90.5 | 92.9 | 92.0 | 90.2 | 92.0 | 92.5 | 82.2 | 73.9 | 71.4 |
| faixa_conhecida | 86.4 | 88.0 | 91.4 | 93.8 | 88.6 | 91.2 | 92.5 | 87.3 | 75.6 | 70.5 |

## Pior fold na faixa conhecida (cobertura %, n)

| candidata | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| atual | 56 (ano_2020, 57) | 57 (ano_2020, 58) | 65 (ano_2020, 60) | 54 (ano_2025, 302) | 60 (ano_2025, 333) | 60 (ano_2025, 348) | 57 (ano_2020, 72) | 69 (ano_2025, 382) | 68 (ano_2025, 372) | 73 (ano_2025, 349) |
| faixa_cota | 58 (ano_2020, 57) | 57 (ano_2020, 58) | 65 (ano_2020, 60) | 55 (ano_2025, 302) | 61 (ano_2025, 333) | 61 (ano_2025, 348) | 61 (ano_2020, 72) | 65 (ano_2025, 382) | 72 (ano_2025, 372) | 72 (ano_2025, 349) |
| faixa_conhecida | 58 (ano_2020, 57) | 59 (ano_2020, 58) | 68 (ano_2020, 60) | 60 (ano_2025, 302) | 65 (ano_2025, 333) | 67 (ano_2025, 348) | 67 (ano_2020, 72) | 72 (ano_2025, 382) | 70 (ano_2025, 372) | 68 (ano_2025, 349) |

## Decisão

- atual: não passa. Desvio máximo de 80%: 7.6 pontos. cobertura fora de 77–83 em 36 h, 48 h.
- faixa_cota: não passa. Desvio máximo de 80%: 9.8 pontos. cobertura fora de 77–83 em 24 h, 36 h, 48 h.
- faixa_conhecida: não passa. Desvio máximo de 80%: 4.7 pontos. cobertura fora de 77–83 em 48 h, 60 h.

Escolhida: nenhuma; o painel não muda.

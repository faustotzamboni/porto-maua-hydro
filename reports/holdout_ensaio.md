# Ensaio do holdout (12 meses antes do holdout; não é o holdout)

Gerado em 2026-12-08 04:34 UTC por `python -m src.backtest.holdout --ensaio`. Horas em UTC.

- Emissões de teste: 7782, de 2024-12-07 00h a 2025-12-06 23h.
- 'M1 congelado (produto)': M1 até 36 h e M1 + chuva prevista ECMWF em 48 h, 60 h, 72 h; regra de cheia em nenhuma antecedência (gatilho em 44 emissões de teste).
- Faixa de decisão: obs, cota publicada ou previsão de algum método entre 600 e 1000 cm.
- Faixas dos baselines: erro empírico no treino. Do produto: conformal com as previsões fora da amostra do treino.

## Aceite (pré-registrado em docs/STATUS.md)

| critério | resultado | onde falha |
|---|---|---|
| MAE na faixa < persistência | passa |  |
| MAE na faixa < tendência amortecida | passa |  |
| CRPS na faixa < persistência | passa |  |
| CRPS na faixa < tendência amortecida | passa |  |
| MAE na faixa < propagação da Foz | passa |  |
| cobertura P10-P90 em 75-85% na faixa conhecida na emissão | falha | 1 h (68.0), 3 h (67.0), 6 h (62.0), 12 h (50.0), 18 h (54.0), 24 h (55.0), 36 h (69.0), 48 h (65.0), 60 h (62.0), 72 h (70.0) |
| BSS de P(H >= 800) x climatologia > 0 em 24 e 48 h | passa |  |
| confiabilidade: \|freq. observada − prob. média\| médio nos bins com n >= 10, fora do 0,0-0,1, <= 0.10 em 24 e 48 h | falha | 24 h (0.12), 48 h (0.10) |

## MAE (cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 27 | 46 | 71 | 113 | 144 | 171 | 213 | 224 | 230 | 232 |
| tendência amortecida | 10 | 20 | 37 | 78 | 113 | 149 | 209 | 234 | 257 | 264 |
| propagação da Foz | 22 | 34 | 51 | 78 | 99 | 113 | 175 | 206 | 232 | 237 |
| legado (produção, sem chuva) | 89 | 125 | 158 | 174 | 183 | 193 | 202 | 202 | 215 | 222 |
| M1 congelado (produto) | 3 | 5 | 10 | 19 | 32 | 51 | 100 | 116 | 137 | 140 |
| n (pares) | 315 | 332 | 355 | 404 | 475 | 514 | 553 | 651 | 636 | 665 |

## MAE (cm), todas as emissões

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 7 | 12 | 18 | 26 | 32 | 37 | 49 | 55 | 61 | 63 |
| tendência amortecida | 5 | 10 | 17 | 29 | 36 | 41 | 57 | 63 | 72 | 73 |
| propagação da Foz | 7 | 11 | 15 | 22 | 26 | 29 | 42 | 52 | 58 | 63 |
| legado (produção, sem chuva) | 21 | 30 | 40 | 48 | 48 | 50 | 52 | 54 | 57 | 64 |
| M1 congelado (produto) | 2 | 3 | 5 | 8 | 12 | 18 | 29 | 37 | 43 | 48 |
| n (pares) | 7350 | 7205 | 7043 | 6967 | 7207 | 7233 | 6893 | 7153 | 6825 | 7105 |

## Viés (previsão − obs, cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | -2 | -3 | -6 | -10 | -12 | -17 | -30 | -25 | -20 | -3 |
| tendência amortecida | 3 | 6 | 9 | 14 | 19 | 16 | 5 | 13 | 16 | 33 |
| propagação da Foz | -1 | -2 | -3 | -6 | -8 | -3 | -11 | -11 | -8 | 3 |
| legado (produção, sem chuva) | -83 | -118 | -151 | -166 | -173 | -183 | -189 | -169 | -157 | -138 |
| M1 congelado (produto) | 0 | 1 | 0 | 0 | -3 | -10 | -29 | -17 | -11 | -15 |
| n (pares) | 315 | 332 | 355 | 404 | 475 | 514 | 553 | 651 | 636 | 665 |

## CRPS (cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 12 | 21 | 36 | 67 | 90 | 112 | 148 | 151 | 155 | 152 |
| tendência amortecida | 7 | 14 | 27 | 57 | 81 | 105 | 142 | 153 | 161 | 161 |
| propagação da Foz | 11 | 18 | 30 | 51 | 67 | 78 | 124 | 142 | 158 | 157 |
| legado (produção, sem chuva) | 39 | 55 | 72 | 88 | 106 | 127 | 152 | 159 | 170 | 172 |
| M1 congelado (produto) | 2 | 4 | 7 | 14 | 24 | 38 | 75 | 83 | 98 | 100 |
| n (pares) | 315 | 332 | 355 | 404 | 475 | 514 | 553 | 651 | 636 | 665 |

## Cobertura P10-P90 (%), faixa conhecida na emissão (critério; alvo 75-85)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 68 | 65 | 58 | 56 | 60 | 64 | 68 | 78 | 79 | 87 |
| tendência amortecida | 70 | 71 | 69 | 63 | 61 | 58 | 65 | 76 | 75 | 74 |
| propagação da Foz | 61 | 59 | 56 | 59 | 59 | 54 | 54 | 65 | 66 | 57 |
| legado (produção, sem chuva) | 53 | 54 | 57 | 69 | 74 | 73 | 72 | 70 | 72 | 67 |
| M1 congelado (produto) | 68 | 67 | 62 | 50 | 54 | 55 | 69 | 65 | 62 | 70 |
| n (M1 congelado (produto)) | 294 | 299 | 314 | 347 | 382 | 400 | 398 | 461 | 459 | 434 |

Ao lado, na faixa de decisão (inclui as emissões que só a cota observada pôs na faixa):

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 67 | 64 | 54 | 46 | 44 | 45 | 43 | 50 | 52 | 57 |
| tendência amortecida | 69 | 68 | 65 | 52 | 49 | 45 | 46 | 53 | 53 | 52 |
| propagação da Foz | 60 | 57 | 53 | 52 | 48 | 45 | 39 | 44 | 46 | 43 |
| legado (produção, sem chuva) | 51 | 50 | 50 | 57 | 57 | 53 | 48 | 47 | 47 | 44 |
| M1 congelado (produto) | 69 | 65 | 59 | 50 | 55 | 54 | 63 | 66 | 58 | 64 |
| n (pares) | 315 | 332 | 355 | 404 | 475 | 514 | 553 | 651 | 636 | 665 |

P5-P95 (%), faixa conhecida na emissão (alvo 85-95):

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 81 | 81 | 77 | 76 | 75 | 79 | 80 | 91 | 94 | 96 |
| tendência amortecida | 78 | 78 | 77 | 80 | 80 | 79 | 78 | 81 | 84 | 82 |
| propagação da Foz | 73 | 72 | 71 | 69 | 71 | 66 | 65 | 76 | 72 | 76 |
| legado (produção, sem chuva) | 73 | 75 | 80 | 81 | 83 | 86 | 87 | 83 | 83 | 80 |
| M1 congelado (produto) | 80 | 80 | 72 | 69 | 73 | 71 | 80 | 74 | 77 | 75 |
| n (M1 congelado (produto)) | 294 | 299 | 314 | 347 | 382 | 400 | 398 | 461 | 459 | 434 |

## Decisão P(H >= 800 cm), todas as emissões

Climatologia = frequência de H >= 800 no treino. POD/FAR com aviso quando P >= 0,5.

| método | antecedência | eventos obs. | Brier | BSS x climatologia | BSS x persistência | POD | FAR |
|---|---|---|---|---|---|---|---|
| persistência | 12 h | 61 | 0.0052 | 0.41 | 0.13 | 0.7 | 0.45 |
| persistência | 24 h | 61 | 0.0072 | 0.16 | 0.21 | 0.49 | 0.55 |
| persistência | 48 h | 68 | 0.0104 | -0.09 | 0.25 | 0.22 | 0.63 |
| persistência | 72 h | 64 | 0.0111 | -0.22 | 0.41 | 0 | 1 |
| tendência amortecida | 12 h | 61 | 0.005 | 0.44 | 0.17 | 0.72 | 0.43 |
| tendência amortecida | 24 h | 61 | 0.0071 | 0.17 | 0.22 | 0.56 | 0.48 |
| tendência amortecida | 48 h | 68 | 0.0099 | -0.03 | 0.28 | 0.34 | 0.59 |
| tendência amortecida | 72 h | 64 | 0.0121 | -0.33 | 0.35 | 0 | 1 |
| propagação da Foz | 12 h | 61 | 0.0048 | 0.46 | 0.21 | 0.75 | 0.38 |
| propagação da Foz | 24 h | 61 | 0.0057 | 0.34 | 0.38 | 0.59 | 0.36 |
| propagação da Foz | 48 h | 68 | 0.0088 | 0.09 | 0.37 | 0.37 | 0.46 |
| propagação da Foz | 72 h | 64 | 0.0121 | -0.32 | 0.35 | 0 | 1 |
| legado (produção, sem chuva) | 12 h | 61 | 0.0032 | 0.64 | 0.47 | 0.52 | 0 |
| legado (produção, sem chuva) | 24 h | 61 | 0.0046 | 0.46 | 0.49 | 0.43 | 0 |
| legado (produção, sem chuva) | 48 h | 68 | 0.0066 | 0.31 | 0.52 | 0.35 | 0.11 |
| legado (produção, sem chuva) | 72 h | 64 | 0.0098 | -0.08 | 0.47 | 0 | 1 |
| M1 congelado (produto) | 12 h | 61 | 0.0017 | 0.81 | 0.72 | 0.93 | 0.15 |
| M1 congelado (produto) | 24 h | 61 | 0.0039 | 0.55 | 0.57 | 0.66 | 0.25 |
| M1 congelado (produto) | 48 h | 68 | 0.0066 | 0.31 | 0.52 | 0.38 | 0.33 |
| M1 congelado (produto) | 72 h | 64 | 0.0094 | -0.03 | 0.5 | 0.11 | 0.81 |

## Decisão P(H >= 720 cm), todas as emissões

| método | antecedência | eventos obs. | Brier | BSS x climatologia | BSS x persistência | POD | FAR |
|---|---|---|---|---|---|---|---|
| persistência | 12 h | 139 | 0.0092 | 0.54 | 0.5 | 0.67 | 0.3 |
| persistência | 24 h | 143 | 0.0164 | 0.16 | 0.42 | 0.31 | 0.62 |
| persistência | 48 h | 151 | 0.0216 | -0.04 | 0.36 | 0.17 | 0.63 |
| persistência | 72 h | 129 | 0.0193 | -0.07 | 0.4 | 0 | 1 |
| tendência amortecida | 12 h | 139 | 0.008 | 0.59 | 0.57 | 0.72 | 0.3 |
| tendência amortecida | 24 h | 143 | 0.0156 | 0.2 | 0.45 | 0.4 | 0.55 |
| tendência amortecida | 48 h | 151 | 0.0217 | -0.04 | 0.35 | 0.21 | 0.61 |
| tendência amortecida | 72 h | 129 | 0.0204 | -0.13 | 0.36 | 0.04 | 0.91 |
| propagação da Foz | 12 h | 139 | 0.0072 | 0.63 | 0.61 | 0.73 | 0.21 |
| propagação da Foz | 24 h | 143 | 0.0119 | 0.39 | 0.58 | 0.56 | 0.35 |
| propagação da Foz | 48 h | 151 | 0.0214 | -0.03 | 0.36 | 0.21 | 0.6 |
| propagação da Foz | 72 h | 129 | 0.0199 | -0.1 | 0.38 | 0.05 | 0.83 |
| legado (produção, sem chuva) | 12 h | 139 | 0.0094 | 0.52 | 0.49 | 0.34 | 0.18 |
| legado (produção, sem chuva) | 24 h | 143 | 0.0136 | 0.3 | 0.52 | 0.25 | 0.29 |
| legado (produção, sem chuva) | 48 h | 151 | 0.0173 | 0.17 | 0.48 | 0.21 | 0.11 |
| legado (produção, sem chuva) | 72 h | 129 | 0.0182 | -0.01 | 0.43 | 0.05 | 0.68 |
| M1 congelado (produto) | 12 h | 139 | 0.0028 | 0.86 | 0.85 | 0.91 | 0.09 |
| M1 congelado (produto) | 24 h | 143 | 0.007 | 0.64 | 0.75 | 0.73 | 0.21 |
| M1 congelado (produto) | 48 h | 151 | 0.0146 | 0.3 | 0.56 | 0.26 | 0.41 |
| M1 congelado (produto) | 72 h | 129 | 0.0162 | 0.1 | 0.49 | 0.13 | 0.67 |

## Diagramas de confiabilidade, P(H >= 800 cm)

![confiabilidade_holdout_ensaio_800_24h](figuras/confiabilidade_holdout_ensaio_800_24h.png)
![confiabilidade_holdout_ensaio_800_48h](figuras/confiabilidade_holdout_ensaio_800_48h.png)

**M1 congelado (produto), 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 7100 | 0.001 | 0.002 |
| 0.1-0.2 | 37 | 0.154 | 0.081 |
| 0.2-0.3 | 18 | 0.245 | 0.167 |
| 0.3-0.4 | 16 | 0.367 | 0.062 |
| 0.4-0.5 | 9 | 0.443 | 0.222 |
| 0.5-0.6 | 4 | 0.547 | 0 |
| 0.6-0.7 | 4 | 0.659 | 0.25 |
| 0.7-0.8 | 4 | 0.738 | 0 |
| 0.8-0.9 | 2 | 0.851 | 0.5 |
| 0.9-1.0 | 39 | 0.992 | 0.974 |

**M1 congelado (produto), 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 6883 | 0.002 | 0.001 |
| 0.1-0.2 | 146 | 0.143 | 0.178 |
| 0.2-0.3 | 62 | 0.239 | 0.081 |
| 0.3-0.4 | 19 | 0.356 | 0.263 |
| 0.4-0.5 | 4 | 0.432 | 0.25 |
| 0.5-0.6 | 2 | 0.52 | 0 |
| 0.6-0.7 | 2 | 0.642 | 0 |
| 0.7-0.8 | 2 | 0.769 | 0 |
| 0.8-0.9 | 3 | 0.869 | 0 |
| 0.9-1.0 | 30 | 0.984 | 0.867 |

## Pico por evento >= 800 cm (erro de altura e de hora do maior valor previsto com hora válida no evento ± 24 h)

| evento (pico UTC) | pico obs (cm) | persistência 24 h | tendência amortecida 24 h | propagação da Foz 24 h | legado (produção, sem chuva) 24 h | M1 congelado (produto) 24 h | persistência 48 h | tendência amortecida 48 h | propagação da Foz 48 h | legado (produção, sem chuva) 48 h | M1 congelado (produto) 48 h |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-12-09 09h | 803 | +0 cm, +26 h | +263 cm, +19 h | -55 cm, +26 h | -405 cm, +19 h | -35 cm, +15 h | -336 cm, +26 h | -243 cm, +22 h | -272 cm, +26 h | -387 cm, +26 h | -50 cm, +13 h |
| 2025-06-24 19h | 801 | +0 cm, +26 h | +108 cm, +19 h | +6 cm, +15 h | -241 cm, +17 h | +35 cm, +6 h | -26 cm, -21 h | +82 cm, -24 h | -66 cm, +26 h | -233 cm, +26 h | -95 cm, +26 h |
| 2025-07-01 01h | 1203 | +0 cm, +26 h | +123 cm, +14 h | +69 cm, +6 h | -253 cm, +10 h | +85 cm, +2 h | +0 cm, +50 h | +162 cm, +35 h | +118 cm, +30 h | -230 cm, +33 h | -90 cm, +24 h |

## Subidas inesperadas: cota abaixo de 600 cm na emissão e rio >= 800 cm depois

P(H >= 800) que o 'M1 congelado (produto)' deu nessas emissões.

| antecedência | emissões | eventos | P mediana | P >= 0,5 |
|---|---|---|---|---|
| 24 h | 20 | 3 | 0.06 | 0% |
| 36 h | 32 | 3 | 0.09 | 3% |
| 48 h | 39 | 2 | 0.15 | 0% |
| 60 h | 41 | 1 | 0.16 | 2% |
| 72 h | 53 | 1 | 0.17 | 0% |

Por evento (emissões: P mediana / P máxima):

| evento (pico UTC) | pico obs (cm) | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|
| 2024-12-09 09h | 803 | 4: 0.05 / 0.11 | 4: 0.20 / 0.20 | 4: 0.23 / 0.30 |  |  |
| 2025-06-24 19h | 801 | 3: 0.28 / 0.44 | 3: 0.12 / 0.14 |  |  |  |
| 2025-07-01 01h | 1203 | 13: 0.05 / 0.34 | 25: 0.04 / 0.50 | 35: 0.14 / 0.46 | 41: 0.16 / 0.51 | 53: 0.17 / 0.32 |

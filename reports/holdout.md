# Holdout final da Fase 4 (aberto uma única vez)

Gerado em 2026-12-08 04:38 UTC por `python -m src.backtest.holdout`. Horas em UTC.

- Emissões de teste: 8741, de 2025-12-07 00h a 2026-12-06 23h.
- 'M1 congelado (produto)': M1 até 36 h e M1 + chuva prevista ECMWF em 48 h, 60 h, 72 h; regra de cheia em nenhuma antecedência (gatilho em 227 emissões de teste).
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
| cobertura P10-P90 em 75-85% na faixa conhecida na emissão | falha | 36 h (73.0), 48 h (72.0), 60 h (70.0), 72 h (74.0) |
| BSS de P(H >= 800) x climatologia > 0 em 24 e 48 h | passa |  |
| confiabilidade: \|freq. observada − prob. média\| médio nos bins com n >= 10, fora do 0,0-0,1, <= 0.10 em 24 e 48 h | falha | 24 h (0.13), 48 h (0.10) |

## MAE (cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 21 | 34 | 55 | 93 | 126 | 153 | 194 | 219 | 233 | 247 |
| tendência amortecida | 7 | 14 | 28 | 60 | 95 | 128 | 180 | 217 | 237 | 252 |
| propagação da Foz | 17 | 25 | 36 | 54 | 70 | 83 | 134 | 180 | 209 | 227 |
| legado (produção, sem chuva) | 54 | 76 | 95 | 112 | 126 | 137 | 154 | 178 | 197 | 214 |
| M1 congelado (produto) | 3 | 5 | 9 | 19 | 30 | 43 | 84 | 110 | 130 | 137 |
| n (pares) | 1329 | 1378 | 1429 | 1547 | 1657 | 1768 | 1925 | 2049 | 2160 | 2254 |

## MAE (cm), todas as emissões

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 9 | 15 | 23 | 37 | 47 | 58 | 76 | 88 | 100 | 108 |
| tendência amortecida | 5 | 10 | 18 | 33 | 45 | 55 | 78 | 92 | 107 | 114 |
| propagação da Foz | 8 | 12 | 18 | 26 | 32 | 37 | 55 | 75 | 90 | 101 |
| legado (produção, sem chuva) | 26 | 38 | 49 | 58 | 60 | 65 | 71 | 82 | 93 | 106 |
| M1 congelado (produto) | 2 | 3 | 6 | 11 | 15 | 21 | 37 | 52 | 62 | 69 |
| n (pares) | 8715 | 8711 | 8705 | 8693 | 8685 | 8679 | 8667 | 8655 | 8644 | 8633 |

## Viés (previsão − obs, cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | -0 | -1 | -2 | -5 | -9 | -12 | -14 | -7 | 3 | 11 |
| tendência amortecida | 2 | 3 | 5 | 7 | 8 | 5 | 6 | 13 | 22 | 29 |
| propagação da Foz | -0 | -1 | -3 | -6 | -6 | -2 | 1 | 2 | 9 | 13 |
| legado (produção, sem chuva) | -44 | -61 | -76 | -92 | -102 | -109 | -110 | -98 | -83 | -71 |
| M1 congelado (produto) | 0 | 0 | 0 | -2 | -4 | -10 | -27 | -26 | -33 | -32 |
| n (pares) | 1329 | 1378 | 1429 | 1547 | 1657 | 1768 | 1925 | 2049 | 2160 | 2254 |

## CRPS (cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 9 | 16 | 28 | 53 | 77 | 98 | 128 | 143 | 149 | 154 |
| tendência amortecida | 5 | 10 | 20 | 43 | 68 | 90 | 122 | 140 | 148 | 154 |
| propagação da Foz | 8 | 14 | 21 | 35 | 48 | 61 | 97 | 126 | 141 | 148 |
| legado (produção, sem chuva) | 32 | 45 | 57 | 70 | 85 | 99 | 121 | 142 | 157 | 166 |
| M1 congelado (produto) | 2 | 4 | 7 | 15 | 23 | 33 | 65 | 80 | 92 | 99 |
| n (pares) | 1329 | 1378 | 1429 | 1547 | 1657 | 1768 | 1925 | 2049 | 2160 | 2254 |

## Cobertura P10-P90 (%), faixa conhecida na emissão (critério; alvo 75-85)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 84 | 84 | 84 | 84 | 82 | 78 | 76 | 74 | 77 | 81 |
| tendência amortecida | 79 | 79 | 80 | 79 | 77 | 74 | 72 | 70 | 73 | 77 |
| propagação da Foz | 80 | 78 | 79 | 77 | 76 | 69 | 69 | 69 | 67 | 68 |
| legado (produção, sem chuva) | 64 | 64 | 64 | 62 | 61 | 63 | 65 | 63 | 62 | 59 |
| M1 congelado (produto) | 77 | 76 | 76 | 76 | 77 | 76 | 73 | 72 | 70 | 74 |
| n (M1 congelado (produto)) | 1254 | 1281 | 1324 | 1404 | 1451 | 1503 | 1532 | 1595 | 1596 | 1566 |

Ao lado, na faixa de decisão (inclui as emissões que só a cota observada pôs na faixa):

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 82 | 79 | 76 | 73 | 68 | 63 | 59 | 53 | 54 | 55 |
| tendência amortecida | 78 | 77 | 75 | 71 | 66 | 62 | 57 | 54 | 54 | 56 |
| propagação da Foz | 78 | 75 | 75 | 73 | 70 | 64 | 60 | 55 | 52 | 51 |
| legado (produção, sem chuva) | 64 | 63 | 63 | 60 | 56 | 56 | 55 | 51 | 48 | 46 |
| M1 congelado (produto) | 77 | 75 | 74 | 74 | 75 | 75 | 67 | 67 | 63 | 65 |
| n (pares) | 1329 | 1378 | 1429 | 1547 | 1657 | 1768 | 1925 | 2049 | 2160 | 2254 |

P5-P95 (%), faixa conhecida na emissão (alvo 85-95):

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 91 | 90 | 90 | 90 | 90 | 89 | 85 | 84 | 87 | 87 |
| tendência amortecida | 90 | 90 | 89 | 89 | 88 | 85 | 83 | 86 | 87 | 87 |
| propagação da Foz | 90 | 90 | 88 | 88 | 85 | 83 | 78 | 80 | 81 | 81 |
| legado (produção, sem chuva) | 78 | 78 | 78 | 75 | 73 | 74 | 76 | 77 | 74 | 72 |
| M1 congelado (produto) | 86 | 86 | 83 | 85 | 87 | 88 | 84 | 84 | 83 | 84 |
| n (M1 congelado (produto)) | 1254 | 1281 | 1324 | 1404 | 1451 | 1503 | 1532 | 1595 | 1596 | 1566 |

## Decisão P(H >= 800 cm), todas as emissões

Climatologia = frequência de H >= 800 no treino. POD/FAR com aviso quando P >= 0,5.

| método | antecedência | eventos obs. | Brier | BSS x climatologia | BSS x persistência | POD | FAR |
|---|---|---|---|---|---|---|---|
| persistência | 12 h | 442 | 0.016 | 0.67 | 0.43 | 0.75 | 0.23 |
| persistência | 24 h | 442 | 0.0307 | 0.38 | 0.38 | 0.5 | 0.36 |
| persistência | 48 h | 443 | 0.0511 | -0.03 | 0.39 | 0.07 | 0.81 |
| persistência | 72 h | 443 | 0.0524 | -0.06 | 0.43 | 0.02 | 0.84 |
| tendência amortecida | 12 h | 442 | 0.012 | 0.76 | 0.58 | 0.83 | 0.13 |
| tendência amortecida | 24 h | 442 | 0.0271 | 0.45 | 0.45 | 0.59 | 0.28 |
| tendência amortecida | 48 h | 443 | 0.0496 | -0 | 0.41 | 0.17 | 0.65 |
| tendência amortecida | 72 h | 443 | 0.0556 | -0.12 | 0.39 | 0.06 | 0.84 |
| propagação da Foz | 12 h | 442 | 0.0131 | 0.73 | 0.54 | 0.83 | 0.16 |
| propagação da Foz | 24 h | 442 | 0.0215 | 0.56 | 0.56 | 0.77 | 0.29 |
| propagação da Foz | 48 h | 443 | 0.0427 | 0.14 | 0.49 | 0.25 | 0.51 |
| propagação da Foz | 72 h | 443 | 0.0534 | -0.08 | 0.41 | 0.07 | 0.76 |
| legado (produção, sem chuva) | 12 h | 442 | 0.0173 | 0.65 | 0.39 | 0.77 | 0.22 |
| legado (produção, sem chuva) | 24 h | 442 | 0.0244 | 0.5 | 0.51 | 0.64 | 0.27 |
| legado (produção, sem chuva) | 48 h | 443 | 0.0401 | 0.19 | 0.52 | 0.37 | 0.44 |
| legado (produção, sem chuva) | 72 h | 443 | 0.0554 | -0.12 | 0.39 | 0.15 | 0.74 |
| M1 congelado (produto) | 12 h | 442 | 0.0054 | 0.89 | 0.81 | 0.95 | 0.08 |
| M1 congelado (produto) | 24 h | 442 | 0.0107 | 0.78 | 0.78 | 0.87 | 0.14 |
| M1 congelado (produto) | 48 h | 443 | 0.033 | 0.33 | 0.61 | 0.37 | 0.44 |
| M1 congelado (produto) | 72 h | 443 | 0.0469 | 0.05 | 0.49 | 0.05 | 0.83 |

## Decisão P(H >= 720 cm), todas as emissões

| método | antecedência | eventos obs. | Brier | BSS x climatologia | BSS x persistência | POD | FAR |
|---|---|---|---|---|---|---|---|
| persistência | 12 h | 735 | 0.0189 | 0.76 | 0.55 | 0.83 | 0.12 |
| persistência | 24 h | 735 | 0.0404 | 0.5 | 0.46 | 0.59 | 0.24 |
| persistência | 48 h | 736 | 0.0767 | 0.05 | 0.37 | 0.16 | 0.65 |
| persistência | 72 h | 736 | 0.0855 | -0.06 | 0.38 | 0.04 | 0.85 |
| tendência amortecida | 12 h | 735 | 0.0164 | 0.8 | 0.61 | 0.83 | 0.09 |
| tendência amortecida | 24 h | 735 | 0.0372 | 0.54 | 0.5 | 0.59 | 0.23 |
| tendência amortecida | 48 h | 736 | 0.0721 | 0.11 | 0.41 | 0.21 | 0.56 |
| tendência amortecida | 72 h | 736 | 0.0884 | -0.09 | 0.36 | 0.06 | 0.85 |
| propagação da Foz | 12 h | 735 | 0.0135 | 0.83 | 0.68 | 0.88 | 0.09 |
| propagação da Foz | 24 h | 735 | 0.0251 | 0.69 | 0.66 | 0.78 | 0.15 |
| propagação da Foz | 48 h | 736 | 0.0649 | 0.2 | 0.47 | 0.34 | 0.46 |
| propagação da Foz | 72 h | 736 | 0.0824 | -0.02 | 0.4 | 0.13 | 0.67 |
| legado (produção, sem chuva) | 12 h | 735 | 0.028 | 0.65 | 0.33 | 0.69 | 0.16 |
| legado (produção, sem chuva) | 24 h | 735 | 0.0374 | 0.53 | 0.5 | 0.57 | 0.18 |
| legado (produção, sem chuva) | 48 h | 736 | 0.065 | 0.19 | 0.47 | 0.37 | 0.4 |
| legado (produção, sem chuva) | 72 h | 736 | 0.0861 | -0.06 | 0.38 | 0.17 | 0.66 |
| M1 congelado (produto) | 12 h | 735 | 0.0057 | 0.93 | 0.86 | 0.95 | 0.03 |
| M1 congelado (produto) | 24 h | 735 | 0.0138 | 0.83 | 0.81 | 0.85 | 0.07 |
| M1 congelado (produto) | 48 h | 736 | 0.0431 | 0.47 | 0.65 | 0.52 | 0.32 |
| M1 congelado (produto) | 72 h | 736 | 0.0651 | 0.2 | 0.53 | 0.21 | 0.54 |

## Diagramas de confiabilidade, P(H >= 800 cm)

![confiabilidade_holdout_800_24h](figuras/confiabilidade_holdout_800_24h.png)
![confiabilidade_holdout_800_48h](figuras/confiabilidade_holdout_800_48h.png)

**M1 congelado (produto), 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 8027 | 0.002 | 0.003 |
| 0.1-0.2 | 89 | 0.138 | 0.112 |
| 0.2-0.3 | 42 | 0.241 | 0.19 |
| 0.3-0.4 | 34 | 0.349 | 0.088 |
| 0.4-0.5 | 39 | 0.456 | 0.282 |
| 0.5-0.6 | 29 | 0.559 | 0.276 |
| 0.6-0.7 | 29 | 0.655 | 0.483 |
| 0.7-0.8 | 30 | 0.759 | 0.567 |
| 0.8-0.9 | 49 | 0.858 | 0.857 |
| 0.9-1.0 | 311 | 0.979 | 0.974 |

**M1 congelado (produto), 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 7686 | 0.006 | 0.01 |
| 0.1-0.2 | 267 | 0.145 | 0.18 |
| 0.2-0.3 | 170 | 0.242 | 0.341 |
| 0.3-0.4 | 142 | 0.347 | 0.401 |
| 0.4-0.5 | 94 | 0.448 | 0.426 |
| 0.5-0.6 | 77 | 0.545 | 0.364 |
| 0.6-0.7 | 69 | 0.644 | 0.435 |
| 0.7-0.8 | 41 | 0.738 | 0.732 |
| 0.8-0.9 | 26 | 0.857 | 0.846 |
| 0.9-1.0 | 83 | 0.97 | 0.663 |

## Pico por evento >= 800 cm (erro de altura e de hora do maior valor previsto com hora válida no evento ± 24 h)

| evento (pico UTC) | pico obs (cm) | persistência 24 h | tendência amortecida 24 h | propagação da Foz 24 h | legado (produção, sem chuva) 24 h | M1 congelado (produto) 24 h | persistência 48 h | tendência amortecida 48 h | propagação da Foz 48 h | legado (produção, sem chuva) 48 h | M1 congelado (produto) 48 h |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-06-30 17h | 808 | +0 cm, +26 h | +65 cm, +13 h | +96 cm, +18 h | -284 cm, +29 h | +108 cm, -3 h | -104 cm, +29 h | +85 cm, +19 h | +50 cm, +29 h | -355 cm, +29 h | +89 cm, +28 h |
| 2026-07-03 22h | 930 | +0 cm, +26 h | +125 cm, +14 h | +6 cm, +5 h | -214 cm, +15 h | +136 cm, +17 h | -9 cm, +45 h | +166 cm, +37 h | +38 cm, +29 h | -204 cm, +29 h | -46 cm, +41 h |
| 2026-07-24 06h | 1270 | +0 cm, +26 h | +191 cm, +17 h | +155 cm, +1 h | -113 cm, +5 h | +130 cm, +1 h | +0 cm, +50 h | +251 cm, +41 h | +264 cm, +22 h | -43 cm, +22 h | -48 cm, +21 h |
| 2026-09-02 13h | 880 | +0 cm, +26 h | +231 cm, +17 h | -17 cm, +11 h | -167 cm, +11 h | +67 cm, +4 h | -144 cm, +38 h | +272 cm, +38 h | +17 cm, +35 h | -148 cm, +33 h | -21 cm, +25 h |
| 2026-09-13 10h | 1058 | +0 cm, +26 h | +174 cm, +15 h | +177 cm, +7 h | -112 cm, +7 h | +138 cm, +1 h | +0 cm, +50 h | +228 cm, +39 h | +246 cm, +31 h | -32 cm, +24 h | -25 cm, +21 h |
| 2026-10-02 12h | 944 | +0 cm, +26 h | +108 cm, -8 h | -22 cm, +3 h | +24 cm, +3 h | +21 cm, +3 h | -1 cm, +49 h | +186 cm, +15 h | -3 cm, +27 h | +57 cm, +26 h | -89 cm, +24 h |
| 2026-10-25 23h | 1022 | +0 cm, +26 h | +97 cm, +11 h | +72 cm, +13 h | -535 cm, +16 h | +160 cm, +6 h | -4 cm, +48 h | +137 cm, +34 h | +93 cm, +37 h | -478 cm, +38 h | +231 cm, +18 h |
| 2026-11-06 17h | 1007 | +0 cm, +26 h | +222 cm, +13 h | +84 cm, +1 h | -54 cm, +11 h | +84 cm, +0 h | +0 cm, +50 h | +300 cm, +36 h | +88 cm, +32 h | -10 cm, +23 h | +53 cm, +23 h |
| 2026-11-26 10h | 1031 | +0 cm, +26 h | +122 cm, +21 h | +13 cm, +11 h | -164 cm, +5 h | +64 cm, +4 h | -10 cm, +47 h | +156 cm, +43 h | +40 cm, +35 h | -114 cm, +27 h | +5 cm, +27 h |

## Subidas inesperadas: cota abaixo de 600 cm na emissão e rio >= 800 cm depois

P(H >= 800) que o 'M1 congelado (produto)' deu nessas emissões.

| antecedência | emissões | eventos | P mediana | P >= 0,5 |
|---|---|---|---|---|
| 24 h | 87 | 6 | 0.68 | 55% |
| 36 h | 162 | 7 | 0.33 | 40% |
| 48 h | 225 | 8 | 0.19 | 17% |
| 60 h | 295 | 8 | 0.1 | 8% |
| 72 h | 333 | 8 | 0.07 | 3% |

Por evento (emissões: P mediana / P máxima):

| evento (pico UTC) | pico obs (cm) | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|
| 2026-06-30 17h | 808 |  | 11: 0.50 / 0.77 | 11: 0.19 / 0.42 | 11: 0.02 / 0.03 | 11: 0.00 / 0.00 |
| 2026-07-24 06h | 1270 | 7: 0.56 / 0.93 | 19: 0.23 / 0.94 | 31: 0.13 / 0.82 | 43: 0.08 / 0.62 | 55: 0.07 / 0.48 |
| 2026-09-02 13h | 880 | 17: 0.80 / 0.96 | 23: 0.44 / 0.91 | 23: 0.13 / 0.33 | 23: 0.07 / 0.10 | 23: 0.08 / 0.14 |
| 2026-09-13 10h | 1058 | 17: 0.24 / 1.00 | 27: 0.16 / 0.98 | 39: 0.11 / 0.96 | 50: 0.09 / 0.68 | 50: 0.05 / 0.16 |
| 2026-10-02 12h | 944 | 12: 0.85 / 0.94 | 24: 0.63 / 0.86 | 36: 0.34 / 0.55 | 48: 0.09 / 0.26 | 50: 0.04 / 0.22 |
| 2026-10-25 23h | 1022 | 15: 0.03 / 0.50 | 27: 0.05 / 0.58 | 39: 0.14 / 0.67 | 50: 0.11 / 0.22 | 50: 0.10 / 0.19 |
| 2026-11-06 17h | 1007 | 19: 0.94 / 1.00 | 31: 0.69 / 0.99 | 43: 0.33 / 0.95 | 55: 0.30 / 0.75 | 67: 0.07 / 0.63 |
| 2026-11-26 10h | 1031 |  |  | 3: 0.40 / 0.41 | 15: 0.24 / 0.26 | 27: 0.35 / 0.40 |

## Janela set/2026 (2026-09-08 00:00 a 2026-09-22 23:00, hora local; emissões de hora em hora)

MAE (cm), todas as emissões da janela:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 17 | 28 | 44 | 72 | 99 | 125 | 171 | 209 | 238 | 262 |
| tendência amortecida | 6 | 13 | 23 | 49 | 77 | 105 | 152 | 193 | 230 | 259 |
| propagação da Foz | 14 | 22 | 31 | 47 | 62 | 79 | 124 | 178 | 219 | 247 |
| legado (produção, sem chuva) | 36 | 51 | 64 | 76 | 95 | 116 | 136 | 173 | 216 | 249 |
| M1 congelado (produto) | 3 | 6 | 12 | 25 | 35 | 45 | 76 | 97 | 120 | 132 |
| n (pares) | 357 | 357 | 357 | 357 | 357 | 357 | 357 | 357 | 357 | 357 |

MAE (cm), faixa de decisão na janela:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 31 | 49 | 77 | 126 | 154 | 190 | 229 | 242 | 274 | 314 |
| tendência amortecida | 6 | 13 | 27 | 70 | 112 | 152 | 199 | 218 | 259 | 305 |
| propagação da Foz | 25 | 35 | 48 | 72 | 89 | 115 | 162 | 206 | 252 | 288 |
| legado (produção, sem chuva) | 45 | 63 | 81 | 95 | 126 | 154 | 163 | 188 | 231 | 270 |
| M1 congelado (produto) | 3 | 6 | 14 | 33 | 48 | 63 | 94 | 105 | 130 | 150 |
| n (pares) | 94 | 100 | 106 | 123 | 148 | 159 | 177 | 195 | 195 | 201 |

Viés (cm), todas as emissões da janela:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | -2 | -3 | -5 | -8 | -13 | -19 | -32 | -42 | -47 | -53 |
| tendência amortecida | -0 | -1 | -1 | -3 | -6 | -12 | -22 | -31 | -36 | -42 |
| propagação da Foz | -2 | -5 | -8 | -12 | -17 | -19 | -23 | -34 | -40 | -48 |
| legado (produção, sem chuva) | -18 | -26 | -34 | -45 | -56 | -68 | -84 | -90 | -92 | -96 |
| M1 congelado (produto) | -0 | -1 | -1 | -4 | -6 | -14 | -35 | -31 | -46 | -56 |
| n (pares) | 357 | 357 | 357 | 357 | 357 | 357 | 357 | 357 | 357 | 357 |

Cobertura P10-P90 (%), todas as emissões da janela:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 78 | 72 | 69 | 67 | 61 | 53 | 46 | 41 | 43 | 39 |
| tendência amortecida | 80 | 76 | 72 | 66 | 59 | 53 | 48 | 44 | 42 | 40 |
| propagação da Foz | 76 | 76 | 77 | 76 | 68 | 60 | 52 | 41 | 37 | 38 |
| legado (produção, sem chuva) | 66 | 66 | 66 | 66 | 58 | 43 | 44 | 41 | 31 | 22 |
| M1 congelado (produto) | 78 | 73 | 70 | 60 | 59 | 62 | 61 | 70 | 61 | 66 |
| n (pares) | 357 | 357 | 357 | 357 | 357 | 357 | 357 | 357 | 357 | 357 |

## Janela out-nov/2026 (2026-10-29 00:00 a 2026-11-09 09:00, hora local; emissões de hora em hora)

MAE (cm), todas as emissões da janela:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 13 | 22 | 35 | 57 | 77 | 94 | 123 | 148 | 178 | 216 |
| tendência amortecida | 8 | 14 | 27 | 53 | 78 | 102 | 141 | 169 | 194 | 216 |
| propagação da Foz | 11 | 16 | 21 | 32 | 39 | 44 | 79 | 121 | 157 | 185 |
| legado (produção, sem chuva) | 22 | 31 | 39 | 46 | 52 | 66 | 97 | 135 | 171 | 197 |
| M1 congelado (produto) | 2 | 4 | 6 | 10 | 17 | 29 | 61 | 86 | 109 | 128 |
| n (pares) | 274 | 274 | 274 | 274 | 274 | 274 | 274 | 274 | 273 | 272 |

MAE (cm), faixa de decisão na janela:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 25 | 41 | 65 | 106 | 134 | 154 | 187 | 218 | 260 | 299 |
| tendência amortecida | 11 | 23 | 44 | 93 | 141 | 180 | 230 | 264 | 289 | 301 |
| propagação da Foz | 18 | 25 | 34 | 50 | 58 | 67 | 123 | 184 | 228 | 243 |
| legado (produção, sem chuva) | 19 | 25 | 27 | 32 | 50 | 78 | 135 | 192 | 237 | 249 |
| M1 congelado (produto) | 2 | 4 | 8 | 16 | 26 | 46 | 100 | 142 | 176 | 186 |
| n (pares) | 91 | 93 | 96 | 102 | 112 | 120 | 131 | 137 | 149 | 154 |

Viés (cm), todas as emissões da janela:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | -4 | -7 | -11 | -19 | -28 | -36 | -49 | -56 | -61 | -66 |
| tendência amortecida | -0 | -1 | -3 | -7 | -12 | -18 | -28 | -34 | -39 | -44 |
| propagação da Foz | -3 | -5 | -8 | -10 | -13 | -10 | -10 | -22 | -30 | -40 |
| legado (produção, sem chuva) | -20 | -27 | -34 | -41 | -51 | -60 | -71 | -76 | -78 | -82 |
| M1 congelado (produto) | -0 | -1 | -2 | -3 | -6 | -13 | -38 | -47 | -71 | -87 |
| n (pares) | 274 | 274 | 274 | 274 | 274 | 274 | 274 | 274 | 273 | 272 |

Cobertura P10-P90 (%), todas as emissões da janela:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 82 | 81 | 78 | 75 | 69 | 70 | 62 | 47 | 44 | 46 |
| tendência amortecida | 80 | 77 | 76 | 71 | 65 | 58 | 55 | 49 | 50 | 52 |
| propagação da Foz | 83 | 82 | 82 | 78 | 80 | 77 | 62 | 57 | 49 | 44 |
| legado (produção, sem chuva) | 73 | 74 | 76 | 78 | 79 | 78 | 69 | 59 | 52 | 42 |
| M1 congelado (produto) | 86 | 84 | 88 | 82 | 82 | 85 | 74 | 85 | 77 | 78 |
| n (pares) | 274 | 274 | 274 | 274 | 274 | 274 | 274 | 274 | 273 | 272 |

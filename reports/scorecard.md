# Scorecard (Fase 2: o juiz)

Gerado em 2026-12-07 19:17 UTC por `python -m src.backtest.scorecard`. Horas em UTC.

## Desenho

- Emissões de hora em hora de 2018-12-22 até o holdout (2025-12-07, intocado até o fim da Fase 4).
- Antecedências: 1, 3, 6, 12, 18, 24, 36, 48, 60, 72 h.
- Disponibilidade: ANA com 2 h e ONS com 2 h de atraso de publicação (log ao vivo: 22-67 min e 37-97 min em 2 medições). A emissão só existe se a última leitura de Porto Mauá publicada tem até 3 h (regra de 'dados atrasados' do produto).
- Alvo: só horas observadas de Porto Mauá (horas interpoladas, travadas ou com oscilação ficam fora). A cota diária do HidroWeb serve só
  para conferir picos que a telemetria perdeu.
- Folds: ano hidrológico começando em 1º de março, deixa-um-ano-de-fora, carência de 72 h; a cheia de mai/2024 é um fold
  próprio, fora das tabelas principais e relatada à parte. Só a propagação da Foz e as faixas de incerteza aprendem algo, e só nos outros folds.
- Métodos: persistência; tendência das últimas 6 h amortecida (meia-vida 12 h); propagação da Foz (ΔH = β·ΔQ da defluência defasada, β por
  antecedência e faixa de cota); legado congelado (`legacy/`, sem chuva, como em produção); legado com chuva perfeita (teto: ERA5 observado);
  legado com chuva prevista real (Previous Runs ECMWF IFS 0,25, só o previous_dayN já publicado na emissão, latência de 12 h).
- Faixa P10-P90 e P(H >= limiar): erro empírico de cada método nos folds de treino (`src/backtest/uncertainty.py`). Não há previsão
  oficial do SGB para Porto Mauá (Fase 1), por isso esse baseline não aparece.
- O ensemble arquivado ao vivo só existe desde 12/2026 e não entra no backtest.

## Prova de sanidade (janelas da auditoria, emissão a cada 3 h, persistência em 12 h)

Sem atraso de publicação, como na auditoria (alinhamento de tempo):

| janela | emissões | pares | MAE persistência (cm) | auditoria (cm) | diferença (cm) |
|---|---|---|---|---|---|
| mai/2024 | 166 | 166 | 63.2 | 64 | -0.8 |
| set/2026 | 118 | 116 | 63.4 | 65 | -1.6 |
| out-nov/2026 | 90 | 90 | 50.2 | 52 | -1.8 |

Com o atraso de 2 h da ANA (o que o produto teria ao vivo):

| janela | emissões | pares | MAE persistência (cm) | auditoria (cm) | diferença (cm) |
|---|---|---|---|---|---|
| mai/2024 | 166 | 166 | 72.9 | 64 | 8.9 |
| set/2026 | 118 | 117 | 72.9 | 65 | 7.9 |
| out-nov/2026 | 90 | 90 | 57.5 | 52 | 5.5 |

set/2026 e out-nov/2026 estão no holdout; só a persistência, que não aprende nada, é calculada ali.

## Folds e eventos

Eventos contados pela hora do pico. 'Só na cota diária' = eventos (dias seguidos) com cota diária HidroWeb >= 800 cm em que
nenhuma hora observada da telemetria chega a 800 cm.

| fold | período | emissões pontuáveis | eventos >= 800 (telemetria) | eventos >= 720 (telemetria) | eventos >= 800 só na cota diária | MAE 24 h persistência | MAE 24 h tendência amortecida | MAE 24 h propagação da Foz | MAE 24 h legado (produção, sem chuva) | MAE 24 h legado + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|---|---|---|
| ano_2019 | 2018-12-22..2020-03-01 | 5216 | 0 | 0 | 2 | 22 | 27 | 20 | 31 | 31 |
| ano_2020 | 2020-03-01..2021-03-01 | 3903 | 1 | 1 | 0 | 26 | 24 | 24 | 51 | 49 |
| ano_2021 | 2021-03-01..2022-03-01 | 4910 | 0 | 0 | 0 | 22 | 28 | 21 | 36 | 36 |
| ano_2022 | 2022-03-01..2023-03-01 | 7658 | 3 | 4 | 1 | 43 | 43 | 30 | 49 | 49 |
| ano_2023 | 2023-03-01..2024-03-01 | 7288 | 6 | 10 | 3 | 52 | 49 | 36 | 57 | 55 |
| ano_2024 | 2024-03-01..2024-04-15 + 2024-06-01..2025-03-01 | 7473 | 3 | 6 | 0 | 38 | 43 | 30 | 44 | 44 |
| cheia_2024_05 | 2024-04-15..2024-06-01 | 1056 | 1 | 1 | 0 | 98 | 81 | 66 | 104 | 100 |
| ano_2025 | 2025-03-01..2025-12-07 | 5631 | 2 | 4 | 0 | 41 | 42 | 31 | 54 | 53 |

### Picos >= 800 cm que a telemetria perdeu (cota diária HidroWeb)

| dias | dias >= 800 | pico diário (cm) | horas com telemetria no dia do pico | máx. telemetria no dia do pico (cm) |
|---|---|---|---|---|
| 2019-05-13..2019-05-13 | 1 | 882 | 0 |  |
| 2019-06-01..2019-06-01 | 1 | 890 | 0 |  |
| 2022-05-05..2022-05-06 | 2 | 1001 | 0 |  |
| 2023-10-06..2023-10-11 | 6 | 1338 | 0 |  |
| 2023-10-13..2023-10-14 | 2 | 944 | 0 |  |
| 2023-10-18..2023-10-21 | 4 | 1518 | 0 |  |

## Scorecard a: 2018-12 até o holdout, sem chuva futura e com chuva perfeita (teto)

Período inteiro com telemetria de Porto Mauá, sem chuva futura; o legado com chuva perfeita é o teto (ERA5 observado
usado como previsão, não é previsão). Mesmas emissões para todos os métodos em cada antecedência.

### MAE (cm), todo o período (sem a cheia de mai/2024)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 7 | 11 | 17 | 25 | 31 | 37 | 49 | 56 | 63 | 68 |
| tendência amortecida | 5 | 8 | 15 | 26 | 33 | 39 | 54 | 61 | 71 | 75 |
| propagação da Foz | 6 | 10 | 14 | 20 | 25 | 28 | 39 | 50 | 57 | 64 |
| legado (produção, sem chuva) | 19 | 28 | 36 | 43 | 44 | 46 | 49 | 53 | 59 | 67 |
| legado + chuva perfeita (teto) | 19 | 28 | 36 | 43 | 43 | 46 | 47 | 50 | 55 | 62 |
| n (pares) | 39820 | 39586 | 39320 | 39531 | 39475 | 39473 | 39264 | 39213 | 39035 | 39032 |

### MAE (cm), faixa de decisão (obs, cota na emissão ou previsão de algum método entre 600 e 1000 cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 21 | 36 | 57 | 95 | 127 | 155 | 200 | 228 | 250 | 264 |
| tendência amortecida | 8 | 15 | 29 | 62 | 96 | 128 | 184 | 221 | 253 | 275 |
| propagação da Foz | 18 | 28 | 41 | 62 | 80 | 94 | 143 | 187 | 220 | 240 |
| legado (produção, sem chuva) | 58 | 82 | 105 | 122 | 135 | 146 | 160 | 176 | 200 | 219 |
| legado + chuva perfeita (teto) | 58 | 82 | 105 | 122 | 133 | 142 | 150 | 159 | 174 | 185 |
| n (pares) | 2215 | 2330 | 2469 | 2703 | 2980 | 3181 | 3431 | 3699 | 3812 | 3953 |

**Contra a persistência, na faixa de decisão:**

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| tendência amortecida | vence | vence | vence | vence | vence | vence | vence | vence | não vence | não vence |
| propagação da Foz | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |
| legado (produção, sem chuva) | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence | vence |
| legado + chuva perfeita (teto) | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence | vence |

### Viés (previsão − obs, cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | -1 | -1 | -2 | -4 | -7 | -12 | -18 | -10 | -5 | 3 |
| tendência amortecida | 2 | 3 | 5 | 9 | 10 | 8 | 3 | 9 | 14 | 23 |
| propagação da Foz | -1 | -1 | -3 | -6 | -8 | -7 | -10 | -8 | -7 | -1 |
| legado (produção, sem chuva) | -52 | -75 | -97 | -113 | -123 | -133 | -138 | -126 | -119 | -108 |
| legado + chuva perfeita (teto) | -52 | -75 | -97 | -112 | -122 | -129 | -127 | -107 | -91 | -71 |
| n (pares) | 2215 | 2330 | 2469 | 2703 | 2980 | 3181 | 3431 | 3699 | 3812 | 3953 |

### RMSE (cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 28 | 47 | 74 | 122 | 162 | 197 | 250 | 280 | 306 | 324 |
| tendência amortecida | 11 | 22 | 40 | 82 | 124 | 163 | 232 | 278 | 315 | 340 |
| propagação da Foz | 24 | 38 | 57 | 89 | 113 | 130 | 185 | 233 | 271 | 296 |
| legado (produção, sem chuva) | 76 | 108 | 138 | 163 | 186 | 209 | 231 | 245 | 269 | 288 |
| legado + chuva perfeita (teto) | 76 | 108 | 138 | 162 | 184 | 204 | 215 | 216 | 228 | 237 |
| n (pares) | 2215 | 2330 | 2469 | 2703 | 2980 | 3181 | 3431 | 3699 | 3812 | 3953 |

### MAE (cm) em subida (obs sobe > 5 cm entre a emissão e o alvo)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 14 | 19 | 26 | 36 | 44 | 54 | 64 | 74 | 79 | 87 |
| tendência amortecida | 8 | 13 | 21 | 34 | 43 | 52 | 68 | 78 | 87 | 93 |
| propagação da Foz | 13 | 16 | 21 | 28 | 35 | 41 | 52 | 67 | 73 | 83 |
| legado (produção, sem chuva) | 32 | 40 | 48 | 54 | 59 | 68 | 69 | 78 | 84 | 98 |
| legado + chuva perfeita (teto) | 32 | 40 | 48 | 53 | 58 | 66 | 65 | 71 | 76 | 86 |
| n (pares) | 7832 | 10373 | 12266 | 13715 | 13670 | 13573 | 14833 | 14668 | 15472 | 15147 |

### MAE (cm) em descida (obs desce > 5 cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 11 | 15 | 20 | 28 | 34 | 37 | 49 | 55 | 63 | 67 |
| tendência amortecida | 5 | 9 | 15 | 27 | 34 | 37 | 51 | 58 | 68 | 72 |
| propagação da Foz | 9 | 12 | 15 | 21 | 24 | 26 | 36 | 46 | 54 | 60 |
| legado (produção, sem chuva) | 21 | 28 | 35 | 42 | 39 | 39 | 39 | 41 | 45 | 51 |
| legado + chuva perfeita (teto) | 21 | 28 | 35 | 42 | 39 | 39 | 39 | 41 | 44 | 51 |
| n (pares) | 8802 | 12633 | 14975 | 16884 | 17917 | 19347 | 19481 | 19867 | 19528 | 19805 |

### CRPS (cm), faixa de decisão

Faixa empírica: previsão + quantis do erro medido nos outros folds (grupo: faixa da cota x tendência de 6 h).

| método | CRPS 1 h | CRPS 3 h | CRPS 6 h | CRPS 12 h | CRPS 18 h | CRPS 24 h | CRPS 36 h | CRPS 48 h | CRPS 60 h | CRPS 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 10 | 18 | 32 | 60 | 84 | 107 | 146 | 166 | 180 | 189 |
| tendência amortecida | 5 | 11 | 22 | 47 | 73 | 99 | 141 | 166 | 181 | 193 |
| propagação da Foz | 10 | 16 | 26 | 42 | 56 | 68 | 108 | 142 | 164 | 176 |
| legado (produção, sem chuva) | 31 | 44 | 59 | 72 | 86 | 100 | 122 | 141 | 163 | 176 |
| legado + chuva perfeita (teto) | 31 | 44 | 58 | 72 | 85 | 98 | 113 | 126 | 139 | 145 |

### Cobertura P10-P90 / P5-P95 (%), faixa de decisão (alvo 75-85 / 85-95)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 74 / 83 | 71 / 79 | 67 / 76 | 62 / 73 | 58 / 70 | 56 / 67 | 51 / 65 | 47 / 59 | 47 / 58 | 47 / 59 |
| tendência amortecida | 76 / 87 | 73 / 85 | 69 / 80 | 63 / 74 | 58 / 70 | 54 / 67 | 49 / 62 | 46 / 57 | 45 / 57 | 44 / 57 |
| propagação da Foz | 72 / 82 | 70 / 80 | 68 / 78 | 63 / 76 | 62 / 74 | 57 / 68 | 48 / 60 | 46 / 55 | 45 / 55 | 44 / 55 |
| legado (produção, sem chuva) | 73 / 83 | 71 / 82 | 69 / 80 | 68 / 78 | 64 / 76 | 62 / 75 | 57 / 69 | 52 / 61 | 50 / 58 | 47 / 57 |
| legado + chuva perfeita (teto) | 73 / 83 | 71 / 82 | 69 / 80 | 68 / 78 | 64 / 76 | 63 / 74 | 57 / 70 | 52 / 61 | 50 / 59 | 48 / 59 |

### Pinball por quantil em 24 h (cm), todo o período

| método | q0.05 | q0.10 | q0.25 | q0.50 | q0.75 | q0.90 | q0.95 |
|---|---|---|---|---|---|---|---|
| persistência | 5.4 | 8.3 | 13.6 | 17.4 | 16.7 | 12 | 8.4 |
| tendência amortecida | 5.4 | 8.4 | 13.9 | 17.5 | 16.2 | 11.3 | 7.7 |
| propagação da Foz | 3.8 | 6 | 10.2 | 13.4 | 12.6 | 9.1 | 6.4 |
| legado (produção, sem chuva) | 5.2 | 8.8 | 16.1 | 22.5 | 21.8 | 15 | 10.1 |
| legado + chuva perfeita (teto) | 5.2 | 8.7 | 16 | 22.2 | 21.3 | 14.6 | 9.8 |

### Decisão P(H >= 800 cm), todo o período

BSS x persistência: a referência é 1 se a cota publicada na emissão já está acima do limiar, 0 se não.
POD/FAR com aviso quando P >= 0,5.

| método | antecedência | eventos obs. | Brier | BSS x climatologia | BSS x persistência | POD | FAR |
|---|---|---|---|---|---|---|---|
| persistência | 12 h | 759 | 0.005 | 0.74 | 0.37 | 0.83 | 0.19 |
| persistência | 24 h | 758 | 0.0087 | 0.54 | 0.32 | 0.67 | 0.25 |
| persistência | 48 h | 780 | 0.0161 | 0.18 | 0.24 | 0.41 | 0.41 |
| persistência | 72 h | 780 | 0.0203 | -0.02 | 0.29 | 0.23 | 0.54 |
| tendência amortecida | 12 h | 759 | 0.0043 | 0.77 | 0.45 | 0.87 | 0.15 |
| tendência amortecida | 24 h | 758 | 0.0079 | 0.59 | 0.39 | 0.72 | 0.22 |
| tendência amortecida | 48 h | 780 | 0.0151 | 0.24 | 0.29 | 0.47 | 0.39 |
| tendência amortecida | 72 h | 780 | 0.0202 | -0.02 | 0.29 | 0.27 | 0.58 |
| propagação da Foz | 12 h | 759 | 0.0036 | 0.81 | 0.54 | 0.87 | 0.12 |
| propagação da Foz | 24 h | 758 | 0.0057 | 0.7 | 0.56 | 0.8 | 0.15 |
| propagação da Foz | 48 h | 780 | 0.0134 | 0.32 | 0.37 | 0.54 | 0.33 |
| propagação da Foz | 72 h | 780 | 0.0198 | -0 | 0.31 | 0.29 | 0.56 |
| legado (produção, sem chuva) | 12 h | 759 | 0.0062 | 0.67 | 0.21 | 0.76 | 0.23 |
| legado (produção, sem chuva) | 24 h | 758 | 0.0079 | 0.59 | 0.39 | 0.63 | 0.18 |
| legado (produção, sem chuva) | 48 h | 780 | 0.0131 | 0.34 | 0.38 | 0.44 | 0.33 |
| legado (produção, sem chuva) | 72 h | 780 | 0.0191 | 0.03 | 0.33 | 0.23 | 0.56 |
| legado + chuva perfeita (teto) | 12 h | 759 | 0.0062 | 0.67 | 0.22 | 0.76 | 0.23 |
| legado + chuva perfeita (teto) | 24 h | 758 | 0.0077 | 0.59 | 0.4 | 0.65 | 0.17 |
| legado + chuva perfeita (teto) | 48 h | 780 | 0.0122 | 0.38 | 0.43 | 0.49 | 0.31 |
| legado + chuva perfeita (teto) | 72 h | 780 | 0.0165 | 0.17 | 0.42 | 0.35 | 0.46 |

### Decisão P(H >= 720 cm), todo o período

BSS x persistência: a referência é 1 se a cota publicada na emissão já está acima do limiar, 0 se não.
POD/FAR com aviso quando P >= 0,5.

| método | antecedência | eventos obs. | Brier | BSS x climatologia | BSS x persistência | POD | FAR |
|---|---|---|---|---|---|---|---|
| persistência | 12 h | 1205 | 0.0079 | 0.74 | 0.51 | 0.8 | 0.16 |
| persistência | 24 h | 1207 | 0.0155 | 0.48 | 0.42 | 0.57 | 0.29 |
| persistência | 48 h | 1229 | 0.0233 | 0.24 | 0.37 | 0.36 | 0.35 |
| persistência | 72 h | 1227 | 0.0294 | 0.04 | 0.35 | 0.2 | 0.55 |
| tendência amortecida | 12 h | 1205 | 0.0071 | 0.76 | 0.56 | 0.81 | 0.14 |
| tendência amortecida | 24 h | 1207 | 0.0147 | 0.51 | 0.45 | 0.6 | 0.27 |
| tendência amortecida | 48 h | 1229 | 0.0234 | 0.24 | 0.37 | 0.39 | 0.37 |
| tendência amortecida | 72 h | 1227 | 0.0291 | 0.05 | 0.36 | 0.24 | 0.53 |
| propagação da Foz | 12 h | 1205 | 0.006 | 0.8 | 0.63 | 0.84 | 0.1 |
| propagação da Foz | 24 h | 1207 | 0.0101 | 0.66 | 0.62 | 0.72 | 0.15 |
| propagação da Foz | 48 h | 1229 | 0.0215 | 0.3 | 0.42 | 0.44 | 0.31 |
| propagação da Foz | 72 h | 1227 | 0.0276 | 0.1 | 0.39 | 0.26 | 0.46 |
| legado (produção, sem chuva) | 12 h | 1205 | 0.0085 | 0.72 | 0.48 | 0.76 | 0.18 |
| legado (produção, sem chuva) | 24 h | 1207 | 0.0133 | 0.56 | 0.5 | 0.57 | 0.2 |
| legado (produção, sem chuva) | 48 h | 1229 | 0.0209 | 0.32 | 0.44 | 0.42 | 0.28 |
| legado (produção, sem chuva) | 72 h | 1227 | 0.0269 | 0.13 | 0.41 | 0.27 | 0.46 |
| legado + chuva perfeita (teto) | 12 h | 1205 | 0.0084 | 0.72 | 0.48 | 0.75 | 0.18 |
| legado + chuva perfeita (teto) | 24 h | 1207 | 0.0132 | 0.56 | 0.51 | 0.57 | 0.2 |
| legado + chuva perfeita (teto) | 48 h | 1229 | 0.0197 | 0.36 | 0.47 | 0.45 | 0.26 |
| legado + chuva perfeita (teto) | 72 h | 1227 | 0.0237 | 0.23 | 0.48 | 0.36 | 0.37 |

### Diagramas de confiabilidade, P(H >= 800 cm)

![confiabilidade_a_800_24h](figuras/confiabilidade_a_800_24h.png)
![confiabilidade_a_800_48h](figuras/confiabilidade_a_800_48h.png)

**persistência, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 38143 | 0.002 | 0.004 |
| 0.1-0.2 | 106 | 0.154 | 0.047 |
| 0.2-0.3 | 258 | 0.251 | 0.202 |
| 0.3-0.4 | 159 | 0.34 | 0.208 |
| 0.4-0.5 | 125 | 0.451 | 0.176 |
| 0.5-0.6 | 74 | 0.543 | 0.23 |
| 0.6-0.7 | 67 | 0.65 | 0.388 |
| 0.7-0.8 | 42 | 0.752 | 0.714 |
| 0.8-0.9 | 46 | 0.838 | 0.652 |
| 0.9-1.0 | 453 | 0.994 | 0.896 |

**legado (produção, sem chuva), 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 38223 | 0.003 | 0.004 |
| 0.1-0.2 | 226 | 0.146 | 0.155 |
| 0.2-0.3 | 162 | 0.253 | 0.228 |
| 0.3-0.4 | 146 | 0.348 | 0.253 |
| 0.4-0.5 | 133 | 0.442 | 0.188 |
| 0.5-0.6 | 85 | 0.539 | 0.459 |
| 0.6-0.7 | 56 | 0.662 | 0.393 |
| 0.7-0.8 | 40 | 0.735 | 0.7 |
| 0.8-0.9 | 20 | 0.848 | 0.8 |
| 0.9-1.0 | 382 | 0.99 | 0.982 |

**persistência, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 37905 | 0.008 | 0.009 |
| 0.1-0.2 | 356 | 0.155 | 0.135 |
| 0.2-0.3 | 204 | 0.249 | 0.123 |
| 0.3-0.4 | 152 | 0.348 | 0.164 |
| 0.4-0.5 | 64 | 0.444 | 0.391 |
| 0.5-0.6 | 56 | 0.555 | 0.571 |
| 0.6-0.7 | 39 | 0.639 | 0.538 |
| 0.7-0.8 | 27 | 0.751 | 0.593 |
| 0.8-0.9 | 4 | 0.823 | 1 |
| 0.9-1.0 | 406 | 0.992 | 0.599 |

**legado (produção, sem chuva), 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 37994 | 0.008 | 0.009 |
| 0.1-0.2 | 423 | 0.133 | 0.059 |
| 0.2-0.3 | 132 | 0.246 | 0.174 |
| 0.3-0.4 | 103 | 0.353 | 0.32 |
| 0.4-0.5 | 52 | 0.442 | 0.481 |
| 0.5-0.6 | 36 | 0.549 | 0.056 |
| 0.6-0.7 | 54 | 0.646 | 0.296 |
| 0.7-0.8 | 38 | 0.761 | 0.579 |
| 0.8-0.9 | 49 | 0.843 | 0.776 |
| 0.9-1.0 | 332 | 0.98 | 0.795 |

### Antecedência do primeiro aviso de cruzamento de 800 cm (h)

Aviso: P(H >= 800) >= 0,5 para alguma antecedência com hora válida até 12 h depois do cruzamento;
conta a sequência de avisos que chega ao cruzamento (0 = sem aviso antes do cruzamento).

| cruzamento (UTC) | fold | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva perfeita (teto) |
|---|---|---|---|---|---|---|
| 2020-06-12 08h | ano_2020 | 5 | 18 | 17 | 0 | 0 |
| 2022-05-30 04h | ano_2022 | 0 | 4 | 1 | 0 | 0 |
| 2022-06-23 14h | ano_2022 | 0 | 4 | 6 | 16 | 16 |
| 2022-10-12 14h | ano_2022 | 0 | 2 | 7 | 10 | 10 |
| 2023-06-25 03h | ano_2023 | 2 | 9 | 0 | 8 | 8 |
| 2023-07-12 23h | ano_2023 | 0 | 4 | 2 | 6 | 6 |
| 2023-09-10 04h | ano_2023 | 8 | 2 | 4 | 0 | 0 |
| 2023-10-22 20h | ano_2023 | 0 | 0 | 0 | 0 | 0 |
| 2023-10-29 13h | ano_2023 | 1 | 4 | 3 | 5 | 5 |
| 2023-11-15 23h | ano_2023 | 2 | 2 | 2 | 5 | 5 |
| 2024-05-03 13h | cheia_2024_05 | 0 | 2 | 4 | 6 | 6 |
| 2024-07-09 03h | ano_2024 | 2 | 7 | 16 | 14 | 14 |
| 2024-10-12 11h | ano_2024 | 3 | 9 | 7 | 4 | 4 |
| 2024-12-09 08h | ano_2024 | 4 | 9 | 1 | 0 | 0 |
| 2025-06-24 19h | ano_2025 | 6 | 9 | 14 | 0 | 0 |
| 2025-06-29 17h | ano_2025 | 0 | 3 | 1 | 0 | 0 |

| cruzamento (UTC) | fold | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva perfeita (teto) |
|---|---|---|---|---|---|---|
| média |  | 2.1 | 5.5 | 5.3 | 4.6 | 4.6 |

### Pico por evento >= 800 cm (previsão pontual, maior valor previsto com hora válida no evento ± 24 h)

A persistência acerta o valor do pico por construção (repete a cota), mas com atraso igual à antecedência mais a idade da leitura.

| método | |erro pico| médio 24 h (cm) | erro pico médio 24 h (cm) | atraso médio 24 h (h) | |erro pico| médio 48 h (cm) | erro pico médio 48 h (cm) | atraso médio 48 h (h) |
|---|---|---|---|---|---|---|
| persistência | 0 | 0 | 26 | 95 | -95 | 37.6 |
| tendência amortecida | 162 | 162 | 14.1 | 215 | 88 | 26.8 |
| propagação da Foz | 67 | 50 | 9 | 135 | 25 | 24.5 |
| legado (produção, sem chuva) | 196 | -195 | 9.1 | 162 | -160 | 22.1 |
| legado + chuva perfeita (teto) | 183 | -183 | 6.1 | 134 | -132 | 20.3 |

Erro do pico em 24 h, evento a evento (cm):

| evento (pico UTC) | fold | pico obs (cm) | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|
| 2020-06-12 17h | ano_2020 | 814 | 0 | 257 | 169 | -141 | -141 |
| 2022-05-31 11h | ano_2022 | 1226 | 0 | 137 | 126 | -256 | -256 |
| 2022-06-24 23h | ano_2022 | 1084 | 0 | 81 | -6 | 7 | 7 |
| 2022-10-13 10h | ano_2022 | 1189 | 0 | 275 | 9 | -233 | -233 |
| 2023-06-25 04h | ano_2023 | 803 | 0 | 367 | 60 | -102 | -102 |
| 2023-07-14 05h | ano_2023 | 1116 | 0 | 79 | 123 | -116 | -116 |
| 2023-09-10 07h | ano_2023 | 803 | 0 | 48 | 18 | -251 | -234 |
| 2023-10-22 20h | ano_2023 | 822 | 0 | 0 | -76 | -193 | -193 |
| 2023-11-05 01h | ano_2023 | 1438 | 0 | 122 | 20 | -339 | -339 |
| 2023-11-19 05h | ano_2023 | 1695 | 0 | 93 | 161 | -56 | -45 |
| 2024-05-04 19h | cheia_2024_05 | 1501 | 0 | 255 | 15 | -282 | -260 |
| 2024-07-09 18h | ano_2024 | 894 | 0 | 141 | 104 | -18 | -18 |
| 2024-10-12 13h | ano_2024 | 809 | 0 | 243 | 50 | -248 | -248 |
| 2024-12-09 09h | ano_2024 | 803 | 0 | 263 | -57 | -405 | -249 |
| 2025-06-24 19h | ano_2025 | 801 | 0 | 108 | 6 | -241 | -241 |
| 2025-07-01 01h | ano_2025 | 1203 | 0 | 123 | 70 | -253 | -253 |

### Custo da decisão (faixa de decisão, limiar 800 cm)

Pesos: viagem perdida = 3, adiada à toa = 1 (`src/backtest/config.py`).

| antecedência | método | corte P(>=800) | viagens perdidas | adiadas à toa | custo |
|---|---|---|---|---|---|
| 24 h | persistência | 0.3 | 192 | 402 | 978 |
| 24 h | persistência | 0.5 | 247 | 173 | 914 |
| 24 h | persistência | 0.7 | 290 | 75 | 945 |
| 24 h | tendência amortecida | 0.3 | 173 | 310 | 829 |
| 24 h | tendência amortecida | 0.5 | 207 | 159 | 780 |
| 24 h | tendência amortecida | 0.7 | 239 | 98 | 815 |
| 24 h | propagação da Foz | 0.3 | 129 | 188 | 575 |
| 24 h | propagação da Foz | 0.5 | 150 | 104 | 554 |
| 24 h | propagação da Foz | 0.7 | 166 | 68 | 566 |
| 24 h | legado (produção, sem chuva) | 0.3 | 209 | 320 | 947 |
| 24 h | legado (produção, sem chuva) | 0.5 | 271 | 103 | 916 |
| 24 h | legado (produção, sem chuva) | 0.7 | 332 | 23 | 1019 |
| 24 h | legado + chuva perfeita (teto) | 0.3 | 202 | 320 | 926 |
| 24 h | legado + chuva perfeita (teto) | 0.5 | 261 | 102 | 885 |
| 24 h | legado + chuva perfeita (teto) | 0.7 | 330 | 24 | 1014 |
| 48 h | persistência | 0.3 | 358 | 382 | 1456 |
| 48 h | persistência | 0.5 | 408 | 216 | 1440 |
| 48 h | persistência | 0.7 | 461 | 174 | 1557 |
| 48 h | tendência amortecida | 0.3 | 329 | 336 | 1323 |
| 48 h | tendência amortecida | 0.5 | 355 | 232 | 1297 |
| 48 h | tendência amortecida | 0.7 | 392 | 187 | 1363 |
| 48 h | propagação da Foz | 0.3 | 280 | 275 | 1115 |
| 48 h | propagação da Foz | 0.5 | 304 | 207 | 1119 |
| 48 h | propagação da Foz | 0.7 | 325 | 176 | 1151 |
| 48 h | legado (produção, sem chuva) | 0.3 | 320 | 264 | 1224 |
| 48 h | legado (produção, sem chuva) | 0.5 | 378 | 167 | 1301 |
| 48 h | legado (produção, sem chuva) | 0.7 | 396 | 95 | 1283 |
| 48 h | legado + chuva perfeita (teto) | 0.3 | 297 | 251 | 1142 |
| 48 h | legado + chuva perfeita (teto) | 0.5 | 338 | 171 | 1185 |
| 48 h | legado + chuva perfeita (teto) | 0.7 | 362 | 97 | 1183 |

### Cheia de mai/2024 (fold próprio, relatado à parte): MAE (cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 13 | 22 | 34 | 57 | 78 | 98 | 134 | 164 | 187 | 205 |
| tendência amortecida | 6 | 11 | 21 | 41 | 61 | 81 | 120 | 153 | 179 | 203 |
| propagação da Foz | 12 | 19 | 28 | 44 | 56 | 66 | 97 | 129 | 155 | 178 |
| legado (produção, sem chuva) | 38 | 54 | 70 | 86 | 95 | 104 | 113 | 126 | 139 | 156 |
| legado + chuva perfeita (teto) | 38 | 54 | 69 | 86 | 93 | 100 | 104 | 111 | 121 | 137 |
| n (pares) | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 |

## Scorecard b: 2024-02 até o holdout, com a chuva prevista real

De 2024-02-06 (primeiro previous_day3 do ECMWF) até o holdout. A linha 'legado + chuva prevista ECMWF' usa a chuva que estava publicada na emissão. **Só este scorecard decide se a chuva prevista ajuda:**
compare 'legado + chuva prevista ECMWF' com 'legado (produção, sem chuva)'.
Para a comparação ser justa, as faixas e probabilidades de todos os métodos deste scorecard aprendem só com emissões de 2024-02-06 em diante (fora do fold testado), onde existe chuva prevista.

### MAE (cm), todo o período (sem a cheia de mai/2024)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 7 | 12 | 18 | 27 | 33 | 39 | 52 | 59 | 66 | 70 |
| tendência amortecida | 5 | 10 | 17 | 30 | 38 | 43 | 60 | 66 | 77 | 79 |
| propagação da Foz | 7 | 10 | 15 | 22 | 27 | 30 | 43 | 55 | 61 | 68 |
| legado (produção, sem chuva) | 20 | 29 | 38 | 44 | 45 | 48 | 50 | 54 | 59 | 69 |
| legado + chuva prevista ECMWF | 20 | 29 | 38 | 44 | 44 | 47 | 49 | 51 | 56 | 63 |
| legado + chuva perfeita (teto) | 20 | 29 | 38 | 44 | 44 | 47 | 49 | 51 | 56 | 64 |
| n (pares) | 12796 | 12653 | 12494 | 12424 | 12670 | 12702 | 12375 | 12647 | 12330 | 12622 |

### MAE (cm), faixa de decisão (obs, cota na emissão ou previsão de algum método entre 600 e 1000 cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 21 | 35 | 56 | 91 | 120 | 143 | 179 | 200 | 216 | 228 |
| tendência amortecida | 9 | 17 | 32 | 67 | 100 | 131 | 180 | 206 | 232 | 252 |
| propagação da Foz | 17 | 26 | 39 | 60 | 79 | 91 | 142 | 178 | 201 | 217 |
| legado (produção, sem chuva) | 63 | 89 | 112 | 126 | 136 | 146 | 159 | 168 | 181 | 195 |
| legado + chuva prevista ECMWF | 63 | 89 | 112 | 126 | 135 | 143 | 148 | 150 | 157 | 163 |
| legado + chuva perfeita (teto) | 63 | 89 | 112 | 126 | 135 | 143 | 149 | 151 | 159 | 166 |
| n (pares) | 767 | 802 | 841 | 925 | 1041 | 1132 | 1236 | 1343 | 1377 | 1455 |

**Contra a persistência, na faixa de decisão:**

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| tendência amortecida | vence | vence | vence | vence | vence | vence | não vence | não vence | não vence | não vence |
| propagação da Foz | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |
| legado (produção, sem chuva) | não vence | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence |
| legado + chuva prevista ECMWF | não vence | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence |
| legado + chuva perfeita (teto) | não vence | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence |

### Viés (previsão − obs, cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | -1 | -2 | -5 | -8 | -12 | -16 | -26 | -21 | -23 | -24 |
| tendência amortecida | 3 | 5 | 7 | 11 | 12 | 9 | 1 | 8 | 4 | 2 |
| propagação da Foz | -1 | -1 | -2 | -5 | -7 | -4 | -10 | -11 | -16 | -20 |
| legado (produção, sem chuva) | -57 | -81 | -104 | -119 | -127 | -134 | -138 | -125 | -119 | -116 |
| legado + chuva prevista ECMWF | -57 | -81 | -104 | -118 | -126 | -131 | -128 | -107 | -92 | -82 |
| legado + chuva perfeita (teto) | -57 | -81 | -104 | -118 | -125 | -131 | -128 | -107 | -93 | -81 |
| n (pares) | 767 | 802 | 841 | 925 | 1041 | 1132 | 1236 | 1343 | 1377 | 1455 |

### RMSE (cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 27 | 45 | 70 | 114 | 148 | 177 | 220 | 240 | 258 | 273 |
| tendência amortecida | 12 | 23 | 42 | 85 | 125 | 161 | 221 | 255 | 283 | 303 |
| propagação da Foz | 22 | 35 | 53 | 84 | 109 | 123 | 179 | 219 | 246 | 265 |
| legado (produção, sem chuva) | 81 | 114 | 144 | 164 | 183 | 201 | 218 | 225 | 239 | 254 |
| legado + chuva prevista ECMWF | 81 | 114 | 144 | 164 | 182 | 198 | 202 | 198 | 202 | 208 |
| legado + chuva perfeita (teto) | 81 | 114 | 144 | 163 | 182 | 198 | 204 | 199 | 204 | 210 |
| n (pares) | 767 | 802 | 841 | 925 | 1041 | 1132 | 1236 | 1343 | 1377 | 1455 |

### MAE (cm) em subida (obs sobe > 5 cm entre a emissão e o alvo)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 14 | 19 | 26 | 36 | 44 | 54 | 65 | 75 | 80 | 84 |
| tendência amortecida | 8 | 14 | 23 | 37 | 46 | 54 | 72 | 80 | 90 | 92 |
| propagação da Foz | 12 | 16 | 21 | 28 | 35 | 41 | 55 | 70 | 74 | 83 |
| legado (produção, sem chuva) | 31 | 39 | 47 | 53 | 59 | 69 | 72 | 80 | 85 | 98 |
| legado + chuva prevista ECMWF | 31 | 39 | 47 | 53 | 59 | 67 | 68 | 74 | 77 | 86 |
| legado + chuva perfeita (teto) | 31 | 39 | 47 | 52 | 59 | 67 | 69 | 74 | 78 | 87 |
| n (pares) | 2978 | 3855 | 4420 | 4728 | 4727 | 4660 | 4984 | 4994 | 5199 | 5234 |

### MAE (cm) em descida (obs desce > 5 cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 11 | 15 | 20 | 29 | 35 | 38 | 50 | 56 | 65 | 69 |
| tendência amortecida | 5 | 9 | 16 | 30 | 37 | 40 | 56 | 61 | 72 | 75 |
| propagação da Foz | 9 | 12 | 15 | 21 | 25 | 27 | 37 | 49 | 56 | 63 |
| legado (produção, sem chuva) | 21 | 27 | 35 | 41 | 38 | 38 | 38 | 38 | 42 | 49 |
| legado + chuva prevista ECMWF | 21 | 27 | 35 | 41 | 38 | 38 | 38 | 38 | 42 | 49 |
| legado + chuva perfeita (teto) | 21 | 27 | 35 | 41 | 38 | 38 | 37 | 38 | 42 | 49 |
| n (pares) | 3387 | 4598 | 5213 | 5571 | 5931 | 6349 | 6194 | 6528 | 6177 | 6365 |

### CRPS (cm), faixa de decisão

Faixa empírica: previsão + quantis do erro medido nos outros folds (grupo: faixa da cota x tendência de 6 h).

| método | CRPS 1 h | CRPS 3 h | CRPS 6 h | CRPS 12 h | CRPS 18 h | CRPS 24 h | CRPS 36 h | CRPS 48 h | CRPS 60 h | CRPS 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 14 | 23 | 37 | 64 | 86 | 104 | 134 | 149 | 163 | 175 |
| tendência amortecida | 6 | 13 | 25 | 53 | 79 | 103 | 139 | 157 | 174 | 190 |
| propagação da Foz | 11 | 17 | 26 | 42 | 57 | 67 | 109 | 137 | 156 | 167 |
| legado (produção, sem chuva) | 39 | 55 | 70 | 78 | 89 | 99 | 114 | 128 | 142 | 151 |
| legado + chuva prevista ECMWF | 38 | 54 | 69 | 78 | 88 | 96 | 105 | 113 | 121 | 125 |
| legado + chuva perfeita (teto) | 39 | 55 | 70 | 78 | 88 | 97 | 107 | 114 | 123 | 126 |

### Cobertura P10-P90 / P5-P95 (%), faixa de decisão (alvo 75-85 / 85-95)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 55 / 67 | 50 / 65 | 47 / 62 | 42 / 58 | 41 / 60 | 40 / 58 | 38 / 56 | 36 / 54 | 32 / 54 | 33 / 55 |
| tendência amortecida | 65 / 76 | 61 / 73 | 57 / 70 | 50 / 64 | 45 / 61 | 39 / 57 | 39 / 56 | 40 / 56 | 39 / 56 | 34 / 54 |
| propagação da Foz | 53 / 67 | 54 / 69 | 51 / 67 | 53 / 68 | 48 / 66 | 46 / 62 | 36 / 51 | 35 / 51 | 36 / 52 | 36 / 53 |
| legado (produção, sem chuva) | 59 / 76 | 58 / 76 | 58 / 75 | 61 / 78 | 57 / 75 | 57 / 75 | 57 / 69 | 48 / 60 | 50 / 58 | 45 / 57 |
| legado + chuva prevista ECMWF | 60 / 77 | 59 / 76 | 58 / 76 | 61 / 78 | 58 / 75 | 57 / 74 | 59 / 69 | 50 / 61 | 50 / 63 | 50 / 62 |
| legado + chuva perfeita (teto) | 59 / 76 | 58 / 76 | 58 / 75 | 61 / 77 | 56 / 74 | 57 / 74 | 57 / 69 | 49 / 61 | 50 / 61 | 48 / 60 |

### Pinball por quantil em 24 h (cm), todo o período

| método | q0.05 | q0.10 | q0.25 | q0.50 | q0.75 | q0.90 | q0.95 |
|---|---|---|---|---|---|---|---|
| persistência | 5.6 | 9 | 14.9 | 18.9 | 18.1 | 12.6 | 8.5 |
| tendência amortecida | 6.2 | 9.5 | 15.4 | 19.2 | 17.6 | 12.1 | 8.3 |
| propagação da Foz | 4 | 6.5 | 11.1 | 14.5 | 13.5 | 9.6 | 6.6 |
| legado (produção, sem chuva) | 5.3 | 9.1 | 16.8 | 23.4 | 23 | 16.1 | 10.4 |
| legado + chuva prevista ECMWF | 5.3 | 9 | 16.7 | 23.2 | 22.8 | 15.8 | 10.3 |
| legado + chuva perfeita (teto) | 5.3 | 9 | 16.7 | 23.1 | 22.7 | 15.7 | 10.2 |

### Decisão P(H >= 800 cm), todo o período

BSS x persistência: a referência é 1 se a cota publicada na emissão já está acima do limiar, 0 se não.
POD/FAR com aviso quando P >= 0,5.

| método | antecedência | eventos obs. | Brier | BSS x climatologia | BSS x persistência | POD | FAR |
|---|---|---|---|---|---|---|---|
| persistência | 12 h | 104 | 0.0054 | 0.37 | 0.2 | 0.6 | 0.4 |
| persistência | 24 h | 104 | 0.0085 | -0.02 | 0.18 | 0.35 | 0.57 |
| persistência | 48 h | 111 | 0.0126 | -0.42 | 0.14 | 0.13 | 0.84 |
| persistência | 72 h | 111 | 0.0146 | -0.64 | 0.17 | 0 | 1 |
| tendência amortecida | 12 h | 104 | 0.0062 | 0.27 | 0.09 | 0.77 | 0.44 |
| tendência amortecida | 24 h | 104 | 0.0105 | -0.27 | -0.01 | 0.5 | 0.64 |
| tendência amortecida | 48 h | 111 | 0.0168 | -0.88 | -0.15 | 0.2 | 0.87 |
| tendência amortecida | 72 h | 111 | 0.0197 | -1.21 | -0.11 | 0 | 1 |
| propagação da Foz | 12 h | 104 | 0.0035 | 0.58 | 0.48 | 0.75 | 0.28 |
| propagação da Foz | 24 h | 104 | 0.0048 | 0.42 | 0.54 | 0.62 | 0.26 |
| propagação da Foz | 48 h | 111 | 0.011 | -0.23 | 0.25 | 0.29 | 0.66 |
| propagação da Foz | 72 h | 111 | 0.0146 | -0.64 | 0.17 | 0 | 1 |
| legado (produção, sem chuva) | 12 h | 104 | 0.0031 | 0.64 | 0.54 | 0.59 | 0.02 |
| legado (produção, sem chuva) | 24 h | 104 | 0.0043 | 0.49 | 0.59 | 0.49 | 0.11 |
| legado (produção, sem chuva) | 48 h | 111 | 0.0089 | 0.01 | 0.39 | 0.31 | 0.49 |
| legado (produção, sem chuva) | 72 h | 111 | 0.0133 | -0.49 | 0.25 | 0 | 1 |
| legado + chuva prevista ECMWF | 12 h | 104 | 0.0031 | 0.64 | 0.54 | 0.59 | 0.02 |
| legado + chuva prevista ECMWF | 24 h | 104 | 0.0042 | 0.49 | 0.59 | 0.49 | 0.11 |
| legado + chuva prevista ECMWF | 48 h | 111 | 0.0087 | 0.02 | 0.41 | 0.3 | 0.51 |
| legado + chuva prevista ECMWF | 72 h | 111 | 0.0124 | -0.4 | 0.3 | 0 | 1 |
| legado + chuva perfeita (teto) | 12 h | 104 | 0.0031 | 0.64 | 0.54 | 0.59 | 0.02 |
| legado + chuva perfeita (teto) | 24 h | 104 | 0.0042 | 0.49 | 0.59 | 0.49 | 0.11 |
| legado + chuva perfeita (teto) | 48 h | 111 | 0.0086 | 0.03 | 0.41 | 0.31 | 0.5 |
| legado + chuva perfeita (teto) | 72 h | 111 | 0.0127 | -0.42 | 0.28 | 0 | 1 |

### Decisão P(H >= 720 cm), todo o período

BSS x persistência: a referência é 1 se a cota publicada na emissão já está acima do limiar, 0 se não.
POD/FAR com aviso quando P >= 0,5.

| método | antecedência | eventos obs. | Brier | BSS x climatologia | BSS x persistência | POD | FAR |
|---|---|---|---|---|---|---|---|
| persistência | 12 h | 294 | 0.0159 | 0.31 | 0.3 | 0.54 | 0.44 |
| persistência | 24 h | 298 | 0.0252 | -0.09 | 0.28 | 0.23 | 0.71 |
| persistência | 48 h | 306 | 0.0316 | -0.33 | 0.24 | 0.11 | 0.84 |
| persistência | 72 h | 304 | 0.0345 | -0.46 | 0.22 | 0.01 | 0.98 |
| tendência amortecida | 12 h | 294 | 0.012 | 0.48 | 0.47 | 0.69 | 0.35 |
| tendência amortecida | 24 h | 298 | 0.0244 | -0.06 | 0.3 | 0.34 | 0.65 |
| tendência amortecida | 48 h | 306 | 0.033 | -0.39 | 0.21 | 0.19 | 0.79 |
| tendência amortecida | 72 h | 304 | 0.0388 | -0.64 | 0.12 | 0.03 | 0.97 |
| propagação da Foz | 12 h | 294 | 0.0092 | 0.6 | 0.6 | 0.69 | 0.22 |
| propagação da Foz | 24 h | 298 | 0.0142 | 0.38 | 0.59 | 0.57 | 0.39 |
| propagação da Foz | 48 h | 306 | 0.0288 | -0.21 | 0.31 | 0.18 | 0.75 |
| propagação da Foz | 72 h | 304 | 0.0318 | -0.35 | 0.28 | 0.04 | 0.94 |
| legado (produção, sem chuva) | 12 h | 294 | 0.0121 | 0.48 | 0.47 | 0.39 | 0.14 |
| legado (produção, sem chuva) | 24 h | 298 | 0.0152 | 0.34 | 0.56 | 0.28 | 0.2 |
| legado (produção, sem chuva) | 48 h | 306 | 0.0229 | 0.04 | 0.45 | 0.19 | 0.55 |
| legado (produção, sem chuva) | 72 h | 304 | 0.0279 | -0.18 | 0.37 | 0.08 | 0.83 |
| legado + chuva prevista ECMWF | 12 h | 294 | 0.0121 | 0.48 | 0.47 | 0.39 | 0.15 |
| legado + chuva prevista ECMWF | 24 h | 298 | 0.0151 | 0.34 | 0.57 | 0.28 | 0.2 |
| legado + chuva prevista ECMWF | 48 h | 306 | 0.0221 | 0.07 | 0.47 | 0.19 | 0.55 |
| legado + chuva prevista ECMWF | 72 h | 304 | 0.0257 | -0.09 | 0.42 | 0.12 | 0.76 |
| legado + chuva perfeita (teto) | 12 h | 294 | 0.0121 | 0.48 | 0.47 | 0.39 | 0.14 |
| legado + chuva perfeita (teto) | 24 h | 298 | 0.0152 | 0.34 | 0.57 | 0.28 | 0.2 |
| legado + chuva perfeita (teto) | 48 h | 306 | 0.022 | 0.07 | 0.47 | 0.19 | 0.55 |
| legado + chuva perfeita (teto) | 72 h | 304 | 0.0261 | -0.1 | 0.41 | 0.1 | 0.79 |

### Diagramas de confiabilidade, P(H >= 800 cm)

![confiabilidade_b_800_24h](figuras/confiabilidade_b_800_24h.png)
![confiabilidade_b_800_48h](figuras/confiabilidade_b_800_48h.png)

**persistência, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12366 | 0.003 | 0.004 |
| 0.1-0.2 | 160 | 0.13 | 0.069 |
| 0.2-0.3 | 38 | 0.238 | 0.079 |
| 0.3-0.4 | 30 | 0.351 | 0.067 |
| 0.4-0.5 | 24 | 0.436 | 0.125 |
| 0.5-0.6 | 9 | 0.55 | 0.111 |
| 0.6-0.7 | 5 | 0.644 | 0.6 |
| 0.7-0.8 | 6 | 0.748 | 0.333 |
| 0.8-0.9 | 14 | 0.864 | 0.5 |
| 0.9-1.0 | 50 | 0.971 | 0.46 |

**legado (produção, sem chuva), 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12505 | 0.005 | 0.003 |
| 0.1-0.2 | 103 | 0.134 | 0.039 |
| 0.2-0.3 | 20 | 0.232 | 0.25 |
| 0.3-0.4 | 12 | 0.337 | 0.333 |
| 0.4-0.5 | 5 | 0.433 | 0.6 |
| 0.5-0.6 | 3 | 0.537 | 1 |
| 0.6-0.7 | 4 | 0.642 | 0.75 |
| 0.7-0.8 | 4 | 0.742 | 0.25 |
| 0.8-0.9 | 5 | 0.858 | 0.8 |
| 0.9-1.0 | 41 | 0.97 | 0.976 |

**legado + chuva prevista ECMWF, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12523 | 0.004 | 0.003 |
| 0.1-0.2 | 85 | 0.142 | 0.024 |
| 0.2-0.3 | 20 | 0.233 | 0.25 |
| 0.3-0.4 | 12 | 0.342 | 0.333 |
| 0.4-0.5 | 5 | 0.442 | 0.6 |
| 0.5-0.6 | 3 | 0.545 | 1 |
| 0.6-0.7 | 4 | 0.649 | 0.75 |
| 0.7-0.8 | 4 | 0.75 | 0.25 |
| 0.8-0.9 | 5 | 0.861 | 0.8 |
| 0.9-1.0 | 41 | 0.97 | 0.976 |

**persistência, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12246 | 0.011 | 0.007 |
| 0.1-0.2 | 206 | 0.138 | 0.015 |
| 0.2-0.3 | 56 | 0.247 | 0.036 |
| 0.3-0.4 | 31 | 0.349 | 0.129 |
| 0.4-0.5 | 22 | 0.447 | 0.091 |
| 0.5-0.6 | 11 | 0.547 | 0.182 |
| 0.6-0.7 | 6 | 0.656 | 0.167 |
| 0.7-0.8 | 8 | 0.751 | 0.125 |
| 0.8-0.9 | 25 | 0.86 | 0.04 |
| 0.9-1.0 | 36 | 0.99 | 0.25 |

**legado (produção, sem chuva), 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12442 | 0.012 | 0.006 |
| 0.1-0.2 | 86 | 0.145 | 0.012 |
| 0.2-0.3 | 35 | 0.232 | 0 |
| 0.3-0.4 | 8 | 0.328 | 0.125 |
| 0.4-0.5 | 9 | 0.435 | 0.111 |
| 0.5-0.6 | 2 | 0.529 | 1 |
| 0.6-0.7 | 4 | 0.651 | 0.75 |
| 0.7-0.8 | 1 | 0.719 | 1 |
| 0.8-0.9 | 15 | 0.853 | 0.867 |
| 0.9-1.0 | 45 | 0.962 | 0.333 |

**legado + chuva prevista ECMWF, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12430 | 0.01 | 0.006 |
| 0.1-0.2 | 87 | 0.135 | 0.057 |
| 0.2-0.3 | 46 | 0.228 | 0 |
| 0.3-0.4 | 8 | 0.329 | 0.125 |
| 0.4-0.5 | 9 | 0.425 | 0.222 |
| 0.5-0.6 | 2 | 0.537 | 0.5 |
| 0.6-0.7 | 3 | 0.632 | 0.667 |
| 0.7-0.8 | 2 | 0.711 | 1 |
| 0.8-0.9 | 15 | 0.852 | 0.867 |
| 0.9-1.0 | 45 | 0.961 | 0.333 |

### Antecedência do primeiro aviso de cruzamento de 800 cm (h)

Aviso: P(H >= 800) >= 0,5 para alguma antecedência com hora válida até 12 h depois do cruzamento;
conta a sequência de avisos que chega ao cruzamento (0 = sem aviso antes do cruzamento).

| cruzamento (UTC) | fold | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva prevista ECMWF | legado + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|
| 2024-05-03 13h | cheia_2024_05 | 0 | 0 | 4 | 6 | 6 | 6 |
| 2024-07-09 03h | ano_2024 | 0 | 7 | 16 | 15 | 15 | 15 |
| 2024-10-12 11h | ano_2024 | 0 | 10 | 5 | 0 | 0 | 0 |
| 2024-12-09 08h | ano_2024 | 0 | 9 | 0 | 0 | 0 | 0 |
| 2025-06-24 19h | ano_2025 | 4 | 7 | 13 | 0 | 0 | 0 |
| 2025-06-29 17h | ano_2025 | 0 | 3 | 0 | 0 | 0 | 0 |

| cruzamento (UTC) | fold | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva prevista ECMWF | legado + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|
| média |  | 0.7 | 6 | 6.3 | 3.5 | 3.5 | 3.5 |

### Pico por evento >= 800 cm (previsão pontual, maior valor previsto com hora válida no evento ± 24 h)

A persistência acerta o valor do pico por construção (repete a cota), mas com atraso igual à antecedência mais a idade da leitura.

| método | |erro pico| médio 24 h (cm) | erro pico médio 24 h (cm) | atraso médio 24 h (h) | |erro pico| médio 48 h (cm) | erro pico médio 48 h (cm) | atraso médio 48 h (h) |
|---|---|---|---|---|---|---|
| persistência | 0 | 0 | 26 | 125 | -125 | 29.5 |
| tendência amortecida | 189 | 189 | 14.3 | 224 | 48 | 20.5 |
| propagação da Foz | 50 | 31 | 9.5 | 147 | -32 | 25.2 |
| legado (produção, sem chuva) | 241 | -241 | 12.3 | 216 | -216 | 25.8 |
| legado + chuva prevista ECMWF | 233 | -233 | 12.3 | 162 | -162 | 21.3 |
| legado + chuva perfeita (teto) | 212 | -212 | 5.2 | 160 | -160 | 20.5 |

Erro do pico em 24 h, evento a evento (cm):

| evento (pico UTC) | fold | pico obs (cm) | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva prevista ECMWF | legado + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|---|
| 2024-05-04 19h | cheia_2024_05 | 1501 | 0 | 255 | 15 | -282 | -237 | -260 |
| 2024-07-09 18h | ano_2024 | 894 | 0 | 141 | 104 | -18 | -18 | -18 |
| 2024-10-12 13h | ano_2024 | 809 | 0 | 243 | 50 | -248 | -248 | -248 |
| 2024-12-09 09h | ano_2024 | 803 | 0 | 263 | -57 | -405 | -403 | -249 |
| 2025-06-24 19h | ano_2025 | 801 | 0 | 108 | 6 | -241 | -241 | -241 |
| 2025-07-01 01h | ano_2025 | 1203 | 0 | 123 | 70 | -253 | -253 | -253 |

### Custo da decisão (faixa de decisão, limiar 800 cm)

Pesos: viagem perdida = 3, adiada à toa = 1 (`src/backtest/config.py`).

| antecedência | método | corte P(>=800) | viagens perdidas | adiadas à toa | custo |
|---|---|---|---|---|---|
| 24 h | persistência | 0.3 | 63 | 97 | 286 |
| 24 h | persistência | 0.5 | 68 | 48 | 252 |
| 24 h | persistência | 0.7 | 72 | 38 | 254 |
| 24 h | tendência amortecida | 0.3 | 50 | 145 | 295 |
| 24 h | tendência amortecida | 0.5 | 52 | 94 | 250 |
| 24 h | tendência amortecida | 0.7 | 55 | 78 | 243 |
| 24 h | propagação da Foz | 0.3 | 39 | 51 | 168 |
| 24 h | propagação da Foz | 0.5 | 40 | 22 | 142 |
| 24 h | propagação da Foz | 0.7 | 41 | 19 | 142 |
| 24 h | legado (produção, sem chuva) | 0.3 | 46 | 16 | 154 |
| 24 h | legado (produção, sem chuva) | 0.5 | 53 | 6 | 165 |
| 24 h | legado (produção, sem chuva) | 0.7 | 59 | 5 | 182 |
| 24 h | legado + chuva prevista ECMWF | 0.3 | 46 | 16 | 154 |
| 24 h | legado + chuva prevista ECMWF | 0.5 | 53 | 6 | 165 |
| 24 h | legado + chuva prevista ECMWF | 0.7 | 59 | 5 | 182 |
| 24 h | legado + chuva perfeita (teto) | 0.3 | 46 | 15 | 153 |
| 24 h | legado + chuva perfeita (teto) | 0.5 | 53 | 6 | 165 |
| 24 h | legado + chuva perfeita (teto) | 0.7 | 59 | 5 | 182 |
| 48 h | persistência | 0.3 | 80 | 119 | 359 |
| 48 h | persistência | 0.5 | 86 | 72 | 330 |
| 48 h | persistência | 0.7 | 89 | 58 | 325 |
| 48 h | tendência amortecida | 0.3 | 76 | 193 | 421 |
| 48 h | tendência amortecida | 0.5 | 78 | 146 | 380 |
| 48 h | tendência amortecida | 0.7 | 81 | 119 | 362 |
| 48 h | propagação da Foz | 0.3 | 66 | 81 | 279 |
| 48 h | propagação da Foz | 0.5 | 68 | 61 | 265 |
| 48 h | propagação da Foz | 0.7 | 70 | 58 | 268 |
| 48 h | legado (produção, sem chuva) | 0.3 | 64 | 48 | 240 |
| 48 h | legado (produção, sem chuva) | 0.5 | 66 | 33 | 231 |
| 48 h | legado (produção, sem chuva) | 0.7 | 71 | 32 | 245 |
| 48 h | legado + chuva prevista ECMWF | 0.3 | 64 | 48 | 240 |
| 48 h | legado + chuva prevista ECMWF | 0.5 | 67 | 34 | 235 |
| 48 h | legado + chuva prevista ECMWF | 0.7 | 70 | 32 | 242 |
| 48 h | legado + chuva perfeita (teto) | 0.3 | 65 | 47 | 242 |
| 48 h | legado + chuva perfeita (teto) | 0.5 | 66 | 34 | 232 |
| 48 h | legado + chuva perfeita (teto) | 0.7 | 71 | 32 | 245 |

### Cheia de mai/2024 (fold próprio, relatado à parte): MAE (cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 13 | 22 | 34 | 57 | 78 | 98 | 134 | 164 | 187 | 205 |
| tendência amortecida | 6 | 11 | 21 | 41 | 61 | 81 | 120 | 153 | 179 | 203 |
| propagação da Foz | 12 | 19 | 28 | 44 | 56 | 66 | 97 | 129 | 155 | 178 |
| legado (produção, sem chuva) | 38 | 54 | 70 | 86 | 95 | 104 | 113 | 126 | 139 | 156 |
| legado + chuva prevista ECMWF | 38 | 54 | 69 | 85 | 93 | 98 | 100 | 105 | 115 | 132 |
| legado + chuva perfeita (teto) | 38 | 54 | 69 | 86 | 93 | 100 | 104 | 111 | 121 | 137 |
| n (pares) | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 |

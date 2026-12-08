# Scorecard (Fase 2: o juiz; Fase 4: modelos)

Gerado em 2026-12-08 03:24 UTC por `python -m src.backtest.scorecard`. Horas em UTC.

## Desenho

- Emissões de hora em hora de 2018-12-22 até o holdout (2025-12-07, intocado até o fim da Fase 4).
- Antecedências: 1, 3, 6, 12, 18, 24, 36, 48, 60, 72 h.
- Disponibilidade: ANA com 2 h e ONS com 2 h de atraso de publicação (log ao vivo: 22-67 min e 37-97 min em 2 medições). A emissão só existe se a última leitura de Porto Mauá publicada tem até 3 h (regra de 'dados atrasados' do produto).
- Alvo: só horas observadas de Porto Mauá (horas interpoladas, travadas ou com oscilação ficam fora). A cota diária do HidroWeb serve só
  para conferir picos que a telemetria perdeu.
- Folds: ano hidrológico começando em 1º de março, deixa-um-ano-de-fora, carência de 72 h; a cheia de mai/2024 é um fold
  próprio, fora das tabelas principais e relatada à parte. Tudo o que aprende (Foz, faixas, modelos) aprende só nos outros folds.
- Métodos: persistência; tendência das últimas 6 h amortecida (meia-vida 12 h); propagação da Foz (ΔH = β·ΔQ da defluência defasada, β por
  antecedência e faixa de cota); legado congelado (`legacy/`, sem chuva, como em produção); legado com chuva perfeita (teto: ERA5 observado);
  legado com chuva prevista real (Previous Runs ECMWF IFS 0,25, só o previous_dayN já publicado na emissão, latência de 12 h).
- Fase 4 (`src/models/ladder.py`), alvo ΔH por antecedência: 'M1 regressão quantílica' (linear por quantis, em cascata conforme a leitura de
  Alto Uruguai e Itapiranga existe); 'M2 LightGBM' (quantílico, grade monotônica/nativa escolhida nos pares aninhados);
  'M1 + chuva prevista ECMWF' (M1 com a chuva prevista publicada); 'M1 + chuva perfeita (teto)' (M1 com o ERA5 observado: teto, não é previsão).
- Faixa P10-P90 e P(H >= limiar): nos baselines, erro empírico nos folds de treino (`src/backtest/uncertainty.py`); nos modelos da
  Fase 4, quantis do próprio modelo com calibração conformal nos pares aninhados. Não há previsão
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

| fold | período | emissões pontuáveis | eventos >= 800 (telemetria) | eventos >= 720 (telemetria) | eventos >= 800 só na cota diária | MAE 24 h persistência | MAE 24 h tendência amortecida | MAE 24 h propagação da Foz | MAE 24 h legado (produção, sem chuva) | MAE 24 h M1 regressão quantílica | MAE 24 h M2 LightGBM |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ano_2019 | 2018-12-22..2020-03-01 | 5216 | 0 | 0 | 2 | 22 | 27 | 20 | 31 | 16 | 15 |
| ano_2020 | 2020-03-01..2021-03-01 | 3903 | 1 | 1 | 0 | 26 | 24 | 24 | 51 | 15 | 11 |
| ano_2021 | 2021-03-01..2022-03-01 | 4910 | 0 | 0 | 0 | 22 | 28 | 21 | 36 | 15 | 8 |
| ano_2022 | 2022-03-01..2023-03-01 | 7658 | 3 | 4 | 1 | 43 | 43 | 30 | 49 | 16 | 12 |
| ano_2023 | 2023-03-01..2024-03-01 | 7288 | 6 | 10 | 3 | 52 | 49 | 36 | 57 | 18 | 15 |
| ano_2024 | 2024-03-01..2024-04-15 + 2024-06-01..2025-03-01 | 7473 | 3 | 6 | 0 | 38 | 43 | 30 | 44 | 18 | 14 |
| cheia_2024_05 | 2024-04-15..2024-06-01 | 1056 | 1 | 1 | 0 | 98 | 81 | 66 | 104 | 30 | 36 |
| ano_2025 | 2025-03-01..2025-12-07 | 5631 | 2 | 4 | 0 | 41 | 42 | 31 | 54 | 18 | 15 |

### Picos >= 800 cm que a telemetria perdeu (cota diária HidroWeb)

| dias | dias >= 800 | pico diário (cm) | horas com telemetria no dia do pico | máx. telemetria no dia do pico (cm) |
|---|---|---|---|---|
| 2019-05-13..2019-05-13 | 1 | 882 | 0 |  |
| 2019-06-01..2019-06-01 | 1 | 890 | 0 |  |
| 2022-05-05..2022-05-06 | 2 | 1001 | 0 |  |
| 2023-10-06..2023-10-11 | 6 | 1338 | 0 |  |
| 2023-10-13..2023-10-14 | 2 | 944 | 0 |  |
| 2023-10-18..2023-10-21 | 4 | 1518 | 0 |  |

## Fase 4: escada de modelos

Gerado a partir de `data/processed/backtest/fase4/` (`python -m src.models.ladder`, treino fora da amostra por fold).
Tudo nesta seção é o scorecard (a): sem chuva futura, faixa de decisão 600-1000 cm, agregado sem a cheia de mai/2024,
que aparece na última coluna. Folds regulares: ano_2019, ano_2020, ano_2021, ano_2022, ano_2023, ano_2024, ano_2025. O holdout não foi aberto.

**Critérios, fixados antes dos resultados (revisão do Claude):**
- só contam folds com pelo menos 30 pares na faixa (ano_2019 tem 4 e ano_2021 tem 0 até 36 h); o pior fold
  também sai só deles;
- um degrau entra se o MAE na faixa for menor que o da propagação da Foz no agregado e em pelo menos 4 folds
  válidos, em cada antecedência (com 5 folds válidos, 4 de 5: mais duro que os 4 de 7 fixados antes de contar os pares);
- o M2 (LightGBM) só entra se, além disso, tiver MAE ao menos 5% abaixo do M1 em 70% dos folds válidos
  (4 de 5), na maioria das antecedências >= 12 h (4 de 7), sem piorar o Brier de P(H >= 800) em 24 e 48 h;
- com ~21 eventos, empate fica com o mais simples.

### Veredito por antecedência (MAE na faixa, cm)

| antecedência | MAE propagação da Foz | MAE M1 regressão quantílica | M1 regressão quantílica vence a Foz (folds) | MAE M2 LightGBM | M2 LightGBM vence a Foz (folds) | folds com M2 >= 5% melhor que M1 |
|---|---|---|---|---|---|---|
| 1 h | 17 | 2 | sim (5/5) | 2 | sim (5/5) | 1/5 |
| 3 h | 27 | 4 | sim (5/5) | 5 | sim (5/5) | 2/5 |
| 6 h | 40 | 7 | sim (5/5) | 9 | sim (5/5) | 1/5 |
| 12 h | 63 | 15 | sim (5/5) | 20 | sim (5/5) | 0/5 |
| 18 h | 81 | 27 | sim (5/5) | 30 | sim (5/5) | 1/5 |
| 24 h | 94 | 43 | sim (5/5) | 43 | sim (5/5) | 1/5 |
| 36 h | 143 | 84 | sim (5/5) | 81 | sim (5/5) | 2/5 |
| 48 h | 186 | 123 | sim (5/5) | 130 | sim (5/5) | 0/5 |
| 60 h | 214 | 153 | sim (5/5) | 163 | sim (5/5) | 0/5 |
| 72 h | 230 | 175 | sim (5/5) | 188 | sim (5/5) | 0/5 |

- **M1 contra a Foz:** vence em todas as antecedências.
- **M2 contra o M1:** ganho de pelo menos 5% em 70% dos folds em 0 de 7 antecedências >= 12 h; Brier 24/48 h M1 0.0034/0.0092, M2 0.0037/0.0097. Não entra: fica o M1, que é mais simples.
- **Modelo escolhido:** M1 regressão quantílica.

### MAE na faixa por fold, 6 h (cm)

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 193 | 80 |  | 66 | 50 | 49 | 67 | 57 | 54 | ano_2020 (80) |
| tendência amortecida | 160 | 43 |  | 28 | 23 | 32 | 33 | 28 | 24 | ano_2020 (43) |
| propagação da Foz | 194 | 67 |  | 46 | 36 | 35 | 48 | 40 | 36 | ano_2020 (67) |
| M1 regressão quantílica | 173 | 10 |  | 7 | 6 | 8 | 8 | 7 | 7 | ano_2020 (10) |
| M2 LightGBM | 156 | 10 |  | 11 | 8 | 9 | 8 | 9 | 10 | ano_2022 (11) |
| n (pares) | 4 | 63 | 0 | 506 | 880 | 529 | 295 | 2277 | 223 |  |

### MAE na faixa por fold, 12 h (cm)

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 225 | 146 |  | 112 | 84 | 82 | 107 | 95 | 94 | ano_2020 (146) |
| tendência amortecida | 193 | 103 |  | 61 | 52 | 66 | 70 | 61 | 55 | ano_2020 (103) |
| propagação da Foz | 226 | 111 |  | 70 | 56 | 55 | 73 | 63 | 51 | ano_2020 (111) |
| M1 regressão quantílica | 224 | 19 |  | 15 | 13 | 16 | 17 | 15 | 16 | ano_2020 (19) |
| M2 LightGBM | 224 | 28 |  | 21 | 19 | 18 | 18 | 20 | 20 | ano_2020 (28) |
| n (pares) | 4 | 68 | 0 | 591 | 989 | 576 | 339 | 2567 | 257 |  |

### MAE na faixa por fold, 24 h (cm)

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 262 | 248 |  | 185 | 142 | 128 | 165 | 155 | 157 | ano_2020 (248) |
| tendência amortecida | 255 | 222 |  | 141 | 108 | 125 | 138 | 127 | 119 | ano_2020 (222) |
| propagação da Foz | 261 | 179 |  | 98 | 87 | 84 | 103 | 94 | 83 | ano_2020 (179) |
| M1 regressão quantílica | 268 | 74 |  | 42 | 41 | 41 | 49 | 43 | 46 | ano_2020 (74) |
| M2 LightGBM | 262 | 80 |  | 43 | 43 | 35 | 49 | 43 | 54 | ano_2020 (80) |
| n (pares) | 4 | 81 | 0 | 747 | 1181 | 682 | 445 | 3140 | 340 |  |

### MAE na faixa por fold, 48 h (cm)

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 314 | 358 | 6 | 256 | 227 | 183 | 215 | 226 | 217 | ano_2020 (358) |
| tendência amortecida | 291 | 374 | 18 | 246 | 207 | 186 | 224 | 219 | 186 | ano_2020 (374) |
| propagação da Foz | 286 | 322 | 9 | 194 | 183 | 156 | 200 | 186 | 152 | ano_2020 (322) |
| M1 regressão quantílica | 291 | 201 | 279 | 111 | 130 | 108 | 129 | 123 | 88 | ano_2020 (201) |
| M2 LightGBM | 263 | 229 | 185 | 121 | 136 | 115 | 137 | 130 | 108 | ano_2020 (229) |
| n (pares) | 4 | 104 | 5 | 953 | 1342 | 826 | 559 | 3793 | 417 |  |

### MAE na faixa por fold, 72 h (cm)

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 318 | 376 | 34 | 270 | 272 | 216 | 222 | 254 | 274 | ano_2020 (376) |
| tendência amortecida | 317 | 425 | 27 | 282 | 263 | 233 | 255 | 264 | 267 | ano_2020 (425) |
| propagação da Foz | 297 | 363 | 26 | 242 | 236 | 191 | 228 | 230 | 219 | ano_2020 (363) |
| M1 regressão quantílica | 269 | 283 | 235 | 160 | 192 | 154 | 167 | 175 | 140 | ano_2020 (283) |
| M2 LightGBM | 269 | 274 | 107 | 160 | 217 | 166 | 183 | 188 | 165 | ano_2020 (274) |
| n (pares) | 4 | 116 | 3 | 949 | 1396 | 883 | 577 | 3928 | 477 |  |

### Acerto do lado de 800 cm por fold, 24 h (%, previsão central, faixa de decisão)

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 100 | 56 |  | 79 | 84 | 89 | 87 | 84 | 85 | ano_2020 (56) |
| tendência amortecida | 100 | 65 |  | 86 | 86 | 83 | 83 | 85 | 91 | ano_2020 (65) |
| propagação da Foz | 100 | 79 |  | 88 | 91 | 96 | 91 | 91 | 92 | ano_2020 (79) |
| M1 regressão quantílica | 100 | 90 |  | 96 | 94 | 93 | 94 | 94 | 97 | ano_2020 (90) |
| M2 LightGBM | 100 | 89 |  | 95 | 93 | 96 | 88 | 93 | 97 | ano_2025 (88) |
| n (pares) | 4 | 81 | 0 | 747 | 1181 | 682 | 445 | 3140 | 340 |  |

### Brier de P(H >= 800) por fold, 24 h (todas as emissões do fold)

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 0 | 0.0059 | 0 | 0.0137 | 0.016 | 0.0091 | 0.0084 | 0.0087 | 0.032 | ano_2023 (0.0160) |
| tendência amortecida | 0 | 0.0034 | 0 | 0.0111 | 0.015 | 0.01 | 0.0071 | 0.0079 | 0.0267 | ano_2023 (0.0150) |
| propagação da Foz | 0 | 0.0052 | 0 | 0.0082 | 0.0119 | 0.0036 | 0.007 | 0.0057 | 0.0167 | ano_2023 (0.0119) |
| M1 regressão quantílica | 0 | 0.0016 | 0 | 0.0033 | 0.007 | 0.0043 | 0.0047 | 0.0034 | 0.0074 | ano_2023 (0.0070) |
| M2 LightGBM | 0 | 0.0024 | 0 | 0.0039 | 0.0079 | 0.0028 | 0.0067 | 0.0037 | 0.0106 | ano_2023 (0.0079) |
| n (pares) | 5173 | 3027 | 4147 | 7503 | 6997 | 7420 | 5206 | 39473 | 1056 |  |

### Acerto do lado de 800 cm por fold, 48 h (%, previsão central, faixa de decisão)

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 100 | 66 | 100 | 71 | 78 | 89 | 86 | 79 | 81 | ano_2020 (66) |
| tendência amortecida | 100 | 48 | 100 | 77 | 81 | 78 | 80 | 79 | 86 | ano_2020 (48) |
| propagação da Foz | 100 | 62 | 100 | 79 | 84 | 91 | 86 | 84 | 88 | ano_2020 (62) |
| M1 regressão quantílica | 100 | 72 | 100 | 92 | 88 | 94 | 93 | 91 | 94 | ano_2020 (72) |
| M2 LightGBM | 100 | 78 | 100 | 87 | 87 | 92 | 92 | 88 | 94 | ano_2020 (78) |
| n (pares) | 4 | 104 | 5 | 953 | 1342 | 826 | 559 | 3793 | 417 |  |

### Brier de P(H >= 800) por fold, 48 h (todas as emissões do fold)

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 0.0001 | 0.007 | 0.0001 | 0.0325 | 0.0334 | 0.0092 | 0.0133 | 0.0161 | 0.0769 | ano_2023 (0.0334) |
| tendência amortecida | 0.0001 | 0.0094 | 0.0001 | 0.0289 | 0.0295 | 0.011 | 0.0117 | 0.0151 | 0.0704 | ano_2023 (0.0295) |
| propagação da Foz | 0.0001 | 0.0095 | 0 | 0.025 | 0.0283 | 0.0073 | 0.0113 | 0.0134 | 0.0666 | ano_2023 (0.0283) |
| M1 regressão quantílica | 0 | 0.0072 | 0.0001 | 0.0128 | 0.02 | 0.0073 | 0.0094 | 0.0092 | 0.0406 | ano_2023 (0.0200) |
| M2 LightGBM | 0 | 0.0064 | 0 | 0.014 | 0.0207 | 0.0078 | 0.0103 | 0.0097 | 0.0398 | ano_2023 (0.0207) |
| n (pares) | 5149 | 3003 | 4107 | 7448 | 6938 | 7420 | 5148 | 39213 | 1056 |  |

### Erro do pico por fold, 24 h (|altura| / |hora| médios por evento >= 800 cm)

Pico previsto = maior previsão central com hora válida no evento ± 24 h; atraso positivo = pico previsto depois do observado.

| método | ano_2020 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior evento |
|---|---|---|---|---|---|---|---|---|
| persistência | 0 cm / 26 h | 0 cm / 26 h | 0 cm / 26 h | 0 cm / 26 h | 0 cm / 26 h | 0 cm / 26 h | 0 cm / 26 h | 2020-06-12 17h: +0 cm, +26 h |
| tendência amortecida | 257 cm / 1 h | 164 cm / 7 h | 118 cm / 20 h | 216 cm / 16 h | 116 cm / 16 h | 156 cm / 15 h | 255 cm / 6 h | 2023-06-25 04h: +367 cm, +19 h |
| propagação da Foz | 169 cm / 12 h | 47 cm / 14 h | 76 cm / 12 h | 70 cm / 15 h | 38 cm / 10 h | 70 cm / 13 h | 15 cm / 9 h | 2020-06-12 17h: +169 cm, +12 h |
| M1 regressão quantílica | 115 cm / 1 h | 105 cm / 3 h | 61 cm / 8 h | 53 cm / 9 h | 56 cm / 4 h | 71 cm / 6 h | 220 cm / 8 h | 2022-05-31 11h: +181 cm, +1 h |
| M2 LightGBM | 96 cm / 3 h | 76 cm / 7 h | 114 cm / 10 h | 65 cm / 7 h | 66 cm / 4 h | 89 cm / 7 h | 23 cm / 29 h | 2023-09-10 07h: +199 cm, -1 h |

### Erro do pico por fold, 48 h (|altura| / |hora| médios por evento >= 800 cm)

Pico previsto = maior previsão central com hora válida no evento ± 24 h; atraso positivo = pico previsto depois do observado.

| método | ano_2020 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior evento |
|---|---|---|---|---|---|---|---|---|
| persistência | 78 cm / 32 h | 0 cm / 50 h | 119 cm / 41 h | 241 cm / 33 h | 13 cm / 36 h | 101 cm / 40 h | 0 cm / 50 h | 2023-06-25 04h: -510 cm, +26 h |
| tendência amortecida | 352 cm / 25 h | 237 cm / 30 h | 163 cm / 33 h | 242 cm / 28 h | 122 cm / 30 h | 203 cm / 30 h | 375 cm / 29 h | 2023-06-25 04h: -396 cm, +26 h |
| propagação da Foz | 173 cm / 32 h | 105 cm / 24 h | 131 cm / 22 h | 188 cm / 27 h | 93 cm / 28 h | 135 cm / 25 h | 133 cm / 15 h | 2023-06-25 04h: -284 cm, +26 h |
| M1 regressão quantílica | 49 cm / 23 h | 91 cm / 17 h | 136 cm / 23 h | 86 cm / 20 h | 68 cm / 25 h | 100 cm / 21 h | 10 cm / 15 h | 2023-11-05 01h: -283 cm, +29 h |
| M2 LightGBM | 17 cm / 27 h | 182 cm / 18 h | 143 cm / 22 h | 56 cm / 20 h | 39 cm / 20 h | 109 cm / 21 h | 43 cm / 49 h | 2023-11-19 05h: -319 cm, +33 h |

Pico em 24 h, evento a evento (erro de altura, erro de hora):

| evento (pico UTC) | fold | pico obs (cm) | persistência | tendência amortecida | propagação da Foz | M1 regressão quantílica | M2 LightGBM |
|---|---|---|---|---|---|---|---|
| 2020-06-12 17h | ano_2020 | 814 | +0 cm, +26 h | +257 cm, +1 h | +169 cm, +12 h | +115 cm, -1 h | +96 cm, +3 h |
| 2022-05-31 11h | ano_2022 | 1226 | +0 cm, +26 h | +137 cm, +11 h | +126 cm, +4 h | +181 cm, +1 h | +69 cm, +4 h |
| 2022-06-24 23h | ano_2022 | 1084 | +0 cm, +26 h | +81 cm, -1 h | -6 cm, +32 h | -35 cm, +4 h | -61 cm, +10 h |
| 2022-10-13 10h | ano_2022 | 1189 | +0 cm, +26 h | +275 cm, +9 h | +9 cm, +5 h | +100 cm, +3 h | -98 cm, +7 h |
| 2023-06-25 04h | ano_2023 | 803 | +0 cm, +26 h | +367 cm, +19 h | +60 cm, +11 h | +60 cm, +7 h | -75 cm, +17 h |
| 2023-07-14 05h | ano_2023 | 1116 | +0 cm, +26 h | +79 cm, +13 h | +123 cm, +0 h | +49 cm, +1 h | +100 cm, +9 h |
| 2023-09-10 07h | ano_2023 | 803 | +0 cm, +26 h | +48 cm, +19 h | +18 cm, +9 h | +33 cm, +3 h | +199 cm, -1 h |
| 2023-10-22 20h | ano_2023 | 822 | +0 cm, +26 h | +0 cm, +26 h | -76 cm, +26 h | -159 cm, +26 h | -180 cm, +26 h |
| 2023-11-05 01h | ano_2023 | 1438 | +0 cm, +26 h | +122 cm, +20 h | +20 cm, +7 h | -25 cm, +5 h | +104 cm, +6 h |
| 2023-11-19 05h | ano_2023 | 1695 | +0 cm, +26 h | +93 cm, +22 h | +161 cm, -19 h | -38 cm, -8 h | +24 cm, +2 h |
| 2024-05-04 19h | cheia_2024_05 | 1501 | +0 cm, +26 h | +255 cm, +6 h | +15 cm, -9 h | +220 cm, -8 h | -23 cm, +29 h |
| 2024-07-09 18h | ano_2024 | 894 | +0 cm, +26 h | +141 cm, +10 h | +104 cm, +0 h | +75 cm, +0 h | +83 cm, -6 h |
| 2024-10-12 13h | ano_2024 | 809 | +0 cm, +26 h | +243 cm, +18 h | +50 cm, +19 h | +56 cm, +12 h | +77 cm, +11 h |
| 2024-12-09 09h | ano_2024 | 803 | +0 cm, +26 h | +263 cm, +19 h | -57 cm, +26 h | -29 cm, +15 h | -36 cm, +3 h |
| 2025-06-24 19h | ano_2025 | 801 | +0 cm, +26 h | +108 cm, +19 h | +6 cm, +15 h | +32 cm, +6 h | +69 cm, +6 h |
| 2025-07-01 01h | ano_2025 | 1203 | +0 cm, +26 h | +123 cm, +14 h | +70 cm, +6 h | +80 cm, +2 h | +64 cm, +1 h |

### Cobertura P10-P90 na faixa conhecida na emissão, antes e depois do conformal (%, alvo 75-85)

Critério de aceite (decisão do usuário, 08/12/2026): emissões com a cota publicada ou a mediana do próprio método em
600-1000 cm. Conformal por quantil, antecedência e grupo (faixa de max(cota, P95 previsto) x tendência de 6 h),
calibrado nas previsões dos pares aninhados (nenhuma linha do fold testado).

| método | quantis | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M1 regressão quantílica | antes do conformal | 76 | 75 | 73 | 72 | 72 | 71 | 68 | 71 | 71 | 69 |
| M1 regressão quantílica | depois do conformal | 79 | 79 | 80 | 78 | 78 | 77 | 76 | 78 | 79 | 79 |
| M2 LightGBM | antes do conformal | 71 | 68 | 64 | 61 | 57 | 56 | 55 | 64 | 61 | 62 |
| M2 LightGBM | depois do conformal | 80 | 80 | 79 | 79 | 80 | 78 | 77 | 79 | 76 | 76 |

**Ao lado, a faixa do scorecard.** Ela inclui as emissões em que só a cota observada caiu em 600-1000 cm. Esse recorte
é escolhido pelo resultado: são as subidas que nada na emissão anunciava (tabela seguinte), e nenhuma previsão
calibrada as cobre a 80%.

| método | recorte | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|---|
| propagação da Foz | faixa conhecida na emissão | 78 | 78 | 77 | 72 | 71 | 67 | 62 | 63 | 64 | 64 |
| propagação da Foz | faixa do scorecard | 75 | 73 | 71 | 64 | 62 | 57 | 48 | 46 | 46 | 46 |
| propagação da Foz | n só pela observação | 90 | 143 | 220 | 366 | 453 | 564 | 876 | 1179 | 1293 | 1364 |
| M1 regressão quantílica | faixa conhecida na emissão | 79 | 79 | 80 | 78 | 78 | 77 | 76 | 78 | 79 | 79 |
| M1 regressão quantílica | faixa do scorecard | 79 | 79 | 79 | 77 | 77 | 74 | 71 | 69 | 69 | 67 |
| M1 regressão quantílica | n só pela observação | 25 | 42 | 74 | 164 | 284 | 402 | 608 | 880 | 1103 | 1278 |
| M2 LightGBM | faixa conhecida na emissão | 80 | 80 | 79 | 79 | 80 | 78 | 77 | 79 | 76 | 76 |
| M2 LightGBM | faixa do scorecard | 79 | 79 | 78 | 77 | 77 | 75 | 71 | 71 | 68 | 67 |
| M2 LightGBM | n só pela observação | 28 | 38 | 70 | 178 | 284 | 367 | 576 | 900 | 1095 | 1203 |

Mesmo recorte no scorecard (b), com a chuva prevista:

| método | recorte | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M1 regressão quantílica | faixa conhecida na emissão | 78 | 75 | 74 | 73 | 75 | 75 | 77 | 76 | 77 | 78 |
| M1 regressão quantílica | faixa do scorecard | 77 | 74 | 72 | 71 | 72 | 70 | 67 | 62 | 63 | 63 |
| M1 regressão quantílica | n só pela observação | 8 | 12 | 24 | 35 | 69 | 114 | 201 | 323 | 441 | 512 |
| M1 + chuva prevista ECMWF | faixa conhecida na emissão | 80 | 78 | 78 | 79 | 79 | 76 | 76 | 73 | 78 | 83 |
| M1 + chuva prevista ECMWF | faixa do scorecard | 80 | 78 | 77 | 77 | 76 | 72 | 69 | 65 | 67 | 69 |
| M1 + chuva prevista ECMWF | n só pela observação | 8 | 11 | 23 | 34 | 68 | 109 | 176 | 264 | 315 | 405 |

Cobertura P10-P90 por fold na faixa conhecida na emissão, 24 h (%; n do M1):

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| M1 regressão quantílica |  | 77 |  | 76 | 81 | 79 | 62 | 77 | 90 | ano_2025 (62) |
| M2 LightGBM |  | 59 |  | 85 | 86 | 71 | 59 | 78 | 90 | ano_2025 (59) |
| propagação da Foz |  | 68 |  | 71 | 64 | 73 | 59 | 67 | 72 | ano_2025 (59) |
| n (pares) | 0 | 66 | 0 | 600 | 1037 | 582 | 349 | 2634 | 262 |  |

Cobertura P10-P90 por fold na faixa conhecida na emissão, 48 h (%; n do M1):

| método | ano_2019 | ano_2020 | ano_2021 | ano_2022 | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|---|---|---|---|
| M1 regressão quantílica |  | 43 | 0 | 83 | 77 | 86 | 65 | 78 | 83 | ano_2020 (43) |
| M2 LightGBM |  | 19 |  | 94 | 77 | 77 | 69 | 79 | 93 | ano_2020 (19) |
| propagação da Foz |  | 51 |  | 59 | 56 | 78 | 65 | 63 | 79 | ano_2020 (51) |
| n (pares) | 0 | 70 | 5 | 665 | 1078 | 604 | 359 | 2781 | 257 |  |

### Subidas inesperadas: cota abaixo de 600 cm na emissão e rio >= 800 cm depois

Emissões com a cota publicada abaixo de 600 cm em que o rio estava em 800 cm ou mais L horas depois,
e a P(H >= 800) que cada método deu nelas. Inclui a cheia de mai/2024. 'Eventos' conta os eventos >= 800 cm distintos.

| antecedência | emissões | eventos | propagação da Foz: P mediana | propagação da Foz: P >= 0,5 | M1 regressão quantílica: P mediana | M1 regressão quantílica: P >= 0,5 | M2 LightGBM: P mediana | M2 LightGBM: P >= 0,5 |
|---|---|---|---|---|---|---|---|---|
| 24 h | 149 | 14 | 0.03 | 22% | 0.27 | 38% | 0.48 | 48% |
| 36 h | 266 | 14 | 0.03 | 18% | 0.21 | 26% | 0.25 | 33% |
| 48 h | 365 | 13 | 0.02 | 10% | 0.1 | 16% | 0.15 | 16% |
| 60 h | 455 | 13 | 0.02 | 5% | 0.07 | 8% | 0.11 | 4% |
| 72 h | 540 | 13 | 0.02 | 2% | 0.07 | 2% | 0.11 | 3% |

Por evento, M1 regressão quantílica: emissões: P mediana / P máxima.

| evento (pico UTC) | fold | pico obs (cm) | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|
| 2020-06-12 17h | ano_2020 | 814 | 9: 0.72 / 0.94 | 18: 0.18 / 0.85 | 18: 0.09 / 0.19 | 18: 0.00 / 0.05 | 18: 0.00 / 0.00 |
| 2022-05-31 11h | ano_2022 | 1226 | 14: 0.13 / 0.82 | 26: 0.09 / 0.83 | 38: 0.07 / 0.71 | 50: 0.07 / 0.62 | 62: 0.07 / 0.52 |
| 2022-06-24 23h | ano_2022 | 1084 | 15: 0.62 / 0.98 | 27: 0.44 / 0.94 | 39: 0.29 / 0.71 | 51: 0.17 / 0.52 | 63: 0.09 / 0.34 |
| 2022-10-13 10h | ano_2022 | 1189 | 21: 0.99 / 1.00 | 33: 0.91 / 1.00 | 45: 0.41 / 0.97 | 57: 0.19 / 0.86 | 59: 0.07 / 0.70 |
| 2023-06-25 04h | ano_2023 | 803 | 4: 0.04 / 0.12 | 4: 0.01 / 0.02 | 4: 0.00 / 0.00 | 4: 0.00 / 0.00 | 4: 0.00 / 0.00 |
| 2023-07-14 05h | ano_2023 | 1116 | 18: 0.34 / 0.96 | 30: 0.20 / 0.96 | 42: 0.15 / 0.81 | 54: 0.06 / 0.66 | 66: 0.05 / 0.44 |
| 2023-11-05 01h | ano_2023 | 1438 | 10: 0.23 / 0.55 | 22: 0.29 / 0.65 | 34: 0.06 / 0.56 | 46: 0.06 / 0.43 | 58: 0.07 / 0.30 |
| 2023-11-19 05h | ano_2023 | 1695 | 3: 0.12 / 0.15 | 15: 0.25 / 0.33 | 27: 0.19 / 0.33 | 39: 0.11 / 0.29 | 50: 0.09 / 0.22 |
| 2024-05-04 19h | cheia_2024_05 | 1501 | 12: 0.19 / 0.98 | 24: 0.01 / 0.99 | 36: 0.02 / 0.94 | 48: 0.06 / 0.88 | 60: 0.09 / 0.72 |
| 2024-07-09 18h | ano_2024 | 894 | 16: 0.91 / 0.98 | 28: 0.53 / 0.94 | 36: 0.19 / 0.72 | 36: 0.05 / 0.29 | 36: 0.07 / 0.08 |
| 2024-10-12 13h | ano_2024 | 809 | 7: 0.03 / 0.25 | 7: 0.09 / 0.13 | 7: 0.00 / 0.00 | 7: 0.00 / 0.04 | 7: 0.00 / 0.00 |
| 2024-12-09 09h | ano_2024 | 803 | 4: 0.04 / 0.09 | 4: 0.22 / 0.22 | 4: 0.11 / 0.16 | 4: 0.00 / 0.00 | 4: 0.00 / 0.00 |
| 2025-06-24 19h | ano_2025 | 801 | 3: 0.29 / 0.44 | 3: 0.12 / 0.13 |  |  |  |
| 2025-07-01 01h | ano_2025 | 1203 | 13: 0.05 / 0.34 | 25: 0.04 / 0.50 | 35: 0.05 / 0.41 | 41: 0.08 / 0.42 | 53: 0.09 / 0.29 |

Scorecard (b), com a chuva prevista (2024-02 até o holdout):

| antecedência | emissões | eventos | M1 regressão quantílica: P mediana | M1 regressão quantílica: P >= 0,5 | M1 + chuva prevista ECMWF: P mediana | M1 + chuva prevista ECMWF: P >= 0,5 |
|---|---|---|---|---|---|---|
| 24 h | 55 | 6 | 0.09 | 27% | 0.16 | 27% |
| 36 h | 91 | 6 | 0.09 | 21% | 0.13 | 24% |
| 48 h | 118 | 5 | 0.03 | 12% | 0.14 | 14% |
| 60 h | 136 | 5 | 0.05 | 4% | 0.13 | 9% |
| 72 h | 160 | 5 | 0.05 | 2% | 0.14 | 8% |

### Modelos de reserva (tarefa 5): MAE na faixa (cm), agregado

Cada reserva roda em todas as emissões como se a fonte tivesse caído. O M1 já usa as reservas sem Alto Uruguai e
sem Itapiranga quando a leitura falta no histórico.

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 21 | 35 | 57 | 96 | 130 | 159 | 205 | 231 | 248 | 260 |
| propagação da Foz | 17 | 27 | 41 | 63 | 81 | 95 | 146 | 190 | 218 | 236 |
| M1 regressão quantílica | 2 | 4 | 7 | 15 | 28 | 44 | 85 | 125 | 155 | 178 |
| M1 reserva sem Alto Uruguai | 3 | 5 | 11 | 22 | 33 | 47 | 87 | 127 | 157 | 179 |
| M1 reserva sem Itapiranga | 2 | 4 | 8 | 18 | 31 | 46 | 87 | 125 | 156 | 177 |
| M1 reserva sem ONS | 2 | 4 | 8 | 16 | 30 | 50 | 93 | 129 | 155 | 177 |
| n (pares) | 2072 | 2143 | 2247 | 2529 | 2813 | 3021 | 3329 | 3622 | 3674 | 3659 |

Cobertura P10-P90 / P5-P95 das reservas (%):

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 76 / 86 | 74 / 83 | 70 / 80 | 63 / 74 | 59 / 71 | 56 / 68 | 51 / 66 | 49 / 60 | 48 / 60 | 48 / 61 |
| propagação da Foz | 75 / 85 | 73 / 84 | 71 / 81 | 64 / 77 | 61 / 74 | 57 / 68 | 48 / 60 | 46 / 55 | 46 / 57 | 46 / 56 |
| M1 regressão quantílica | 79 / 89 | 79 / 90 | 79 / 89 | 77 / 89 | 77 / 87 | 74 / 86 | 71 / 83 | 69 / 80 | 69 / 81 | 67 / 80 |
| M1 reserva sem Alto Uruguai | 79 / 90 | 79 / 89 | 77 / 88 | 77 / 88 | 76 / 86 | 74 / 85 | 71 / 83 | 68 / 80 | 69 / 81 | 67 / 79 |
| M1 reserva sem Itapiranga | 80 / 90 | 78 / 89 | 78 / 89 | 78 / 89 | 77 / 88 | 75 / 86 | 71 / 83 | 69 / 80 | 68 / 81 | 67 / 80 |
| M1 reserva sem ONS | 79 / 90 | 79 / 89 | 78 / 89 | 77 / 88 | 77 / 88 | 75 / 86 | 73 / 84 | 70 / 82 | 69 / 82 | 67 / 79 |

### Calibração isotônica de P(H >= 800) (candidata)

Ajustada nas previsões dos pares aninhados já com o conformal; adotada só se o Brier melhorar em 24 e 48 h no agregado
e na maioria dos folds com evento. 'M1 + chuva prevista ECMWF' é julgado no período (b).

| método | antecedência | Brier conformal | Brier isotônica | folds com evento em que a isotônica ganha | adotada |
|---|---|---|---|---|---|
| M1 regressão quantílica | 24 h | 0.0034 | 0.0034 | 2/5 | não |
| M1 regressão quantílica | 48 h | 0.0092 | 0.009 | 3/5 | não |
| M1 + chuva prevista ECMWF | 24 h | 0.004 | 0.0033 | 2/2 | não |
| M1 + chuva prevista ECMWF | 48 h | 0.0071 | 0.0073 | 1/2 | não |
| M1 + chuva perfeita (teto) | 24 h | 0.0033 | 0.0033 | 2/5 | não |
| M1 + chuva perfeita (teto) | 48 h | 0.0075 | 0.0077 | 1/5 | não |
| M2 LightGBM | 24 h | 0.0037 | 0.0036 | 3/5 | não |
| M2 LightGBM | 48 h | 0.0097 | 0.0099 | 3/5 | não |
| M1 reserva sem Alto Uruguai | 24 h | 0.0036 | 0.0035 | 2/5 | não |
| M1 reserva sem Alto Uruguai | 48 h | 0.0093 | 0.0092 | 3/5 | não |
| M1 reserva sem Itapiranga | 24 h | 0.0034 | 0.0034 | 3/5 | não |
| M1 reserva sem Itapiranga | 48 h | 0.0093 | 0.0094 | 3/5 | não |
| M1 reserva sem ONS | 24 h | 0.0037 | 0.0035 | 2/5 | não |
| M1 reserva sem ONS | 48 h | 0.0096 | 0.0092 | 4/5 | não |

### Chuva no M1, scorecard (b) (2024-02 até o holdout): MAE na faixa (cm), agregado

'M1 + chuva perfeita (teto)' usa o ERA5 observado como se fosse previsão: é o teto, não é previsão. A chuva prevista entra numa
antecedência se tiver MAE ao menos 5% abaixo do M1 no agregado e em todos os folds válidos do período (b):
é mais uma fonte que pode cair ao vivo, e empate fica com o mais simples (mesma folga pedida ao M2).

| antecedência | propagação da Foz | M1 regressão quantílica | M1 + chuva prevista ECMWF | M1 + chuva perfeita (teto) | ganho da chuva prevista no agregado | folds com ganho >= 5% | entra | n (pares) |
|---|---|---|---|---|---|---|---|---|
| 1 h | 17 | 2 | 2 | 2 | -0.3% | 0/2 | não | 745 |
| 3 h | 26 | 4 | 4 | 4 | +0.2% | 0/2 | não | 770 |
| 6 h | 39 | 8 | 8 | 8 | +0.8% | 0/2 | não | 815 |
| 12 h | 62 | 16 | 16 | 16 | +1.0% | 0/2 | não | 903 |
| 18 h | 81 | 28 | 28 | 28 | +1.3% | 0/2 | não | 1004 |
| 24 h | 93 | 44 | 44 | 45 | +0.6% | 0/2 | não | 1095 |
| 36 h | 142 | 84 | 80 | 82 | +4.6% | 0/2 | não | 1201 |
| 48 h | 180 | 122 | 107 | 110 | +12.2% | 2/2 | sim | 1341 |
| 60 h | 201 | 148 | 124 | 124 | +16.3% | 2/2 | sim | 1388 |
| 72 h | 214 | 166 | 127 | 127 | +23.3% | 2/2 | sim | 1404 |

- **Chuva prevista ECMWF no M1:** entra em 48 h, 60 h, 72 h. Nas outras fica o M1 sem chuva, que é também a reserva quando a previsão ECMWF não chega.

Chuva no M1 por fold, 24 h (cm):

| método | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|
| propagação da Foz |  | 85 | 106 | 93 | 88 | ano_2025 (106) |
| M1 regressão quantílica |  | 41 | 51 | 44 | 49 | ano_2025 (51) |
| M1 + chuva prevista ECMWF |  | 41 | 50 | 44 | 47 | ano_2025 (50) |
| M1 + chuva perfeita (teto) |  | 42 | 50 | 45 | 46 | ano_2025 (50) |
| n (pares) | 0 | 671 | 424 | 1095 | 314 |  |

Chuva no M1 por fold, 48 h (cm):

| método | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|
| propagação da Foz |  | 159 | 211 | 180 | 181 | ano_2025 (211) |
| M1 regressão quantílica |  | 110 | 139 | 122 | 115 | ano_2025 (139) |
| M1 + chuva prevista ECMWF |  | 95 | 124 | 107 | 96 | ano_2025 (124) |
| M1 + chuva perfeita (teto) |  | 99 | 125 | 110 | 98 | ano_2025 (125) |
| n (pares) | 0 | 801 | 540 | 1341 | 393 |  |

Chuva no M1 por fold, 72 h (cm):

| método | ano_2023 | ano_2024 | ano_2025 | agregado | cheia mai/2024 | pior fold |
|---|---|---|---|---|---|---|
| propagação da Foz |  | 195 | 247 | 214 | 278 | ano_2025 (247) |
| M1 regressão quantílica |  | 156 | 182 | 166 | 202 | ano_2025 (182) |
| M1 + chuva prevista ECMWF |  | 116 | 146 | 127 | 158 | ano_2025 (146) |
| M1 + chuva perfeita (teto) |  | 117 | 143 | 127 | 154 | ano_2025 (143) |
| n (pares) | 0 | 875 | 529 | 1404 | 455 |  |

### Configuração do M2 escolhida nos pares aninhados

Folds em que a escolha foi a monotônica (7 folhas); no resto, a quantílica nativa sem restrição (31 folhas).

| antecedência | monotônica |
|---|---|
| 1 h | 0/8 |
| 3 h | 0/8 |
| 6 h | 0/8 |
| 12 h | 0/8 |
| 18 h | 0/8 |
| 24 h | 0/8 |
| 36 h | 3/8 |
| 48 h | 8/8 |
| 60 h | 8/8 |
| 72 h | 8/8 |

### Degraus não executados

- **Ensemble meteorológico (degrau 3):** o ensemble ECMWF só é arquivado desde 12/2026 e não existe no histórico. Sem
  backtest, não entra (princípio 1). O scorecard (b) mede a previsão determinística ECMWF como substituta.
- **LSTM e redes (degrau 6):** só se o M2 estagnar e houver dados. Com ~21 eventos, não há dados para isso.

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
| M1 regressão quantílica | 2 | 3 | 5 | 9 | 12 | 17 | 27 | 37 | 45 | 52 |
| M2 LightGBM | 1 | 2 | 4 | 7 | 10 | 13 | 23 | 36 | 46 | 55 |
| M1 + chuva perfeita (teto) | 2 | 3 | 5 | 9 | 12 | 16 | 26 | 36 | 42 | 47 |
| n (pares) | 39820 | 39586 | 39320 | 39531 | 39475 | 39473 | 39264 | 39213 | 39035 | 39032 |

### MAE (cm), faixa de decisão (obs, cota na emissão ou previsão de algum método entre 600 e 1000 cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 21 | 36 | 57 | 95 | 127 | 155 | 201 | 228 | 251 | 263 |
| tendência amortecida | 7 | 15 | 29 | 62 | 96 | 128 | 184 | 221 | 253 | 272 |
| propagação da Foz | 18 | 28 | 41 | 63 | 80 | 94 | 144 | 187 | 220 | 238 |
| legado (produção, sem chuva) | 58 | 82 | 105 | 123 | 136 | 147 | 163 | 180 | 203 | 219 |
| legado + chuva perfeita (teto) | 58 | 82 | 105 | 122 | 134 | 143 | 153 | 162 | 177 | 185 |
| M1 regressão quantílica | 2 | 4 | 8 | 16 | 28 | 44 | 84 | 125 | 161 | 185 |
| M2 LightGBM | 3 | 5 | 10 | 20 | 30 | 44 | 82 | 132 | 170 | 198 |
| M1 + chuva perfeita (teto) | 2 | 4 | 8 | 16 | 27 | 43 | 79 | 109 | 132 | 142 |
| n (pares) | 2217 | 2334 | 2481 | 2721 | 3001 | 3215 | 3493 | 3818 | 3969 | 4111 |

**Contra a persistência, na faixa de decisão:**

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| tendência amortecida | vence | vence | vence | vence | vence | vence | vence | vence | não vence | não vence |
| propagação da Foz | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |
| legado (produção, sem chuva) | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence | vence |
| legado + chuva perfeita (teto) | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence | vence |
| M1 regressão quantílica | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |
| M2 LightGBM | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |
| M1 + chuva perfeita (teto) | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |

### Viés (previsão − obs, cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | -1 | -1 | -3 | -5 | -8 | -12 | -21 | -17 | -15 | -5 |
| tendência amortecida | 2 | 3 | 5 | 8 | 9 | 7 | 0 | 3 | 6 | 16 |
| propagação da Foz | -1 | -1 | -3 | -6 | -8 | -8 | -13 | -14 | -14 | -5 |
| legado (produção, sem chuva) | -52 | -75 | -97 | -114 | -124 | -134 | -141 | -131 | -124 | -112 |
| legado + chuva perfeita (teto) | -52 | -75 | -97 | -113 | -123 | -130 | -130 | -113 | -96 | -73 |
| M1 regressão quantílica | -0 | -0 | -1 | -5 | -10 | -18 | -40 | -65 | -92 | -114 |
| M2 LightGBM | -0 | -0 | 0 | 1 | -1 | -5 | -27 | -74 | -106 | -124 |
| M1 + chuva perfeita (teto) | -0 | -0 | -1 | -4 | -10 | -17 | -37 | -51 | -64 | -75 |
| n (pares) | 2217 | 2334 | 2481 | 2721 | 3001 | 3215 | 3493 | 3818 | 3969 | 4111 |

### RMSE (cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 28 | 46 | 74 | 122 | 162 | 197 | 252 | 283 | 310 | 324 |
| tendência amortecida | 11 | 22 | 40 | 82 | 124 | 163 | 233 | 279 | 317 | 339 |
| propagação da Foz | 24 | 38 | 57 | 89 | 114 | 131 | 188 | 237 | 274 | 295 |
| legado (produção, sem chuva) | 76 | 108 | 138 | 163 | 187 | 210 | 235 | 250 | 273 | 290 |
| legado + chuva perfeita (teto) | 76 | 108 | 138 | 162 | 185 | 205 | 219 | 222 | 233 | 238 |
| M1 regressão quantílica | 4 | 9 | 15 | 28 | 46 | 69 | 127 | 180 | 227 | 257 |
| M2 LightGBM | 5 | 10 | 19 | 34 | 48 | 65 | 118 | 184 | 235 | 269 |
| M1 + chuva perfeita (teto) | 4 | 9 | 15 | 28 | 45 | 67 | 118 | 155 | 184 | 198 |
| n (pares) | 2217 | 2334 | 2481 | 2721 | 3001 | 3215 | 3493 | 3818 | 3969 | 4111 |

### MAE (cm) em subida (obs sobe > 5 cm entre a emissão e o alvo)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 14 | 19 | 26 | 36 | 44 | 54 | 64 | 74 | 79 | 87 |
| tendência amortecida | 8 | 13 | 21 | 34 | 43 | 52 | 68 | 78 | 87 | 93 |
| propagação da Foz | 13 | 16 | 21 | 28 | 35 | 41 | 52 | 67 | 73 | 83 |
| legado (produção, sem chuva) | 32 | 40 | 48 | 54 | 59 | 68 | 69 | 78 | 84 | 98 |
| legado + chuva perfeita (teto) | 32 | 40 | 48 | 53 | 58 | 66 | 65 | 71 | 76 | 86 |
| M1 regressão quantílica | 3 | 5 | 8 | 12 | 17 | 24 | 39 | 58 | 69 | 83 |
| M2 LightGBM | 2 | 4 | 6 | 11 | 16 | 21 | 34 | 56 | 68 | 82 |
| M1 + chuva perfeita (teto) | 3 | 5 | 7 | 12 | 16 | 23 | 37 | 52 | 59 | 67 |
| n (pares) | 7832 | 10373 | 12266 | 13715 | 13670 | 13573 | 14833 | 14668 | 15472 | 15147 |

### MAE (cm) em descida (obs desce > 5 cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 11 | 15 | 20 | 28 | 34 | 37 | 49 | 55 | 63 | 67 |
| tendência amortecida | 5 | 9 | 15 | 27 | 34 | 37 | 51 | 58 | 68 | 72 |
| propagação da Foz | 9 | 12 | 15 | 21 | 24 | 26 | 36 | 46 | 54 | 60 |
| legado (produção, sem chuva) | 21 | 28 | 35 | 42 | 39 | 39 | 39 | 41 | 45 | 51 |
| legado + chuva perfeita (teto) | 21 | 28 | 35 | 42 | 39 | 39 | 39 | 41 | 44 | 51 |
| M1 regressão quantílica | 2 | 3 | 5 | 7 | 10 | 13 | 20 | 27 | 31 | 36 |
| M2 LightGBM | 1 | 2 | 3 | 6 | 8 | 10 | 18 | 27 | 34 | 40 |
| M1 + chuva perfeita (teto) | 2 | 3 | 5 | 7 | 10 | 13 | 20 | 27 | 32 | 36 |
| n (pares) | 8802 | 12633 | 14975 | 16884 | 17917 | 19347 | 19481 | 19867 | 19528 | 19805 |

### CRPS (cm), faixa de decisão

Faixa empírica: previsão + quantis do erro medido nos outros folds (grupo: faixa da cota x tendência de 6 h).

| método | CRPS 1 h | CRPS 3 h | CRPS 6 h | CRPS 12 h | CRPS 18 h | CRPS 24 h | CRPS 36 h | CRPS 48 h | CRPS 60 h | CRPS 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 10 | 18 | 32 | 60 | 84 | 107 | 146 | 167 | 182 | 189 |
| tendência amortecida | 5 | 11 | 22 | 47 | 73 | 99 | 141 | 167 | 182 | 192 |
| propagação da Foz | 10 | 16 | 26 | 43 | 57 | 69 | 109 | 143 | 164 | 175 |
| legado (produção, sem chuva) | 31 | 44 | 59 | 73 | 87 | 102 | 124 | 144 | 165 | 176 |
| legado + chuva perfeita (teto) | 31 | 44 | 59 | 72 | 86 | 99 | 115 | 129 | 141 | 146 |
| M1 regressão quantílica | 2 | 3 | 6 | 12 | 20 | 32 | 63 | 94 | 122 | 142 |
| M2 LightGBM | 2 | 4 | 7 | 15 | 23 | 34 | 62 | 96 | 125 | 145 |
| M1 + chuva perfeita (teto) | 2 | 3 | 6 | 12 | 20 | 30 | 56 | 76 | 91 | 99 |

### Cobertura P10-P90 / P5-P95 (%), faixa conhecida na emissão (critério de aceite; alvo 75-85 / 85-95)

Emissões com a cota publicada ou a mediana do próprio método em 600-1000 cm (decisão do usuário, 08/12/2026).

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 80 / 89 | 79 / 88 | 79 / 88 | 78 / 87 | 78 / 87 | 78 / 86 | 77 / 89 | 75 / 86 | 75 / 86 | 77 / 86 |
| tendência amortecida | 78 / 88 | 77 / 88 | 76 / 87 | 74 / 85 | 72 / 83 | 71 / 83 | 69 / 82 | 68 / 77 | 67 / 78 | 67 / 78 |
| propagação da Foz | 78 / 87 | 78 / 88 | 77 / 86 | 72 / 85 | 71 / 83 | 67 / 78 | 62 / 73 | 63 / 72 | 64 / 75 | 64 / 74 |
| legado (produção, sem chuva) | 75 / 85 | 74 / 84 | 72 / 83 | 72 / 83 | 73 / 84 | 74 / 86 | 71 / 84 | 68 / 76 | 68 / 76 | 66 / 75 |
| legado + chuva perfeita (teto) | 75 / 85 | 74 / 84 | 72 / 83 | 72 / 83 | 73 / 84 | 74 / 85 | 70 / 83 | 65 / 74 | 65 / 73 | 64 / 73 |
| M1 regressão quantílica | 79 / 90 | 79 / 90 | 80 / 90 | 78 / 90 | 78 / 89 | 77 / 88 | 76 / 88 | 78 / 87 | 79 / 90 | 79 / 90 |
| M2 LightGBM | 80 / 89 | 80 / 90 | 79 / 90 | 79 / 90 | 80 / 89 | 78 / 90 | 77 / 90 | 79 / 91 | 76 / 91 | 76 / 89 |
| M1 + chuva perfeita (teto) | 79 / 90 | 79 / 90 | 80 / 90 | 77 / 90 | 79 / 89 | 78 / 89 | 78 / 89 | 80 / 88 | 79 / 88 | 78 / 89 |

Ao lado, na faixa de decisão do scorecard, que inclui as emissões que só a cota observada pôs na faixa:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 74 / 83 | 71 / 79 | 67 / 76 | 61 / 72 | 58 / 70 | 55 / 67 | 51 / 65 | 47 / 59 | 47 / 58 | 47 / 59 |
| tendência amortecida | 76 / 87 | 73 / 84 | 69 / 80 | 62 / 74 | 58 / 70 | 54 / 66 | 49 / 62 | 46 / 57 | 45 / 57 | 45 / 57 |
| propagação da Foz | 72 / 82 | 70 / 80 | 68 / 77 | 63 / 76 | 61 / 73 | 57 / 68 | 48 / 60 | 46 / 55 | 45 / 56 | 44 / 55 |
| legado (produção, sem chuva) | 73 / 83 | 71 / 82 | 69 / 80 | 67 / 78 | 64 / 76 | 62 / 74 | 56 / 69 | 52 / 61 | 49 / 58 | 47 / 57 |
| legado + chuva perfeita (teto) | 73 / 83 | 71 / 82 | 69 / 80 | 67 / 78 | 64 / 76 | 62 / 74 | 56 / 70 | 51 / 61 | 50 / 59 | 49 / 59 |
| M1 regressão quantílica | 79 / 89 | 78 / 89 | 78 / 88 | 76 / 88 | 77 / 88 | 75 / 86 | 71 / 83 | 69 / 80 | 68 / 80 | 66 / 78 |
| M2 LightGBM | 78 / 89 | 77 / 89 | 76 / 88 | 76 / 87 | 77 / 86 | 74 / 87 | 71 / 84 | 71 / 83 | 68 / 82 | 66 / 79 |
| M1 + chuva perfeita (teto) | 79 / 89 | 78 / 89 | 78 / 88 | 76 / 88 | 77 / 88 | 76 / 87 | 75 / 86 | 76 / 85 | 74 / 85 | 74 / 85 |

### Pinball por quantil em 24 h (cm), todo o período

| método | q0.05 | q0.10 | q0.25 | q0.50 | q0.75 | q0.90 | q0.95 |
|---|---|---|---|---|---|---|---|
| persistência | 5.4 | 8.3 | 13.6 | 17.4 | 16.7 | 12 | 8.4 |
| tendência amortecida | 5.4 | 8.4 | 13.9 | 17.5 | 16.2 | 11.3 | 7.7 |
| propagação da Foz | 3.8 | 6 | 10.2 | 13.4 | 12.6 | 9.1 | 6.4 |
| legado (produção, sem chuva) | 5.2 | 8.8 | 16.1 | 22.5 | 21.8 | 15 | 10.1 |
| legado + chuva perfeita (teto) | 5.2 | 8.7 | 16 | 22.2 | 21.3 | 14.6 | 9.8 |
| M1 regressão quantílica | 2.1 | 3.4 | 6.2 | 8.3 | 7.4 | 4.7 | 3.1 |
| M2 LightGBM | 1.9 | 3 | 5 | 6.5 | 6 | 4.1 | 2.8 |
| M1 + chuva perfeita (teto) | 2.1 | 3.4 | 6.2 | 8.2 | 7.2 | 4.5 | 2.8 |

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
| M1 regressão quantílica | 12 h | 759 | 0.0013 | 0.93 | 0.84 | 0.97 | 0.06 |
| M1 regressão quantílica | 24 h | 758 | 0.0034 | 0.82 | 0.74 | 0.86 | 0.11 |
| M1 regressão quantílica | 48 h | 780 | 0.0092 | 0.54 | 0.57 | 0.55 | 0.12 |
| M1 regressão quantílica | 72 h | 780 | 0.016 | 0.19 | 0.44 | 0.19 | 0.41 |
| M2 LightGBM | 12 h | 759 | 0.0017 | 0.91 | 0.78 | 0.95 | 0.08 |
| M2 LightGBM | 24 h | 758 | 0.0037 | 0.8 | 0.71 | 0.89 | 0.16 |
| M2 LightGBM | 48 h | 780 | 0.0097 | 0.51 | 0.55 | 0.5 | 0.21 |
| M2 LightGBM | 72 h | 780 | 0.0169 | 0.15 | 0.41 | 0.14 | 0.51 |
| M1 + chuva perfeita (teto) | 12 h | 759 | 0.0013 | 0.93 | 0.84 | 0.97 | 0.06 |
| M1 + chuva perfeita (teto) | 24 h | 758 | 0.0033 | 0.83 | 0.75 | 0.87 | 0.11 |
| M1 + chuva perfeita (teto) | 48 h | 780 | 0.0075 | 0.62 | 0.65 | 0.6 | 0.11 |
| M1 + chuva perfeita (teto) | 72 h | 780 | 0.0123 | 0.38 | 0.57 | 0.28 | 0.3 |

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
| M1 regressão quantílica | 12 h | 1205 | 0.002 | 0.93 | 0.88 | 0.94 | 0.03 |
| M1 regressão quantílica | 24 h | 1207 | 0.006 | 0.8 | 0.78 | 0.83 | 0.1 |
| M1 regressão quantílica | 48 h | 1229 | 0.0159 | 0.48 | 0.57 | 0.49 | 0.19 |
| M1 regressão quantílica | 72 h | 1227 | 0.0237 | 0.23 | 0.48 | 0.24 | 0.29 |
| M2 LightGBM | 12 h | 1205 | 0.0024 | 0.92 | 0.85 | 0.94 | 0.06 |
| M2 LightGBM | 24 h | 1207 | 0.0059 | 0.8 | 0.78 | 0.85 | 0.11 |
| M2 LightGBM | 48 h | 1229 | 0.0161 | 0.47 | 0.57 | 0.48 | 0.25 |
| M2 LightGBM | 72 h | 1227 | 0.0247 | 0.2 | 0.46 | 0.19 | 0.44 |
| M1 + chuva perfeita (teto) | 12 h | 1205 | 0.002 | 0.93 | 0.88 | 0.94 | 0.03 |
| M1 + chuva perfeita (teto) | 24 h | 1207 | 0.0059 | 0.8 | 0.78 | 0.83 | 0.09 |
| M1 + chuva perfeita (teto) | 48 h | 1229 | 0.0138 | 0.55 | 0.63 | 0.52 | 0.18 |
| M1 + chuva perfeita (teto) | 72 h | 1227 | 0.018 | 0.41 | 0.6 | 0.32 | 0.21 |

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

**propagação da Foz, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 38341 | 0.001 | 0.003 |
| 0.1-0.2 | 242 | 0.14 | 0.07 |
| 0.2-0.3 | 75 | 0.24 | 0.093 |
| 0.3-0.4 | 52 | 0.353 | 0.231 |
| 0.4-0.5 | 53 | 0.448 | 0.17 |
| 0.5-0.6 | 39 | 0.541 | 0.231 |
| 0.6-0.7 | 13 | 0.656 | 0.538 |
| 0.7-0.8 | 27 | 0.75 | 0.63 |
| 0.8-0.9 | 28 | 0.855 | 0.75 |
| 0.9-1.0 | 603 | 0.993 | 0.915 |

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

**M1 regressão quantílica, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 38347 | 0.001 | 0.001 |
| 0.1-0.2 | 226 | 0.139 | 0.088 |
| 0.2-0.3 | 68 | 0.241 | 0.279 |
| 0.3-0.4 | 59 | 0.351 | 0.203 |
| 0.4-0.5 | 39 | 0.446 | 0.333 |
| 0.5-0.6 | 25 | 0.552 | 0.16 |
| 0.6-0.7 | 40 | 0.654 | 0.475 |
| 0.7-0.8 | 33 | 0.749 | 0.394 |
| 0.8-0.9 | 40 | 0.851 | 0.7 |
| 0.9-1.0 | 596 | 0.986 | 0.992 |

**M2 LightGBM, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 38321 | 0.001 | 0.001 |
| 0.1-0.2 | 195 | 0.14 | 0.087 |
| 0.2-0.3 | 85 | 0.241 | 0.141 |
| 0.3-0.4 | 32 | 0.341 | 0.219 |
| 0.4-0.5 | 36 | 0.456 | 0.306 |
| 0.5-0.6 | 63 | 0.545 | 0.333 |
| 0.6-0.7 | 44 | 0.647 | 0.341 |
| 0.7-0.8 | 58 | 0.757 | 0.552 |
| 0.8-0.9 | 90 | 0.852 | 0.8 |
| 0.9-1.0 | 549 | 0.982 | 0.978 |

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

**propagação da Foz, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 37965 | 0.007 | 0.008 |
| 0.1-0.2 | 442 | 0.138 | 0.032 |
| 0.2-0.3 | 87 | 0.253 | 0.126 |
| 0.3-0.4 | 70 | 0.343 | 0.186 |
| 0.4-0.5 | 22 | 0.443 | 0.5 |
| 0.5-0.6 | 24 | 0.551 | 0.417 |
| 0.6-0.7 | 28 | 0.655 | 0.393 |
| 0.7-0.8 | 43 | 0.753 | 0.605 |
| 0.8-0.9 | 37 | 0.853 | 0.405 |
| 0.9-1.0 | 495 | 0.984 | 0.723 |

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

**M1 regressão quantílica, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 37284 | 0.004 | 0.004 |
| 0.1-0.2 | 865 | 0.149 | 0.052 |
| 0.2-0.3 | 331 | 0.234 | 0.154 |
| 0.3-0.4 | 149 | 0.349 | 0.329 |
| 0.4-0.5 | 92 | 0.446 | 0.446 |
| 0.5-0.6 | 58 | 0.55 | 0.569 |
| 0.6-0.7 | 96 | 0.655 | 0.823 |
| 0.7-0.8 | 87 | 0.75 | 0.862 |
| 0.8-0.9 | 75 | 0.849 | 0.96 |
| 0.9-1.0 | 176 | 0.978 | 0.977 |

**M2 LightGBM, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 37403 | 0.004 | 0.004 |
| 0.1-0.2 | 676 | 0.142 | 0.068 |
| 0.2-0.3 | 263 | 0.239 | 0.194 |
| 0.3-0.4 | 156 | 0.357 | 0.333 |
| 0.4-0.5 | 223 | 0.446 | 0.444 |
| 0.5-0.6 | 113 | 0.553 | 0.469 |
| 0.6-0.7 | 70 | 0.649 | 0.6 |
| 0.7-0.8 | 84 | 0.757 | 0.94 |
| 0.8-0.9 | 65 | 0.845 | 0.985 |
| 0.9-1.0 | 160 | 0.967 | 0.956 |

### Antecedência do primeiro aviso de cruzamento de 800 cm (h)

Aviso: P(H >= 800) >= 0,5 para alguma antecedência com hora válida até 12 h depois do cruzamento;
conta a sequência de avisos que chega ao cruzamento (0 = sem aviso antes do cruzamento).

| cruzamento (UTC) | fold | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva perfeita (teto) | M1 regressão quantílica | M2 LightGBM | M1 + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|---|---|
| 2020-06-12 08h | ano_2020 | 5 | 18 | 17 | 0 | 0 | 22 | 20 | 22 |
| 2022-05-30 04h | ano_2022 | 0 | 4 | 1 | 0 | 0 | 12 | 13 | 12 |
| 2022-06-23 14h | ano_2022 | 0 | 4 | 6 | 16 | 16 | 17 | 15 | 17 |
| 2022-10-12 14h | ano_2022 | 0 | 2 | 7 | 10 | 10 | 18 | 20 | 18 |
| 2023-06-25 03h | ano_2023 | 2 | 9 | 0 | 8 | 8 | 0 | 1 | 0 |
| 2023-07-12 23h | ano_2023 | 0 | 4 | 2 | 6 | 6 | 14 | 15 | 14 |
| 2023-09-10 04h | ano_2023 | 8 | 2 | 4 | 0 | 0 | 26 | 34 | 26 |
| 2023-10-22 20h | ano_2023 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2023-10-29 13h | ano_2023 | 1 | 4 | 3 | 5 | 5 | 15 | 20 | 15 |
| 2023-11-15 23h | ano_2023 | 2 | 2 | 2 | 5 | 5 | 14 | 17 | 14 |
| 2024-05-03 13h | cheia_2024_05 | 0 | 2 | 4 | 6 | 6 | 16 | 13 | 16 |
| 2024-07-09 03h | ano_2024 | 2 | 7 | 16 | 14 | 14 | 19 | 28 | 19 |
| 2024-10-12 11h | ano_2024 | 3 | 9 | 7 | 4 | 4 | 15 | 4 | 15 |
| 2024-12-09 08h | ano_2024 | 4 | 9 | 1 | 0 | 0 | 0 | 8 | 0 |
| 2025-06-24 19h | ano_2025 | 6 | 9 | 14 | 0 | 0 | 2 | 25 | 2 |
| 2025-06-29 17h | ano_2025 | 0 | 3 | 1 | 0 | 0 | 9 | 10 | 9 |

| cruzamento (UTC) | fold | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva perfeita (teto) | M1 regressão quantílica | M2 LightGBM | M1 + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|---|---|
| média |  | 2.1 | 5.5 | 5.3 | 4.6 | 4.6 | 12.4 | 15.2 | 12.4 |

### Pico por evento >= 800 cm (previsão pontual, maior valor previsto com hora válida no evento ± 24 h)

A persistência acerta o valor do pico por construção (repete a cota), mas com atraso igual à antecedência mais a idade da leitura.

| método | |erro pico| médio 24 h (cm) | erro pico médio 24 h (cm) | atraso médio 24 h (h) | |erro pico| médio 48 h (cm) | erro pico médio 48 h (cm) | atraso médio 48 h (h) |
|---|---|---|---|---|---|---|
| persistência | 0 | 0 | 26 | 95 | -95 | 37.6 |
| tendência amortecida | 162 | 162 | 14.1 | 215 | 88 | 26.8 |
| propagação da Foz | 67 | 50 | 9 | 135 | 25 | 24.5 |
| legado (produção, sem chuva) | 196 | -195 | 9.1 | 162 | -160 | 22.1 |
| legado + chuva perfeita (teto) | 183 | -183 | 6.1 | 134 | -132 | 20.3 |
| M1 regressão quantílica | 80 | 45 | 4.2 | 94 | -69 | 20.9 |
| M2 LightGBM | 85 | 26 | 7.9 | 104 | -88 | 22.8 |
| M1 + chuva perfeita (teto) | 78 | 44 | 4.1 | 105 | -84 | 20.9 |

Erro do pico em 24 h, evento a evento (cm):

| evento (pico UTC) | fold | pico obs (cm) | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva perfeita (teto) | M1 regressão quantílica | M2 LightGBM | M1 + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|---|---|---|
| 2020-06-12 17h | ano_2020 | 814 | 0 | 257 | 169 | -141 | -141 | 115 | 96 | 106 |
| 2022-05-31 11h | ano_2022 | 1226 | 0 | 137 | 126 | -256 | -256 | 181 | 69 | 176 |
| 2022-06-24 23h | ano_2022 | 1084 | 0 | 81 | -6 | 7 | 7 | -35 | -61 | -37 |
| 2022-10-13 10h | ano_2022 | 1189 | 0 | 275 | 9 | -233 | -233 | 100 | -98 | 99 |
| 2023-06-25 04h | ano_2023 | 803 | 0 | 367 | 60 | -102 | -102 | 60 | -75 | 59 |
| 2023-07-14 05h | ano_2023 | 1116 | 0 | 79 | 123 | -116 | -116 | 49 | 100 | 46 |
| 2023-09-10 07h | ano_2023 | 803 | 0 | 48 | 18 | -251 | -234 | 33 | 199 | 28 |
| 2023-10-22 20h | ano_2023 | 822 | 0 | 0 | -76 | -193 | -193 | -159 | -180 | -157 |
| 2023-11-05 01h | ano_2023 | 1438 | 0 | 122 | 20 | -339 | -339 | -25 | 104 | -30 |
| 2023-11-19 05h | ano_2023 | 1695 | 0 | 93 | 161 | -56 | -45 | -38 | 24 | -36 |
| 2024-05-04 19h | cheia_2024_05 | 1501 | 0 | 255 | 15 | -282 | -260 | 220 | -23 | 235 |
| 2024-07-09 18h | ano_2024 | 894 | 0 | 141 | 104 | -18 | -18 | 75 | 83 | 68 |
| 2024-10-12 13h | ano_2024 | 809 | 0 | 243 | 50 | -248 | -248 | 56 | 77 | 52 |
| 2024-12-09 09h | ano_2024 | 803 | 0 | 263 | -57 | -405 | -249 | -29 | -36 | -15 |
| 2025-06-24 19h | ano_2025 | 801 | 0 | 108 | 6 | -241 | -241 | 32 | 69 | 29 |
| 2025-07-01 01h | ano_2025 | 1203 | 0 | 123 | 70 | -253 | -253 | 80 | 64 | 77 |

### Custo da decisão (faixa de decisão, limiar 800 cm)

Pesos: viagem perdida = 3, adiada à toa = 1 (`src/backtest/config.py`).

| antecedência | método | corte P(>=800) | viagens perdidas | adiadas à toa | custo |
|---|---|---|---|---|---|
| 24 h | persistência | 0.3 | 194 | 402 | 984 |
| 24 h | persistência | 0.5 | 249 | 173 | 920 |
| 24 h | persistência | 0.7 | 292 | 75 | 951 |
| 24 h | tendência amortecida | 0.3 | 175 | 310 | 835 |
| 24 h | tendência amortecida | 0.5 | 209 | 159 | 786 |
| 24 h | tendência amortecida | 0.7 | 241 | 98 | 821 |
| 24 h | propagação da Foz | 0.3 | 131 | 188 | 581 |
| 24 h | propagação da Foz | 0.5 | 152 | 104 | 560 |
| 24 h | propagação da Foz | 0.7 | 168 | 68 | 572 |
| 24 h | legado (produção, sem chuva) | 0.3 | 216 | 320 | 968 |
| 24 h | legado (produção, sem chuva) | 0.5 | 278 | 103 | 937 |
| 24 h | legado (produção, sem chuva) | 0.7 | 339 | 23 | 1040 |
| 24 h | legado + chuva perfeita (teto) | 0.3 | 209 | 320 | 947 |
| 24 h | legado + chuva perfeita (teto) | 0.5 | 268 | 102 | 906 |
| 24 h | legado + chuva perfeita (teto) | 0.7 | 337 | 24 | 1035 |
| 24 h | M1 regressão quantílica | 0.3 | 78 | 152 | 386 |
| 24 h | M1 regressão quantílica | 0.5 | 103 | 79 | 388 |
| 24 h | M1 regressão quantílica | 0.7 | 126 | 37 | 415 |
| 24 h | M2 LightGBM | 0.3 | 63 | 177 | 366 |
| 24 h | M2 LightGBM | 0.5 | 81 | 127 | 370 |
| 24 h | M2 LightGBM | 0.7 | 117 | 56 | 407 |
| 24 h | M1 + chuva perfeita (teto) | 0.3 | 75 | 157 | 382 |
| 24 h | M1 + chuva perfeita (teto) | 0.5 | 99 | 78 | 375 |
| 24 h | M1 + chuva perfeita (teto) | 0.7 | 125 | 34 | 409 |
| 48 h | persistência | 0.3 | 383 | 382 | 1531 |
| 48 h | persistência | 0.5 | 433 | 216 | 1515 |
| 48 h | persistência | 0.7 | 486 | 174 | 1632 |
| 48 h | tendência amortecida | 0.3 | 354 | 336 | 1398 |
| 48 h | tendência amortecida | 0.5 | 380 | 232 | 1372 |
| 48 h | tendência amortecida | 0.7 | 417 | 187 | 1438 |
| 48 h | propagação da Foz | 0.3 | 305 | 275 | 1190 |
| 48 h | propagação da Foz | 0.5 | 329 | 207 | 1194 |
| 48 h | propagação da Foz | 0.7 | 350 | 176 | 1226 |
| 48 h | legado (produção, sem chuva) | 0.3 | 349 | 264 | 1311 |
| 48 h | legado (produção, sem chuva) | 0.5 | 407 | 167 | 1388 |
| 48 h | legado (produção, sem chuva) | 0.7 | 425 | 95 | 1370 |
| 48 h | legado + chuva perfeita (teto) | 0.3 | 326 | 251 | 1229 |
| 48 h | legado + chuva perfeita (teto) | 0.5 | 367 | 171 | 1272 |
| 48 h | legado + chuva perfeita (teto) | 0.7 | 391 | 97 | 1270 |
| 48 h | M1 regressão quantílica | 0.3 | 228 | 212 | 896 |
| 48 h | M1 regressão quantílica | 0.5 | 318 | 61 | 1015 |
| 48 h | M1 regressão quantílica | 0.7 | 430 | 19 | 1309 |
| 48 h | M2 LightGBM | 0.3 | 207 | 329 | 950 |
| 48 h | M2 LightGBM | 0.5 | 358 | 101 | 1175 |
| 48 h | M2 LightGBM | 0.7 | 453 | 13 | 1372 |
| 48 h | M1 + chuva perfeita (teto) | 0.3 | 180 | 185 | 725 |
| 48 h | M1 + chuva perfeita (teto) | 0.5 | 282 | 56 | 902 |
| 48 h | M1 + chuva perfeita (teto) | 0.7 | 345 | 30 | 1065 |

### Cheia de mai/2024 (fold próprio, relatado à parte): MAE (cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 13 | 22 | 34 | 57 | 78 | 98 | 134 | 164 | 187 | 205 |
| tendência amortecida | 6 | 11 | 21 | 41 | 61 | 81 | 120 | 153 | 179 | 203 |
| propagação da Foz | 12 | 19 | 28 | 44 | 56 | 66 | 97 | 129 | 155 | 178 |
| legado (produção, sem chuva) | 38 | 54 | 70 | 86 | 95 | 104 | 113 | 126 | 139 | 156 |
| legado + chuva perfeita (teto) | 38 | 54 | 69 | 86 | 93 | 100 | 104 | 111 | 121 | 137 |
| M1 regressão quantílica | 2 | 4 | 7 | 12 | 21 | 30 | 55 | 86 | 115 | 138 |
| M2 LightGBM | 2 | 4 | 7 | 15 | 26 | 36 | 64 | 98 | 129 | 146 |
| M1 + chuva perfeita (teto) | 2 | 4 | 6 | 12 | 20 | 28 | 49 | 72 | 90 | 105 |
| n (pares) | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 |

## Scorecard b: 2024-02 até o holdout, com a chuva prevista real

De 2024-02-06 (primeiro previous_day3 do ECMWF) até o holdout. A linha 'legado + chuva prevista ECMWF' usa a chuva que estava publicada na emissão. **Só este scorecard decide se a chuva prevista ajuda:**
compare 'legado + chuva prevista ECMWF' com 'legado (produção, sem chuva)', e 'M1 + chuva prevista ECMWF' com 'M1 regressão quantílica'.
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
| M1 regressão quantílica | 2 | 3 | 5 | 8 | 12 | 18 | 28 | 40 | 47 | 54 |
| M2 LightGBM | 1 | 2 | 4 | 7 | 10 | 14 | 25 | 39 | 49 | 57 |
| M1 + chuva prevista ECMWF | 2 | 3 | 5 | 8 | 12 | 18 | 28 | 38 | 44 | 49 |
| M1 + chuva perfeita (teto) | 2 | 3 | 5 | 8 | 12 | 18 | 28 | 38 | 43 | 48 |
| n (pares) | 12796 | 12653 | 12494 | 12424 | 12670 | 12702 | 12375 | 12647 | 12330 | 12622 |

### MAE (cm), faixa de decisão (obs, cota na emissão ou previsão de algum método entre 600 e 1000 cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 21 | 35 | 56 | 92 | 120 | 142 | 177 | 197 | 213 | 220 |
| tendência amortecida | 9 | 17 | 32 | 67 | 100 | 131 | 178 | 203 | 228 | 242 |
| propagação da Foz | 17 | 26 | 39 | 61 | 79 | 91 | 141 | 175 | 197 | 209 |
| legado (produção, sem chuva) | 63 | 89 | 113 | 127 | 137 | 146 | 159 | 169 | 182 | 192 |
| legado + chuva prevista ECMWF | 63 | 89 | 113 | 127 | 136 | 143 | 148 | 152 | 156 | 158 |
| legado + chuva perfeita (teto) | 63 | 89 | 113 | 127 | 136 | 143 | 149 | 152 | 159 | 161 |
| M1 regressão quantílica | 2 | 4 | 8 | 16 | 28 | 44 | 84 | 119 | 146 | 164 |
| M2 LightGBM | 2 | 4 | 8 | 18 | 27 | 41 | 79 | 126 | 157 | 177 |
| M1 + chuva prevista ECMWF | 2 | 4 | 8 | 16 | 27 | 44 | 80 | 105 | 123 | 127 |
| M1 + chuva perfeita (teto) | 2 | 4 | 8 | 16 | 28 | 44 | 82 | 107 | 123 | 126 |
| n (pares) | 767 | 802 | 848 | 934 | 1051 | 1137 | 1254 | 1402 | 1459 | 1544 |

**Contra a persistência, na faixa de decisão:**

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| tendência amortecida | vence | vence | vence | vence | vence | vence | não vence | não vence | não vence | não vence |
| propagação da Foz | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |
| legado (produção, sem chuva) | não vence | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence |
| legado + chuva prevista ECMWF | não vence | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence |
| legado + chuva perfeita (teto) | não vence | não vence | não vence | não vence | não vence | não vence | vence | vence | vence | vence |
| M1 regressão quantílica | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |
| M2 LightGBM | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |
| M1 + chuva prevista ECMWF | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |
| M1 + chuva perfeita (teto) | vence | vence | vence | vence | vence | vence | vence | vence | vence | vence |

### Viés (previsão − obs, cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | -1 | -2 | -5 | -9 | -13 | -17 | -26 | -26 | -30 | -26 |
| tendência amortecida | 3 | 5 | 7 | 10 | 11 | 9 | 2 | 3 | -3 | 0 |
| propagação da Foz | -1 | -1 | -3 | -6 | -8 | -4 | -11 | -15 | -21 | -21 |
| legado (produção, sem chuva) | -57 | -81 | -104 | -120 | -128 | -134 | -139 | -129 | -124 | -117 |
| legado + chuva prevista ECMWF | -57 | -81 | -104 | -119 | -127 | -131 | -128 | -110 | -96 | -81 |
| legado + chuva perfeita (teto) | -57 | -81 | -104 | -119 | -126 | -131 | -128 | -111 | -97 | -81 |
| M1 regressão quantílica | 0 | 0 | 0 | -0 | -3 | -9 | -29 | -52 | -74 | -95 |
| M2 LightGBM | 1 | 1 | 2 | 4 | 3 | 1 | -17 | -49 | -72 | -84 |
| M1 + chuva prevista ECMWF | 0 | 0 | 0 | -0 | -3 | -7 | -21 | -31 | -41 | -50 |
| M1 + chuva perfeita (teto) | 0 | 0 | 0 | -0 | -3 | -8 | -25 | -38 | -44 | -51 |
| n (pares) | 767 | 802 | 848 | 934 | 1051 | 1137 | 1254 | 1402 | 1459 | 1544 |

### RMSE (cm), faixa de decisão

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 27 | 45 | 70 | 114 | 148 | 177 | 219 | 240 | 259 | 266 |
| tendência amortecida | 12 | 23 | 42 | 86 | 125 | 161 | 219 | 254 | 282 | 295 |
| propagação da Foz | 22 | 35 | 53 | 85 | 109 | 123 | 178 | 219 | 246 | 258 |
| legado (produção, sem chuva) | 81 | 114 | 145 | 165 | 184 | 201 | 217 | 227 | 242 | 249 |
| legado + chuva prevista ECMWF | 81 | 114 | 145 | 164 | 182 | 198 | 202 | 200 | 205 | 204 |
| legado + chuva perfeita (teto) | 81 | 114 | 145 | 164 | 182 | 198 | 204 | 201 | 207 | 206 |
| M1 regressão quantílica | 3 | 6 | 13 | 26 | 44 | 67 | 122 | 167 | 202 | 223 |
| M2 LightGBM | 3 | 7 | 13 | 27 | 41 | 60 | 115 | 170 | 208 | 226 |
| M1 + chuva prevista ECMWF | 3 | 6 | 13 | 26 | 43 | 65 | 113 | 141 | 164 | 169 |
| M1 + chuva perfeita (teto) | 3 | 6 | 13 | 26 | 44 | 66 | 116 | 146 | 164 | 168 |
| n (pares) | 767 | 802 | 848 | 934 | 1051 | 1137 | 1254 | 1402 | 1459 | 1544 |

### MAE (cm) em subida (obs sobe > 5 cm entre a emissão e o alvo)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 14 | 19 | 26 | 36 | 44 | 54 | 65 | 75 | 80 | 84 |
| tendência amortecida | 8 | 14 | 23 | 37 | 46 | 54 | 72 | 80 | 90 | 92 |
| propagação da Foz | 12 | 16 | 21 | 28 | 35 | 41 | 55 | 70 | 74 | 83 |
| legado (produção, sem chuva) | 31 | 39 | 47 | 53 | 59 | 69 | 72 | 80 | 85 | 98 |
| legado + chuva prevista ECMWF | 31 | 39 | 47 | 53 | 59 | 67 | 68 | 74 | 77 | 86 |
| legado + chuva perfeita (teto) | 31 | 39 | 47 | 52 | 59 | 67 | 69 | 74 | 78 | 87 |
| M1 regressão quantílica | 2 | 4 | 7 | 11 | 17 | 26 | 42 | 61 | 72 | 85 |
| M2 LightGBM | 2 | 3 | 5 | 9 | 15 | 22 | 36 | 58 | 70 | 84 |
| M1 + chuva prevista ECMWF | 2 | 4 | 7 | 11 | 17 | 25 | 39 | 52 | 59 | 66 |
| M1 + chuva perfeita (teto) | 2 | 4 | 7 | 11 | 17 | 25 | 39 | 53 | 59 | 66 |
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
| M1 regressão quantílica | 2 | 3 | 4 | 6 | 10 | 14 | 20 | 27 | 30 | 34 |
| M2 LightGBM | 1 | 2 | 3 | 5 | 8 | 11 | 18 | 28 | 35 | 40 |
| M1 + chuva prevista ECMWF | 2 | 3 | 4 | 7 | 10 | 14 | 21 | 30 | 34 | 37 |
| M1 + chuva perfeita (teto) | 2 | 3 | 4 | 6 | 10 | 14 | 21 | 28 | 33 | 36 |
| n (pares) | 3387 | 4598 | 5213 | 5571 | 5931 | 6349 | 6194 | 6528 | 6177 | 6365 |

### CRPS (cm), faixa de decisão

Faixa empírica: previsão + quantis do erro medido nos outros folds (grupo: faixa da cota x tendência de 6 h).

| método | CRPS 1 h | CRPS 3 h | CRPS 6 h | CRPS 12 h | CRPS 18 h | CRPS 24 h | CRPS 36 h | CRPS 48 h | CRPS 60 h | CRPS 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 14 | 23 | 37 | 65 | 86 | 104 | 132 | 148 | 162 | 168 |
| tendência amortecida | 6 | 13 | 25 | 53 | 79 | 103 | 138 | 155 | 172 | 182 |
| propagação da Foz | 11 | 17 | 26 | 43 | 57 | 67 | 108 | 135 | 154 | 160 |
| legado (produção, sem chuva) | 39 | 55 | 70 | 79 | 89 | 99 | 114 | 129 | 142 | 147 |
| legado + chuva prevista ECMWF | 38 | 54 | 70 | 79 | 88 | 96 | 105 | 114 | 121 | 121 |
| legado + chuva perfeita (teto) | 39 | 55 | 70 | 79 | 89 | 97 | 107 | 115 | 123 | 122 |
| M1 regressão quantílica | 2 | 3 | 6 | 12 | 20 | 32 | 63 | 91 | 112 | 125 |
| M2 LightGBM | 2 | 3 | 6 | 14 | 21 | 33 | 61 | 92 | 115 | 127 |
| M1 + chuva prevista ECMWF | 2 | 3 | 6 | 12 | 19 | 30 | 57 | 77 | 87 | 92 |
| M1 + chuva perfeita (teto) | 2 | 3 | 6 | 12 | 20 | 31 | 60 | 77 | 87 | 88 |

### Cobertura P10-P90 / P5-P95 (%), faixa conhecida na emissão (critério de aceite; alvo 75-85 / 85-95)

Emissões com a cota publicada ou a mediana do próprio método em 600-1000 cm (decisão do usuário, 08/12/2026).

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 58 / 70 | 53 / 69 | 50 / 66 | 48 / 66 | 50 / 69 | 51 / 68 | 52 / 68 | 48 / 67 | 39 / 67 | 42 / 69 |
| tendência amortecida | 66 / 77 | 63 / 75 | 61 / 74 | 58 / 70 | 54 / 69 | 49 / 67 | 52 / 67 | 55 / 67 | 52 / 69 | 44 / 67 |
| propagação da Foz | 55 / 70 | 56 / 72 | 54 / 70 | 58 / 72 | 54 / 72 | 54 / 71 | 44 / 61 | 46 / 63 | 47 / 64 | 49 / 66 |
| legado (produção, sem chuva) | 61 / 79 | 62 / 80 | 63 / 81 | 68 / 85 | 68 / 86 | 71 / 90 | 74 / 87 | 64 / 76 | 70 / 74 | 65 / 72 |
| legado + chuva prevista ECMWF | 62 / 79 | 63 / 80 | 64 / 82 | 68 / 86 | 70 / 86 | 71 / 88 | 75 / 86 | 64 / 74 | 67 / 72 | 66 / 72 |
| legado + chuva perfeita (teto) | 61 / 79 | 62 / 80 | 63 / 81 | 68 / 85 | 67 / 85 | 71 / 89 | 73 / 86 | 63 / 75 | 67 / 73 | 63 / 71 |
| M1 regressão quantílica | 78 / 87 | 75 / 86 | 74 / 84 | 73 / 83 | 75 / 86 | 75 / 89 | 77 / 86 | 76 / 83 | 77 / 84 | 78 / 84 |
| M2 LightGBM | 77 / 88 | 74 / 88 | 73 / 86 | 73 / 85 | 69 / 81 | 72 / 89 | 75 / 88 | 69 / 87 | 64 / 89 | 72 / 90 |
| M1 + chuva prevista ECMWF | 80 / 90 | 78 / 90 | 78 / 88 | 79 / 88 | 79 / 89 | 76 / 89 | 76 / 86 | 73 / 84 | 78 / 87 | 83 / 87 |
| M1 + chuva perfeita (teto) | 77 / 88 | 75 / 87 | 74 / 84 | 73 / 84 | 74 / 86 | 73 / 88 | 74 / 85 | 77 / 85 | 76 / 83 | 78 / 85 |

Ao lado, na faixa de decisão do scorecard, que inclui as emissões que só a cota observada pôs na faixa:

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 55 / 67 | 50 / 65 | 46 / 61 | 41 / 58 | 41 / 60 | 40 / 58 | 39 / 57 | 38 / 55 | 35 / 56 | 36 / 57 |
| tendência amortecida | 65 / 76 | 61 / 73 | 57 / 70 | 50 / 63 | 45 / 61 | 39 / 57 | 39 / 56 | 42 / 57 | 41 / 57 | 36 / 57 |
| propagação da Foz | 53 / 67 | 54 / 69 | 51 / 67 | 52 / 67 | 48 / 66 | 46 / 62 | 36 / 52 | 37 / 52 | 38 / 54 | 38 / 55 |
| legado (produção, sem chuva) | 59 / 76 | 58 / 76 | 58 / 74 | 61 / 77 | 56 / 75 | 57 / 75 | 57 / 69 | 49 / 61 | 51 / 59 | 46 / 59 |
| legado + chuva prevista ECMWF | 60 / 77 | 59 / 76 | 58 / 75 | 61 / 77 | 58 / 75 | 57 / 74 | 59 / 70 | 50 / 62 | 52 / 64 | 52 / 63 |
| legado + chuva perfeita (teto) | 59 / 76 | 58 / 76 | 58 / 74 | 61 / 76 | 56 / 74 | 57 / 74 | 57 / 70 | 50 / 62 | 51 / 62 | 50 / 62 |
| M1 regressão quantílica | 78 / 87 | 74 / 86 | 72 / 83 | 72 / 82 | 74 / 85 | 72 / 87 | 69 / 78 | 63 / 73 | 62 / 74 | 63 / 73 |
| M2 LightGBM | 76 / 88 | 73 / 88 | 72 / 85 | 71 / 85 | 67 / 80 | 68 / 85 | 67 / 81 | 64 / 81 | 58 / 80 | 60 / 78 |
| M1 + chuva prevista ECMWF | 80 / 90 | 78 / 89 | 77 / 87 | 78 / 87 | 78 / 89 | 74 / 88 | 71 / 82 | 66 / 79 | 68 / 80 | 70 / 79 |
| M1 + chuva perfeita (teto) | 77 / 87 | 74 / 86 | 73 / 84 | 72 / 82 | 73 / 86 | 70 / 87 | 68 / 80 | 69 / 79 | 67 / 76 | 71 / 80 |

### Pinball por quantil em 24 h (cm), todo o período

| método | q0.05 | q0.10 | q0.25 | q0.50 | q0.75 | q0.90 | q0.95 |
|---|---|---|---|---|---|---|---|
| persistência | 5.6 | 9 | 14.9 | 18.9 | 18.1 | 12.6 | 8.5 |
| tendência amortecida | 6.2 | 9.5 | 15.4 | 19.2 | 17.6 | 12.1 | 8.3 |
| propagação da Foz | 4 | 6.5 | 11.1 | 14.5 | 13.5 | 9.6 | 6.6 |
| legado (produção, sem chuva) | 5.3 | 9.1 | 16.8 | 23.4 | 23 | 16.1 | 10.4 |
| legado + chuva prevista ECMWF | 5.3 | 9 | 16.7 | 23.2 | 22.8 | 15.8 | 10.3 |
| legado + chuva perfeita (teto) | 5.3 | 9 | 16.7 | 23.1 | 22.7 | 15.7 | 10.2 |
| M1 regressão quantílica | 2.1 | 3.5 | 6.6 | 8.8 | 8 | 5.2 | 3.5 |
| M2 LightGBM | 1.9 | 3.1 | 5.4 | 7.1 | 6.7 | 4.7 | 3.3 |
| M1 + chuva prevista ECMWF | 2.1 | 3.6 | 6.5 | 8.9 | 8 | 4.8 | 3 |
| M1 + chuva perfeita (teto) | 2.2 | 3.5 | 6.5 | 8.8 | 7.8 | 4.8 | 3 |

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
| M1 regressão quantílica | 12 h | 104 | 0.0017 | 0.81 | 0.76 | 0.95 | 0.2 |
| M1 regressão quantílica | 24 h | 104 | 0.0042 | 0.5 | 0.6 | 0.68 | 0.37 |
| M1 regressão quantílica | 48 h | 111 | 0.0079 | 0.11 | 0.46 | 0.31 | 0.39 |
| M1 regressão quantílica | 72 h | 111 | 0.0109 | -0.22 | 0.38 | 0.05 | 0.83 |
| M2 LightGBM | 12 h | 104 | 0.0024 | 0.72 | 0.64 | 0.89 | 0.27 |
| M2 LightGBM | 24 h | 104 | 0.0044 | 0.48 | 0.58 | 0.79 | 0.42 |
| M2 LightGBM | 48 h | 111 | 0.0089 | 0 | 0.39 | 0.35 | 0.56 |
| M2 LightGBM | 72 h | 111 | 0.0121 | -0.36 | 0.31 | 0.08 | 0.82 |
| M1 + chuva prevista ECMWF | 12 h | 104 | 0.0016 | 0.81 | 0.76 | 0.95 | 0.2 |
| M1 + chuva prevista ECMWF | 24 h | 104 | 0.0041 | 0.5 | 0.6 | 0.68 | 0.38 |
| M1 + chuva prevista ECMWF | 48 h | 111 | 0.0073 | 0.18 | 0.5 | 0.3 | 0.42 |
| M1 + chuva prevista ECMWF | 72 h | 111 | 0.0095 | -0.06 | 0.46 | 0.05 | 0.83 |
| M1 + chuva perfeita (teto) | 12 h | 104 | 0.0016 | 0.81 | 0.76 | 0.95 | 0.2 |
| M1 + chuva perfeita (teto) | 24 h | 104 | 0.0041 | 0.5 | 0.6 | 0.68 | 0.38 |
| M1 + chuva perfeita (teto) | 48 h | 111 | 0.0075 | 0.15 | 0.49 | 0.3 | 0.38 |
| M1 + chuva perfeita (teto) | 72 h | 111 | 0.0098 | -0.1 | 0.45 | 0.04 | 0.87 |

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
| M1 regressão quantílica | 12 h | 294 | 0.0033 | 0.86 | 0.85 | 0.88 | 0.08 |
| M1 regressão quantílica | 24 h | 298 | 0.0086 | 0.63 | 0.75 | 0.68 | 0.19 |
| M1 regressão quantílica | 48 h | 306 | 0.0206 | 0.13 | 0.51 | 0.17 | 0.52 |
| M1 regressão quantílica | 72 h | 304 | 0.0251 | -0.06 | 0.43 | 0.05 | 0.71 |
| M2 LightGBM | 12 h | 294 | 0.0042 | 0.82 | 0.81 | 0.89 | 0.14 |
| M2 LightGBM | 24 h | 298 | 0.0087 | 0.62 | 0.75 | 0.69 | 0.17 |
| M2 LightGBM | 48 h | 306 | 0.0213 | 0.1 | 0.49 | 0.25 | 0.58 |
| M2 LightGBM | 72 h | 304 | 0.0271 | -0.15 | 0.39 | 0.05 | 0.87 |
| M1 + chuva prevista ECMWF | 12 h | 294 | 0.0033 | 0.86 | 0.86 | 0.88 | 0.08 |
| M1 + chuva prevista ECMWF | 24 h | 298 | 0.0085 | 0.63 | 0.76 | 0.68 | 0.19 |
| M1 + chuva prevista ECMWF | 48 h | 306 | 0.0189 | 0.2 | 0.55 | 0.2 | 0.5 |
| M1 + chuva prevista ECMWF | 72 h | 304 | 0.0215 | 0.09 | 0.51 | 0.05 | 0.66 |
| M1 + chuva perfeita (teto) | 12 h | 294 | 0.0033 | 0.86 | 0.86 | 0.88 | 0.08 |
| M1 + chuva perfeita (teto) | 24 h | 298 | 0.0086 | 0.63 | 0.75 | 0.68 | 0.19 |
| M1 + chuva perfeita (teto) | 48 h | 306 | 0.019 | 0.2 | 0.55 | 0.17 | 0.49 |
| M1 + chuva perfeita (teto) | 72 h | 304 | 0.0215 | 0.09 | 0.51 | 0.04 | 0.73 |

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

**propagação da Foz, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12505 | 0.002 | 0.003 |
| 0.1-0.2 | 60 | 0.14 | 0.083 |
| 0.2-0.3 | 21 | 0.243 | 0.095 |
| 0.3-0.4 | 16 | 0.347 | 0 |
| 0.4-0.5 | 14 | 0.452 | 0.071 |
| 0.5-0.6 | 3 | 0.545 | 0.333 |
| 0.6-0.7 | 1 | 0.681 | 0 |
| 0.7-0.8 | 2 | 0.762 | 0.5 |
| 0.8-0.9 | 6 | 0.874 | 0.167 |
| 0.9-1.0 | 74 | 0.981 | 0.824 |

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

**M1 regressão quantílica, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12481 | 0.002 | 0.002 |
| 0.1-0.2 | 54 | 0.141 | 0.037 |
| 0.2-0.3 | 23 | 0.242 | 0.174 |
| 0.3-0.4 | 18 | 0.34 | 0.056 |
| 0.4-0.5 | 13 | 0.442 | 0.231 |
| 0.5-0.6 | 12 | 0.549 | 0 |
| 0.6-0.7 | 18 | 0.64 | 0.111 |
| 0.7-0.8 | 14 | 0.748 | 0.214 |
| 0.8-0.9 | 7 | 0.852 | 0.857 |
| 0.9-1.0 | 62 | 0.986 | 0.968 |

**M2 LightGBM, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12479 | 0.002 | 0.001 |
| 0.1-0.2 | 31 | 0.155 | 0.097 |
| 0.2-0.3 | 26 | 0.25 | 0.038 |
| 0.3-0.4 | 11 | 0.343 | 0.182 |
| 0.4-0.5 | 13 | 0.457 | 0.077 |
| 0.5-0.6 | 25 | 0.54 | 0.28 |
| 0.6-0.7 | 22 | 0.652 | 0.136 |
| 0.7-0.8 | 31 | 0.756 | 0.452 |
| 0.8-0.9 | 26 | 0.844 | 0.846 |
| 0.9-1.0 | 38 | 0.978 | 0.947 |

**M1 + chuva prevista ECMWF, 24 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12504 | 0.001 | 0.002 |
| 0.1-0.2 | 34 | 0.141 | 0.088 |
| 0.2-0.3 | 21 | 0.254 | 0.143 |
| 0.3-0.4 | 16 | 0.343 | 0.188 |
| 0.4-0.5 | 13 | 0.447 | 0.077 |
| 0.5-0.6 | 13 | 0.567 | 0 |
| 0.6-0.7 | 18 | 0.639 | 0.111 |
| 0.7-0.8 | 16 | 0.742 | 0.25 |
| 0.8-0.9 | 7 | 0.861 | 0.857 |
| 0.9-1.0 | 60 | 0.986 | 0.983 |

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

**propagação da Foz, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12292 | 0.01 | 0.006 |
| 0.1-0.2 | 173 | 0.133 | 0.006 |
| 0.2-0.3 | 67 | 0.248 | 0.015 |
| 0.3-0.4 | 16 | 0.333 | 0.062 |
| 0.4-0.5 | 6 | 0.442 | 0.167 |
| 0.5-0.6 | 1 | 0.543 | 1 |
| 0.6-0.7 | 4 | 0.66 | 0.25 |
| 0.7-0.8 | 6 | 0.75 | 0.5 |
| 0.8-0.9 | 15 | 0.86 | 0.067 |
| 0.9-1.0 | 67 | 0.977 | 0.388 |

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

**M1 regressão quantílica, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12083 | 0.004 | 0.005 |
| 0.1-0.2 | 357 | 0.148 | 0.022 |
| 0.2-0.3 | 118 | 0.234 | 0.068 |
| 0.3-0.4 | 20 | 0.342 | 0.2 |
| 0.4-0.5 | 13 | 0.45 | 0.154 |
| 0.5-0.6 | 5 | 0.551 | 0.4 |
| 0.6-0.7 | 7 | 0.66 | 0.143 |
| 0.7-0.8 | 10 | 0.735 | 0.5 |
| 0.8-0.9 | 2 | 0.851 | 0 |
| 0.9-1.0 | 32 | 0.983 | 0.812 |

**M2 LightGBM, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12073 | 0.005 | 0.004 |
| 0.1-0.2 | 277 | 0.14 | 0.029 |
| 0.2-0.3 | 108 | 0.237 | 0.046 |
| 0.3-0.4 | 47 | 0.347 | 0.064 |
| 0.4-0.5 | 54 | 0.452 | 0.13 |
| 0.5-0.6 | 26 | 0.562 | 0.308 |
| 0.6-0.7 | 23 | 0.637 | 0.217 |
| 0.7-0.8 | 9 | 0.75 | 0 |
| 0.8-0.9 | 2 | 0.894 | 0.5 |
| 0.9-1.0 | 28 | 0.941 | 0.893 |

**M1 + chuva prevista ECMWF, 48 h, P(H >= 800):**

| faixa | n | prob. média | freq. observada |
|---|---|---|---|
| 0.0-0.1 | 12200 | 0.003 | 0.003 |
| 0.1-0.2 | 230 | 0.142 | 0.091 |
| 0.2-0.3 | 108 | 0.237 | 0.065 |
| 0.3-0.4 | 35 | 0.345 | 0.229 |
| 0.4-0.5 | 17 | 0.437 | 0.176 |
| 0.5-0.6 | 8 | 0.534 | 0.125 |
| 0.6-0.7 | 7 | 0.644 | 0.286 |
| 0.7-0.8 | 9 | 0.739 | 0.444 |
| 0.8-0.9 | 4 | 0.866 | 0.25 |
| 0.9-1.0 | 29 | 0.986 | 0.862 |

### Antecedência do primeiro aviso de cruzamento de 800 cm (h)

Aviso: P(H >= 800) >= 0,5 para alguma antecedência com hora válida até 12 h depois do cruzamento;
conta a sequência de avisos que chega ao cruzamento (0 = sem aviso antes do cruzamento).

| cruzamento (UTC) | fold | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva prevista ECMWF | legado + chuva perfeita (teto) | M1 regressão quantílica | M2 LightGBM | M1 + chuva prevista ECMWF | M1 + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-05-03 13h | cheia_2024_05 | 0 | 0 | 4 | 6 | 6 | 6 | 16 | 13 | 16 | 16 |
| 2024-07-09 03h | ano_2024 | 0 | 7 | 16 | 15 | 15 | 15 | 19 | 28 | 19 | 19 |
| 2024-10-12 11h | ano_2024 | 0 | 10 | 5 | 0 | 0 | 0 | 15 | 4 | 15 | 15 |
| 2024-12-09 08h | ano_2024 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 |
| 2025-06-24 19h | ano_2025 | 4 | 7 | 13 | 0 | 0 | 0 | 2 | 25 | 2 | 2 |
| 2025-06-29 17h | ano_2025 | 0 | 3 | 0 | 0 | 0 | 0 | 9 | 10 | 10 | 9 |

| cruzamento (UTC) | fold | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva prevista ECMWF | legado + chuva perfeita (teto) | M1 regressão quantílica | M2 LightGBM | M1 + chuva prevista ECMWF | M1 + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| média |  | 0.7 | 6 | 6.3 | 3.5 | 3.5 | 3.5 | 10.2 | 14.7 | 10.3 | 10.2 |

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
| M1 regressão quantílica | 82 | 72 | 4.5 | 68 | -64 | 20.8 |
| M2 LightGBM | 59 | 39 | 7.3 | 48 | -20 | 24.7 |
| M1 + chuva prevista ECMWF | 84 | 78 | 4.5 | 78 | -38 | 20.8 |
| M1 + chuva perfeita (teto) | 79 | 74 | 5.5 | 86 | -61 | 21 |

Erro do pico em 24 h, evento a evento (cm):

| evento (pico UTC) | fold | pico obs (cm) | persistência | tendência amortecida | propagação da Foz | legado (produção, sem chuva) | legado + chuva prevista ECMWF | legado + chuva perfeita (teto) | M1 regressão quantílica | M2 LightGBM | M1 + chuva prevista ECMWF | M1 + chuva perfeita (teto) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-05-04 19h | cheia_2024_05 | 1501 | 0 | 255 | 15 | -282 | -237 | -260 | 220 | -23 | 244 | 235 |
| 2024-07-09 18h | ano_2024 | 894 | 0 | 141 | 104 | -18 | -18 | -18 | 75 | 83 | 74 | 68 |
| 2024-10-12 13h | ano_2024 | 809 | 0 | 243 | 50 | -248 | -248 | -248 | 56 | 77 | 56 | 52 |
| 2024-12-09 09h | ano_2024 | 803 | 0 | 263 | -57 | -405 | -403 | -249 | -29 | -36 | -21 | -15 |
| 2025-06-24 19h | ano_2025 | 801 | 0 | 108 | 6 | -241 | -241 | -241 | 32 | 69 | 32 | 29 |
| 2025-07-01 01h | ano_2025 | 1203 | 0 | 123 | 70 | -253 | -253 | -253 | 80 | 64 | 80 | 77 |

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
| 24 h | M1 regressão quantílica | 0.3 | 29 | 69 | 156 |
| 24 h | M1 regressão quantílica | 0.5 | 33 | 42 | 141 |
| 24 h | M1 regressão quantílica | 0.7 | 35 | 14 | 119 |
| 24 h | M2 LightGBM | 0.3 | 19 | 81 | 138 |
| 24 h | M2 LightGBM | 0.5 | 22 | 60 | 126 |
| 24 h | M2 LightGBM | 0.7 | 32 | 23 | 119 |
| 24 h | M1 + chuva prevista ECMWF | 0.3 | 29 | 68 | 155 |
| 24 h | M1 + chuva prevista ECMWF | 0.5 | 33 | 43 | 142 |
| 24 h | M1 + chuva prevista ECMWF | 0.7 | 35 | 14 | 119 |
| 24 h | M1 + chuva perfeita (teto) | 0.3 | 29 | 64 | 151 |
| 24 h | M1 + chuva perfeita (teto) | 0.5 | 33 | 43 | 142 |
| 24 h | M1 + chuva perfeita (teto) | 0.7 | 35 | 13 | 118 |
| 48 h | persistência | 0.3 | 88 | 119 | 383 |
| 48 h | persistência | 0.5 | 94 | 72 | 354 |
| 48 h | persistência | 0.7 | 97 | 58 | 349 |
| 48 h | tendência amortecida | 0.3 | 84 | 193 | 445 |
| 48 h | tendência amortecida | 0.5 | 86 | 146 | 404 |
| 48 h | tendência amortecida | 0.7 | 89 | 119 | 386 |
| 48 h | propagação da Foz | 0.3 | 74 | 81 | 303 |
| 48 h | propagação da Foz | 0.5 | 76 | 61 | 289 |
| 48 h | propagação da Foz | 0.7 | 78 | 58 | 292 |
| 48 h | legado (produção, sem chuva) | 0.3 | 72 | 48 | 264 |
| 48 h | legado (produção, sem chuva) | 0.5 | 74 | 33 | 255 |
| 48 h | legado (produção, sem chuva) | 0.7 | 79 | 32 | 269 |
| 48 h | legado + chuva prevista ECMWF | 0.3 | 72 | 48 | 264 |
| 48 h | legado + chuva prevista ECMWF | 0.5 | 75 | 34 | 259 |
| 48 h | legado + chuva prevista ECMWF | 0.7 | 78 | 32 | 266 |
| 48 h | legado + chuva perfeita (teto) | 0.3 | 73 | 47 | 266 |
| 48 h | legado + chuva perfeita (teto) | 0.5 | 74 | 34 | 256 |
| 48 h | legado + chuva perfeita (teto) | 0.7 | 79 | 32 | 269 |
| 48 h | M1 regressão quantílica | 0.3 | 68 | 49 | 253 |
| 48 h | M1 regressão quantílica | 0.5 | 74 | 22 | 244 |
| 48 h | M1 regressão quantílica | 0.7 | 77 | 13 | 244 |
| 48 h | M2 LightGBM | 0.3 | 59 | 140 | 317 |
| 48 h | M2 LightGBM | 0.5 | 69 | 49 | 256 |
| 48 h | M2 LightGBM | 0.7 | 82 | 13 | 259 |
| 48 h | M1 + chuva prevista ECMWF | 0.3 | 64 | 65 | 257 |
| 48 h | M1 + chuva prevista ECMWF | 0.5 | 75 | 24 | 249 |
| 48 h | M1 + chuva prevista ECMWF | 0.7 | 78 | 12 | 246 |
| 48 h | M1 + chuva perfeita (teto) | 0.3 | 70 | 77 | 287 |
| 48 h | M1 + chuva perfeita (teto) | 0.5 | 75 | 20 | 245 |
| 48 h | M1 + chuva perfeita (teto) | 0.7 | 78 | 12 | 246 |

### Cheia de mai/2024 (fold próprio, relatado à parte): MAE (cm)

| método | 1 h | 3 h | 6 h | 12 h | 18 h | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|---|---|---|---|---|
| persistência | 13 | 22 | 34 | 57 | 78 | 98 | 134 | 164 | 187 | 205 |
| tendência amortecida | 6 | 11 | 21 | 41 | 61 | 81 | 120 | 153 | 179 | 203 |
| propagação da Foz | 12 | 19 | 28 | 44 | 56 | 66 | 97 | 129 | 155 | 178 |
| legado (produção, sem chuva) | 38 | 54 | 70 | 86 | 95 | 104 | 113 | 126 | 139 | 156 |
| legado + chuva prevista ECMWF | 38 | 54 | 69 | 85 | 93 | 98 | 100 | 105 | 115 | 132 |
| legado + chuva perfeita (teto) | 38 | 54 | 69 | 86 | 93 | 100 | 104 | 111 | 121 | 137 |
| M1 regressão quantílica | 2 | 4 | 7 | 12 | 21 | 30 | 55 | 86 | 115 | 138 |
| M2 LightGBM | 2 | 4 | 7 | 15 | 26 | 36 | 64 | 98 | 129 | 146 |
| M1 + chuva prevista ECMWF | 2 | 4 | 6 | 12 | 20 | 28 | 49 | 70 | 89 | 104 |
| M1 + chuva perfeita (teto) | 2 | 4 | 6 | 12 | 20 | 28 | 49 | 72 | 90 | 105 |
| n (pares) | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 | 1056 |

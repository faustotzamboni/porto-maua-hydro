# Fase 4b — curva-chave, água gerada e barragens

Experimento nos folds, até o holdout (2025-12-07), que não foi aberto. O M1 é a mediana fora da amostra já gravada (`m1__point` em `data/processed/backtest/fase4`). Comando: `python -m src.backtest.fase4b`. Números em `reports/fase4b_numeros.json`.

Critério de folga, o do M2 na Fase 4: MAE na faixa 600–1000 cm, sem a cheia de mai/2024, pelo menos 5% menor que o M1 no agregado e em pelo menos 4 folds com 30 pares ou mais. Chuva perfeita é teto, não previsão, e não vai para a sombra.

Curva-chave de Porto Mauá nos 1857 pares diários consistidos (2018-12-01 a 2023-12-31, HidroWeb `NivelConsistencia` 2): Q = 0.5078 (H − 49)^1.50. A vazão consistida já sai de uma curva: invertida, devolve a cota com mediana de 0.04 cm (p90 0.3 cm, máximo 56 cm; 1.1 cm nos 47 dias ≥ 800 cm).

MAE na faixa, cm. Persistência = a cota fica igual.

| prazo | persistência | M1 | curva → cota | água gerada (teto) | cota com barragens |
|---|---:|---:|---:|---:|---:|
| 24 h | 162 | 45 | 67 | 44 | 45 |
| 48 h | 233 | 127 | 168 | 106 | 128 |
| 72 h | 265 | 182 | 217 | 126 | 182 |

Contra o M1 (agregado e folds com 5%):

- 24 h: curva não passa (0 folds); água teto não passa (2 folds); barragens não passa (1 fold). n do M1 = 2906.
- 48 h: curva não passa (0 folds); água teto passa (4 folds); barragens não passa (1 fold). n do M1 = 3502.
- 72 h: curva não passa (0 folds); água teto passa (5 folds); barragens não passa (1 fold). n do M1 = 3481.

Erro do pico em 24 h nos eventos ≥ 800 cm dos folds (mediana, previsão − observado). O +108 cm citado é o do holdout, que não foi recalculado.

- M1: +52 cm em 16 eventos.
- curva: +10 cm em 16 eventos.
- média: +29 cm em 16 eventos.
- curva se M1 ≥ 800: +10 cm em 16 eventos.
- água teto: +29 cm em 16 eventos.
- barragens: +33 cm em 16 eventos.

Regras da curva, fixadas na revisão (MAE na faixa, cm):

| prazo | M1 | média | curva se M1 ≥ 800 |
|---|---:|---:|---:|
| 24 h | 45 | 54 | 50 |
| 48 h | 127 | 144 | 133 |
| 72 h | 182 | 195 | 185 |

- 24 h: média não passa (0 folds); troca não passa (0 folds).
- 48 h: média não passa (0 folds); troca não passa (0 folds).
- 72 h: média não passa (0 folds); troca não passa (0 folds).

Defluência futura da Foz (Foz do Chapecó, Itá, Machadinho, Barra Grande, Campos Novos: nível, afluência e defluência publicados, e a variação em 24 h). Em 24 h o modelo não vence a última defluência repetida: 531 × 528 m³/s (n = 42085, todas as emissões dos folds). Em 72 h vence a repetição, 672 × 747 m³/s (n = 42071), e a cota com essas variáveis continua empatada com o M1.

Água gerada com chuva perfeita em 96 h: MAE 134 cm, persistência 277 cm, tendência amortecida 282 cm (n = 3290). O estado do rio é o das features de 72 h; não há M1 nesse prazo.
Água gerada com chuva perfeita em 120 h: MAE 144 cm, persistência 294 cm, tendência amortecida 297 cm (n = 3352). O estado do rio é o das features de 72 h; não há M1 nesse prazo.

Água gerada com chuva prevista, de 2024-02-06 até o holdout (15095 emissões). O M1 é o do cache, medido nesse período. Folds com 30 pares: a folga pede 5% no agregado e em todos esses folds, porque são menos de 4.

| prazo | M1 | ECMWF | GFS |
|---|---:|---:|---:|
| 48 h | 121 | 92 | 96 |
| 72 h | 171 | 108 | 111 |

São 2 folds com 30 pares ou mais: ano_2024 e ano_2025. ano_2023 não tem par na faixa nesse recorte. A cheia de mai/2024 fica de fora da folga, como no restante da fase. A folga pede 5% nos 2. A persistência nesse período é 204 cm em 48 h e 235 cm em 72 h: ECMWF e GFS vencem a persistência e o M1.
- ecmwf 48 h: passa. ano_2024 88×112 cm, ano_2025 100×134 cm. n = 1265.
- ecmwf 72 h: passa. ano_2024 104×163 cm, ano_2025 114×185 cm. n = 1263.
- gfs 48 h: passa. ano_2024 94×112 cm, ano_2025 99×134 cm. n = 1265.
- gfs 72 h: passa. ano_2024 109×163 cm, ano_2025 114×185 cm. n = 1263.
- 96 h, sem M1: ECMWF 120 cm, GFS 136 cm, persistência 249 cm, tendência amortecida 266 cm (n ECMWF = 1217).
- 120 h, sem M1: ECMWF 141 cm, GFS 162 cm, persistência 270 cm, tendência amortecida 287 cm (n ECMWF = 1203).

Sanidade (`python -m src.backtest.fase4b --sanidade`), nas mesmas linhas desde 2024-02: chuva perfeita 94 cm em 48 h e 102 cm em 72 h. ECMWF 92 e 108, GFS 96 e 111. A prevista não ganha da perfeita por mais de 10% (em 48 h o ECMWF fica 2% abaixo; em 72 h fica acima).

Sombra (calcula e grava, sem ir ao painel): água gerada ecmwf em 48, 72 h, água gerada gfs em 48, 72 h. ECMWF também em 96 e 120 h, onde não há M1: a comparação é com a persistência.

Atrasos da água gerada, em horas, fixados antes do erro: altouruguai_portomaua 12, itapiranga_altouruguai 18, peperi 24, turvo 30, irai_itapiranga 30, guarita 36, foz_irai 42, chapeco 48, varzea 48, acima_foz 72.

Barragens: encerrado. Em 24 h a defluência prevista não vence a última defluência repetida.

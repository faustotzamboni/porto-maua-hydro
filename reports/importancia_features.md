# Importância preliminar das features (Fase 3)

Gerado em 2026-12-07 19:32 UTC por `python -m src.features.importance`, a partir de `data/processed/features/` (`python -m src.features.table`).

- Medida: correlação de Spearman (ρ) entre a feature e a variação da cota ΔH(L) = H(t+L) − H publicada em t.
- Emissões de 2018-12-01 até o holdout (2025-12-07), com leitura de Porto Mauá publicada e alvo observado. O holdout não entra.
- Faixa de decisão: cota publicada ou observada em t+L entre 600 e 1000 cm.
- Chuva prevista só no período b (2024-02-06 em diante). Colunas `teto_` são chuva ERA5 observada entre t e t+L: **chuva perfeita (teto)**, não é previsão.
- Correlação alta não garante ganho no modelo (as features se repetem entre si). Quem decide é o scorecard da Fase 4.

## Mais correlacionadas com ΔH na faixa de decisão, por antecedência

Sem chuva prevista e sem teto (essas estão na seção seguinte, no período b).

### 1 h

| feature | grupo | ρ faixa | n faixa | ρ todo o período | cobertura |
|---|---|---|---|---|---|
| pm_d1 | Porto Mauá | +0.98 | 2246 | +0.88 | 100 |
| au_d12 | cotas a montante | +0.98 | 2086 | +0.41 | 82 |
| pm_d3 | Porto Mauá | +0.98 | 2226 | +0.82 | 99 |
| au_d_atraso | cotas a montante | +0.95 | 2092 | +0.53 | 82 |
| ita_d24 | cotas a montante | +0.95 | 2054 | +0.47 | 77 |
| pm_d6 | Porto Mauá | +0.95 | 2209 | +0.67 | 98 |
| au_d24 | cotas a montante | +0.94 | 2068 | +0.68 | 82 |
| au_d6 | cotas a montante | +0.89 | 2096 | +0.05 | 82 |
| pm_d12 | Porto Mauá | +0.88 | 2190 | +0.38 | 98 |
| ita_d_atraso | cotas a montante | +0.83 | 2012 | +0.35 | 76 |
| au_d3 | cotas a montante | +0.81 | 2103 | -0.05 | 82 |
| irai_d24 | cotas a montante | +0.78 | 2257 | +0.13 | 99 |
| au_d1 | cotas a montante | +0.76 | 2110 | -0.08 | 82 |
| ita_d12 | cotas a montante | +0.74 | 2028 | -0.02 | 76 |
| pm_d24 | Porto Mauá | +0.71 | 2206 | +0.32 | 98 |

### 6 h

| feature | grupo | ρ faixa | n faixa | ρ todo o período | cobertura |
|---|---|---|---|---|---|
| au_d12 | cotas a montante | +0.99 | 2243 | +0.68 | 82 |
| au_d_atraso | cotas a montante | +0.98 | 2250 | +0.78 | 82 |
| au_d6 | cotas a montante | +0.96 | 2259 | +0.32 | 82 |
| pm_d1 | Porto Mauá | +0.95 | 2419 | +0.66 | 100 |
| ita_d24 | cotas a montante | +0.95 | 2198 | +0.57 | 77 |
| pm_d3 | Porto Mauá | +0.94 | 2398 | +0.56 | 99 |
| au_d3 | cotas a montante | +0.91 | 2265 | +0.16 | 82 |
| au_d24 | cotas a montante | +0.90 | 2229 | +0.71 | 82 |
| ita_d_atraso | cotas a montante | +0.90 | 2149 | +0.50 | 75 |
| pm_d6 | Porto Mauá | +0.90 | 2381 | +0.41 | 98 |
| au_d1 | cotas a montante | +0.87 | 2271 | +0.07 | 82 |
| irai_d24 | cotas a montante | +0.85 | 2433 | +0.17 | 99 |
| ita_d12 | cotas a montante | +0.84 | 2168 | +0.00 | 75 |
| pm_d12 | Porto Mauá | +0.82 | 2381 | +0.19 | 98 |
| irai_d_atraso | cotas a montante | +0.81 | 2433 | +0.45 | 98 |

### 12 h

| feature | grupo | ρ faixa | n faixa | ρ todo o período | cobertura |
|---|---|---|---|---|---|
| au_d6 | cotas a montante | +0.97 | 2465 | +0.62 | 82 |
| au_d_atraso | cotas a montante | +0.97 | 2461 | +0.88 | 82 |
| au_d12 | cotas a montante | +0.96 | 2452 | +0.82 | 82 |
| au_d3 | cotas a montante | +0.95 | 2474 | +0.48 | 82 |
| ita_d_atraso | cotas a montante | +0.94 | 2334 | +0.68 | 75 |
| au_d1 | cotas a montante | +0.93 | 2483 | +0.39 | 82 |
| ita_d24 | cotas a montante | +0.92 | 2399 | +0.68 | 77 |
| ita_d12 | cotas a montante | +0.91 | 2360 | +0.20 | 75 |
| irai_d24 | cotas a montante | +0.90 | 2661 | +0.26 | 98 |
| pm_d1 | Porto Mauá | +0.89 | 2645 | +0.40 | 99 |
| irai_d_atraso | cotas a montante | +0.87 | 2661 | +0.49 | 98 |
| pm_d3 | Porto Mauá | +0.87 | 2626 | +0.32 | 98 |
| au_d24 | cotas a montante | +0.84 | 2441 | +0.71 | 82 |
| pm_d6 | Porto Mauá | +0.83 | 2622 | +0.21 | 98 |
| ita_d6 | cotas a montante | +0.79 | 2321 | +0.03 | 73 |

### 24 h

| feature | grupo | ρ faixa | n faixa | ρ todo o período | cobertura |
|---|---|---|---|---|---|
| au_d1 | cotas a montante | +0.90 | 2894 | +0.42 | 82 |
| au_d3 | cotas a montante | +0.90 | 2884 | +0.43 | 82 |
| au_d6 | cotas a montante | +0.88 | 2877 | +0.46 | 82 |
| irai_d_atraso | cotas a montante | +0.87 | 3112 | +0.52 | 98 |
| irai_d24 | cotas a montante | +0.87 | 3112 | +0.48 | 99 |
| ita_d12 | cotas a montante | +0.86 | 2739 | +0.44 | 76 |
| ita_d_atraso | cotas a montante | +0.86 | 2704 | +0.75 | 75 |
| au_d_atraso | cotas a montante | +0.85 | 2876 | +0.58 | 82 |
| au_d12 | cotas a montante | +0.83 | 2868 | +0.53 | 82 |
| foz_dq24 | usinas (ONS) | +0.83 | 3112 | +0.30 | 100 |
| ita_d6 | cotas a montante | +0.82 | 2684 | +0.34 | 73 |
| ita_d24 | cotas a montante | +0.80 | 2788 | +0.75 | 77 |
| chapeco_d24 | cotas a montante | +0.79 | 2643 | +0.41 | 95 |
| ita_d3 | cotas a montante | +0.77 | 2728 | +0.31 | 75 |
| irai_d12 | cotas a montante | +0.76 | 3112 | +0.20 | 99 |

### 48 h

| feature | grupo | ρ faixa | n faixa | ρ todo o período | cobertura |
|---|---|---|---|---|---|
| pm_h | Porto Mauá | -0.77 | 3542 | -0.32 | 100 |
| au_h | cotas a montante | -0.67 | 3367 | -0.25 | 82 |
| au_d1 | cotas a montante | +0.66 | 3358 | +0.28 | 82 |
| chapeco_d12 | cotas a montante | +0.65 | 3038 | +0.30 | 94 |
| chuva_inc_24h | chuva observada (pluviômetros) | +0.64 | 3542 | +0.29 | 100 |
| foz_musk_q | Foz propagada (Muskingum) | -0.64 | 3542 | -0.28 | 100 |
| au_d3 | cotas a montante | +0.64 | 3346 | +0.29 | 82 |
| chuva_guarita_24h | chuva observada (pluviômetros) | +0.63 | 3542 | +0.23 | 100 |
| foz_dq24 | usinas (ONS) | +0.62 | 3542 | +0.37 | 100 |
| irai_d_atraso | cotas a montante | +0.62 | 3542 | +0.45 | 98 |
| chapeco_d24 | cotas a montante | +0.62 | 3066 | +0.34 | 95 |
| chuva_inc_6h | chuva observada (pluviômetros) | +0.61 | 3542 | +0.26 | 100 |
| chapeco_d6 | cotas a montante | +0.61 | 2989 | +0.25 | 93 |
| au_d6 | cotas a montante | +0.61 | 3337 | +0.30 | 82 |
| irai_d24 | cotas a montante | +0.61 | 3542 | +0.46 | 99 |

### 72 h

| feature | grupo | ρ faixa | n faixa | ρ todo o período | cobertura |
|---|---|---|---|---|---|
| pm_h | Porto Mauá | -0.82 | 3594 | -0.33 | 100 |
| au_h | cotas a montante | -0.72 | 3442 | -0.29 | 83 |
| foz_musk_q | Foz propagada (Muskingum) | -0.67 | 3594 | -0.28 | 100 |
| ita_h | cotas a montante | -0.60 | 3330 | -0.24 | 78 |
| chapeco_h | cotas a montante | -0.58 | 3253 | -0.24 | 96 |
| chuva_chapeco_168h | chuva observada (pluviômetros) | -0.52 | 3594 | -0.16 | 100 |
| chapeco_d12 | cotas a montante | +0.52 | 3117 | +0.21 | 94 |
| chapeco_d6 | cotas a montante | +0.51 | 3073 | +0.18 | 93 |
| api_foz_irai | chuva observada (pluviômetros) | -0.50 | 3594 | -0.17 | 100 |
| au_d1 | cotas a montante | +0.50 | 3431 | +0.20 | 82 |
| chapeco_d3 | cotas a montante | +0.48 | 3148 | +0.16 | 94 |
| au_d3 | cotas a montante | +0.48 | 3420 | +0.21 | 82 |
| foz_dq24 | usinas (ONS) | +0.48 | 3594 | +0.29 | 100 |
| irai_h | cotas a montante | -0.48 | 3594 | -0.16 | 99 |
| chapeco_d24 | cotas a montante | +0.47 | 3160 | +0.23 | 95 |

## Melhor feature de cada grupo (|ρ| na faixa de decisão)

| antecedência | Foz propagada (Muskingum) | Porto Mauá | chuva observada (pluviômetros) | cotas a montante | sazonalidade | umidade do solo (ERA5-Land, 6 dias) | usinas (ONS) |
|---|---|---|---|---|---|---|---|
| 1 h | foz_musk_dq (+0.59) | pm_d1 (+0.98) | chuva_inc_72h (+0.56) | au_d12 (+0.98) | sazon_cos (+0.03) | um7_28_acima_foz (-0.10) | foz_dq24 (+0.54) |
| 6 h | foz_musk_dq (+0.61) | pm_d1 (+0.95) | chuva_chapeco_24h (+0.59) | au_d12 (+0.99) | sazon_sen (+0.03) | um7_28_acima_foz (-0.13) | foz_dq24 (+0.67) |
| 12 h | foz_musk_dq (+0.62) | pm_d1 (+0.89) | chuva_chapeco_24h (+0.65) | au_d6 (+0.97) | sazon_sen (+0.04) | um7_28_acima_foz (-0.18) | foz_dq24 (+0.77) |
| 24 h | foz_musk_dq (+0.65) | pm_d1 (+0.74) | chuva_inc_24h (+0.73) | au_d1 (+0.90) | sazon_sen (+0.05) | um7_28_varzea (-0.23) | foz_dq24 (+0.83) |
| 48 h | foz_musk_q (-0.64) | pm_h (-0.77) | chuva_inc_24h (+0.64) | au_h (-0.67) | sazon_sen (+0.05) | um7_28_varzea (-0.27) | foz_dq24 (+0.62) |
| 72 h | foz_musk_q (-0.67) | pm_h (-0.82) | chuva_chapeco_168h (-0.52) | au_h (-0.72) | sazon_sen (+0.06) | um7_28_turvo (-0.26) | foz_dq24 (+0.48) |

## Chuva prevista x chuva perfeita (teto), período b

Soma ponderada por área das zonas incrementais (`_inc`) e da zona acima da Foz. ρ com ΔH no período b.

| antecedência | ECMWF incremental: ρ todo | ECMWF incremental: ρ faixa | GFS incremental: ρ todo | GFS incremental: ρ faixa | teto incremental: ρ todo | teto incremental: ρ faixa | ECMWF acima da Foz: ρ todo | ECMWF acima da Foz: ρ faixa | teto acima da Foz: ρ todo | teto acima da Foz: ρ faixa | observada 72 h (pluviômetros): ρ todo | observada 72 h (pluviômetros): ρ faixa |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 h | +0.09 | +0.22 | +0.11 | +0.24 | +0.08 | +0.21 | +0.09 | +0.23 | +0.10 | +0.24 | +0.17 | +0.43 |
| 3 h | +0.09 | +0.23 | +0.11 | +0.25 | +0.09 | +0.22 | +0.10 | +0.25 | +0.11 | +0.25 | +0.17 | +0.42 |
| 6 h | +0.11 | +0.25 | +0.13 | +0.27 | +0.10 | +0.23 | +0.11 | +0.27 | +0.12 | +0.26 | +0.17 | +0.40 |
| 12 h | +0.15 | +0.27 | +0.17 | +0.30 | +0.14 | +0.25 | +0.15 | +0.30 | +0.16 | +0.27 | +0.17 | +0.37 |
| 18 h | +0.21 | +0.29 | +0.23 | +0.30 | +0.19 | +0.27 | +0.21 | +0.35 | +0.22 | +0.29 | +0.17 | +0.34 |
| 24 h | +0.24 | +0.31 | +0.26 | +0.30 | +0.22 | +0.28 | +0.25 | +0.37 | +0.25 | +0.30 | +0.15 | +0.28 |
| 36 h | +0.28 | +0.37 | +0.30 | +0.34 | +0.27 | +0.33 | +0.30 | +0.45 | +0.29 | +0.37 | +0.12 | +0.15 |
| 48 h | +0.37 | +0.47 | +0.37 | +0.44 | +0.35 | +0.44 | +0.38 | +0.56 | +0.37 | +0.48 | +0.07 | -0.01 |
| 60 h | +0.40 | +0.56 | +0.40 | +0.54 | +0.39 | +0.55 | +0.42 | +0.66 | +0.41 | +0.59 | +0.03 | -0.16 |
| 72 h | +0.46 | +0.63 | +0.46 | +0.64 | +0.44 | +0.64 | +0.47 | +0.74 | +0.46 | +0.70 | -0.01 | -0.30 |

Pares no período b (ECMWF incremental): 1 h: 14630 (934 na faixa), 3 h: 14488 (962 na faixa), 6 h: 14329 (1008 na faixa), 12 h: 14259 (1106 na faixa), 18 h: 14505 (1217 na faixa), 24 h: 14537 (1309 na faixa), 36 h: 14208 (1400 na faixa), 48 h: 14480 (1518 na faixa), 60 h: 14164 (1527 na faixa), 72 h: 14456 (1557 na faixa)

## Cobertura por grupo (emissões válidas antes do holdout, 24 h)

| grupo | features | cobertura_media |
|---|---|---|
| Foz propagada (Muskingum) | 2 | 100 |
| Porto Mauá | 8 | 99 |
| chuva observada (pluviômetros) | 50 | 98 |
| chuva perfeita (teto) | 11 | 100 |
| chuva prevista | 22 | 36 |
| cotas a montante | 34 | 89 |
| sazonalidade | 2 | 100 |
| umidade do solo (ERA5-Land, 6 dias) | 22 | 100 |
| usinas (ONS) | 13 | 100 |

A cobertura da chuva prevista é baixa porque ela só existe desde 2024-01/02 (Previous Runs).

Tabela completa: `reports/importancia_features.csv`.

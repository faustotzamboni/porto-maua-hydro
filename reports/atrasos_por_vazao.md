# Atrasos a montante -> Porto Mauá por faixa de vazão (Fase 1, tarefa 4)

Gerado por `python -m src.features.lag_by_flow` sobre `data/processed/series/*_horario.parquet` (UTC).
Janelas de 120 h com passo de 24 h; correlação das variações de 3 h; atraso de 0 a 60 h;
só janelas com r máximo >= 0.6. Faixa = cota mediana de Porto Mauá na janela.

## Vazão de cada faixa de cota (HidroWeb consistido, 2018-12 a 2023-12, pares diários)

| faixa | vazao_mediana_m3s | dias |
|---|---|---|
| [0, 300) | 869.238 | 1218 |
| [300, 500) | 2616.07 | 478 |
| [500, 700) | 6120.44 | 93 |
| [700, 900) | 9521.45 | 34 |
| [900, 10000) | 16304.8 | 34 |

## Todas as faixas

| montante | janelas | lag_mediano_h | lag_p25_h | lag_p75_h |
|---|---|---|---|---|
| Alto Uruguai 74500000 | 1195 | 13 | 11 | 16 |
| Foz do Chapecó defluência (ONS) | 299 | 30 | 26 | 36 |
| Iraí 74100000 | 834 | 31 | 24 | 34 |
| Itapiranga 74329000 | 1340 | 21 | 18 | 25 |
| Itá defluência (ONS) | 129 | 32 | 26 | 37 |

## Por faixa

| montante | faixa | janelas | lag_mediano_h | lag_p25_h | lag_p75_h | r_mediano |
|---|---|---|---|---|---|---|
| Alto Uruguai 74500000 | [0, 300) | 671 | 15 | 14 | 18 | 0.882 |
| Alto Uruguai 74500000 | [300, 500) | 359 | 12 | 11 | 12 | 0.932 |
| Alto Uruguai 74500000 | [500, 700) | 123 | 10 | 9 | 10 | 0.961 |
| Alto Uruguai 74500000 | [700, 900) | 35 | 9 | 8.5 | 10 | 0.976 |
| Alto Uruguai 74500000 | [900, 10000) | 7 | 11 | 9 | 11 | 0.977 |
| Foz do Chapecó defluência (ONS) | [0, 300) | 92 | 37 | 36 | 39 | 0.648 |
| Foz do Chapecó defluência (ONS) | [300, 500) | 89 | 32 | 25 | 34 | 0.644 |
| Foz do Chapecó defluência (ONS) | [500, 700) | 79 | 26 | 25 | 29 | 0.676 |
| Foz do Chapecó defluência (ONS) | [700, 900) | 36 | 25.5 | 23.75 | 26 | 0.7025 |
| Foz do Chapecó defluência (ONS) | [900, 10000) | 3 | 22 | 22 | 25 | 0.757 |
| Iraí 74100000 | [0, 300) | 328 | 35 | 33 | 38 | 0.695 |
| Iraí 74100000 | [300, 500) | 324 | 30 | 27 | 31 | 0.6855 |
| Iraí 74100000 | [500, 700) | 129 | 23 | 21 | 24 | 0.724 |
| Iraí 74100000 | [700, 900) | 43 | 21 | 20 | 23 | 0.814 |
| Iraí 74100000 | [900, 10000) | 10 | 22 | 19.5 | 25.5 | 0.803 |
| Itapiranga 74329000 | [0, 300) | 688 | 25 | 22 | 28 | 0.7515 |
| Itapiranga 74329000 | [300, 500) | 435 | 19 | 18 | 20 | 0.82 |
| Itapiranga 74329000 | [500, 700) | 156 | 15 | 15 | 16 | 0.8635 |
| Itapiranga 74329000 | [700, 900) | 52 | 15 | 13.75 | 16 | 0.906 |
| Itapiranga 74329000 | [900, 10000) | 9 | 15 | 14 | 18 | 0.882 |
| Itá defluência (ONS) | [0, 300) | 56 | 37 | 37 | 38.25 | 0.644 |
| Itá defluência (ONS) | [300, 500) | 33 | 27 | 24 | 34 | 0.654 |
| Itá defluência (ONS) | [500, 700) | 26 | 28 | 27 | 30 | 0.628 |
| Itá defluência (ONS) | [700, 900) | 9 | 26 | 26 | 27 | 0.671 |
| Itá defluência (ONS) | [900, 10000) | 5 | 28 | 27 | 30 | 0.656 |

## Leitura

- O atraso cai com a vazão em todos os postos e se estabiliza a partir de ~500 cm em Porto Mauá. A faixa >= 900 cm tem
  poucas janelas (3 a 10): use o valor de 700-900 cm como referência para cheias até haver mais eventos.
- Itá chega quase junto com a Foz do Chapecó porque o reservatório da Foz, entre os dois, regula o sinal de Itá; as janelas
  aceitas para Itá são as em que as duas usinas variam juntas. Para previsão, a Foz é o sinal útil do trecho regulado.
- Cotas abaixo de 300 cm (vazão ~900 m³/s) misturam a operação de ponta das usinas com a propagação; o atraso ali é mais
  disperso e menos relevante para a decisão da balsa (paralisação em 800 cm).

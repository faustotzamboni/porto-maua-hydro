# Auditoria da cheia de maio de 2024

Segunda calibração, no mesmo intervalo 26/04/2024–16/05/2024. A rugosidade e o fator de tempo de pico dos afluentes entram na perda junto com a curva-chave. Acima de 800 cm a largura da planície reduz a celeridade. h0, CN e a recessão da Foz ficaram nos valores da rodada anterior.

Estas métricas repetem o período de ajuste.

| Métrica | Antes (n = 0,035) | Depois |
|---|---:|---:|
| NSE | 0.824 | 0.905 |
| KGE | 0.865 | 0.935 |
| Δh de pico (cm) | -9.8 | 1.9 |
| Δt de pico (h) | -12 | -2 |

Manning n = 0.0579. Curva-chave a = 356.690, b = 1.586, h0 = 62.8 cm. Fator de t_p = 1.824. Tempo de viagem K total dos dois trechos = 29.3 h. MAE = 77.9 cm. Pico observado 1501.0 cm, pico simulado 1502.9 cm. NSE ≥ 0,78 e |Δt| ≤ 3 h: sim.

| Sub-bacia | Lag SCS ilimitado (h) | t_p adotado (h) |
|---|---:|---:|
| Chapecó | 610 | 51.4 |
| Várzea | 485 | 43.8 |
| Guarita | 350 | 26.7 |
| Turvo | 289 | 21.9 |
| Peperi-Guaçu | 390 | 34.8 |

| Trecho | Células | K (h) | X | C0 | C1 | C2 |
|---|---:|---:|---:|---:|---:|---:|
| Foz–Itapiranga | 3 | 3.76 | 0.046 | 0.080 | 0.165 | 0.755 |
| Itapiranga–Porto Mauá | 5 | 3.61 | 0.028 | 0.100 | 0.149 | 0.751 |

## Limiar de 800 cm

|  | Previsto acima | Previsto abaixo |
|---|---:|---:|
| Observado acima | 105 | 2 |
| Observado abaixo | 1 | 396 |

Precisão: 0.991. Sensibilidade: 0.981. Lead time do primeiro cruzamento: -2 h.


## Fora da amostra: 08/09/2026 a 22/09/2026

Outubro e novembro de 2023 não saíram do serviço legado (erro 504). Esta janela responde e a cota passou de 800 cm. Os parâmetros de `config/calibrated_parameters.yaml` ficaram congelados. A chuva é o arquivo Open-Meteo e a defluência é a série horária da Foz do Chapecó.

| Métrica | Valor |
|---|---:|
| NSE | 0.814 |
| KGE | 0.860 |
| MAE (cm) | 51.1 |
| Δh de pico (cm) | -109.5 |
| Δt de pico (h) | 10 |
| Pico observado (cm) | 1052.7 |
| Pico simulado (cm) | 943.2 |

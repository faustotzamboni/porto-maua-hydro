# Atraso da previsão: resultado (30/12/2026)

Critério e versões: `reports/atraso_criterio.md`, com cada parte commitada antes de rodar. Comandos: `python -m src.backtest.atraso` e `python -m src.backtest.sombra_faixa`. Números em `reports/atraso_numeros.json` e `reports/sombra_faixa_numeros.json`. Só os folds, com chuva prevista real desde 06/02/2024. O holdout não foi usado, e o painel não mudou.

## Conclusão

1. **Nenhuma das cinco versões novas passou.** Nada novo entra na sombra.
2. **O atraso em 48 h não cedeu a nada que testamos:** 21 a 24 h em todas as versões. Com a chuva ERA5 que de fato caiu (teto, 2019–2023), ainda ficam 18 h na melhor versão, contra 23 h do M1.
3. **A sombra que já roda erra menos que o M1 publicado** em 48 e 72 h, e isso não depende de uma cheia só.
4. **A faixa provável da sombra quase passa:** 8 de 9 checagens. A cobertura em 48 h deu 74,8%, e o mínimo era 75%. Pela regra, não está pronta. A troca depende do usuário.

## Versões, nas mesmas linhas

| prazo | versão | erro na faixa (cm) | descida (cm) | atraso (h) | rio baixo (cm) | alarme falso (h) | horas de 800 perdidas |
|---|---|---:|---:|---:|---:|---:|---:|
| 48 h | M1 publicado | 109 | 81 | 22 | 31 | 20 | 93 |
| 48 h | **sombra atual** | **96** | **55** | 22 | 32 | 4 | 89 |
| 48 h | B, onda | 107 | 75 | 22 | 30 | 15 | 93 |
| 48 h | C, onda e solo | 105 | 69 | 22 | 30 | 10 | 63 |
| 48 h | D, onda, solo e curva | 109 | 83 | 24 | 31 | 22 | 69 |
| 48 h | E, C com treino real | 100 | 65 | 21 | 32 | 6 | 83 |
| 48 h | F, média sombra e C | 99 | 60 | 22 | 30 | 4 | 85 |
| 72 h | M1 publicado | 130 | 92 | 46 | 40 | 53 | 144 |
| 72 h | **sombra atual** | **110** | 66 | 26 | 41 | 3 | 92 |
| 72 h | B, onda | 120 | 81 | 42 | 38 | 41 | 125 |
| 72 h | C, onda e solo | 117 | 72 | 16 | 39 | 46 | 53 |
| 72 h | D, onda, solo e curva | 118 | 89 | 40 | 41 | 70 | 72 |
| 72 h | E, C com treino real | 114 | 61 | 13 | 41 | 24 | 92 |
| 72 h | F, média sombra e C | 110 | 65 | 24 | 38 | 24 | 71 |

"Horas perdidas": rio em 800 cm ou mais e previsão abaixo de 720. São 10 cheias com pico de 720 cm ou mais. Em 72 h a mediana do atraso esconde dois grupos: em algumas cheias o atraso some, em outras continua perto de 50 h. Não leia 13 ou 16 h como o atraso típico.

A, a sombra com treino longo, é diagnóstico: 105 e 114 cm, pior que a sombra. Treinar com a chuva ERA5 antiga deixa a previsão alta quando entra a chuva do ECMWF.

## O ganho da sombra é firme?

Contra o M1 publicado, reamostrando blocos de 10 dias (`scratch/firmeza.py`):

- 48 h: −14 cm, intervalo de 90% de −21 a −7. Melhor em 12 de 17 blocos, em 2024 (−9) e em 2025 (−21).
- 72 h: −20 cm, intervalo de 90% de −34 a −7. Melhor em 12 de 18 blocos, em 2024 (−12) e em 2025 (−33).
- Ao vivo, de 10 a 30/12 (`scratch/dez_vivo.py`, não serve para escolher): 122 × 132 cm em 48 h e 119 × 144 cm em 72 h. Horas de alarme falso em 72 h: 2 × 20.
- Na cheia de dez/2026 a sombra atrasou tanto quanto o M1: 33 × 32 h em 48 h e 58 × 56 h em 72 h. Para C e E essa conta não foi feita, porque não passaram.

Correção: a Fase 4b compara a sombra com o M1 **sem** chuva prevista (108 × 171 cm em 72 h). O painel usa o M1 **com** a chuva do ECMWF, que já erra menos. A comparação certa com o painel é 110 × 130 cm.

## Faixa provável e chance de passar de 800 cm

| prazo | modelo | CRPS (cm) | cobertura P10–P90 | largura (cm) | Brier de 800 | confiabilidade |
|---|---|---:|---:|---:|---:|---:|
| 48 h | produto atual | 81,0 | 75,9% | 261 | 0,00671 | 0,145 |
| 48 h | sombra | 68,9 | **74,8%** | 261 | 0,00587 | 0,064 |
| 60 h | produto atual | 92,4 | 75,3% | 279 | 0,00825 | 0,187 |
| 60 h | sombra | 79,5 | 75,4% | 270 | 0,00735 | 0,179 |
| 72 h | produto atual | 100,0 | 79,2% | 284 | 0,00912 | 0,299 |
| 72 h | sombra | 87,6 | 76,9% | 330 | 0,00772 | 0,082 |

O CRPS cai 12 a 15% e o Brier 11 a 15%. Há só 111 horas acima de 800 cm nestas linhas, então a chance de passar de 800 é a parte menos segura.

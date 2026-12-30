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

---

# Terceira rodada: a causa do atraso (30/12/2026)

O usuário não aceitou que, com a chuva que de fato caiu, a previsão ainda atrasasse 18 h. **Estava certo: era erro do modelo.** Isto corrige a conclusão 2 acima, que tratava o resto do atraso como limite.

Comandos: `python -m src.backtest.rio_teste` (G a J), `python -m src.backtest.rio_teste --teto tudo` (chuva medida), `scripts/atraso_diag_dados.py` e `scripts/atraso_diag_sim.py` (diagnóstico). Números: `reports/rio_numeros.json` e `reports/rio_teto_*.json`. Os postos de cima vêm de `python -m src.ingest.ana_gauges --acima`.

## O que estava errado

1. **Tempo de viagem da água.** A tabela dava 72 h à água de cima da Foz do Chapecó e 48 h ao Chapecó e ao Várzea. Medido contra a subida da régua, o melhor atraso é de 24 a 33 h em todas as zonas. Em 48 h, a sombra ignora as últimas 24 h de chuva de cima e toda a previsão de chuva dali.
2. **A água da barragem não era prevista.** Na maioria das 26 cheias desde 2020, o máximo da Foz foi de 54% a 89% da vazão do pico em Porto Mauá, com 15 a 41 h de adianto. O modelo só conhecia a vazão atual da Foz.
3. **A "chuva que de fato caiu" do teste antigo era o ERA5**, uma estimativa. Nos dias com 40 mm ou mais nos postos, ele marca perto da metade (parte disso é efeito de escolher os dias pelo posto).
4. **Faltavam postos.** As sub-bacias 70 (Pelotas), 71 (Canoas) e 72 (Peixe) não estavam na lista. Foram achados 120 postos com chuva acima da Foz.
5. **A regressão final recria o atraso.** Ela minimiza o erro absoluto e, na dúvida, puxa para o nível atual. Misturando a física com o nível atual em 75, 50 e 25%, o atraso em 48 h vai de 4 para 22, 44 e 48 h.

## Qual informação falta (simulação, cada ano fora do treino)

| o que se sabe do futuro | 48 h | 72 h |
|---|---|---|
| chuva dos postos e vazão da Foz | −1 h, 43 cm | −1 h, 44 cm |
| só a vazão da Foz | 8 h, 78 cm | 8 h, 105 cm |
| só a chuva abaixo da Foz | 19 h, 100 cm | 44 h, 136 cm |
| nada | 24 h, 136 cm | 48 h, 201 cm |

## Com o modelo corrigido (10 cheias, 2024 e 2025)

"Física" é o rio em duas etapas com postos acima da Foz (H), sem a regressão final. A vazão futura da Foz é sempre prevista, nunca informada.

| versão | 48 h: erro / atraso mediano (menor a maior) | 72 h: erro / atraso mediano (menor a maior) |
|---|---|---|
| sombra | 96 cm / 22 h (4 a 24) | 110 cm / 26 h (−12 a 55) |
| física, chuva prevista | 104 cm / 6 h (−12 a 70) | 119 cm / 4 h (−12 a 72) |
| **física, chuva medida** | **76 cm / 0 h (−12 a 6)** | **81 cm / −2 h (−7 a 3)** |

O atraso é procurado entre −12 e 72 h; −12 pode ser mais que isso. Com a chuva certa, nenhuma cheia atrasa mais de 6 h. **O que sobra hoje é erro da previsão de chuva**, e ele agora aparece como cheia adiantada, atrasada ou alarme falso, e não mais como atraso fixo.

## Versões julgadas

| versão | 48 h: erro, atraso, falso, perdidas | 72 h: erro, atraso, falso, perdidas | passa |
|---|---|---|---|
| M1 com ECMWF (site até 30/12) | 110 cm, 22 h, 20 h, 93 h | 129 cm, 46 h, 53 h, 143 h | |
| sombra | 96 cm, 22 h, 4 h, 89 h | 110 cm, 26 h, 3 h, 91 h | |
| G, duas etapas | 99 cm, 20 h, 10 h, 84 h | 111 cm, 32 h, 21 h, 112 h | não |
| H, G com postos de cima | 96 cm, 20 h, 14 h, 82 h | 108 cm, 24 h, 19 h, 121 h | não |
| I, física na cheia e sombra no rio baixo | 100 cm, 12 h, 67 h, 43 h | 118 cm, 14 h, 153 h, 45 h | não |
| J, H com média de ECMWF e GFS | 97 cm, 19 h, 19 h, 83 h | 103 cm, 15 h, 24 h, 81 h | não |

Nenhuma passa pela regra. A física perde metade das horas acima de 800 que as outras perdem (43 × 89 h em 48 h), mas dá muito mais alarme falso. J é a melhor em 72 h.

A cheia de dezembro de 2026 seria prevista uma vez pela versão escolhida. Como nenhuma foi escolhida, ela não foi usada. São só 10 cheias e quatro rodadas nas mesmas: qualquer nova versão será julgada **ao vivo**.

## O que mudou no site

A sombra passou para o painel em 48, 60 e 72 h em 30/12/2026, por decisão do usuário ("Se é [melhor], pode trocar"), mesmo com a checagem que faltou (cobertura de 74,8% em 48 h, mínimo 75%). Ela erra menos; **não reduz o atraso**. O M1 com ECMWF fica de reserva, quando falta a umidade do solo, e a mediana dele é gravada em cada linha da sombra (`m1_anterior_cm`).

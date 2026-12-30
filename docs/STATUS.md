# Status do projeto

Atualize este arquivo ao fim de cada tarefa ou fase. As entradas mais novas vão no topo.

## Fase atual: 5 no ar. Painel público: https://faustotzamboni.github.io/porto-maua-hydro/

## 30/12/2026: causa do atraso encontrada, e modelo do site trocado em 48 a 72 h (feito pelo Claude)

Detalhes em `reports/atraso.md`, terceira rodada.

- **Era erro do modelo.** Os tempos de viagem estavam longos demais (72 h para a água de cima da Foz; o medido é perto de 30 h) e a vazão futura da Foz não era prevista. Corrigido e com a chuva medida nos postos, o atraso fica entre −12 e 6 h em 48 h e entre −7 e 3 h em 72 h nas 10 cheias.
- Com a chuva **prevista**, a versão corrigida deixa de atrasar sempre, mas ora adianta, ora atrasa, e dá mais alarme falso. G, H, I e J não passaram na regra. Não há mais rodada nestas cheias.
- **Site:** em 48, 60 e 72 h, o painel usa a água gerada (a sombra), treinada até 09/12/2026 (`python -m src.product.train --agua`). Reserva: M1 com ECMWF, quando falta a umidade do solo. O aviso de que a cheia costuma chegar cerca de 1 dia antes da linha está na página.
- Novos: `src/features/rio.py`, `src/backtest/rio_teste.py`, `src/backtest/sombra_faixa.py`, coleta `ana_gauges --acima` e produto `ifs_hist` do Open-Meteo. Os brutos deles ficam fora do git.

**Próximo passo proposto:** rodar a física corrigida ao vivo, só gravando, e testar mais serviços de chuva ali.

## 30/12/2026: por que a previsão atrasa, e o que dá para fazer (feito pelo Claude)

O usuário notou no painel que a previsão de 72 h chega "2 dias depois". Medido ao vivo na cheia de dezembro, o pico atrasou 14, 27 e 50 h nas previsões de 24, 48 e 72 h. Detalhes em `reports/atraso.md`; critério escrito antes em `reports/atraso_criterio.md`.

- Cinco versões novas (hidrograma por zona, chuva já caída nos postos, solo não linear, curva-chave, misturas): **nenhuma passou**. Em 48 h o atraso ficou em 21–24 h em todas.
- A sombra atual vence o M1 publicado: 96 × 109 cm em 48 h e 110 × 130 cm em 72 h.
- A faixa provável da sombra passa em 8 de 9 checagens. Falta 0,2 ponto de cobertura em 48 h (74,8%, mínimo 75%).
- Itens 1 e 2 do prompt de 06/01 (chuva dos postos e resposta não linear) estão respondidos aqui. O item 3, "balseiro atento", segue em aberto.

**Decidido pelo usuário em 30/12/2026:** a sombra vai ao painel (ver a seção acima). A conclusão de que o resto do atraso era limite foi corrigida na terceira rodada.

## 22/12/2026: página redesenhada, com histórico, previsto × real e autoria (feito pelo Claude)

Aprovada pelo usuário e enviada ao `main` em 22/12/2026. `python scratch/previa.py` gera uma prévia local em `scratch/previa/`.

- Ordem nova: a resposta com a régua, os próximos três dias (gráfico e uma tabela só, com hora de relógio), previsto × real, histórico e cheias, como funciona, autor.
- `src/product/web/painel.css` e `painel.js`: estilo e gráficos, embutidos no HTML por `panel.py`. Os gráficos são desenhados no navegador, na largura da tela. Sem JavaScript, ficam o topo e as tabelas.
- `src/product/history.py`: `site/historico.json`, cota de hora em hora desde 21/12/2018 (cerca de 300 KB, 52 KB comprimido). É regravado quando entra um dia novo e volta do branch `previsao` a cada rodada (`forecast.yml`). Ele passa a alimentar também a verificação, que depois de 8/1 perderia as leituras de 17 a 31/12.
- `verify.placar`: previsto × real em 24, 48 e 72 h, só com emissões publicadas, últimos 30 dias.
- Autoria: rodapé "Criado por Fausto Thomas Zamboni", `<meta name="author">` e link do repositório.

Livro até 22/12 13:00 UTC, erro médio do p50 contra repetir a cota do dia: 24 h, 76 contra 120 cm (230 emissões); 48 h, 179 contra 205 (210); 72 h, 202 contra 258 (197). A cota ficou na faixa P10–P90 em 53%, 57% e 60% das horas; o esperado é 80%. O período é curto e tem uma cheia. Quando o rio passou de 800 cm (14/12 22h de Brasília), a previsão de 24 h antes dizia 443 cm.

O histórico tem 25 passagens de 800 cm (separadas por mais de 72 h), 9 em 2026. Faltam 55% das leituras horárias de 2019 a 2021, então pode ter havido mais.

`python -m pytest -q`: 179 passed. Uma rodada completa em cópia limpa, só com o que está no git, gerou a página, a verificação e o histórico.

## 22/12/2026: a página mantém a última previsão quando a ANA não responde (feito pelo Claude)

A rota 2 salvou 6 emissões de 20 a 22/12, mas 12 de 53 ainda saíram sem previsão. Nelas o runner não chegou à ANA pelas duas rotas, que ficam no mesmo host: na maioria a conexão falhou em 0,2 s (`Network is unreachable`), nas outras o login deu 504. Desde 08/12, 53 de 300 emissões ficaram sem previsão, todas com uma boa de 1 a 5 h antes.

`forecast.keep_last` monta a página com a última previsão de até 6 h, desloca as horas e mostra de quando ela é. Aplicado ao livro até 22/12 13:00 UTC, cobre as 53. O livro continua gravando a emissão vazia como vazia, então a verificação não conta a mesma previsão duas vezes.

## 19/12/2026: reserva da ANA pelo HidroWebService (feito pelo Claude)

O usuário viu o painel com "Travessia incerta" e o gráfico vazio. A rota legada da ANA (`telemetria1ws`) falhou em 28 das 72 emissões de 17/12 06:00 a 19/12 17:00 UTC, sempre para as cinco estações juntas. No Actions, o único bruto da ANA no disco é o do git (parcial de 16/12). Por isso a falha tirava a previsão: a página saía só com a leitura do ClimaRS, e o texto padrão "incerta" parecia uma previsão.

O que mudou:

- `src/ingest/ana.py`: a rota 2 (HidroWebService) funciona. O login devolve dois tokens; o que as consultas aceitam é `items.tokenautenticacao`, válido por 1 h. A v2 da série telemétrica aceita várias estações numa consulta e traz 30 dias. Ela foi conferida contra a legada em dezembro inteiro, nas cinco estações: as mesmas horas locais e o mesmo nível em todas. Em Iraí há dois registros às 07:00 e às 17:00, e as rotas os entregam em ordem diferente. O QC fica com o primeiro, então a vazão e a chuva de Iraí podem mudar nessas horas, mas o modelo só lê `nivel_cm`. A credencial vem de `ANA_HIDRO_ID`/`ANA_HIDRO_SENHA`: segredos do repositório no Actions, `.env` no PC (`.env` entrou no `.gitignore`). Credencial e token vão em cabeçalho, nunca na URL.
- `src/product/refresh.py`: cada estação tenta a legada. Na primeira falha, a emissão inteira passa à rota 2, com uma consulta para as cinco estações, reusada. O teto da estação foi de 45 para 90 s: a consulta da rota 2 levou 14 s no PC e 32 s no Actions.
- Virada do mês: até o dia 8, o mês anterior também é pedido. Antes, só o mês aberto era baixado, e o runner ficaria sem os últimos dias do mês anterior. As features olham até 168 h para trás, então em 1º/1 a previsão ficaria sem dados.
- `src/product/panel.py`: sem horas de previsão, a página diz "Sem previsão nesta hora" e explica que as réguas da ANA não responderam.
- `forecast.yml`: passa os segredos ao passo Previsão. O input `forcar_rota2` testa a reserva pulando a legada.

`python -m pytest -q`: 174 passed, com 7 testes novos em `tests/test_product_refresh.py` e `tests/test_product_panel.py`.

Teste no Actions com `forcar_rota2` (execução 50533155777, 19/12 20:00 UTC): as cinco estações vieram pela rota 2, com 1.783 linhas de Porto Mauá, e a emissão saiu com veredito, cota 447 cm e idade 1,0 h.

Os pluviômetros continuam só na legada. Eles têm reserva no modelo, e a previsão sai sem eles.

## 16/12/2026: cheia ao vivo, sem mudar o modelo

Primeiro evento ≥ 800 cm com o modelo no ar. Relatório: `reports/cheia_2026-12.md`. O modelo, o painel e os testes não mudaram.

A linha do tempo sai do livro (`origin/previsao`, commit `5911149`, 164 emissões até 16/12 13:00 UTC) e da sombra (`origin/archive`, commit `f14a4b9`). Comando: `python scratch/cheia_2026_12/linha.py`.

No livro, a cota vai de 326 cm em 13/12 12:00 a 1008 cm em 15/12 17:00–19:00. A primeira hora ≥ 800 é 15/12 01:00, 815 cm (00:00 estava em 792). Às 16/12 12:00 o rio estava em 830 cm.

- M1: a primeira emissão com P(≥ 800) ≥ 0,50 ou p50 ≥ 800 é 14/12 11:00, 14 h antes da travessia, no prazo de 43–48 h (p50 846 cm, válido em 16/12 11:00). Em 24 h dessa emissão o p50 é 680 cm.
- Sombra ECMWF: 11/12 20:00, 120 h, 800,1 cm, 77 h antes, válido em 16/12 20:00.
- ENS, pela mediana: a mesma hora do M1, 14/12 11:00, 48 h, 820 cm.
- Na hora do pico, o M1 de 72 h (emissão 12/12 18:00) dá 488 cm. O de 48 h (13/12 18:00) dá 511 cm. O 1008 cm fica acima do P90 do ENS nesses prazos.

Chuva (`python scratch/cheia_2026_12/chuva.py`). O ERA5 pedido em 16/12 acaba em 10/12 23:00 UTC; não há ERA5 desta cheia. Em 72 h, a média da área incremental é 99 mm no ECMWF contra 108 mm nos postos no dia 12, 82 contra 109 no dia 13 e 60 contra 83 no dia 14. O Guarita no dia 13 fica 73 contra 180 mm. Chapecó e Peperi ficam acima dos postos.

Decidi rodar o teto da água gerada com os pluviômetros, porque o ERA5 não cobre o evento. É chuva perfeita (teto) com postos, no coeficiente já gravado, sem retreino. Refazer a sombra com o ECMWF reproduz a linha ao vivo (12/12 18:00, 72 h: 476,1 cm nos dois). Com a chuva dos postos, a mesma conta vai a 687 cm, contra o pico de 1008. Na emissão das 13/12 18:00, 48 h, vai de 482 cm para 733 cm. A chuva prevista explica uma parte; a resposta do modelo não chega no pico.

**Próximo passo:** revisão do Claude. Quando o ERA5 passar de 15/12, o mesmo script refaz o teto com a chuva do ERA5.

## 11/12/2026 (noite): a página abre no gráfico

A tela estreita (até 559 px) continua com o gráfico desenhado para o celular; daí para cima, o de computador. Não há detecção de aparelho. Os dois tamanhos abrem na mesma página curta: travessia, cota, gráfico, chance de passar de 800 cm nas próximas 24 h e a tabela Quando / Cota / Passar de 800. Régua, faixa, teste de 43 cm contra 153 cm, alertas e fontes ficam em "Mais detalhes". O histórico continua em `verificacao.html`, no link de dentro.

`python -m pytest -q tests/test_product_panel.py tests/test_product_forecast.py::test_panel_shows_the_level_the_chance_and_the_limitations tests/test_product_forecast.py::test_stale_reading_still_shows_the_forecast`: 7 passed. Em 390 px e em 320 px o HTML gerado não rola para o lado; em 1100 px entra o gráfico largo. O modelo não mudou. A página no ar troca na previsão seguinte a este envio.

## 11/12/2026 (noite): o painel deixa de explicar o bastidor

A frase da margem de 2 h da ANA saiu de `src/product/panel.py`. A conferência ficou "Mesma régua", sem o código 74720000. A idade da leitura ficou "Há X h". No gráfico estreito o fim da linha diz "chuva: N cm", acima da curva. Abaixo de 560 px os números da tabela ficam numa linha só. A verificação diz que o livro ao vivo mistura todas as cotas, e que na faixa de 600 a 1000 cm o teste de dez/2025 a dez/2026 deu 43 cm contra 153 cm em 24 h (`reports/holdout.md`). O link dessa comparação subiu para junto do texto do teste.

`python -m pytest -q tests/test_product_panel.py tests/test_product_forecast.py::test_ledger_keeps_the_first_verdict_and_scores_it tests/test_product_forecast.py::test_panel_shows_the_level_the_chance_and_the_limitations`: 7 passed. Em 320 px de largura, o HTML gerado não rola para o lado e a frase interna não aparece. O modelo não mudou. A página no ar troca na previsão seguinte a este envio.

## 10/12/2026 (noite): pico e EMOS não passam; a sombra ganha os membros

Revisão do Claude da literatura. GloFAS, Google e El Soberbio não entram. O LSTM fica no degrau 6 do plano. O critério foi commitado antes de rodar (`c269b32`). O holdout não foi aberto. O painel não muda.

**1. Pico.** `python -m src.backtest.pico`. A mediana do M1 em 24 h reproduz os +52 cm: 52,3 cm em 16 eventos. A correção, regressão quantílica do erro com a cota e a variação de 6 h, vai para 58,5 cm. O aceite era no máximo +26 cm. O MAE na faixa piora pouco (24 h: 45,3 para 45,7 cm, n = 2906) e ficaria dentro dos 2%, mas o pico não passa. Altura e hora de cada evento: `reports/pico.md`. O `scorecard.peak_table` agora também grava as duas; o `reports/scorecard.md` inteiro não foi refeito.

**2. EMOS.** `python -m src.backtest.emos`, contra a faixa_conhecida. A cobertura sai de 77–83 em 1 h (92,8%), 3 h (89,8%), 6 h (85,8%), 24 h (76,3%), 36 h (74,7%) e 72 h (85,1%). A confiabilidade em 24 h piora, de 0,131 para 0,144. Em 48 h fica 0,142 contra 0,145. Não passa.

**3. Sombra com os membros.** Sem backtest. A previsão passa a ler o ECMWF ENS já arquivado e grava P10, P50 e P90 em 48, 72, 96 e 120 h na linha da sombra. No arquivo de 10/12 06Z (51 membros) a conta levou 6 s, abaixo dos 10 min. O painel não lê essa linha.

`python -m pytest -q tests/test_pico_emos.py tests/test_fase4b.py`: 17 passed.

**Próximo passo:** revisão do Claude.

## 10/12/2026 (noite): revisão de literatura, sem mudar o modelo

Pesquisa. Código e painel não mudaram. Relatório: `reports/revisao_literatura.md`.

Pedidos de 10/12/2026, cerca de 21:40 UTC. Alba Posse (INA, id 63) fica a 0,8 km e não tem série prevista. El Soberbio (id 1038) fica a 58 km, a montante, com altura diária desde 1980; a amostra de 1–3/12 foi gravada cerca de 12 h depois da leitura. San Javier (id 65, 56 km a jusante) tem, no catálogo, previsão diária `uruguay_medio` até 22/12/2026 (42 valores); o pedido do valor voltou vazio. O GloFAS público não devolveu ponto nesse trecho; o mais próximo na tabela de Harrigan et al. (2023) é Porto Lucena, cerca de 40 km, vazão diária. A API do Google Flood Hub, sem chave, respondeu 403. Nos boletins do SGB de 09/11, 10/11 e 02/12/2026, a previsão de Porto Mauá é "#".

Nada disso entra no M1. O teste mais barato, se a revisão pedir, é EMOS ou conformal atualizado dentro do ano, nos quantis que já estão fora da amostra. O holdout não se abre de novo.

**Próximo passo:** revisão do Claude.

## 10/12/2026 (noite): faixa_conhecida no painel; isotônica não entra

Revisão do Claude: adotar a `faixa_conhecida`. Ela não passou o 77–83% pré-registrado (48 h em 75,9% e 60 h em 75,3%, `python -m src.backtest.calibracao`). Fica mais perto de 80% que a atual em todos os prazos: desvio máximo de 4,7 pontos, contra 7,6. A confiabilidade de P(H ≥ 800) melhora, de 0,148 para 0,131 em 24 h e de 0,196 para 0,145 em 48 h. O CRPS na faixa piora no máximo 1,3%.

O painel usa essa calibração. `python -m src.product.train` e, em seguida, `--reserva-ons`. O artefato vai até 2026-12-09 13:00 UTC, porque a série tinha passado da tabela de 2026-12-08 15:00. Os grupos 200, 201 e 202 (faixa 600–1000 × tendência) estão no M1, no M1+ECMWF e na reserva sem ONS. A mediana não se desloca. Os números do holdout em `desempenho_publicado` continuam os de 08/12, da calibração anterior. **A prova final da faixa_conhecida é ao vivo.**

**Isotônica de P(H ≥ 800), por prazo.** O critério foi commitado antes de rodar (`38b392e`): confiabilidade em 24 h até 0,10 e Brier, em cada uma das 10 antecedências, não pior que o da `faixa_conhecida`. `python -m src.backtest.isotonica`, 43.791 emissões com fold até 2025-12-06 23:00 UTC. Holdout não aberto. **Não passa.** A confiabilidade em 24 h ficou 0,116. O Brier piora em 6 h (0,0006 para 0,0007), 12 h (0,0012 para 0,0013), 48 h (0,0067 para 0,0071), 60 h (0,0082 para 0,0087) e 72 h (0,0091 para 0,0099). O painel não recebe a isotônica. Relatório: `reports/isotonica.md`.

**Sombra em 120 h.** A emissão das 20:00 UTC (execução `48634752184`, commit `231c758`) já tem número. Cota 343 cm. ECMWF 48 h 433,4, 72 h 547,6, 96 h 604,7 e 120 h 639,0. GFS 48 h 462,6 e 72 h 583,7. As três fontes com `idade_h` 0,1. A umidade no cache vai até 2026-12-04 23:00. Linha em `git show origin/archive:data/archive/log/sombra.jsonl`.

**Próximo passo:** revisão do Claude. A faixa nova entra na previsão da hora seguinte ao push. A prova dela é o que o livro passar a acumular.

## 10/12/2026 (noite): bloco "enquanto a sombra acumula"

O painel não mudou. `python -m pytest -q`: 157 passed (8 novos em `tests/test_fase4b.py`, `tests/test_product_refresh.py` e `tests/test_sombra_semanal.py`; nenhum teste antigo mudou).

**1. Sombra em 96 e 120 h.** O ECMWF passou a ter 48, 72, 96 e 120 h. Em 96 e 120 h, o estado do rio é o da linha de features de 72 h e a água gerada é a do prazo, como no experimento. A linha do artefato diz `"linha": 72`. O GFS continua só em 48 e 72 h. O treino tem 13.825 linhas em 96 h e 13.791 em 120 h.

Não há M1 nesses prazos. `python -m src.backtest.fase4b`, desde 2024-02-06, faixa 600–1000 cm, sem a cheia de mai/2024. A umidade da chuva futura é a última já publicada na emissão: a série atrasada 6 dias, sem usar a umidade de uma hora que ainda não chegou. Sem esse corte, o backtest usava umidade posterior à emissão e, ao vivo, 120 h saía vazio.

| prazo | ECMWF | GFS | persistência | tendência amortecida | n |
|---|---:|---:|---:|---:|---:|
| 96 h | 120 | 136 | 249 | 266 | 1.217 |
| 120 h | 143 | 165 | 270 | 287 | 1.203 |

Em 48 e 72 h o ECMWF continua 92 e 108 cm (M1 121 e 171). O GFS em 72 h ficou 110 cm; antes do corte da umidade era 111. A tendência amortecida perde para a persistência nos dois prazos longos.

A primeira emissão com 96 h foi a das 19:00 UTC (execução `48622892488`, commit `6ce88ee`, antes do corte da umidade). Cota 345 cm. ECMWF 48 h 328,5, 72 h 314,7, 96 h 317,4 e 120 h vazio, com o motivo "chuva prevista sem a janela": a umidade no cache ia até 2026-12-04 23:00, e a janela de 120 h pedia hora de chuva depois disso. ECMWF e GFS tinham acabado de atualizar (`idade_h` 0,1; dado até 2026-12-15 23:00). A hora seguinte, já com o corte, é a que passa a gravar 120 h.

**2. GFS desatualizado.** No Actions, o GFS falha no handshake TLS dos lotes 0 e 70 (execução `48599751971`), e a sombra usa o cache. Cada linha da sombra ganhou o campo `fontes`, com `baixado_em`, `idade_h` e `dado_ate` para `ecmwf`, `gfs` e `solo`.
- `baixado_em` é a hora da última resposta inteira. O `refresh` grava essa hora em `data/processed/features/atualizado_<produto>.json`, que vai junto no cache do Actions.
- Um cache refeito do bruto não tem essa hora: `baixado_em` e `idade_h` ficam nulos, e `dado_ate` (a última hora com dado no cache) continua aparecendo.
- O relatório semanal separa "gfs atualizado" (idade até 1,5 h) de "gfs do cache". As linhas antigas, sem idade, são separadas pelo motivo "sem atualização".

**3. Calibração das faixas, só nos folds** (`python -m src.backtest.calibracao`, 31 min, `reports/calibracao.md`). Holdout não aberto. O produto nos folds é o M1 de 1 a 36 h e o M1 + ECMWF de 48 a 72 h, desde 2024-02-06. A calibração usa as previsões dos pares aninhados. As candidatas e o critério foram commitados antes de rodar (`7101531`): cobertura P10–P90 na faixa conhecida entre 77% e 83% em todos os prazos, CRPS no máximo 2% pior e confiabilidade no máximo 0,02 pior. A candidata `atual` refaz os quantis da escada com diferença de 0,0 cm em todos os prazos.

| candidata | 24 h | 36 h | 48 h | 60 h | 72 h | confiab. 24 h | confiab. 48 h |
|---|---:|---:|---:|---:|---:|---:|---:|
| atual | 77,7 | 76,8 | 72,4 | 77,6 | 82,0 | 0,148 | 0,196 |
| faixa_cota | 76,3 | 76,0 | 70,2 | 80,0 | 82,7 | 0,128 | 0,198 |
| faixa_conhecida | 78,3 | 77,3 | 75,9 | 75,3 | 79,2 | 0,131 | 0,145 |

De 1 a 18 h, as três ficam entre 77,6% e 79,6%.
- **Nenhuma passa. O painel não muda.** Os folds reproduzem a falha do holdout: com a calibração atual, 72,4% em 48 h e 76,8% em 36 h.
- A `faixa_conhecida` foi a que chegou mais perto. Fica entre 75,3% e 79,6% em todos os prazos, dentro do alvo de 75–85% do plano, mas fora do 77–83% pré-registrado em 48 e 60 h. O CRPS na faixa piora no máximo 1,3%, e a confiabilidade melhora em 24 h e em 48 h.
- Nenhuma candidata leva a confiabilidade de 24 h a 0,10. Conformal por grupo de cota não resolve o alarme alto em 24 h.
- O pior fold de cada prazo continua baixo. Com a atual, fica entre 54% (ano_2025, 12 h) e 73% (ano_2025, 72 h). Com a `faixa_conhecida`, entre 58% (ano_2020, 1 h) e 72% (ano_2025, 48 h).
- Decidi que "perto de 80%" seria 77–83%, porque 75–85% já era o critério que falhou no holdout. Não troquei o critério depois de ver os números. Adotar a `faixa_conhecida` fica para a revisão.

**4. Relatório semanal** (commit `6ce88ee`). `python -m src.product.sombra_semanal` compara sombra, M1 e cota observada nos prazos vencidos e grava `reports/sombra_semanal.md` no branch `archive`. Leia com `git show origin/archive:reports/sombra_semanal.md`.
- **Fontes:** a sombra vem de `data/archive/log/sombra.jsonl`. O M1 é a mediana publicada, tirada do `ledger.jsonl` do branch `previsao`. A cota observada são as leituras de hora cheia que o livro já guarda em `observado`.
- **Comparação:** em 48 e 72 h, sombra, M1 e persistência entram nas mesmas emissões. Em 96 e 120 h, a sombra é comparada só com a persistência. O relatório mostra os últimos 7 dias, o acumulado desde o início e a faixa 600–1000 cm.
- **Workflow `sombra_semanal.yml`:** usa só a biblioteca padrão e não instala nada. O `forecast.yml` o dispara às segundas, às 12 e às 13 UTC. O cron do GitHub (segunda, 11:47 UTC) fica de reserva. Se o relatório tem menos de 3 dias, a execução não o regrava.
- **Teste manual:** execução `48613914678`, com sucesso, que gravou o commit `c10adf6` no `archive`. Deu 0 pares vencidos, porque a primeira linha com número é das 16:00 UTC de hoje.
- Decidi gravar no branch `archive`, e não no `main`, porque um commit semanal do Actions no `main` divergiria do `main` local, e a previsão já evita escrever no `main`.

**Achado fora do bloco:** cada emissão ocupa cerca de 18 KB no `ledger.jsonl` (27 emissões somam 478 KB no branch `previsao`), o que dá cerca de 150 MB por ano com a previsão de hora em hora. Não mexi.

**Próximo passo:** revisão do Claude. Pergunta da revisão: adotar a `faixa_conhecida` no painel (75–85% nos folds em todos os prazos, confiabilidade melhor), com a prova final ao vivo, ou manter a calibração atual?

## 10/12/2026 (tarde): a sombra acumula no branch archive

Cada emissão acrescenta uma linha em `data/archive/log/sombra.jsonl` no branch `archive`. Não grava por cima. O painel não lê esse arquivo.

Sanidade (`python -m src.backtest.fase4b --sanidade`), mesmas linhas desde 2024-02: chuva perfeita 94 cm em 48 h e 102 cm em 72 h. ECMWF 92 e 108, GFS 96 e 111. A prevista não ganha da perfeita por mais de 10%.

A umidade ERA5-Land passou a ser pedida na rodada. Às 14:00 UTC (`48562590597`) o lote 20 falhou e a linha ficou sem número, com o motivo. Às 15:00 o handshake TLS estourou 40 s e a linha nem foi escrita (`FileNotFoundError` num segundo `load_sources`, depois dos pluviômetros pulados). O lote agora espera 70 s, a fonte tem 4 min, e a sombra reusa a leitura que o painel já fez.

Duas emissões seguintes, com número (`git show origin/archive:data/archive/log/sombra.jsonl`):

- 16:00 UTC, cota 351 cm. ECMWF 48 h 352,5 e 72 h 325,2. GFS 48 h 314,7 e 72 h 293,5. A umidade entrou (`era5_land 2026-11-30..2026-12-10`). O GFS ao vivo não atualizou; o número saiu do cache e a linha diz `prev_gfs_seamless sem atualização`. Job da previsão: 16:00:27–16:13:18, 12 min 51 s (`48587157201`).
- 17:00 UTC, cota 350 cm. ECMWF 48 h 361,3 e 72 h 334,4. GFS 48 h 327,6 e 72 h 306,9. Mesmo motivo do GFS. Job: 17:00:22–17:07:07 (`48599751971`).

A das 14:00 continua no arquivo, sem número. Paro aqui para a revisão do Claude.

## 10/12/2026 (madrugada): chuva prevista na sombra; curva e barragens não

Revisão do Claude. Os commits `558d924` e `0755bac` foram enviados ao `main` (`d0979e6..0755bac`). A rodada das 04:00 UTC é a primeira com o limite de tempo.

`python -m src.backtest.fase4b` de novo. A água gerada passou a usar a chuva prevista (Previous Runs, `previous_dayN` honesto), de 2024-02-06 até o holdout. São 2 folds com 30 pares na faixa: ano_2024 e ano_2025. ano_2023 tem 0. A cheia de mai/2024 fica de fora da folga. Com 2 folds, a folga pede 5% no agregado e nos dois.

| prazo | M1 | ECMWF | GFS | persistência |
|---|---:|---:|---:|---:|
| 48 h | 121 | 92 | 96 | 204 |
| 72 h | 171 | 108 | 111 | 235 |

Os dois passam nos dois folds (ECMWF em 48 h: 88×112 e 100×134; em 72 h: 104×163 e 114×185). Em 96 e 120 h não há M1: ECMWF 120 e 141 cm, contra persistência 249 e 270. GFS 136 e 162.

As duas regras da curva não passam. Média: 54, 144 e 195 cm em 24, 48 e 72 h, contra M1 45, 127 e 182. Curva quando o M1 prevê 800 ou mais: 50, 133 e 185. O pico em 24 h da troca fica em +10 cm, como a curva sozinha, e o MAE da faixa piora.

Barragens: encerrado.

**Sombra:** ECMWF e GFS em 48 e 72 h. `data/product/sombra_modelo.json` (treino com fold, 14.121 linhas em 48 h). Cada emissão grava `data/product/sombra.json` e o painel não lê. `python -m pytest -q`: 147 passed.

## 10/12/2026: Fase 4b, experimento nos folds. Nada entra na sombra

`python -m src.backtest.fase4b` (89 s). Holdout não aberto. O M1 é o `m1__point` do cache da Fase 4. Faixa 600–1000 cm, agregado sem a cheia de mai/2024. Folga: 5% abaixo do M1 no agregado e em pelo menos 4 folds com 30 pares (`src/backtest/fase4b.py`). Relato: `reports/fase4b_resumo.md`.

| prazo | persistência | M1 | curva → cota | água gerada (teto) | cota com barragens |
|---|---:|---:|---:|---:|---:|
| 24 h | 162 | 45 | 67 | 44 | 45 |
| 48 h | 233 | 127 | 168 | 106 | 128 |
| 72 h | 265 | 182 | 217 | 126 | 182 |

O 45 cm do M1 em 24 h é este comando (n = 2906). O número publicado continua o do holdout, 43 cm (`reports/holdout.md`).

- **Curva-chave.** 1.857 pares consistidos, 2018-12-01 a 2023-12-31. Q = 0,5078 (H − 49)^1,50. A vazão consistida já é curva: invertida, erra a cota em 0,04 cm na mediana. Prever a vazão e converter baixa o pico dos folds (+10 cm contra +52 do M1, 16 eventos, mediana em 24 h) e piora o MAE da faixa (67 × 45 cm em 24 h). Não passa. Não vence o M1 em prazo nenhum; vence a persistência.
- **Água gerada**, chuva ERA5 × umidade ERA5-Land atrasada 6 dias, com atraso fixo por zona. Teto. Em 72 h o MAE é 126 cm, acima do corte de 90 cm. A chuva prevista real não foi testada. O teto passaria a folga em 48 h (106 × 127) e em 72 h (126 × 182), e não entra na sombra porque não é previsão.
- **Barragens.** Nível, afluência e defluência de Foz do Chapecó, Itá, Machadinho, Barra Grande e Campos Novos. A cota não muda (45, 128 e 182 cm). A defluência prevista em 24 h não vence a última defluência repetida: 531 × 528 m³/s (n = 42.085). Em 72 h vence a repetição, 672 × 747 m³/s, sem ganho na cota.

**Decisão:** nenhuma sombra. O painel e o modelo no ar não mudam. Próximo passo: revisão do Claude. Não seguir para a Fase 6 neste chat.

## 10/12/2026: a previsão não espera fonte lenta

A execução `48444643542` (10/12/2026 01:00 UTC, `workflow_dispatch`) foi cancelada aos 25 min no passo Previsão. O log só tem a falha do lote 60 do ECMWF, às 01:15 UTC; os pluviômetros não terminaram. O normal é cerca de 7 min: a execução `48326314698` levou 6 min 43 s no job e 5 min 58 s no passo (ANA+ONS 7 s, pluviômetros 324 s, QC 15 s).

Cada fonte tem um teto, e a rede toda tem 12 min (`src/product/refresh.py`). O que estoura é pulado e a emissão segue. Uma falha rápida não pula: fica o arquivo que já estava no disco, e a idade máxima das features decide se a leitura ainda serve. O arquivo anterior só é substituído quando a resposta chega inteira.

| fonte | teto | se estourar |
|---|---|---|
| cada estação da ANA | 45 s | Alto Uruguai, Itapiranga, Iraí e Barra do Chapecó saem da emissão. Porto Mauá não tem reserva: segue a leitura que já está no disco |
| ONS | 60 s | modelo reserva sem ONS |
| ECMWF | 90 s | M1, sem a chuva prevista |
| pluviômetros | 8 min | as colunas de chuva observada ficam faltantes e o M1 usa a mediana do treino |
| QC | 60 s, fora da rede | local; na rodada boa foram 15 s |
| rede, no total | 12 min | o que não couber é pulado |

Os tetos vêm da rodada `48326314698`, da atualização local do ECMWF (14 s, STATUS de 08/12) e da latência da ANA de 3 a 18 s por pedido (09/12). O pedido ao vivo não repete: o coletor histórico continua com o timeout e as tentativas de antes.

A reserva sem ONS estava no artefato e não entrava. `hourly` procurava a chave `("sem_ons", 24)`, e a chave gravada é `("sem_ons", 24, padrão)`. Com o ONS faltando, a previsão usava o M1 completo e preenchia a coluna com a mediana. Agora usa o modelo sem usinas, e a linha de 48–72 h não se chama "com chuva", porque essa reserva não tem as colunas da chuva prevista.

`actions/cache` passou de v4 para v6. A v4 avisou "Node.js 20 is deprecated" no fim da execução `48444643542`. A v6.1.0 (26/06/2026) declara `using: node24` no `action.yml`. Os campos `path`, `key` e `restore-keys` são os mesmos.

`python -m pytest -q`: 141 passed (eram 131; 10 novos em `tests/test_product_refresh.py`).

**Próximo passo:** Fase 4b, experimento, sem mudar o que está no ar.

## 09/12/2026 (noite): a previsão dispara o arquivamento

**Decisão do usuário (09/12, 17:15 BRT):** no cron-job.org ficou só o disparo da previsão, de hora em hora. O `forecast.yml` abre o `archive_live.yml` por `workflow_dispatch`, com o `GITHUB_TOKEN` e permissão `actions: write`, quando a hora UTC da execução é 0, 1, 3, 6, 9, 12, 15, 18, 21 ou 23. Nas outras horas o job `arquivo` só registra que não é hora.
- O job `arquivo` só roda quando a trava da previsão deixa a execução seguir. Um segundo disparo da previsão, pulado pela trava de 30 min, não abre outro arquivamento.
- O cron do GitHub dos dois workflows continua de reserva. A trava de 30 min do `archive_live.yml` continua: se a previsão já arquivou, o cron das :40 sai sem fazer nada.
- O `GITHUB_TOKEN` abre `workflow_dispatch`. Os outros eventos disparados por ele não abrem workflow.
- Confirmado no `gh run list` (commit `6e32da6`):
  - 21:00:07 UTC, previsão `48404059566` (`workflow_dispatch`, sucesso). O job `arquivo` registrou "arquivamento disparado na hora 21 UTC".
  - 21:00:24 UTC, arquivamento `48404118219` (`workflow_dispatch`, sucesso), aberto por essa previsão.
  - 22:00:08 UTC, previsão `48415376225` (sucesso). Hora 22 está fora da grade: "hora 22 UTC fora da grade do arquivamento", e não houve arquivamento depois dela.
- O cron do GitHub do arquivamento também rodou, às 21:42 (`48412067957`, `schedule`, sucesso). 21:00 e 21:42 ficam a 42 min, fora da trava de 30 min, então os dois trabalharam. O cron-job.org está na hora cheia, não aos 23 min. Decidi subir a trava do arquivamento para 50 min, para o cron das :40 servir de reserva e sair sem fazer nada quando a previsão daquela hora já arquivou. A trava da previsão continua em 30 min.

## 09/12/2026 (noite): disparador externo (cron-job.org)

**Decisão do usuário (09/12, 16:39 BRT):** ligar o cron-job.org já, sem esperar o mês fechar (a regra de 08/12 era avaliar os 30% de perdas em 01/01). O motivo é que o GitHub não rodou nenhuma execução agendada depois das 11:25 UTC (previsão) e das 07:56 UTC (arquivamento) em 09/12 (`gh run list`). Os quatro workflows estão `active` (`gh workflow list`).
- O cron do GitHub fica de reserva, nos mesmos horários. O cron-job.org chama a API `workflow_dispatch` de cada workflow, com um token fine-grained só de Actions neste repositório. O token fica só no cron-job.org: não entra no repositório nem nos segredos.
- **Sem rodada dupla:** os dois workflows começam pelo job `guarda`. Se outra execução do mesmo workflow, criada há menos de 30 min, terminou o job de trabalho (`forecast` ou `archive`) com sucesso, a execução sai sem fazer nada. O `concurrency` do workflow põe o segundo disparo na fila até o primeiro acabar. Execução pulada ou que falhou não conta. A entrada `forcar` (`gh workflow run forecast.yml -f forcar=true`) passa por cima da trava.
- Testado em 09/12 às 19:42 UTC:
  - arquivamento `48389010372`, 2 min depois do `48388648265`: `archive` pulado;
  - duas previsões com 7 s de diferença: `48389017792` rodou (6 min 43 s), e `48389040458` esperou na fila e pulou `forecast`.
- Horários no cron-job.org, em UTC: previsão aos 23 min de cada hora; arquivamento aos 40 min de 0, 1, 3, 6, 9, 12, 15, 18, 21 e 23 h.
- Disparei um arquivamento manual às 19:40 UTC (`48388648265`, sucesso), para não perder a rodada do ensemble em vigor. A contagem de perdas do mês sai em `python -m src.ingest.live_archive --perdas`.
- Decidi commitar os brutos que as rodadas locais de 09/12 deixaram fora do git: 6 parciais do dia (5 estações e ONS), 207 pluviômetros e 2 leituras do ClimaRS, 0,77 MB (commit `42a0e4f`). Fiz isso porque são o que a fonte devolveu, o ClimaRS não devolve leituras passadas, e o git já guarda parciais e leituras do ClimaRS de dias anteriores.

## 09/12/2026 (tarde): publicação sem falha dupla, gráfico novo, previsão de hora em hora

Nenhum arquivo de `src/models`, `src/backtest` ou `src/features` mudou, e nenhum teste antigo mudou. `python -m pytest -q`: 131 passed (eram 124; 7 novos em `tests/test_product_panel.py` e `tests/test_qc_flat_runs.py`).

**1. Publicação.** A falha das 11:42 UTC (execução `48294034571`) foi do `pages.yml`, que ainda disparava por `workflow_run` depois de cada previsão. A própria previsão (`48291237428`) já tinha publicado o Pages às 11:41:53. O segundo envio subiu o pacote às 11:42:09, e o `deploy-pages` consultou a API 2 s depois: "Found 0 artifact(s)".
- O `pages.yml` ficou só manual: republica o branch `previsao`.
- No `forecast.yml`, o branch `previsao` é gravado antes do Pages, então uma falha do GitHub não perde a emissão. Depois o pacote sobe na mesma execução, uma etapa espera até 60 s ele aparecer em `actions/runs/<id>/artifacts`, e o envio ao Pages tem uma 2ª tentativa 60 s depois. O pacote também tem 2ª tentativa, com o nome `github-pages-2`.

**2. Gráfico** (`src/product/panel.py`). São dois SVG escritos no Python, um com 360 de largura (celular) e outro com 600 (PC), trocados por CSS em 560 px. Num viewBox só, o texto saía minúsculo no celular ou enorme no PC. O script embutido tem cerca de 40 linhas e não usa biblioteca.
- Eixo em cm com grade a cada 100. O tempo vai em hora de Brasília: marcas a cada 12 h no celular e 6 h no PC, e o dia embaixo.
- Linha "agora": o navegador a move para a hora em que a página é aberta. A cota atual fica marcada com o valor.
- Faixa P10–P90, mediana, zona acima de 800 cm em vermelho claro e linha de 720.
- No fim, dois rótulos: "com chuva prevista: X cm" e "sem chuva: Y cm".
- Ao tocar ou passar o mouse aparecem a data, a mediana, a faixa, a chance de passar de 800 e o valor sem chuva. No observado, a cota.
- **36–48 h:** a linha principal já misturava linearmente os quantis do M1 em 36 h com os do M1+ECMWF em 48 h. O degrau que aparecia era a linha "sem chuva", que só começava em 48 h, 78 cm abaixo da principal na emissão das 11:00 UTC, num eixo espremido. Agora ela sai da principal em 36 h com a mesma mistura (`src/product/forecast.py`). Os números de 0–36 e 48–72 h não mudam. A linha sem chuva em 37–47 h é interpolação e não tem backtest próprio, como a transição da principal.
- Decidi mostrar 3 dias observados, em vez de 7, para as 72 h à frente ficarem com metade da largura.
- Decidi que a escala só vai até 800 cm quando o maior valor do gráfico (observado, P90 ou sem chuva) passa de 600 cm. Abaixo disso, o topo segue os dados (com amplitude mínima de 200 cm), e um aviso "800 ↑ paralisação, acima da escala" fica no alto. Na emissão de hoje, o P90 de 72 h é 754 cm, e a escala vai a 850.
- Prints conferidos em 375 px e em 1366 px.

**3. Agendamento e duração.**
- `AGENTS.md`, regra "Custo zero" (decisão do usuário, commit `953b972`): o repositório é público (`gh repo view`: PUBLIC), e o runner padrão não é cobrado. A previsão vai para `23 * * * *`. Entre 00:27 e 11:25 UTC de 09/12, o cron `20 */3 * * *` não gerou nenhuma execução (`gh run list`).
- O passo "Previsão" levou 15 min 48 s em `48291237428`. Medição local por etapa (`scratch/painel/profile_refresh.py`, 09/12 de manhã): QC completo das 5 estações 491 s, QC causal 445 s, ONS 91 s, download de 210 pluviômetros 216 s, chuva por zona 60 s. A previsão em si leva 2 s.
- **Gargalo:** `flags.flat_runs` chamava uma `lambda` por trecho de valor repetido, 40 s por chamada numa estação (74100000, `scratch/painel/time_flags.py`). São 2 chamadas por estação no QC completo e 2 no causal, que refaz o nativo, mais 4 no ONS. Troquei por `transform("max") - transform("min")`. Ficou: QC completo 13 s, causal 11 s e ONS 5 s. As 19 saídas (nativo, horário e causal das 5 estações, mais 4 usinas) ficaram idênticas, com `assert_frame_equal(check_exact=True)` (`scratch/painel/compare_qc.py`). Um teste novo compara as duas versões em dados sintéticos.
- **Cache:** `actions/cache` de `data/processed/features/`, a chuva por zona (cerca de 15 MB). A chave é o hash do bruto Open-Meteo e da bacia. Sem o cache, o ERA5, o ERA5-Land e o GFS eram refeitos do bruto em toda rodada (cerca de 21 s locais).
- Pluviômetros em 6 threads. O intervalo mínimo por host passou a valer entre threads (`src/ingest/http.py`, com trava), e a ANA segue com no máximo 1 pedido por segundo. Em 09/12 à tarde, a latência da ANA variou de 3 a 18 s por pedido: 6 pedidos levaram 54 s em sequência e 6 s com 3 threads (`scratch/painel/ana_latency.py`).
- Rodada local completa depois da mudança: 723 s, quase tudo rede (ANA e ONS 175 s, pluviômetros 491 s, com a ANA lenta) e 31 s de QC. O log da rodada agora tem o tempo de cada etapa.
- **No Actions** (`gh run view`):

  | execução | job inteiro | passo Previsão | ANA e ONS | pluviômetros | QC | cache da chuva |
  |---|---|---|---|---|---|---|
  | `48291237428` (antes) | 16 min 24 s | 15 min 48 s | — | — | — | não havia |
  | `48324355450` (3 threads) | 8 min 38 s | 8 min 0 s | 54 s | 393 s | 12 s | não achado (primeira) |
  | `48326314698` (6 threads) | 6 min 43 s | 5 min 58 s | 7 s | 324 s | 15 s | restaurado |

  Nas duas, o Pages foi na primeira tentativa, e o pacote estava visível na API em 0 s. O que sobra é a latência da ANA (cerca de 9 s por pedido na última). Página no ar com o gráfico novo e a emissão das 14:00 UTC.
- A emissão das 11:00 UTC no Actions saiu com "reserva sem ONS". A das 14:00 UTC saiu sem reserva. Fica para acompanhar se o ONS falta em alguma hora fixa.
- Os arquivos brutos baixados nas rodadas locais de hoje ficaram fora do commit. A rodada do Actions os baixa de novo.

**Próximo passo:** acompanhar no `gh run list` se o cron de hora em hora (aos 23 min) dispara de fato. Depois, Fase 6 (régua da balsa, nota técnica, Telegram).

## 09/12/2026: o painel passa a acompanhar a previsão

A página pública ficou na emissão das 18:00 UTC porque o `forecast.yml` só gravava o branch `previsao`. Um push feito pelo `GITHUB_TOKEN` não dispara outro workflow, então o Pages não rodava. Cada execução da previsão agora publica o Pages no mesmo job.

A cota atrasada não era a ANA em si. O arquivo de dezembro já no git tinha a data do checkout, a rodada tratava isso como "acabou de baixar" e não pedia a fonte de novo. Uma consulta direta em 08/12 21:10 BRT devolveu 20:30 e 323 cm, igual ao ClimaRS (SEMA). O modelo segue com a margem de 2 h da ANA. O ClimaRS entra só como cota atual, conferência e reserva, com o JSON bruto em `data/raw/climars/`.

A frase das próximas 24 h usa a maior P(cota ≥ 800): abaixo de 0,15 é provável, até 0,50 é incerta, acima é improvável. Dado com mais de 3 h continua na página, com aviso; a idade é calculada no navegador ao abrir. Se faltam Alto Uruguai, Itapiranga, ONS ou chuva prevista, entra a reserva da Fase 4 (o M1 sem ONS foi acrescentado ao artefato, sem refazer o M1). A mediana do treino não substitui essas fontes. Os pluviômetros passam a ser baixados em toda execução.

Emissão local 2026-12-09 00:00 UTC, depois de atualizar a ANA: cota 323 cm (ClimaRS 20:30 e ANA 20:00, diferença 0). Em 24 h, mediana 329 cm (307–347). Em 72 h, com a chuva prevista 458 cm e sem chuva 278 cm.

## 08/12/2026 (tarde): Fase 5, produto

A revisão do holdout foi aprovada para seguir com as falhas declaradas (cobertura P10–P90 de 70–74% em 36–72 h e confiabilidade de 0,13 em 24 h e 0,10 em 48 h). Nenhum arquivo de `src/models`, `src/backtest` ou `src/features` foi alterado, e nenhum teste antigo mudou de asserção.

**Modelo** (`python -m src.product.train`, 5,4 min, commit `8cca673`). O procedimento é o do holdout: M1 até 36 h, M1 + ECMWF em 48, 60 e 72 h, conformal deixa-um-fold-de-fora, sem regra de cheia e sem isotônica. A fronteira do holdout foi empurrada para depois da última hora, pela função que já existia, para o ano guardado entrar no treino.
- Última hora de treino: 2026-12-08 15:00 UTC. 52.572 emissões, 51.913 rotuladas, 9 folds.
- Sanidade, e não desempenho: MAE fora da amostra na faixa da cota publicada, em 24 h, 29 cm (n = 3.315). O número publicado continua o do holdout: 43 cm em 24 h e 137 cm em 72 h (`reports/holdout.md`).
- O bruto de dezembro foi atualizado (ANA das 5 estações e ONS). A cota de Porto Mauá no QC completo vai até 2026-12-08 15:00 UTC, 349 cm.

**Previsão e painel** (commit `1439802`). Emissão 2026-12-08 16:00 UTC, cota usada 353 cm (leitura das 14:00 UTC, idade 2 h, tendência de descida). `python -m src.product.forecast --sem-atualizar`, 3 s.

| hora | linha | mediana | P10–P90 | P(≥ 800) |
|---|---|---|---|---|
| 24 h | M1 | 357 cm | 331–374 | 0 |
| 48 h | com a chuva prevista | 368 cm | 307–472 | 0 |
| 48 h | sem chuva | 323 cm | 284–376 | 0 |
| 72 h | com a chuva prevista | 416 cm | 295–562 | 0,003 |
| 72 h | sem chuva | 299 cm | 258–374 | 0 |

- "Sem chuva" é o mesmo M1+ECMWF com acumulado previsto 0 e o indicador de previsão ligado. Não é previsão ausente.
- De 36 a 48 h a linha principal interpola os quantis, para não saltar. A probabilidade sai desses quantis.
- Nas próximas 24 h, P(≥ 800) e P(≥ 720) ficam abaixo de 1%.
- O painel (`site/index.html`) mostra a cota, as 72 h, a chance e a hora da atualização. Leitura com mais de 3 h tira o veredito e avisa em destaque. As duas limitações estão na página: pico de cheia tende a sair alto; subida repentina por chuva forte pode chegar sem aviso. Também está o 43 cm contra 153 cm da persistência, do holdout.
- A chuva dos pluviômetros só vai até 2026-12-07 03:00 UTC. O painel avisa que, depois disso, o modelo usa a mediana do treino. São 82 postos; não entram na rodada de 3 h.
- Cada emissão vai para `data/product/ledger.jsonl`. A página `site/verificacao.html` compara com a cota observada. Ainda não há hora alvo vencida: a primeira emissão é de hoje.

**Infraestrutura.** Escolhi o GitHub Actions (workflow `forecast.yml`, commit `3a4496f`), a cada 3 h, no `ubuntu-latest`. O job aplica o modelo já treinado e grava o painel no branch `previsao`, sem mexer no `main`. Não foi publicado: o push que liga o cron está pendente.

| opção | por que ficou de fora ou entrou |
|---|---|
| GitHub Actions | Já existe a conta e o repositório. A cota grátis é US$ 12/mês, e o Linux padrão custa US$ 0,006/min, ou 2.000 min (`docs.github.com/en/billing/concepts/product-billing/github-actions` e a tabela de preço dos runners, lidas em 08/12/2026). O arquivamento usa ~300 min. Cabe outra rodada curta. |
| Cloudflare Workers, cron grátis | 10 ms de CPU por disparo e 5 crons por conta (`developers.cloudflare.com/workers/platform/limits/`, lido em 08/12/2026). A conta nova seria um risco, e as features teriam de ser reescritas em JavaScript. |
| Cálculo no navegador | A multiplicação do M1 cabe no celular. A coleta da ANA, do ONS e da chuva não: o celular fica fechado, e essas fontes não respondem à página. |

- O ano inteiro do Previous Runs não voltou em 20 min. A rodada pede só 8 dias para trás e 5 para a frente: em 08/12, 13,5 s até 07/12 e, com o fim em 13/12, 14 s (`python -c` chamando `update_recent_ecmwf`).
- A previsão em si levou 3 s. O QC largo no OneDrive levou 20 min; no Actions o disco é local e o job só refaz 5 estações e 4 usinas. Para os dois jobs ficarem sob metade da cota (1.000 min), esta rodada precisa ficar perto de 2,5 min. A primeira execução mede isso. Se passar de 3 min, o cron vai para 6 h.
- GitHub Pages no plano grátis só existe em repositório público (`docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site`). Tornar este repositório público seria publicar o painel na internet. Não foi feito.
- Decidi o `pytest.ini` com `pythonpath = .` porque o pytest 9.1.1 não achava o pacote `src`. `python -m pytest -q`: 123 passed.
- Sem Telegram, como pedido.

**Publicação (08/12, noite).** O usuário pediu o push agora e, em seguida, preparar o repositório público. O aviso no topo do painel e da verificação passou a ser: "Experimental, não oficial. Ferramenta complementar; a referência oficial é o SGB e a Defesa Civil."
- Varredura de segredo em todos os commits (`git log --all -p`, 6,5 milhões de caracteres de diff): 0 tokens `ghp_`/`github_pat_`, 0 chave AWS, 0 chave privada, 0 segredo atribuído (`NETLIFY_AUTH_TOKEN=`, `ANA_HIDRO_SENHA=` etc.) e 0 token de Slack. Nenhum arquivo `.env`, `.pem` ou de credencial entrou no git. `gh secret list` veio vazio. O código só cita os nomes `ANA_HIDRO_ID`, `ANA_HIDRO_SENHA` e `NETLIFY_AUTH_TOKEN`, sem valor.
- O repositório **não** foi tornado público nesta etapa: o resultado da varredura vai ao usuário antes disso.
- Nova emissão ao regenerar o painel, 2026-12-08 18:00 UTC: cota 349 cm (leitura das 15:00, idade 3,0 h, no limite). Em 24 h, mediana 356 cm (331–372). Em 72 h, com a chuva prevista 432 cm (307–578) e sem chuva 300 cm (263–366). P(≥ 800) em 72 h: 0,002.

**Público em 08/12 à noite.** Backup completo fora do repositório: `pessoal- balsa/porto-maua-hydro-2026-12-08.bundle` (75 MB, `git bundle verify` ok; main, archive e a tag `v0-legacy`; o branch `previsao` ainda não existia). Workflows desligados, Gmail trocado por vazio com `git filter-repo` em main, archive e `v0-legacy`, `git log --all -p` com 0 ocorrências, force push, workflows religados.
- A primeira previsão no Actions falhou no pip (numpy 2.5 exige Python 3.12). A seguinte falhou por falta do parquet dos pluviômetros, que não vai no git. A de `48170052349` passou e criou o branch `previsao`.
- Repositório público. Pages: https://faustotzamboni.github.io/porto-maua-hydro/ (resposta 200, com o aviso experimental). O nome do autor continua no rodapé do painel antigo, em `src/service/build_site.py`.

**Próximo passo:** Fase 6 (régua da balsa, nota técnica, Telegram), que não começou.

## 08/12/2026 (manhã): holdout aberto uma única vez

`python -m src.backtest.holdout` (modelo `70caa17`, pré-registro `2db5bdc`, resultado em `reports/holdout.md`, commit `306bb07`). 8.741 emissões, de 2025-12-07 00h a 2026-12-06 23h UTC. Na faixa de decisão, são 1.329 pares em 1 h e 2.254 em 72 h.

| critério pré-registrado | resultado |
|---|---|
| 1. MAE na faixa < persistência e tendência, 1-72 h | **passa**: em 24 h, 43 × 153 × 128 cm; em 72 h, 137 × 247 × 252 |
| 2. CRPS na faixa < persistência e tendência, 1-72 h | **passa**: em 24 h, 33 × 98 × 90 cm |
| 3. Cobertura P10-P90 em 75-85% na faixa conhecida | **falha** em 36 h (73%), 48 h (72%), 60 h (70%) e 72 h (74%). De 1 a 24 h fica entre 76% e 77% |
| 4. BSS de P(H ≥ 800) × climatologia > 0 em 24 e 48 h | **passa**: 0,78 e 0,33 (em 72 h, 0,05) |
| 5. Confiabilidade ≤ 0,10 em 24 e 48 h | **falha**: 0,13 em 24 h. Em 48 h dá 0,103 e falha por pouco |
| 6. MAE na faixa < propagação da Foz, 1-72 h | **passa**: em 24 h, 43 × 83 cm; em 72 h, 137 × 227 |

- Os valores de confiabilidade de 0,129 e 0,103 são a média das 9 linhas acima de 0,1 nas tabelas de `reports/holdout.md`.
- Na faixa, o MAE do holdout é igual ao dos folds: 43 cm em 24 h, contra 43 no scorecard (a). O legado erra de 54 cm (1 h) a 214 cm (72 h), com viés de −44 a −110 cm.
- **O que falhou:**
  - Em 36-72 h, a faixa do produto é estreita demais, com cobertura de 70-74% (P5-P95 de 83-84%).
  - A persistência também cobre menos que o alvo em 48 h (74%), e a Foz cobre 67-69% em 36-72 h.
  - No ensaio de 2025, a cobertura foi de 50-70%. No holdout melhorou, mas não chegou a 75%.
  - Em 24 h, as P entre 0,3 e 0,8 saem altas demais. Por exemplo, o bin 0,3-0,4 tem frequência observada de 0,09. A falha é alarme exagerado, não cheia perdida: o POD é de 0,87 com FAR de 0,14.
  - Em 48 h, o bin 0,9-1,0 tem frequência observada de 0,66.
- **Pico** (9 eventos ≥ 800 cm). Em 24 h, o produto erra o pico para cima em todos os 9, de +21 a +160 cm (mediana de +108).
  - Em 48 h, o erro fica entre −89 e +231 cm.
  - A propagação da Foz erra de −22 a +177 cm em 24 h.
  - É o mesmo padrão do pico de mai/2024. A faixa como um todo tem viés negativo: −10 cm em 24 h e −32 cm em 72 h.
- **Subidas inesperadas:**
  - Em 24 h, são 87 emissões em 6 eventos, com P mediana de 0,68 (nos folds, 0,27).
  - Em 72 h, a P mediana é de 0,07.
  - O evento de 2026-10-25 (pico de 1.022 cm) repetiu o ponto fraco, com P mediana de 0,03 em 24 h.
- **set/2026** (08 a 22/09, hora local, 357 emissões):
  - Na faixa, o produto tem MAE de 63 cm em 24 h, contra 190 da persistência, 152 da tendência e 115 da Foz. Em 72 h, tem 150, contra 288 da Foz.
  - Erro de pico em 24 h: +138 cm na cheia de 13/09 (1.058 cm). Em 48 h, −25 cm.
  - A cobertura da janela fica entre 59% e 78% e fica baixa a partir de 6 h.
  - O viés chega a −56 cm em 72 h, porque o modelo atrasa a subida.
- **out-nov/2026** (29/10 a 09/11, 274 emissões):
  - Na faixa, o produto tem MAE de 46 cm em 24 h, contra 67 da Foz e 154 da persistência. Em 72 h, tem 186, contra 243 da Foz.
  - A cobertura fica entre 74% e 88%.
  - O viés chega a −87 cm em 72 h.
  - Erro de pico em 24 h: +84 cm na cheia de 06/11 (1.007 cm).
  - Na cheia de 25/10, o erro é de +160 cm em 24 h e +231 cm em 48 h, logo depois de a subida ter sido prevista com P de 0,03.
- Depois de abrir o holdout, não fiz nenhum ajuste. Os critérios 3 e 5 ficam registrados como falha.

**Próximo passo:** revisão do Claude, que decide se o produto segue para a Fase 5 com as falhas de cobertura em 36-72 h e de confiabilidade em 24 h declaradas. A Fase 5 não começou.

## 08/12/2026 (manhã): revisão do Claude da Fase 4, antes do holdout

**1. QC causal (feito).** As features usavam QC que olhava o futuro em cinco pontos:
- pico isolado: compara com a leitura seguinte;
- oscilação: janela centrada;
- travado: invalidava o trecho inteiro, desde a primeira leitura;
- correção de deriva: usa a cota consistida do HidroWeb e mediana centrada (só Porto Mauá, 5.677 horas, até 53 cm em 2019-08..2020-02);
- pluviômetros: contador travado e "dia excessivo" invalidavam horas anteriores à detecção.

As lacunas interpoladas já ficavam fora das features (só `obs` e `obs_vizinho` entram).
- A versão causal (`python -m src.qc.causal` e `python -m src.qc.gauges --causal`) julga cada registro só com o passado: sem pico isolado, oscilação e travado só depois de detectados, sem correção de deriva.
- As features, a cota publicada e o legado passaram a usar o QC causal. O alvo segue com o QC completo.
- Novo `tests/test_qc_causal.py`: o QC causal até T não muda quando chegam dados depois de T. Com as flags do QC completo, o teste falha (`scratch/causal_mutation.py`).
- **M1 com QC completo × causal, nas mesmas 43.687 emissões** (`scratch/causal_compare.py`), MAE na faixa: 2,1 × 2,1 cm em 1 h, 45,3 × 45,3 em 24 h, 127,3 × 127,0 em 48 h, 181,6 × 181,4 em 72 h. A diferença fica abaixo de 0,5% em todas as antecedências, abaixo do limite de 5%.
- Em todas as emissões, a 1 h, o MAE sobe de 1,7 para 5,1 cm. É a deriva de 2019-2020, que ao vivo também não seria corrigida.
- Decidi adotar a versão causal mesmo assim, porque é a que o produto vai rodar ao vivo. `PM_FEATURE_QC=completo` reproduz a versão anterior, com caches próprios.
- O scorecard com o QC causal mantém as decisões da Fase 4:
  - o M1 vence a Foz em 10 de 10 antecedências (MAE na faixa em 24 h: 43 × 94 cm);
  - o M2 não entra;
  - a chuva ECMWF entra em 48, 60 e 72 h (ganho de 12,5%, 16,4% e 23,5%);
  - a isotônica não entra.

**2. Regra de cheia (avaliada nos folds e fixada: não entra).** `src/models/extreme.py`, seção "Regra de cheia" do scorecard.
- Na cheia de mai/2024, a Foz (20.240 m³/s) e a cota (1.501 cm) ficaram **abaixo** do máximo do treino (28.966 m³/s e 1.695 cm, cheias de 2023), mas no 1% mais alto.
- Gatilho: Foz publicada ou cota publicada acima do P99 do treino do fold. Duas candidatas, com critério fixado antes dos números:
  - "mistura": o M1 anda 50% até a propagação da Foz;
  - "teto": a mesma mistura, só quando o M1 está acima da Foz.
- Critério: MAE nas emissões com gatilho ao menos 5% menor, ganho na maioria dos folds e MAE na faixa no máximo 1% pior.
- Em 24 h, nas 756 emissões com gatilho, o MAE é de 59 cm no M1, 128 na Foz, 84 na mistura e 68 no teto. Nenhuma candidata passou em nenhuma antecedência.
- Fora o pico de mai/2024, a Foz erra o dobro nessas horas, inclusive na descida perto de 800 cm.
- Erro de pico em 24 h:
  - em mai/2024, M1 +224 cm e Foz +15 cm;
  - em 2023-11-19, M1 −39 e Foz +161;
  - em 2020-06-12, M1 +111 e Foz +169.
- `ADOPTED = {}` fica congelado. A ultrapassagem de pico em cheia extrema vira ponto fraco conhecido.

**5. Ponto fraco conhecido: subidas inesperadas.** Não há correção nesta fase.
- Em 24 h, há 149 emissões com cota abaixo de 600 cm e rio a 800 cm ou mais depois, em 14 eventos.
- A P(H ≥ 800) mediana do M1 nelas é 0,27, e só 39% têm P ≥ 0,5 (scorecard, seção "Subidas inesperadas").
- O M1 não viu (P máxima de no máximo 0,15 em 24 h) as subidas de 2023-06-25 (803 cm), **2023-11-19 (1.695 cm)** e 2024-12-09 (803 cm).
- A causa provável é chuva intensa nos afluentes sem sinal a montante na emissão. Com chuva prevista, a P mediana em 72 h passa de 0,05 para 0,14.

**3. Pré-registro do holdout** (escrito antes de abrir):
- **Modelo congelado: commit `70caa17`.** Comando: `python -m src.backtest.holdout`, uma única vez. O script se recusa a rodar se `reports/holdout.md` existir.
- Produto (`M1 congelado (produto)`):
  - M1 com QC causal de 1 a 36 h;
  - M1 + chuva prevista ECMWF em 48, 60 e 72 h;
  - sem regra de cheia e sem isotônica.
- Treino: todas as emissões dos folds até 144 h antes de 2025-12-07 00 UTC.
- Calibração: conformal por quantil, antecedência e grupo, com as previsões fora da amostra (deixa-um-fold-de-fora) do treino. Para o M1 + ECMWF, só com emissões de 2024-02-06 em diante.
- Baselines: persistência, tendência amortecida, propagação da Foz (β do treino) e legado em produção. As faixas vêm do erro no treino.
- Janela: emissões de 2025-12-07 00 UTC a 2026-12-06 23 UTC, com alvo até 2026-12-07 00 UTC.
- Faixa de decisão: obs, cota publicada ou previsão de algum dos 5 métodos entre 600 e 1000 cm.
- **Critérios de aceite** (os do PLANO_MESTRE, Fase 4, mais o dos folds), todos medidos no holdout:
  1. MAE na faixa menor que o da persistência e o da tendência amortecida, em todas as antecedências (1 a 72 h).
  2. CRPS na faixa menor que o da persistência e o da tendência amortecida, em todas as antecedências.
  3. Cobertura P10-P90 entre 75% e 85% na faixa conhecida na emissão, em todas as antecedências. A faixa observada vai ao lado, e as subidas inesperadas são contadas à parte com a P(> 800).
  4. BSS de P(H ≥ 800) contra a climatologia do treino maior que 0, em 24 e 48 h.
  5. Confiabilidade próxima da diagonal. Quantifiquei antes de abrir: média simples de |freq. observada − prob. média| nos bins com n ≥ 10, fora do bin 0,0-0,1, de no máximo 0,10 em 24 e 48 h. Sem tirar o bin 0,0-0,1, que tem ~98% das emissões, a média ponderada dava 0,00 no ensaio e não dizia nada.
  6. Como nos folds: MAE na faixa menor que o da propagação da Foz, em todas as antecedências.
- Relato: tudo, inclusive o que falhar, com destaque para set/2026 e out-nov/2026. Depois disso, nenhum ajuste com base no holdout.
- **Ensaio** (`python -m src.backtest.holdout --ensaio`, `reports/holdout_ensaio.md`): o mesmo código em 2024-12-07..2025-12-07, que são dados de fold, com treino só antes.
  - Passam os critérios 1, 2, 4 e 6.
  - Falham o 3 (cobertura de 50-70%; a persistência também cobre só 58-87% nesse ano, que foi o pior fold na Fase 4) e o 5 (0,12 em 24 h e 0,10 em 48 h).
  - Nada foi ajustado por causa do ensaio.

## 08/12/2026 (madrugada): Fase 4, escada de modelos

**Resultado:** o modelo escolhido é o **M1, regressão linear por quantis** por antecedência, com a chuva prevista ECMWF só em
48, 60 e 72 h. O M2 (LightGBM) não entrou. Tudo abaixo vem de `reports/scorecard.md`, seção "Fase 4"
(`python -m src.models.ladder`, 36 min, e depois `python -m src.backtest.scorecard`). Os valores são do scorecard (a), na faixa
600-1000 cm, no agregado dos folds sem a cheia de mai/2024. O holdout não foi aberto.

**Degrau 1, M1 contra a propagação da Foz** (MAE na faixa, cm):

| | 1 h | 6 h | 12 h | 24 h | 48 h | 72 h |
|---|---|---|---|---|---|---|
| Foz | 17 | 40 | 63 | 94 | 186 | 230 |
| M1 | 2 | 7 | 15 | 43 | 123 | 175 |

- O M1 vence em todas as 10 antecedências e em 5 de 5 folds válidos em cada uma.
- Pior fold: ano_2020 (n = 81 pares em 24 h), com 74 cm em 24 h contra 179 da Foz.
- Acerto do lado de 800 cm: 94% contra 91% em 24 h, e 91% contra 84% em 48 h. Pior fold, ano_2020: 90% e 72%.
- Brier de P(H >= 800): 0,0034 contra 0,0057 em 24 h, e 0,0092 contra 0,0134 em 48 h. Pior fold, ano_2023: 0,0070 e 0,0200.
- O M1 perde para a Foz em um fold: ano_2024 em 24 h, com Brier 0,0043 contra 0,0036.
- Erro do pico em 24 h (média por evento >= 800 cm): 71 cm e 6 h contra 70 cm e 13 h. A altura empata e a hora é melhor. Em 48 h:
  100 cm e 21 h contra 135 cm e 25 h.
- Pior evento em 24 h: 2022-05-31, 181 cm acima. Na cheia de mai/2024, o M1 passa 220 cm do pico em 24 h; a Foz passa 15 cm.
- CRPS e MAE na faixa ficam abaixo da persistência e da tendência amortecida em todas as antecedências: CRPS de 32 contra 107 e 99 em
  24 h, e de 142 contra 189 e 192 em 72 h.
- BSS contra a climatologia: 0,82 em 24 h e 0,54 em 48 h.

**Degrau 2, M2 (LightGBM) contra o M1:**
- A grade tem duas famílias: uma monotônica com pinball próprio e 7 folhas, e a quantílica nativa com 31 folhas. A escolha é por
  fold, nos pares aninhados. A monotônica ganhou em 48-72 h (8 de 8 folds) e a nativa até 24 h.
- MAE agregado parecido: 43 contra 43 em 24 h, e 130 contra 123 em 48 h. O ganho de pelo menos 5% em 4 de 5 folds aconteceu em
  0 das 7 antecedências >= 12 h.
- Brier pior em 24 e 48 h: 0,0037 e 0,0097 contra 0,0034 e 0,0092.
- **Não entra.** Fica o M1, que é mais simples.

**Degrau 3, ensemble meteorológico:** não executado. O ensemble só é arquivado desde 06/12/2026 e não há histórico para o backtest
(princípio 1). O scorecard (b) usa a previsão determinística ECMWF no lugar dele.

**Degrau 4, calibração:**
- Quantis ordenados, depois conformal de Mondrian por quantil, antecedência e grupo. O grupo é a faixa de max(cota, P95 previsto)
  cruzada com a tendência de 6 h. A calibração usa só as previsões dos pares aninhados, sem nenhuma linha do fold avaliado.
- Cobertura P10-P90 do M1 na faixa do scorecard, antes e depois do conformal:

  | | 1 h | 24 h | 36 h | 48 h | 72 h |
  |---|---|---|---|---|---|
  | antes | 76% | 68% | 63% | 62% | 58% |
  | depois | 79% | 75% | 71% | 70% | 67% |

  Nessa faixa, a cobertura fica abaixo de 75% de 36 h em diante.
- **Critério novo (decisão do usuário, 08/12; PLANO_MESTRE atualizado em `e80b8cc`):** a cobertura passa a ser medida na faixa
  conhecida na emissão (cota publicada ou mediana do próprio método em 600-1000), com a faixa do scorecard ao lado.
- Nesse critério, o M1 cobre 76-80% em todas as antecedências no scorecard (a). A diferença para a faixa do scorecard são as emissões
  que entram nela só pela cota observada: 402 pares em 24 h e 1.278 em 72 h.
- Pior fold na faixa conhecida na emissão: ano_2025 com 62% em 24 h, e ano_2020 com 43% em 48 h (n = 70).
- No scorecard (b) (2024-02 em diante), o M1 fica em 73-74% em 6 e 12 h, e o M1 + ECMWF em 73% em 48 h. As outras antecedências
  ficam em 75-83%.
- **Atenção: nesse recorte, a cobertura não separa os modelos.** No scorecard (a), a persistência também cobre 75-80%, porque o
  intervalo dela é largo. A nitidez aparece no CRPS: 32 cm do M1 contra 107 da persistência em 24 h.
- **Subidas inesperadas** (cota publicada abaixo de 600 cm e rio a 800 cm ou mais L horas depois; inclui mai/2024; seção "Subidas
  inesperadas" do scorecard):

  | | 24 h | 48 h | 72 h |
  |---|---|---|---|
  | emissões | 149 | 365 | 540 |
  | eventos | 14 | 13 | 13 |
  | P(H >= 800) mediana do M1 | 0,27 | 0,10 | 0,07 |
  | M1 com P >= 0,5 | 38% | 16% | 2% |
  | P mediana da Foz | 0,03 | 0,02 | 0,02 |
  | P mediana do M2 | 0,48 | 0,15 | 0,11 |

  - O M2 avisa mais nessas emissões, mas tem Brier pior no conjunto e por isso não entrou.
  - Eventos que o M1 não viu em 24 h (P máxima de no máximo 0,15): 2023-06-25 (803 cm), 2023-11-19 (1.695 cm), 2024-12-09 (803 cm).
  - Eventos que o M1 viu: 2022-10-13 (P mediana 0,99) e 2024-07-09 (0,91).
  - No scorecard (b), a chuva prevista sobe a P mediana em 72 h de 0,05 para 0,14, e a fração com P >= 0,5 de 2% para 8%.
- P5-P95: 80-90%. Fica no alvo de 85-95% até 36 h.
- Isotônica candidata para P(H >= 800): reduz o Brier do M1 em 48 h (0,0092 para 0,0090, ganho em 3 de 5 folds), mas empata em
  24 h (0,0034, ganho em 2 de 5). O critério pede melhora em 24 e em 48 h, no agregado e na maioria dos folds com evento. Nenhum
  método passou.
- No diagrama de confiabilidade de 48 h (`reports/figuras/confiabilidade_a_800_48h.png`), o M1 fica perto da diagonal até 0,6. Acima
  disso é subconfiante: prevê 0,65-0,75 e observa 0,80-0,86.

**Degrau 5, reservas** (MAE na faixa em 24 h, cm; cada reserva simula a fonte caída em todas as emissões):
- Sem Alto Uruguai: 47. Sem Itapiranga: 46. Sem ONS: 50. O M1 completo fica em 44 e a Foz em 95.
- Todas as reservas vencem a Foz em todas as antecedências.
- A cobertura das reservas é igual à do M1.
- A reserva sem chuva prevista é o próprio M1.

**Chuva prevista ECMWF no M1** (scorecard (b), de 2024-02 até o holdout, 2 folds válidos):

| | 24 h | 36 h | 48 h | 60 h | 72 h |
|---|---|---|---|---|---|
| ganho sobre o M1 | +0,6% | +4,6% | +12,2% | +16,3% | +23,3% |

- Em 72 h, o MAE cai de 166 para 127 cm. A chuva perfeita (teto) fica igual, em 127.
- Entra em 48, 60 e 72 h.
- Na cobertura da faixa conhecida na emissão, o M1 + ECMWF fica em 73-83%.

**Degrau 6, LSTM:** não executado. O M2 não ganhou do M1, e com ~21 eventos não há dados para redes neurais.

**Decisões:**
- Decidi pedir à chuva prevista a mesma folga de 5% sobre o M1 que foi pedida ao M2, em todos os folds válidos. Ela é mais uma
  fonte que pode cair ao vivo, e empate fica com o mais simples. Sem a folga, entraria também em 12, 18 e 36 h, com ganho de
  1,0-4,7% (`scratch/rain_margin.py`).
- Decidi não adotar a isotônica, pelo critério fixado antes dos resultados (tabela "Calibração isotônica" no scorecard).
- O produto junta dois modelos: o M1 até 36 h e o M1 + ECMWF de 48 a 72 h. Na Fase 5, a faixa horária entre 36 e 48 h precisa ser
  interpolada sem salto.
- Testes: `python -m pytest -q` com 105 passed. Os 13 em `tests/test_models.py` e 1 em `tests/test_live_archive.py` são novos, e
  nenhum teste antigo mudou.
- `requirements.txt` ganhou joblib, lightgbm e scikit-learn. A coleta do Actions usa `requirements-archive.txt`, que não mudou.

**Próximo passo:** revisão do Claude. Depois, abrir o holdout uma única vez com o M1 (+ ECMWF em 48-72 h) congelado e medir o
aceite da Fase 4.

**Arquivamento ao vivo (fora da Fase 4, achado no caminho):**
- O GitHub não disparou nenhuma execução agendada entre 07/12 09:55 UTC e 08/12 03:13 UTC (`gh run list`). O workflow está ativo e o
  cron está no `main`.
- Disparei uma execução manual às 03:13 UTC. Ela gravou ECMWF e GEFS 18Z de 07/12 (`archive_log_2026.csv`, branch `archive`).
- Ficaram perdidas as rodadas 12Z de 07/12 dos dois modelos, além da ECMWF 00Z, já registrada antes. A fonte não devolve rodadas
  passadas.
- Minutos de Actions em dezembro: 5 execuções e ~7 min antes desta (`scratch/actions_usage.py`, 08/12 03:10 UTC). Isso é menos de 1%
  da cota de 2.000 min.
- **Decisão do usuário (08/12):** continuar só com o agendador do GitHub e registrar as perdas. Se passar de 30% das rodadas perdidas
  num mês, liga-se um disparador externo (cron-job.org, com token só de Actions).
- Contagem: `python -m src.ingest.live_archive --perdas` lê o log do branch `archive`. Cada execução da Action imprime a mesma tabela e
  marca com `::warning::` o modelo que passar de 30%.
- **Perdas em dezembro (08/12 03:15 UTC):** ECMWF com 2 de 6 rodadas perdidas (33%, acima do gatilho; 00Z e 12Z de 07/12), GEFS com
  1 de 5 (20%). A amostra é de 2 dias. **Decisão do usuário (08/12):** o gatilho é avaliado com o mês fechado (dezembro, em 01/01/2027). Abaixo
  de 30%, segue só o agendador do GitHub; acima, liga-se o disparador externo.

**Decisões anteriores da Fase 4 (antes do desligamento):**
- Decidi testar o M2 com duas famílias na grade (monotônica com objetivo pinball próprio e quantílica nativa sem restrição),
  escolhidas por fold nos pares aninhados, porque o LightGBM 4.7 recusa `monotone_constraints` com `objective="quantile"`.
- Decidi agrupar o conformal pelo P95 previsto (e não pela mediana): nos folds (`scratch/conformal_v5.py`), a cobertura do M1 na
  faixa em 72 h subiu de 61% para 67%, e a cobertura total ficou em 80%. Grupos mais finos e resíduo escalado não ajudaram.
- A cobertura na faixa só fica abaixo de 75% nas emissões que entram na faixa só porque a cota observada chegou lá: na faixa
  conhecida na emissão (cota publicada ou mediana em 600-1000), o M1 cobre 76-79% em todas as antecedências (`scratch/cov_diag.py`).
- Folds com menos de 30 pares na faixa (ano_2019, 4; ano_2021, 0) não contam vitória nem pior fold. O critério de entrada passa de
  4 de 7 folds para 4 de 5: mais duro que o fixado.
- Apaguei o cache da primeira execução (7 arquivos de ~225 MB no OneDrive), recriável com `python -m src.models.ladder`. O cache
  novo guarda só os 7 quantis em float32.

## 07/12/2026 (noite): Fase 3, variáveis

**Aceite:**
- Tabela de features gerada para todo o histórico, de 2018-12-01 a 2026-12-07 (`python -m src.features.table`, ~3 min). São 70.273 emissões horárias, com 130 colunas na base e 34 por antecedência, além de `alvo_h` e `alvo_dh`. Ficam em `data/processed/features/base.parquet` e `lead_LL.parquet`.
- Testes anti-vazamento passando: `python -m pytest -q` com 91 passed (9 novos em `tests/test_features.py`; os 82 antigos não mudaram).
  - O teste monta a tabela com fontes sintéticas e troca por ruído tudo o que cada fonte ainda não tinha publicado no instante T: ANA e ONS 2 h; ERA5-Land 144 h; `previous_dayN` em v − 24N + 12 h. Exige que nenhuma das ~160 colunas mude até T, fora `teto_` e `alvo_`, que têm de mudar.
  - Os atrasos esperados estão fixos no teste, para que baixar um atraso no código quebre o teste.
  - Teste de mutação (`scratch/leak_mutation.py`): umidade com 100 h, chuva prevista sem latência, pluviômetro sem atraso e ONS com 1 h foram acusados, os 4.
- Relatório de importância: `reports/importancia_features.md` e `.csv` (`python -m src.features.importance`). Usa só emissões antes do holdout, e a chuva prevista só no período b.

**Feito:**
- **QC dos pluviômetros** (`python -m src.qc.gauges`). Gera `chuva_postos_horario.parquet` e `chuva_zona_postos_horario.parquet` em `data/processed/series/`, a partir dos 82 postos com chuva.
  - Regras aplicáveis ao vivo: valor travado (contador preso), mais de 60 mm/h, valor isolado sem chuva nos vizinhos a até 60 km e dia com mais de 250 mm.
  - Invalidou 466 horas por excesso, 376 isoladas, 273 travadas e 48 em dias excessivos, de 4,02 milhões de horas-posto.
  - Total anual por posto depois do QC: 555 a 2.921 mm, mediana de 1.806. Antes chegava a 40.954 (posto 74319000).
  - Contra o ERA5, por zona: totais anuais de 1.268–1.880 mm contra 1.631–1.893, e correlação diária de 0,65 a 0,76 (`scratch/gauge_check.py`).
- **Features** (`src/features/table.py`):
  - **Porto Mauá:** cota, idade da leitura, variações em 1/3/6/12/24 h e aceleração.
  - **Alto Uruguai, Itapiranga, Iraí e Barra do Chapecó:** as mesmas variáveis, mais a variação desde t − atraso, com o atraso da faixa de cota da Fase 1.
  - **Usinas:** defluência da Foz, de Itá, de Quebra-Queixo e de Monjolinho (atual e variações em 6 e 24 h), afluência da Foz, `cascata_sup_q` (Itá + Monjolinho, o que entra no reservatório da Foz) e `entrada_regulada_q` (Foz + Quebra-Queixo, a água regulada que entra no trecho).
  - **Foz propagada pelo Muskingum-Cunge do legado**, importado de `legacy/` sem recalibrar: `foz_musk_q` (vazão propagada em t) e `foz_musk_dq` (variação entre t e t+L, com a defluência futura constante).
  - **Chuva observada pelos pluviômetros:** acumulados de 6/24/72/168 h por zona e o índice antecedente com decaimento de 0,9 por dia.
  - **Umidade do solo** ERA5-Land, de 0–7 e de 7–28 cm, com 6 dias de atraso.
  - **Chuva prevista** ECMWF e GFS, acumulada por zona em (t, t+L], só com o `previous_dayN` honesto.
  - **Teto:** chuva ERA5 observada em (t, t+L], nas colunas `teto_`.
  - **Sazonalidade.**

**Números** (`reports/importancia_features.md`; ρ de Spearman com ΔH na faixa de decisão, antes do holdout):
- 1–12 h: as variações recentes em Alto Uruguai e em Porto Mauá dominam: `au_d12` com ρ 0,98 a 0,99 em 1 e 6 h, e `au_d6` com 0,97 em 12 h.
- 24 h: Alto Uruguai, Iraí e Itapiranga (0,86–0,90) e a variação da defluência da Foz em 24 h (`foz_dq24`, 0,83). O Muskingum do legado (`foz_musk_dq`, 0,65) fica abaixo da simples `foz_dq24`.
- 48–72 h: a cota atual (rio alto tende a baixar, `pm_h` −0,77 e −0,82), a chuva observada em 24 h (0,64 em 48 h) e a chuva prevista acima da Foz (ECMWF 0,56 e 0,74). A umidade do solo fica fraca: |ρ| ≤ 0,27.
- Chuva prevista no período b, ρ na faixa em 72 h: ECMWF incremental 0,63, GFS 0,64 e teto 0,64. Acima da Foz: ECMWF 0,74 e teto 0,70.
- A previsão empata com o teto também aqui. Conferi que não é vazamento: a concordância diária do `previous_dayN` com o ERA5 cai com N, de 0,91 (dia 0) a 0,74 (dia 5) no ECMWF e de 0,87 a 0,54 no GFS. O ERA5 também é modelo, e não verdade de campo.

**Decisões:**
- Decidi usar os pluviômetros da ANA para a chuva recente, e não o ERA5, porque o ERA5 chega com 6 dias de atraso e não existe ao vivo. O ERA5-Land entra só como umidade do solo, atrasada 6 dias.
- A zona acima da Foz não tem pluviômetro baixado. A chuva já caída lá aparece na afluência da Foz (ONS), e a futura, na chuva prevista.
- A tabela histórica não tem as features do ensemble (média e P10/P50/P90). O ensemble arquivado só existe desde 12/2026 e fica fora do backtest, como pedido na revisão da Fase 1. No histórico entra a previsão determinística do Previous Runs, ECMWF e GFS. O plano previa a Historical Forecast API, que a Fase 1 já trocou pelo Previous Runs.
- Decidi aceitar leitura de até 6 h nas outras estações e usinas; para Porto Mauá, o limite segue em 3 h. A idade de cada leitura vira feature.
- A tabela tem as linhas do holdout, porque features não aprendem nada. A importância e qualquer ajuste da Fase 4 ficam antes de 2025-12-07.
- Decidi deixar fora do git a tabela e a chuva processada dos postos, porque se regeneram com `python -m src.qc.gauges` e `python -m src.features.table`.

**Scorecard:** `python -m src.backtest.scorecard` saiu igual ao da Fase 2, mudando só a hora de geração. A Fase 3 não traz modelo novo, então os baselines continuam os mesmos, e a propagação da Foz é o que a Fase 4 tem de bater.

**Próximo passo:** Fase 4, degrau M1 (regressão linear por quantis por antecedência, com alvo ΔH), julgado pelo scorecard contra a persistência, a tendência e a propagação da Foz.

## 07/12/2026 (noite): Fase 2, o juiz

**Aceite:**
- `python -m src.backtest.scorecard` gera `reports/scorecard.md` e `reports/figuras/` em ~20 s (a primeira execução leva ~7 min para gerar o cache do legado).
- Prova de sanidade: persistência em 12 h, sem atraso de publicação, como na auditoria, deu 63,2 / 63,4 / 50,2 cm, contra 64 / 65 / 52 cm. Com o atraso de 2 h da ANA, que é o que o produto teria ao vivo, sobe para 72,9 / 72,9 / 57,5 cm (`python -m src.backtest.sanity`).
- Testes: `python -m pytest -q` com 82 passed. São 14 novos em `tests/test_backtest.py`, e os 68 antigos não mudaram.

**Revisão da Fase 1, item a item:**
1. **Degraus de datum** (commit `ea39641`). Comparei a média diária da telemetria com a cota consistida do HidroWeb, de 2018-12 a 2023-12. Nenhum dos 8 "degraus" era troca de zero:
   - eram subidas reais ou trechos com leitura ruim;
   - houve deriva do sensor de 2019-08 a 2020-02, de até +50 cm;
   - um trecho ficou travado e outro oscilava.
   - Correções em `data/processed`, com as colunas `correcao_cm` e `nivel_cm_sem_correcao`: deriva corrigida em 5.677 horas (mediana móvel de 15 dias, partida nas lacunas ≥ 6 h, só quando a diferença passa de 5 cm, em `src/qc/datum.py`); 1.117 registros travados por mais de 72 h e 82 registros com oscilação de mais de 30 cm marcados como inválidos; 32 degraus recontados só sobre valores válidos (`data/processed/series/resumo_qc.csv`).
2. **Alvo só com horas observadas** (`origem` em obs e obs_vizinho). A tabela de folds traz os eventos por fold. Eventos ≥ 800 cm na telemetria: ano_2019 0, 2020 1, 2021 0, 2022 3, 2023 6, 2024 3, cheia de mai/2024 1, 2025 2. Outros 9 estão no holdout.
   - A cota diária do HidroWeb mostra **6 eventos ≥ 800 cm que a telemetria perdeu**, todos em lacuna completa: 2019-05-13 (882), 2019-06-01 (890), 2022-05-05 (1.001), 2023-10-06..11 (1.338), 2023-10-13..14 (944) e 2023-10-18..21 (1.518 cm).
3. **Dois scorecards:**
   - (a) De 2018-12 ao holdout, sem chuva futura e com "chuva perfeita (teto)".
   - (b) De 2024-02-06 ao holdout, com a chuva prevista real do Previous Runs. Para cada valor previsto, uso só o `previous_dayN` já publicado na emissão: N = ⌈(h + 12 h)/24⌉.
4. O ensemble arquivado ao vivo fica fora do backtest, como está escrito no relatório.
5. Execuções extras às 23:40 e 01:40 UTC (commit `ac7c362`).

**Números (faixa de decisão: observação, cota na emissão ou alguma previsão entre 600 e 1.000 cm; `reports/scorecard.md`):**

Scorecard (a), MAE em cm, sem a cheia de mai/2024:

| Método | 12 h | 24 h | 48 h | 72 h |
|---|---|---|---|---|
| Persistência | 95 | 155 | 228 | 264 |
| Tendência amortecida | 62 | 128 | 221 | 275 |
| Propagação da Foz | 62 | 94 | 187 | 240 |
| Legado (produção) | 122 | 146 | 176 | 219 |
| Legado + chuva perfeita (teto) | 122 | 142 | 159 | 185 |

- **Propagação da Foz vence a persistência em todas as antecedências**, de 1 a 72 h. É o baseline a bater na Fase 4.
- **O legado não vence a persistência até 18 h.** Tem viés de −113 a −138 cm entre 12 e 36 h: a previsão fica baixa justo nas cheias. Erro do pico em 24 h por evento: de +7 a −405 cm, negativo em 15 dos 16 eventos.
- A tendência amortecida não vence a persistência em 60 e 72 h.
- P(H ≥ 800) em 24 h, BSS contra a persistência: Foz 0,56, legado 0,39 e tendência 0,39. A referência é a persistência binária (1 se a cota publicada já passa de 800 cm); a persistência com faixa empírica tem 0,32.
- Custo da decisão em 24 h, com P ≥ 0,5: Foz 554, legado 916 e persistência 914.

Scorecard (b), MAE em cm:

| Método | 24 h | 36 h | 48 h | 72 h |
|---|---|---|---|---|
| Persistência | 143 | 179 | 200 | 228 |
| Propagação da Foz | 91 | 142 | 178 | 217 |
| Legado (produção) | 146 | 159 | 168 | 195 |
| Legado + chuva prevista ECMWF | 143 | 148 | 150 | 163 |
| Legado + chuva perfeita (teto) | 143 | 149 | 151 | 166 |

- **No legado, a chuva prevista só ajuda de 36 h em diante.** Até 24 h, ela mal mexe na previsão (a chuva leva mais de um dia para chegar ao rio). Em 72 h, o Brier de P(≥ 800) passa de 0,0133 para 0,0124 e o MAE de 195 para 163 cm.
- **A chuva prevista empata com a perfeita** (diferença ≤ 3 cm). Ela não é maior que o ERA5: nos 26 dias de zona com ERA5 > 30 mm, a previsão deu 34–37 mm contra 44 mm. A explicação é que o legado erra por viés (−80 a −130 cm), não por falta de chuva. Para ele, o "teto" não limita o erro de verdade. O teto só faz sentido para um modelo sem viés, o que a Fase 4 vai testar.
- Cobertura P10–P90 fora do alvo de 75–85% em quase tudo: 44–58% em 48–72 h no (a), e 33–59% no (b), que treina com menos dados. Calibração fica para a Fase 4.

**Decisões:**
- Decidi um atraso de publicação de 2 h para a ANA e o ONS, e emissão só quando a última leitura de Porto Mauá tem até 3 h, porque o log ao vivo mediu 22–67 min (ANA) e 37–97 min (ONS) em 2 amostras. Margem de folga: 2 h.
- Decidi que o ano hidrológico começa em 1º de março (mediana mensal mais baixa, 194 cm) e que a cheia de mai/2024 (2024-04-15 a 2024-06-01) vira um fold próprio, relatado à parte, para não dominar as médias. O primeiro fold junta 2018-12-22 a 2020-03-01, porque o pedaço inicial é curto.
- Decidi os pesos de custo: viagem perdida = 3, adiada à toa = 1 (`src/backtest/config.py`). Dá para trocar quando houver dado do operador.
- Decidi gerar a faixa de incerteza dos baselines pelo erro empírico nos folds de treino, agrupado por faixa de cota × tendência de 6 h (`src/backtest/uncertainty.py`). No scorecard (b), todos os métodos aprendem só com emissões de 2024-02 em diante. Antes, só o legado com chuva prevista era treinado assim, e isso dava a ele um BSS de 0,54 em 12 h, idêntico na previsão pontual ao legado sem chuva. Era artefato, e foi corrigido antes do commit.
- Decidi deixar fora do git os caches `data/processed/backtest/` e `data/processed/features/` (12 MB), porque o scorecard os regenera.
- **A auditoria de 06/12 usou uma série da Foz parada.** `data/raw/ons_RIUHFC_outflow.csv`, o arquivo dela, fica constante em 2.312 m³/s de 2024-05-31 a 2026-10-01 (20.450 horas). A série do ONS processada na Fase 1 mostra um pico de 12.236 m³/s em 2026-09-12. Então o "legado set/2026" e a frase "na cheia de set/2026, a Foz não explicou a cota" vêm desse arquivo parado. Os números de mai/2024, anteriores ao trecho parado, se reproduzem: legado sem chuva, de 12 a 72 h, deu 106/130/154/196 contra 108/134/161/207 cm.

**Minutos de Actions:** 5 execuções e ~7 min cobrados em dezembro (`scratch/actions_usage.py`, 19:18 UTC). Com as execuções extras, são 10 por dia × ~1 min = ~300 min/mês, ou 15% da cota de 2.000 min. Até 19:18 UTC, a execução agendada das 18:40 não tinha aparecido em `gh run list`. O GitHub atrasa os agendamentos; acompanhar as linhas `perdida` no log.

**Próximo passo:** Fase 3 (tabela de features sem vazamento).

## 07/12/2026 (tarde): arquivamento na regra "Custo zero"

**Feito:**
- `archive_live.yml` passou a rodar de 3 em 3 h, aos 40 min (`40 */3 * * *`). O ECMWF ENS chegou ao Open-Meteo às 22:58 (12Z), 02:57 (18Z) e 15:23 UTC (06Z), entre 9 e 11 h depois da inicialização. O GEFS chega ~5h45 depois. Fonte: `available_at_utc` no log do branch `archive`.
  - 00:40, 03:40 e 15:40 caem logo depois do ECMWF.
  - Cada rodada do GEFS tem duas execuções na janela em que é a mais recente.
  - A ECMWF 12Z só tem uma (00:40), porque é substituída ~4 h depois de chegar.
- Job enxuto:
  - checkout esparso do `main` (só `src`, a grade e `requirements-archive.txt`);
  - do branch `archive` vem só o log, sem os parquets (`filter: blob:none`);
  - instala só pandas e pyarrow, com cache de pip;
  - timeout de 10 min, e a ANA espera no máximo 60 s, sem nova tentativa.
  - Execução de teste `47880859962`: 30 s de job, ou 1 min cobrado.
- Recuperação: cada execução procura as rodadas que faltam desde a primeira arquivada. O índice é o próprio log (linhas `gravado` e `recuperado`).
  - As rodadas dos últimos 2 dias são pedidas com `run=`.
  - O que a fonte recusar vai ao log como `perdida`, uma vez só.
  - Testei em 07/12: a API de ensemble do Open-Meteo recusa `run=` para qualquer rodada, inclusive a atual (HTTP 400 "model run is not available"). A Single Runs API também recusa `ecmwf_ifs025_ensemble`, `ncep_gefs025` e as médias de ensemble. Ou seja, rodada de ensemble que não foi arquivada enquanto era a mais recente está perdida de vez.
  - A previsão determinística ECMWF IFS 0,25 sai na Single Runs API por rodada (testado com 06/12 12Z), então não precisa de arquivo ao vivo.
- A latência da ANA (3 estações) e do ONS passou a ser medida em toda execução, e não só nas horas múltiplas de 3: com atraso do GitHub, a execução das 15:40 podia cair às 16:05 e pular a medição.
- Testes: 64 passed (4 novos em `test_live_archive.py`; os 60 antigos sem mudança).

**Rodadas de ensemble perdidas de vez** (log `data/archive/log/archive_log_2026.csv` do branch `archive`, linhas `perdida`):

| Modelo | Rodada | Motivo |
| --- | --- | --- |
| ECMWF IFS 0,25 ENS | 07/12 00Z | O GitHub rodou só 1 das 8 execuções horárias entre 03:24 e 11:52 UTC. A execução das 09:55 ainda viu a 18Z, e a seguinte, das 17:34, já viu a 06Z. |

Arquivadas até 07/12 17:37 UTC: ECMWF 06/12 12Z e 18Z e 07/12 06Z; GEFS 06/12 18Z e 07/12 00Z e 06Z. Daqui em diante, o próprio workflow registra as perdas no log, e `python -m src.qc.inventory` as mostra.

**Minutos de Actions** (repositório privado, plano gratuito de 2.000 min/mês: não consegui ler a cobrança, porque a API exige o escopo `user` no token do `gh`):
- Dezembro até 07/12 17:40 UTC: 5 execuções e ~7 min cobrados, todos neste repositório. Os outros repositórios da conta não rodaram Actions. Medido por `scratch/actions_usage.py`, que soma a duração dos jobs, arredondada para cima por minuto.
- Previsão: 8 execuções por dia × ~1 min = ~250 min/mês, ou 12% da cota (o limite da regra é 50%).
- A cota renova no início de cada ciclo de cobrança: 1º de janeiro, se a conta segue o ciclo mensal padrão. A data exata fica em github.com/settings/billing.

**Decisões:**
- Decidi não arquivar o ECMWF determinístico ao vivo porque a Single Runs API o devolve por rodada depois.
- Decidi usar o log, e não os arquivos, como índice do arquivo ao vivo, porque assim a Action não baixa o branch inteiro, que cresce ~1,6 MB por dia.
- A pergunta pendente sobre reforçar o agendamento (agendador local ou cron a cada 30 min) ficou respondida pela regra "Custo zero": nada roda no PC, e o mínimo é 3 h.

**Pendências:**
- O GitHub atrasa e pula execuções agendadas. Com 8 por dia, cada pulo arrisca uma rodada, sobretudo a ECMWF 12Z. Acompanhar as linhas `perdida` no log.

**Próximo passo:** Fase 2, num chat novo.

## 07/12/2026: Fase 1, banco de dados histórico

**Aceite:**
- Séries da tabela do plano: todas baixadas, menos as medições de descarga e a curva-chave (pendem da credencial do HidroWebService) e as datas de paralisação da balsa (não têm fonte pública). Detalhe em `reports/inventario_dados.md`, seção 8.
- Inventário gerado: `reports/inventario_dados.md` (`python -m src.qc.inventory`).
- Eventos acima de 800 cm com Porto Mauá, Itapiranga ou Alto Uruguai e a Foz completos (>= 90% das horas em [início − 72 h, fim]): **21** de 25 eventos na telemetria horária (critério: 15). Acima de 720 cm: 33 de 38. Lista em `data/processed/eventos_porto_maua.csv`.

**Feito, por tarefa:**
- **T6, arquivamento ao vivo** (ligado primeiro, em 07/12 01:14 UTC). `src/ingest/live_archive.py` e `.github/workflows/archive_live.yml`, com cron `17 * * * *`. A cada execução, grava só as rodadas novas do ensemble ECMWF IFS 0,25 (51 membros) e do GEFS 0,25 (31 membros) nos 77 pontos, no passo nativo de 3 h, em `data/archive/ensemble/<modelo>/AAAA/MM/` no branch `archive`. Também registra a latência da ANA e do ONS em `data/archive/log/`.
  - Primeiras rodadas: ECMWF 06/12 12Z (198 KB, disponível às 22:58Z, cerca de 11 h após a inicialização) e GEFS 06/12 18Z (133 KB). Execuções manuais `47727682358` e `47735180807` com sucesso.
- **T1, coletores.** `src/ingest/http.py`: cache por arquivo, retry com espera exponencial (2 s, dobrando até 300 s, respeitando Retry-After), User-Agent genérico, intervalo mínimo por host e POST.
  - ANA, `src/ingest/ana.py`: rota legada mensal, com o mês aberto gravado como `_parcial_AAAAMMDD`. A rota HidroWebService está pronta, mas só implementa a autenticação quando houver credencial. Resultado: 7 estações, 1.620 meses, 0 erros (`python -m src.ingest.ana`).
  - HidroWeb, `src/ingest/ana_hidroserie.py`: cota e vazão diárias consistidas de Porto Mauá, de 2018-12 a 2023-12 (1.857 dias), e brutas até 2026-06.
  - ONS, `src/ingest/ons.py`: 204 meses (2010-01 a 2026-12) e 1.584.835 linhas da bacia do Uruguai, 0 erros.
  - Open-Meteo, `src/ingest/openmeteo.py`, nos 77 pontos de grade:
    - ERA5 (chuva) e ERA5-Land (umidade do solo 0–7 e 7–28 cm), de 2016-01 a 2026-12, 88 blocos cada.
    - Previous Runs ECMWF IFS 0,25 (previous_day1..5) desde 2024-02 e GFS desde 2024-01, 24 blocos cada. O limite da API gratuita interrompeu ERA5 e GFS uma vez cada; a retomada, menos de 1 h depois, continuou do cache.
  - Bacia, `src/ingest/hydrobasins.py`: HydroBASINS nível 8 com 137 polígonos e área de 90.708,7 km² (ANA: 90.700). São 10 zonas, com grade de 0,25° (0,5° acima da Foz).
  - SGB, `src/ingest/sgb.py`: gráfico do SACE com as cotas de Porto Mauá: **atenção 800, alerta 950 e inundação 1050 cm**. O SGB não publica previsão numérica para Porto Mauá.
  - Pluviômetros, `src/ingest/ana_gauges.py`: 135 plataformas fluviométricas telemétricas da área incremental sondadas em out/2026. As 77 que têm chuva foram baixadas desde 2018-09, com 0 erros. Somando as 5 estações principais que medem chuva, são 82 em `data/processed/basins/ana_pluviometros.csv`, com pelo menos uma em cada uma das 9 zonas incrementais. Muitas também medem nível em afluentes (Chapecó, Peperi, Turvo, Guarita, Várzea), o que serve à Fase 3.
- **T2, fuso** (`reports/fuso_horario.md`, `python -m src.qc.timezone_check`):
  - **ANA: UTC−3 fixo.**
  - **ONS: hora civil de Brasília com horário de verão até fev/2019**, rotulada pelo fim da hora. A hora que não existe ou que se repete é descartada (`hora_ambigua`: 14 a 17 por usina).
  - **Open-Meteo:** pedido em GMT.
  - Evidências:
    - Na Foz do Chapecó, a hora 01:00 do ONS falha em 6 dos 7 dias de entrada no horário de verão, contra 0,9% dos dias comuns.
    - Os degraus de defluência na Foz caem 1 h antes na ANA dentro do horário de verão (78 de 97 eventos) e na mesma hora fora dele (416 de 634).
    - Contra o ERA5, a ANA tem pico em +3 ou +4 h.
    - De 27/11 a 07/12, a cota do SGB com epoch UTC é idêntica a 100% da ANA convertida com UTC−3.
    - Depois da conversão, os pares ONS–ANA têm a mesma defasagem dentro e fora do horário de verão (Foz → Itapiranga: 14,0 h e 13,8 h).
- **T3, QC** (`src/qc/flags.py`, `src/qc/process.py`, `python -m src.qc.process`):
  - Marca picos isolados (> 25 cm), valores fora de 1–3000 cm, trechos parados (> 12 h), degraus de datum (salto > 50 cm que persiste por 24 registros), duplicatas conflitantes e lacunas.
  - Preenche só lacunas de até 2 h e nunca em subida (> 5 cm).
  - A série horária guarda a origem de cada valor: `obs`, `obs_vizinho` (até 15 min da hora cheia), `interp` ou `faltante`.
  - Contagens em `data/processed/series/resumo_qc.csv`. Porto Mauá: 2 picos, 1.725 registros parados, 8 degraus e 193 horas interpoladas.
- **T4, atrasos por faixa** (`reports/atrasos_por_vazao.md`, `python -m src.features.lag_by_flow`): o atraso cai com a vazão. Abaixo de 300 cm (~870 m³/s) contra 500–900 cm (6.100–9.500 m³/s):
  - Itapiranga: 25 h contra 15 h.
  - Alto Uruguai: 15 h contra 9 h.
  - Iraí: 35 h contra 21 h.
  - Foz (ONS): 37 h contra 25,5 h.
- **T5, inventário:** `reports/inventario_dados.md`, com cobertura por série e ano, QC, eventos de 720 e 800 cm (duração e pico), meteorologia, ensemble arquivado, pluviômetros e situação de cada série do plano.
- Testes: `python -m pytest -q` com 60 passed (eram 32 na Fase 0). Novos: `test_ingest_http`, `test_live_archive`, `test_qc_flags` (inclui fuso), `test_events` e `test_sgb`.

**Decisões (tomadas sozinho; simples e reversíveis):**
- Os brutos ficam no git: cerca de 113 MB (ANA 54, Open-Meteo 43, ONS 16). Os zips do HydroBASINS (157 MB) ficam fora, porque se baixam de novo pelo `src/ingest/hydrobasins.py`. As séries processadas (`data/processed/series/*.parquet`) não, porque se regeneram com `python -m src.qc.process`. O `.gitattributes` marca `data/raw/` e `data/archive/` como binários, para o `autocrlf` não mudar bytes.
- O arquivo ao vivo fica no branch `archive`, fora do `main`, para não inchar o histórico do código.
- Grade de 0,25° na área incremental e de 0,5° acima da Foz, onde a afluência já vem medida pelo ONS.
- Chuva do ERA5, e não do ERA5-Land: o Open-Meteo devolve a chuva do ERA5-Land nula. O ERA5-Land fica só para a umidade do solo.
- Previsões passadas via Previous Runs (desde 2024), e não via Historical Forecast API, que costura só os primeiros prazos de cada rodada.
- O plano cita o Open-Meteo com `timezone=America/Sao_Paulo`. Os pedidos usam `timezone=GMT`: os dados são os mesmos, sem a hora ambígua do horário de verão.
- Pluviômetros: no serviço legado da ANA, a chuva sai pelo código da plataforma fluviométrica. Os códigos pluviométricos (26xxxxx, 27xxxxx) respondem "Sem dados para esta estação": testei 36 postos × 100 meses, 0 linhas. A lista passou a ser a das plataformas fluviométricas telemétricas da área incremental com chuva no mês de sondagem (out/2026), desde 2018-09.
- Apaguei `data/raw/ana/26*/` e `data/raw/ana/27*/` porque eram só respostas "Sem dados" da rota pluviométrica: 39 pastas e 3.564 meses com 0 linhas (`scratch/empty_check.py`), nunca commitados, aprovado pelo usuário. Dá para recriar rodando a coleta antiga por esses códigos.
- `src/collectors`, `src/data`, `src/evaluation` e `src/service` ficaram como estavam. O código novo mora em `src/ingest` e `src/qc` e só reaproveita o leitor de XML `_rows` e a URL do inventário de `src/collectors/ana_collector.py`. O `requirements.txt` ganhou numpy, pandas, pyarrow e pytest.
- Iraí e Porto Lucena têm muitas horas interpoladas (17.825 e 10.147) porque a leitura antiga era espaçada (de 2 em 2 h ou mais). Está dentro da regra de até 2 h fora de subida, mas a Fase 2 deve conferir se usa esses anos.

**Pendências:**
- Credencial do HidroWebService (hidro@ana.gov.br), para as medições de descarga e a curva-chave de Porto Mauá. A API de documentos do HidroWeb devolve 401 sem login.
- Datas reais de paralisação da balsa (operador, prefeitura, imprensa e registro próprio).
- Telemetria de Porto Mauá com nível em só 39–55% das horas em 2019–2021. A cota diária do HidroWeb mostra eventos que a telemetria perdeu (2019-05 com 882 e 890 cm, 2022-05-05 com 1.001 cm).
- O serviço legado da ANA teve descontinuação anunciada. Se cair, o arquivo ao vivo registra a falha no log de latência.
- Agendamento e minutos de Actions: ver a entrada "arquivamento na regra Custo zero", acima.

**Próximo passo:** Fase 2 (scorecard com persistência, tendência amortecida e legado, folds por ano hidrológico com carência de 72 h e holdout dos 12 meses mais recentes), num chat novo.

## 06/12/2026: Fase 0, recomeço limpo

**Feito:**
- Git próprio em `porto_maua_hydro/`, branch `main`, tag `v0-legacy` no commit `42456cb` (estado da auditoria, 69 arquivos). A pasta-mãe `pessoal- balsa` ignora `porto_maua_hydro/` no `.gitignore` dela.
- Modelo antigo em `legacy/` (commit `27ab6ff`): `forecast.py`, `models/hydrology_physics.py`, `config/calibrated_parameters.yaml`, `scripts/calibrate_may2024.py`, `scripts/run_sensitivity_check.py`, `scripts/run_out_of_sample_test.py` e `tests/test_hydrology_physics.py`. Rodar com `python legacy/forecast.py`.
- Estrutura nova (commit `c46116b`): `src/ingest`, `src/qc`, `src/backtest`, `src/product` (com `src/features` e `src/models`, que já existiam) e `data/archive/`.
- `scripts/audit_2026_12/hindcast.py` com raiz relativa ao arquivo, em vez de caminho absoluto (commit `5bb7647`).
- Repositório privado: https://github.com/faustotzamboni/porto-maua-hydro, com push de `main` e da tag.

**Números:**
- `python -m pytest -q`: 32 passed antes e depois da mudança (19 deles agora em `legacy/tests/`).
- `python hindcast.py` em `scripts/audit_2026_12/`: stdout com o mesmo hash e JSON sem diferenças contra a execução de antes da Fase 0. Persistência em 12 h = 64 / 65 / 52 cm, igual à auditoria.
- `gh repo view`: visibilidade PRIVATE. `gh run list`: nenhuma execução. `gh secret list`: vazio.

**Decisões (aprovadas pelo usuário):**
- O legado é autocontido: `legacy/` tem uma cópia congelada de `src/collectors`, `src/data`, `src/evaluation` e `src/service`, e importa só de `legacy.*`. A Fase 1 pode mudar `src/` sem quebrar o baseline.
- No teste movido, só as 4 linhas de import mudaram (`src.models.hydrology_physics` → `legacy.models.hydrology_physics`). As asserções ficaram intactas.
- `scripts/generate_audit_report.py`, `scripts/audit_2026_12/`, `Consultar_Balsa.bat`, `deploy_netlify.py`, `src/service/build_site.py` e `dist/` ficaram no lugar; só os imports e caminhos que apontavam para arquivos movidos foram ajustados. O `.bat` chama `legacy\forecast.py` e `legacy\service\build_site.py`.
- Workflow `update_forecast.yml` sem `schedule` e sem o passo do Netlify: só `workflow_dispatch`, rodando `legacy/forecast.py`. Os segredos do Netlify ficam para quando a publicação voltar.
- `.gitignore`: `__pycache__/`, `*.pyc`, `.venv/`, `.pytest_cache/`, `dist/*.png`. Os dados atuais (~1 MB em `data/raw/`) estão versionados.

**Para decidir nas próximas fases:**
- Fase 1: o que fazer com `src/collectors`, `src/data`, `src/evaluation` e `src/service`, que o legado não usa mais, ao lado de `src/ingest`. E se os dados brutos de 7 anos ficam no git.
- `requirements.txt` só tem `matplotlib` e `scipy`. Falta pelo menos `pytest`, e a Fase 1 vai precisar de `pandas` e `pyarrow`.
- Fase 3: a função Muskingum a reaproveitar está em `legacy/models/hydrology_physics.py`. Decidir entre importar de `legacy/` ou copiar para `src/features/`.

**Próximo passo:** Fase 1, começando pelo coletor da ANA com cache mensal, testado num único mês de Porto Mauá.

## 06/12/2026: auditoria do modelo legado (Claude)

**Dados disponíveis hoje:**
- Porto Mauá: 26/04–16/05/2024, 08–22/09/2026 e 29/10–09/11/2026. São cerca de 45 dias, em passo de 15 min.
- Itapiranga: 2024 e de 29/10/2026 em diante.
- Defluência da Foz (ONS): horária e contínua desde 04/2024.
- Itá: só desde 01/11/2026.

**Hindcast nas 3 janelas, emissão a cada 3 h** (scripts em `scripts/audit_2026_12/`). MAE em cm, na ordem mai/2024, set/2026, out–nov/2026:

| Antecedência | Persistência | Tendência 6 h amortecida | Legado sem chuva | Legado com chuva perfeita |
|---|---|---|---|---|
| 12 h | 64 / 65 / 52 | 39 / 41 / 46 | 108 / 155 / 71 | 107 / 155 / 71 |
| 24 h | 122 / 121 / 95 | 90 / 97 / 100 | 134 / 179 / 68 | 127 / 179 / 68 |
| 48 h | 227 / 220 / 153 | 201 / 200 / 167 | 161 / 196 / 138 | 126 / 192 / 137 |
| 72 h | 319 / 299 / 217 | 296 / 300 / 223 | 207 / 213 / 195 | 173 / 202 / 183 |

**Acerto do lado de 800 cm,** só nos casos em que a observação ou a previsão estavam entre 650 e 950 cm:

| Antecedência | Legado | Persistência |
|---|---|---|
| 24 h | 82% | 66% |
| 48 h | 72% | 49% |

A propagação da Foz é a parte que tem valor.

**Diagnóstico:**
- O espalhamento do ensemble foi de 2 cm (P10–P90 em 24 h, emissão de 09/11/2026), contra um erro real de 70–180 cm. As probabilidades eram inválidas.
- O nudging com τ = 6 h, somado ao viés de 50–130 cm, faz a previsão despencar. Faltam 49% da área incremental, e a chuva já caída era ignorada (`forecast.py:495`).
- A vazão futura da Foz era só a última vazão repetida, e `k_rec` e `turbine_m3s` nunca eram usados.
- A calibração usou um único evento extremo, com a vazão da Foz observada (contorno perfeito).
- Manning ficou colado no limite de 0,058.
- Os parâmetros da calibração diferem dos da previsão: área do Peperi (3.200 × 2.090 km²), classe de umidade do solo (seca × úmida) e vazão de referência do Muskingum.
- Na cheia de set/2026, a Foz não explicou a cota (correlação ≈ 0): a cheia veio dos afluentes.
- A regressão simples, treinada em 2 cheias e testada na 3ª, ganhou em 12 h (37–49 cm), mas não em 24 h ou mais. **O gargalo é a quantidade de dados.**
- O git não tem commits nem remote, então a Action e o Netlify nunca rodaram. O ledger tem 16 linhas.

**Decisão:** seguir `docs/PLANO_MESTRE.md`. O legado fica congelado como baseline.

## Pendências abertas

- Pedir credencial do HidroWebService à ANA (hidro@ana.gov.br). O serviço legado teve descontinuação anunciada.
- **SGB SAH Uruguai** (resolvido em 07/12/2026): Porto Mauá é o ponto 56 do painel https://sace.sgb.gov.br/uruguai/. Os dados vêm por DWR (POST, sem sessão).
  - `GeradorGraficoService.obtemGraficoPontoMonitoramento` devolve ~30 dias de cota (epoch UTC) e as cotas de atenção (800), alerta (950) e inundação (1050 cm). O coletor é `python -m src.ingest.sgb`.
  - `RelatorioService.gerarRelatorioVerDados` devolve uma tabela das últimas 24 h, de 15 em 15 min.
  - Não há previsão numérica pública para Porto Mauá. Os boletins em PDF ficam em `sgb.gov.br/sace/boletins/Uruguai/`.
- Começar o registro de paralisações reais da balsa (data, hora, cota e motivo).

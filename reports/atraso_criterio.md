# Atraso da previsão: critério escrito antes de rodar (30/12/2026)

## Por que

No livro ao vivo, o pico previsto da cheia de dez/2026 atrasou 14 h na previsão de 24 h, 27 h na de 48 h e 50 h na de 72 h (`scratch/atraso.py`). Depois de perceber a subida, o M1 esticou a cheia: a emissão de 14/12 17:00 UTC dava 1052 cm em 72 h (961 cm sem chuva nova) e o rio estava em 560 cm.

Hipótese: a água gerada da sombra soma tudo o que chega entre t e t + L. Ela não separa a água que já passou em t + L da que ainda está chegando, e por isso não faz o rio descer. O M1 usa a chuva média da bacia e também não separa.

A cheia de dez/2026 só levantou a hipótese. Ela não escolhe nada aqui. O holdout (07/12/2025 a 06/12/2026) já foi aberto uma vez para o M1 e **não é usado**.

## Versões, fixadas agora

Todas são a mesma regressão linear da mediana, com as colunas de estado do rio do M1.

| nome | o que muda |
|---|---|
| M1 publicado | referência: M1 com a chuva do ECMWF em 48 e 72 h, e o M1 em 24 h |
| sombra | referência: água gerada somada na janela, treino só desde 06/02/2024 |
| A, treino longo | a sombra, treinada também em 2018–2024 com chuva ERA5 no lugar da prevista. É só diagnóstico: separa o efeito do treino do efeito da onda. Não pode ser escolhida |
| B, onda | a água de cada zona passa por um hidrograma unitário triangular e vira a vazão que chega **na hora** t + L e a que chega em t |
| C, onda e solo | B, com a parte da chuva que escorre crescendo com a chuva acumulada (balde de umidade, expoente 2) |
| D, onda, solo e curva | C, prevendo a variação de vazão e voltando para cota pela curva-chave da Fase 4b |

Em B, C e D:

- **Chuva já caída:** pluviômetros da ANA até t − 2 h. Zona sem posto usa o ECMWF já publicado (ERA5 antes de 06/02/2024).
- **Chuva que ainda vai cair:** ECMWF com o `previous_dayN` honesto. Antes de 06/02/2024, ERA5, que é chuva perfeita e serve só para treino e teto.
- **Hidrograma:** triângulo do SCS, pico em Tp e base de 2,67 Tp. Tp é o atraso da zona que a Fase 4b já tinha fixado (`LAG_H`).
- **Grupos:** as zonas são somadas pela área em três grupos: perto (atraso até 24 h), meio (30 a 48 h) e acima da Foz (72 h). São 6 colunas: vazão em t e em t + L por grupo.
- **Balde (C e D):** perde 10% ao dia, a constante que o projeto já usa na chuva antecedente. A capacidade sai do balanço de água: é a que faz escorrer 40% da chuva ERA5 de 2019 a 2023. Não sai do erro da previsão.

Nenhum desses números muda depois de ver o resultado.

## Onde se julga

Emissões com chuva prevista real, de 06/02/2024 até o holdout, fora da amostra pelos mesmos folds e carências da Fase 4. Prazos de 48 e 72 h. Todas as versões são medidas nas mesmas linhas. A cheia de mai/2024 é relatada à parte no erro médio, como no resto do projeto, e entra na conta do atraso.

## Medidas

1. **Erro na faixa:** MAE com cota observada, cota de partida ou previsão do M1 entre 600 e 1000 cm.
2. **Atraso:** para cada cheia com pico de 720 cm ou mais, o deslocamento (−12 a 72 h) que dá a maior correlação entre a previsão e a régua, de 72 h antes do início a 72 h depois do fim. Vale a mediana das cheias. A cheia só conta se todas as versões cobrem 70% da janela.
3. **Descida:** MAE das emissões feitas de 24 h antes a 24 h depois do pico dessas cheias.
4. **Rio baixo:** MAE com cota de partida e observada abaixo de 600 cm.
5. **Alarme falso:** horas com previsão de 800 cm ou mais e rio abaixo de 720 cm.

## Passa se, em 48 h **e** em 72 h

1. Erro na faixa pelo menos 5% menor que o do M1 publicado e não maior que o da sombra.
2. Atraso mediano pelo menos 6 h menor que o do M1 publicado.
3. Erro na descida pelo menos 10% menor que o do M1 publicado.
4. Rio baixo no máximo 5% pior que o M1 publicado.
5. Alarmes falsos não passam dos do M1 publicado.

Se mais de uma passar, fica a de menor média do erro na faixa em 48 e 72 h. Se nenhuma passar, nada muda e isso fica escrito.

Também será mostrado, sem decidir: 24 h, os folds de 2019 a 2023 com chuva perfeita (teto) e a cheia de dez/2026.

## O que passar **não** vai direto ao painel

A versão que passar entra na sombra ao vivo. Para o painel, ainda faltam a faixa provável e a chance de passar de 800 cm calibradas, e a decisão do usuário.

Fraqueza conhecida: com chuva prevista real só há 2 folds e cerca de 11 cheias acima de 720 cm. Passar aqui é indício bom, não prova. A prova é ao vivo.

## Segunda rodada, escrita depois da primeira e antes de rodar (30/12/2026)

Na primeira rodada nenhuma versão passou. A, que é a sombra com treino longo, ficou pior que a sombra (105 × 96 cm em 48 h, 114 × 110 cm em 72 h) e com viés para cima na descida (+44 e +53 cm, contra +10 e +8). A chuva ERA5 do treino antigo não se comporta como a do ECMWF. C foi a melhor das candidatas e tem esse mesmo treino.

Só duas versões novas, sem mexer em nenhuma constante:

- **E:** C, treinada só com chuva prevista real, desde 06/02/2024, como a sombra.
- **F:** a média simples da sombra e de C.

Critério, linhas e medidas iguais aos da primeira rodada. É a segunda olhada nos mesmos folds, com poucas cheias, então passar aqui vale menos do que valeria na primeira. Por isso, quem passar só pode ir para a sombra ao vivo, e não há terceira rodada nestes dados.

## Segunda rodada: resultado, e a preparação da troca (escrito antes de rodar a faixa, 30/12/2026)

E e F também não passaram. Não há mais versões novas nestes dados. O que os números mostram é que a **sombra atual**, aprovada na Fase 4b antes da cheia, erra menos que o M1 publicado nas mesmas linhas: 96 × 109 cm em 48 h e 110 × 130 cm em 72 h. Ela não reduz o atraso em 48 h (22 h nas duas).

Para a sombra ir ao painel em 48, 60 e 72 h faltam a faixa provável e a chance de passar de 800 cm. O teste:

- **Previsão:** os sete quantis do produto, com as colunas da sombra, treino desde 06/02/2024, pelos mesmos folds.
- **Calibração:** a `faixa_conhecida` já em uso, sem mudança. Os resíduos do fold k vêm de blocos de 90 dias dentro do treino de k, cada um previsto por um modelo que não viu o bloco nem k, com carência de 72 h. Os pares de folds usados no M1 deixariam 2 meses de treino, porque aqui só há 2 anos.
- **Referência:** o produto atual (M1 com ECMWF e `faixa_conhecida`), nas mesmas linhas, sem mai/2024.

Está pronta para o painel se, em 48, 60 e 72 h:

1. CRPS na faixa de decisão pelo menos 5% menor que o do produto atual.
2. Cobertura P10–P90 na faixa conhecida entre 75% e 85%, o alvo do projeto.
3. Brier de "passar de 800 cm" não pior que o do produto atual.

A troca do painel só acontece com a decisão do usuário, mesmo que passe.

## Terceira rodada, pedida pelo usuário (escrita antes de rodar, 30/12/2026)

A regra acima dizia que não haveria terceira rodada. O usuário pediu para achar a causa do atraso, e o diagnóstico (`scratch/diag_*.py`) mostrou um erro de método, não falta de ajuste:

- Com a chuva dos postos e a vazão real da Foz do Chapecó, uma simulação simples acerta a hora do pico (atraso de −1 h em 48 e 72 h) e erra 43 e 44 cm. Sem a vazão futura da Foz, o atraso volta a 19 e 44 h. O que atrasa a previsão é não prever a água que chega à Foz.
- A tabela de tempos (`LAG_H`, `TP_H`) dá 72 h à água de cima da Foz e 48 h ao Chapecó e ao Várzea. Medido contra a subida da régua, o tempo é de 27 a 30 h em todas as zonas. A sombra e as versões A a F usam essa tabela: em 48 h, elas ignoram as últimas 24 h de chuva acima da Foz e toda a previsão de chuva dali.
- Acima da Foz (53 mil km²) a chuva entrava como uma zona só, e os pluviômetros das sub-bacias 70, 71 e 72 nem estavam na lista.

Versões, com os tempos **ajustados nos dados** dentro de cada treino, em duas etapas (chuva → vazão da Foz; Foz e chuva de baixo → Porto Mauá), com correção pelo último valor medido:

- **G, rio em duas etapas:** chuva já caída acima da Foz pelo ECMWF; abaixo, pelos postos como hoje.
- **H, G com postos acima da Foz:** troca a chuva já caída de cima pelos pluviômetros da ANA, onde medem.

A previsão da etapa física entra como coluna na mesma regressão da sombra, treinada desde 06/02/2024. A versão só com a física aparece como diagnóstico.

A regra de aprovação é a mesma, nas mesmas linhas, em 48 h e 72 h. Se as duas passam, fica a de menor erro médio. Limite desta rodada: o diagnóstico usou as mesmas cheias que julgam, então o ganho pode estar um pouco inflado. Por isso a cheia de dezembro de 2026, que não entrou em nada disto, será prevista **uma vez**, só com a versão escolhida, e o resultado será mostrado, bom ou ruim.

### Adendo da terceira rodada (escrito antes de ver qualquer número com os postos de cima)

G rodou primeiro, sem os postos novos: 98 e 111 cm em 48 e 72 h, atraso de 21 e 32 h. **Não passa.** A física sozinha, que era diagnóstico, atrasa 4 e 0 h na mediana, mas com cheias de −12 a +67 h, e tem mais alarme falso (82 e 179 h, contra 20 e 53 h do M1).

Entendido por que a regressão recria o atraso: ela minimiza o erro absoluto e, na dúvida, puxa a previsão para o nível atual. Misturando a física com o nível atual em 75%, 50% e 25%, o atraso em 48 h vai de 4 para 22, 44 e 48 h. Uma versão a mais, com regra fixa, sem ajuste:

- **I, por regime:** a física de H quando o rio está ou deve ficar alto; a sombra quando está baixo. O peso da física sobe em linha reta de 0 em 500 cm a 1 em 700 cm, pela maior entre a cota publicada e a cota prevista pela física. A mesma conta com a física de G já foi vista (100 e 117 cm, atraso de 12 e 4 h) e não passaria.

Julgadas pela mesma regra: G, H e I.

### Resultado da terceira rodada e última versão (escrito antes de rodar J)

G, H e I não passam. H empata com a sombra (96 e 108 cm; sombra 96 e 110). Trocando a chuva prevista pela **medida nos postos**, sem informar a vazão futura da Foz (`scratch/oraculo.py`), a física de H erra 76 e 81 cm com atraso mediano de 0 e −2 h. A cadeia corrigida não atrasa quando a chuva está certa; o que falta é a chuva prevista.

- **J, H com a média de ECMWF e GFS** como chuva prevista (média simples, hora a hora; só ECMWF onde o GFS falta). Motivo: a média de modelos independentes costuma errar menos que cada um. Mesma regra. É a última versão julgada nestas cheias; as próximas só ao vivo.

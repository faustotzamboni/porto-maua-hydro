# Como conduzir o Cursor neste projeto

## Antes de tudo

1. **Abra uma janela nova do Cursor com a pasta `porto_maua_hydro` como raiz** (File → Open Folder), e não `pessoal- balsa`. Isso faz o Cursor ler `AGENTS.md` e deixa de lado a regra de peça física, que está sempre ativa na pasta-mãe.
2. **Não use o chat antigo.** Chat longo acumula decisões contraditórias e o modelo passa a defender o que já fez. O plano agora mora nos arquivos, não na memória do chat.
3. **Um chat por bloco, e o Cursor roda o bloco inteiro sem parar.** Os blocos são: Fase 1 | Fases 2 e 3 | Fase 4 | Fases 5 e 6. Dentro do bloco ele só para em `RISCO:` ou se um critério de aceite falhar. Ao fim de cada um dos três primeiros blocos, mande o `STATUS.md` ao Claude antes de abrir o próximo. Ao fechar o bloco, peça para atualizar `docs/STATUS.md`, faça o commit e abra um chat novo.
4. Use o modelo mais forte do Cursor no planejamento e na revisão de cada fase. Um modelo mais barato serve para o código repetitivo.
5. Peça sempre **plano antes de código** (modo Plan/Ask) e **prova depois**: saída de comando, tabela, gráfico.

## Prompt de abertura (cole no chat novo de cada fase)

```
Leia AGENTS.md, docs/PLANO_MESTRE.md e docs/STATUS.md inteiros antes de responder.
Vamos executar somente a FASE <N> do plano mestre.
1) Resuma em até 10 linhas o objetivo da fase e o critério de aceite, com suas palavras.
2) Liste as tarefas em ordem, os arquivos que vai criar ou alterar e como vai verificar cada uma.
3) Aponte o que no plano estiver ambíguo ou parecer errado. Não decida sozinho.
Não escreva código ainda. Espere o meu OK.
```

## Prompts por fase (depois do OK no plano)

**Fase 0**
```
Execute a Fase 0. Um commit por tarefa. Antes de mover qualquer arquivo para legacy/, confirme que os testes antigos passam. Depois de mover, confirme de novo. No fim, mostre git log --oneline e a árvore de pastas.
```

**Fase 1**
```
Execute a Fase 1, tarefa por tarefa, na ordem do plano. Comece pelo coletor da ANA com cache mensal e teste com Porto Mauá em um único mês antes de baixar o histórico inteiro. Para cada série baixada, mostre: período, número de pontos, % de lacunas e passo mediano. O teste de fuso horário (tarefa 2) é obrigatório antes do QC. No fim, gere reports/inventario_dados.md.
```

**Fase 2**
```
Execute a Fase 2. Ainda não crie nenhum modelo novo. Implemente as emissões históricas com atraso de disponibilidade por fonte, os folds por ano com carência de 72 h, as métricas e os baselines. Rode a prova de sanidade descrita no plano (persistência 12 h ≈ 64/65/52 cm nas 3 janelas da auditoria) e mostre o resultado ao lado do esperado. Gere reports/scorecard.md.
```

**Fase 3**
```
Execute a Fase 3. Para cada variável, escreva um teste que falhe se ela usar qualquer dado com timestamp > t − atraso da fonte. Mostre a tabela de correlação de cada variável com ΔH por antecedência.
```

**Fase 4**
```
Execute a Fase 4, subindo a escada de modelos na ordem (M1, depois M2...). Depois de cada degrau, rode o scorecard e mostre a tabela contra os baselines. Não toque no holdout final até eu autorizar. Pare depois de cada degrau e espere o meu OK.
```

**Fases 5 e 6:** use o prompt de abertura e siga o plano.

## Fechamento de fase (cole antes de trocar de chat)

```
Antes de encerrar: 1) rode os testes e o scorecard e cole as saídas; 2) atualize docs/STATUS.md com o feito, os números (com o comando de origem), as decisões e o próximo passo; 3) liste o que ficou pendente ou incerto; 4) faça o commit.
```

## Quando o Cursor teimar

- **Não discuta por três mensagens.** Reverta (`git restore` ou `git reset` para o último commit bom) e mande um pedido mais estreito.
- Cite a regra: `Isso viola o princípio N do AGENTS.md: <texto>. Refaça respeitando isso.`
- Se ele disser que "melhorou", responda: `Mostre o scorecard fora da amostra contra persistência e tendência, na faixa 600–1000 cm.`
- Se ele mexer em teste para passar: `Reverta a mudança no teste. Explique por que o código falha.`
- Se ele começar a inventar parâmetro físico, CN, Manning ou fator de pico: `Pare. O plano usa a física só como variável (Fase 3). Volte ao plano.`
- Se o chat passar de umas 40–50 mensagens, ou ele começar a se contradizer: feche a fase como está, atualize o STATUS e abra um chat novo.

## O que mandar ao Claude nos pontos de checagem

Ao fim das fases 1, 2 e 4, e antes do lançamento: só `docs/STATUS.md` mais o relatório da fase. Pergunta sugerida:

```
Revise criticamente: o método está certo? Há vazamento de futuro, métrica enganosa ou conclusão sem suporte? O que fazer a seguir?
```

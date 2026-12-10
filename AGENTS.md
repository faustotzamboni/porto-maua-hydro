# Regras do projeto (leia antes de qualquer tarefa)

Projeto: previsão da cota do Rio Uruguai em Porto Mauá (ANA 74720000) para decidir a travessia da balsa Porto Mauá–Alba Posse. Paralisação em 800 cm, atenção em 720 cm.

O plano está em `docs/PLANO_MESTRE.md` e o estado atual em `docs/STATUS.md`. Leia os dois antes de começar. Faça só a fase e a tarefa pedidas.

## Princípios que não se negociam

1. **Nenhuma melhoria sem backtest.** Um modelo, parâmetro ou ajuste só entra se o scorecard (`python -m src.backtest.scorecard`) mostrar ganho fora da amostra contra os baselines. "Parece melhor" não conta.
2. **Baselines sempre na tabela.** Persistência (cota atual), tendência amortecida e o modelo em produção. Se o novo modelo não vence a persistência numa antecedência, diga isso explicitamente.
3. **Sem vazamento de futuro.** Em cada emissão t, use só o que estaria disponível em t, incluindo o atraso de publicação de cada fonte. Nunca use chuva observada como se fosse previsão sem rotular o resultado como "chuva perfeita (teto)".
4. **Validação por blocos de tempo.** Nunca use divisão aleatória de linhas. Use folds por ano hidrológico com carência de 72 h nas bordas, e um holdout final com os 12 meses mais recentes.
5. **Probabilidade tem de ser calibrada.** Toda probabilidade publicada precisa de diagrama de confiabilidade e de cobertura do intervalo P10–P90 (alvo 75–85%) medidos no backtest.
6. **Dado bruto é imutável.** `data/raw/` só recebe o que a fonte devolveu. Limpeza, QC e preenchimento vão para `data/processed/` com flag de origem. Nunca grave valor derivado em arquivo bruto.
7. **Não altere testes para passar.** Se um teste falha, corrija o código ou explique por que o teste está errado e peça aprovação.
8. **Números com fonte.** Qualquer número em relatório ou commit precisa dizer de onde veio: comando, arquivo ou período.

## Forma de trabalhar

- Antes de codar, escreva um plano curto: arquivos que vai tocar, como vai verificar e o critério de aceite da tarefa.
- Passos pequenos. Faça um commit por passo verificado, com mensagem que diga o que mudou e o número que comprova.
- Ao fim de cada tarefa, atualize `docs/STATUS.md`: o que foi feito, os números, as decisões tomadas e o próximo passo.
- Se a tarefa exigir mudar uma decisão do plano, pare e pergunte. Não siga por conta própria.
- Python 3.11+. pandas, numpy, pyarrow, lightgbm e scikit-learn são permitidos. Use parquet para séries.
- **Custo zero.** Nenhum serviço pago sem o usuário pedir. O PC dele fica desligado a maior parte do tempo, e ele abre o projeto sem horário certo. O que precisa rodar sozinho vai para o GitHub Actions com estas regras:
 - `ubuntu-latest`. O repositório é público, e os minutos do runner padrão em repositório público não são cobrados (decisão do usuário, 09/12/2026). A previsão roda de hora em hora, num minuto quebrado, porque o GitHub atrasa e pula disparos agendados. O arquivamento segue a cada 3 h, com execuções extras em horário fixo quando uma rodada de previsão teria menos de duas chances de ser arquivada;
 - job enxuto, só com as dependências da coleta e com cache;
 - cada execução recupera o que faltou desde a última que deu certo.
 Se o repositório voltar a ser privado, volte à rodada de 3 h, mantenha o consumo abaixo de metade da cota grátis e registre o consumo no STATUS.md.
- O modelo antigo (SCS + Muskingum + curva-chave calibrada) está congelado em `legacy/` como baseline. Não o recalibre.

## Autonomia: quando agir sozinho e quando parar

O usuário não lê os comandos, e cada pergunta custa a atenção dele. Decida sozinho quase tudo. Pergunte só quando o erro não tiver volta.

**Teste antes de perguntar.** Só pergunte se a ação cair em pelo menos um destes casos:
1. **Perda sem volta:** apaga ou sobrescreve algo que não está no git e não pode ser recriado rodando um comando de novo. Exemplos: `data/archive/`, que guarda previsões que a fonte não devolve depois, e edições do usuário ainda não commitadas.
2. **Efeito fora do PC:** publica algo (Netlify, Telegram, e-mail), gasta dinheiro, cria, apaga ou torna público um repositório, reescreve histórico já enviado (`push --force`, `rebase` de branch publicada), ou lê, grava ou exibe segredos (`.env`, tokens).
3. **Muda o plano:** altera uma decisão do PLANO_MESTRE, um critério de aceite, um princípio deste arquivo ou um teste existente.
4. **Fora da pasta:** altera arquivos fora de `porto_maua_hydro/`.

**Todo o resto você decide e faz.** Isso inclui:
- apagar o que dá para recriar: cache, respostas vazias ou "sem dados", saídas de script, pastas temporárias. Deixe o motivo no commit ou no STATUS;
- escolher nomes, pastas, formatos, organização, parâmetros de coleta e bibliotecas permitidas;
- refazer uma coleta, corrigir um bug, desfazer um commit seu que ainda não foi enviado;
- `git add`, `commit`, `tag`, `branch` e `push` normal. Ao fim de cada bloco, ou antes de parar para revisão, faça `push` e confira que `git log origin/main..HEAD` está vazio: o que não foi enviado não roda no Actions.

Na dúvida entre opções, escolha a mais simples e reversível, anote uma linha no STATUS.md ("Decidi X porque Y") e siga.

Quando a decisão só aplica uma regra que o usuário já deu (por exemplo, um gatilho ou um limiar registrado no STATUS.md), decida sozinho e só avise. Não pergunte de novo.

**Não trave esperando resposta.** Se uma ação cair no teste acima, não a faça. Siga com o resto do bloco e junte as perguntas `RISCO:` numa mensagem só, no fim. Pergunte no meio só se nada mais puder avançar sem a resposta.

## Como fazer perguntas ao usuário

O usuário não acompanha o código linha a linha. Toda pergunta tem de ser respondível sem ler o resto do chat.
- Comece com 1 ou 2 frases de contexto, em linguagem simples: o que estava fazendo e por que precisa da decisão.
- Em cada opção, diga o que acontece na prática se ela for escolhida, e o que dá para desfazer depois.
- Marque uma opção como **(Recomendado)**, coloque-a primeiro e diga o porquê em uma frase.
- Não pergunte o que este arquivo já responde, nem confirme de novo algo que o usuário já aprovou. Mudanças do usuário ou do Claude em `AGENTS.md` e `docs/` são legítimas: faça um commit separado com elas e siga.

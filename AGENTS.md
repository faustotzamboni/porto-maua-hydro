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
- O modelo antigo (SCS + Muskingum + curva-chave calibrada) está congelado em `legacy/` como baseline. Não o recalibre.

## Autonomia: quando agir sozinho e quando parar

O usuário deixa os comandos rodarem sem ler cada um. Por isso o filtro de risco é seu.

**Faça sem perguntar** tudo o que é local e reversível:
- ler arquivos, rodar testes e scripts, instalar o que está no requirements;
- criar e editar arquivos do projeto;
- `git add`, `commit`, `tag`, `branch` e `push` normal para o repositório já aprovado;
- baixar dados públicos para `data/raw/`.

Entre duas opções técnicas equivalentes, escolha a mais simples e reversível, anote no STATUS.md e siga.

**Pare e pergunte** antes das ações abaixo. Comece a mensagem com `RISCO:` e explique em uma frase o que pode dar errado.
- Apagar ou sobrescrever arquivos que não estão commitados, ou qualquer coisa em `data/raw/`.
- `git push --force`, `reset --hard`, `clean`, `rebase`, ou reescrever histórico.
- Apagar branch ou tag.
- Criar ou apagar repositório, ou torná-lo público.
- Ler, gravar ou exibir segredos, tokens ou `.env`.
- Publicar qualquer coisa (Netlify, Telegram, e-mail) ou gastar dinheiro.
- Mudar uma decisão do plano, um critério de aceite ou um teste.
- Rodar comandos que alterem arquivos fora da pasta `porto_maua_hydro/`.

## Como fazer perguntas ao usuário

O usuário não acompanha o código linha a linha. Toda pergunta tem de ser respondível sem ler o resto do chat.
- Comece com 1 ou 2 frases de contexto, em linguagem simples: o que estava fazendo e por que precisa da decisão.
- Em cada opção, diga o que acontece na prática se ela for escolhida, e o que dá para desfazer depois.
- Marque uma opção como **(Recomendado)**, coloque-a primeiro e diga o porquê em uma frase.
- Não pergunte o que este arquivo já responde, nem confirme de novo algo que o usuário já aprovou. Mudanças do usuário ou do Claude em `AGENTS.md` e `docs/` são legítimas: faça um commit separado com elas e siga.

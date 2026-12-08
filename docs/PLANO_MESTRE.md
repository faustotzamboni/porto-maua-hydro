# Plano mestre: previsão de cota em Porto Mauá

Versão 1. Escrito em 06/12/2026, a partir da auditoria do modelo atual (ver `docs/STATUS.md` e `scripts/audit_2026_12/`).

## 1. Big picture: estamos no caminho certo?

O objetivo está certo e a disciplina com a origem dos dados é um ativo. O caminho técnico estava errado.

**O que estava errado:**
- Tentamos montar do zero um modelo "físico" de chuva-vazão e propagação: SCS, hidrograma triangular, Muskingum-Cunge e curva-chave otimizada.
- Os parâmetros foram ajustados numa única cheia, sem medições de vazão e com metade da bacia incremental faltando.
- As probabilidades vinham só do espalhamento da chuva, que quase não mexe no resultado.

**Resultado medido no hindcast de 3 cheias:**
- Em 12 h, o modelo erra mais que "a cota fica igual".
- Em 48–72 h, ele erra de 1,3 a 2 m.
- Todos os "100%" eram ilusão de certeza.

**Para onde ir:**
- O que funciona em previsão operacional de curto prazo num posto com bons dados a montante é um **modelo híbrido orientado a dados**, julgado por backtest rigoroso.
- A física entra como *variável explicativa*, por exemplo a vazão da Foz propagada até Porto Mauá, e não como motor com 15 parâmetros chutados.
- A estatística ou o ML aprende o resto com anos de histórico.
- A incerteza vem do erro real medido, não de suposição.

**O que a ferramenta entrega:**
- **O centro é a previsão da cota**, hora a hora até 72 h, com uma mediana e uma faixa (P10–P90). A operação usa a régua: paralisa em 800 cm.
- **A probabilidade é derivada da mesma previsão, não é outro modelo.** P(cota ≥ 800) sai da faixa de erro em torno da mediana. Exemplo: mediana de 780 cm em 24 h, com erro típico de ±60 cm, dá ~35–40% de chance de passar de 800. O número 780 sozinho diria "opera", com uma certeza falsa.
- O painel mostra as duas coisas: a cota prevista com a faixa e, logo abaixo, a chance de paralisação por hora, com a melhor janela de travessia destacada.
- O treino e a avaliação dão peso maior à faixa de 600–1000 cm, onde o erro muda a decisão. Errar 50 cm com o rio em 400 cm não muda nada; errar 50 cm perto de 800 muda tudo.

**O que torna a ferramenta digna de autoridade pública:** não é sofisticação. São quatro coisas:
1. **Precisão provada**, com um scorecard público contra a persistência e contra a previsão oficial do SGB.
2. **Confiabilidade operacional:** roda toda hora, avisa quando falta dado e nunca falha em silêncio.
3. **Comunicação clara da incerteza.**
4. **Transparência do método.**

## 2. O que a física do rio diz sobre o que é possível

Tempos de viagem medidos na cheia de mai/2024. Na fase 1, eles serão remedidos por faixa de vazão no histórico longo.

| Fonte do sinal | Atraso até Porto Mauá | Implicação |
|---|---|---|
| Alto Uruguai, ANA 74500000, telemétrica e **não usada hoje** | ~6–10 h (a medir) | Domina a previsão de 0–10 h |
| Itapiranga, 74329000 | ~12–14 h | Domina a previsão de até ~14 h |
| Defluência da UHE Foz do Chapecó (ONS) | ~24–25 h | A água das próximas 24 h já foi solta |
| Defluência da UHE Itá (ONS) | ~36 h | Estende o "já conhecido" até ~36 h |
| Chuva já caída nos afluentes (Chapecó, Várzea, Guarita, Turvo, Peperi-Guaçu e afluentes argentinos) | 1–4 dias | Foi a origem da cheia de set/2026, em que a Foz não explicou nada |
| Chuva ainda não caída (previsão ECMWF/GFS) | — | Domina depois de ~36–48 h. É inerentemente probabilística |

Hipóteses de precisão, a confirmar no backtest, para a faixa de 600–1000 cm:
- 0–12 h: MAE de 10–30 cm.
- 24 h: MAE de 30–60 cm.
- 48 h: MAE de 80–150 cm.
- 72 h: faixa larga, mas probabilidade útil.

Promessas além disso seriam desonestas.

## 3. Fases

Cada fase tem objetivo, tarefas, entregável e critério de aceite. Uma fase só começa quando a anterior passou no critério. Ao fim de cada fase, atualize `docs/STATUS.md` e abra um chat novo para a próxima.

---

### Fase 0: Recomeço limpo (1 sessão)

**Objetivo:** base versionada, com o modelo antigo congelado como baseline.

Tarefas:
1. Iniciar o git dentro de `porto_maua_hydro/` com `.gitignore` (`__pycache__/`, `.venv/`, `dist/*.png` e dados grandes, se necessário). Fazer o commit do estado atual e criar a tag `v0-legacy`.
2. Mover `forecast.py`, `src/models/hydrology_physics.py` e os scripts de calibração para `legacy/`, mantendo-os executáveis. Do modelo antigo, **só a função de propagação Muskingum da Foz** será reutilizada, como variável, na fase 3.
3. Criar a estrutura nova:
   ```
   src/ingest/     coletores (ANA, ONS, chuva), com cache e retry
   src/qc/         controle de qualidade e flags
   src/features/   construção de variáveis com controle de disponibilidade no tempo
   src/backtest/   emissões históricas, métricas e scorecard
   src/models/     baselines e modelos novos
   src/product/    JSON de saída, painel e alertas
   data/raw/ data/processed/ data/archive/   (archive = previsões de chuva gravadas ao vivo)
   ```
4. Criar o repositório no GitHub (privado), fazer o push e configurar os segredos. A Action de hora em hora só volta a rodar quando houver modelo aprovado. Até lá, rodar só a coleta e o arquivamento (ver fase 1, tarefa 6).

Aceite: `git log` mostra a tag `v0-legacy`, os testes antigos passam e a estrutura nova existe.

---

### Fase 1: Banco de dados histórico (o maior ganho do projeto)

**Objetivo:** de ~45 dias de régua para 7 anos ou mais de séries horárias limpas. Sem isso, nenhum modelo pode ser treinado nem julgado.

Fontes e séries:

| Série | Fonte | Desde | Uso |
|---|---|---|---|
| Cota de Porto Mauá, 74720000 | ANA telemetria (legado `DadosHidrometeorologicos`, consultas mensais) | 2018-12 | Alvo |
| Cota e vazão de Porto Mauá (consistidas, medições de descarga, curva-chave) | HidroWeb, séries históricas | 2019 | Conferência do alvo e conversão cota/vazão |
| Alto Uruguai 74500000, Itapiranga 74329000, Iraí 74100000, Foz do Chapecó Jusante 74050000, Barra do Chapecó Aux. 73960000 | ANA telemetria | 1992–2016 | Sinais a montante |
| Porto Lucena 74800000 | ANA telemetria | 2004 | QC (coerência a jusante) |
| Vazões defluente e afluente e nível: Foz do Chapecó, Itá, Machadinho, Barra Grande e Campos Novos | ONS dados abertos, horário (`DADOS_HIDROLOGICOS_HO_AAAA_MM.csv`) | ~2010+ | Contorno de montante e estado da cascata |
| Chuva horária observada, em grade sobre polígonos de sub-bacia | Open-Meteo Archive (ERA5/ERA5-Land), várias coordenadas numa chamada | 2016+ | Chuva antecedente |
| Pluviômetros telemétricos da ANA na bacia | ANA telemetria | variável | Correção e conferência da grade |
| Umidade do solo (ERA5-Land, camadas 0–7 e 7–28 cm) | Open-Meteo Archive | 2016+ | Condição antecedente (substitui o "CN AMC") |
| Previsões de chuva arquivadas (determinísticas) | Open-Meteo Historical Forecast API / Previous Runs | ~2022+ | Hindcast honesto com previsão real |
| Cotas de alerta e de inundação de Porto Mauá e previsões oficiais | Boletins SGB SAH Uruguai | — | Limiares públicos e benchmark |
| Datas reais de paralisação da balsa | Operador, prefeitura, redes sociais, imprensa e registro próprio | — | **Verdade de campo da decisão** |

Polígonos das sub-bacias: HydroBASINS (nível 7–8) ou as ottobacias da ANA. Cobrir **toda** a área incremental entre a Foz (53.000 km²) e Porto Mauá (90.700 km²), inclusive o lado argentino. A chuva de cada sub-bacia é a média ponderada dos pontos de grade de 0,1–0,25° que caem dentro do polígono.

Tarefas:
1. Coletores com cache local por mês, retry com espera crescente, User-Agent genérico e intervalo entre chamadas. O serviço legado da ANA teve descontinuação anunciada: pedir credencial do HidroWebService (hidro@ana.gov.br) e deixar o coletor pronto para as duas rotas.
2. **Fuso horário:** confirmar o fuso de cada fonte (ANA legado, ONS e Open-Meteo com `timezone=America/Sao_Paulo`) com um teste empírico: correlação cruzada de eventos conhecidos entre Itapiranga e Porto Mauá, e entre a Foz e Itapiranga. Converter tudo para UTC internamente.
3. QC com flags e sem apagar nada:
   - picos isolados;
   - valores fora da faixa física;
   - trechos parados (mesmo valor por mais de 12 h);
   - degraus de datum;
   - lacunas.
   Preencher só lacunas curtas (≤ 2 h), por interpolação linear, com flag.
4. Remedir os atrasos a montante → Porto Mauá **por faixa de vazão** (a celeridade muda com a cota), com correlação cruzada em janelas móveis.
5. Relatório de inventário (`reports/inventario_dados.md`): cobertura por série e ano, % de lacunas, número de eventos acima de 720 e 800 cm, e duração e pico de cada evento.
6. **Começar hoje a arquivar a previsão ao vivo:** a cada 3 h, gravar em `data/archive/` o ensemble bruto do ECMWF, e de outros modelos se houver, para as sub-bacias. Sem esse arquivo não existe hindcast honesto com ensemble no futuro.

Aceite:
- Todas as séries da tabela baixadas (ou documentado por que não).
- Inventário gerado.
- Pelo menos 15 eventos acima de 800 cm com dados de Porto Mauá, de Itapiranga ou Alto Uruguai e da Foz completos.

Armadilha: não interpolar subidas para "completar" o evento. Lacuna em subida é dado faltante.

---

### Fase 2: O juiz (backtest e baselines) antes de qualquer modelo novo

**Objetivo:** uma régua imparcial que diga, para qualquer método, quanto ele erra e se a probabilidade é confiável.

Desenho:
- **Emissões:** de hora em hora, ao longo de todo o histórico.
- **Antecedências:** 1, 3, 6, 12, 18, 24, 36, 48, 60 e 72 h.
- **Disponibilidade:** cada fonte tem atraso de publicação configurável. Na emissão t, a ANA só tem dados até t − atraso_ANA, e o mesmo vale para o ONS. Medir o atraso real nos logs ao vivo.
- **Validação:**
  - folds por ano hidrológico (deixa-um-ano-de-fora), com carência de 72 h;
  - holdout final com os 12 meses mais recentes, intocado até a fase 4 terminar;
  - a cheia de mai/2024 fica num fold próprio e é relatada à parte, porque é extrema.
- **Estratos de relatório:**
  - todo o período;
  - faixa de decisão (obs ou previsão entre 600 e 1000 cm);
  - subida × descida;
  - por evento.
  O período calmo infla qualquer métrica, por isso o número que importa é o da faixa de decisão.

Métricas:
- Determinísticas: MAE, viés e RMSE por antecedência; erro e atraso de pico por evento.
- Probabilísticas: CRPS, pinball loss por quantil e cobertura de P10–P90 e de P5–P95.
- Decisão (limiares de 800 e 720 cm):
  - Brier e Brier Skill Score contra climatologia e persistência;
  - diagrama de confiabilidade;
  - taxa de acerto e de falso alarme;
  - antecedência média do primeiro aviso de cruzamento.
- Custo da decisão: tabela de "viagem perdida" × "viagem adiada à toa", com pesos configuráveis.

Baselines obrigatórios:
1. Persistência.
2. Tendência das últimas 6 h, amortecida (meia-vida de 12 h).
3. Propagação simples da Foz: variação da cota pela vazão da Foz defasada.
4. Modelo legado (quando viável rodar no histórico).
5. Previsão oficial do SGB, quando houver boletins arquivados.

Aceite:
- `python -m src.backtest.scorecard` gera `reports/scorecard.md` com tabelas e gráficos de confiabilidade.
- Prova de sanidade: nas janelas mai/2024, set/2026 e out–nov/2026, emitindo a cada 3 h, a persistência deve dar MAE em 12 h de ≈ 64 / 65 / 52 cm. São os números da auditoria, ver `scripts/audit_2026_12/`. Divergência grande indica bug de alinhamento de tempo.

---

### Fase 3: Variáveis (a física vira feature)

Todas calculadas só com dados disponíveis na emissão. Cada variável tem um teste de "não olha o futuro".

- **Porto Mauá:** cota atual e variações em 1, 3, 6, 12 e 24 h; aceleração (variação da variação).
- **A montante:** cota atual e variações em Alto Uruguai, Itapiranga e Iraí; variações desde t − atraso.
- **Usinas:** defluência da Foz e de Itá, atual e variações em 6 e 24 h; afluência da Foz; soma da defluência da cascata.
- **"Já conhecido" da Foz:** a vazão da Foz propagada até Porto Mauá por Muskingum, reaproveitando a função do legado. Para antecedências até ~24 h, esse valor é determinado por dado já observado. Entrar como "variação esperada de vazão em Porto Mauá entre t e t+L".
- **Chuva observada por sub-bacia:** acumulados de 6, 24, 72 e 168 h, mais um índice de precipitação antecedente com decaimento diário de ~0,9.
- **Umidade do solo** ERA5-Land média por sub-bacia.
- **Chuva prevista por sub-bacia:** acumulados entre t e t+L, com média, P10, P50 e P90 do ensemble. No hindcast, usar o arquivo da Historical Forecast API, com rótulo claro. Fazer também duas rodadas extremas: "sem chuva futura" (piso) e "chuva perfeita ERA5" (teto).
- **Sazonalidade:** seno e cosseno do dia do ano.

Aceite: tabela de features gerada para todo o histórico, testes anti-vazamento passando e um relatório de importância preliminar (correlação com a variação da cota por antecedência).

---

### Fase 4: Modelos e incerteza

Alvo: variação da cota, ΔH(L) = H(t+L) − H(t). A avaliação final é sempre sobre H.

Escada de modelos. Só suba um degrau se o anterior estiver medido.
1. **M1, regressão linear por quantis, por antecedência.** É interpretável e serve de sanidade dos sinais.
2. **M2, LightGBM com perda quantílica** (q = 0,05, 0,10, 0,25, 0,50, 0,75, 0,90 e 0,95), um modelo por antecedência:
   - restrições monotônicas onde a física manda (mais subida a montante → mais subida em Porto Mauá);
   - peso maior para a faixa de 600–1000 cm e para subidas;
   - ajuste de hiperparâmetros só dentro dos folds de validação.
3. **Ensemble meteorológico:** rodar o M2 com as variáveis de chuva de cada membro do ECMWF e juntar os quantis. A incerteza meteorológica se soma à hidrológica.
4. **Calibração:**
   - ordenar os quantis para evitar cruzamento;
   - aplicar **conformal prediction** por antecedência, para garantir a cobertura;
   - tirar P(H > 800) da distribuição interpolada e conferir no diagrama de confiabilidade;
   - se a confiabilidade ficar ruim, usar calibração isotônica.
5. **Modelos de reserva** treinados sem cada fonte crítica (sem Alto Uruguai, sem Itá, sem chuva prevista), para quando uma fonte falhar ao vivo.
6. LSTM e outras redes neurais só se o M2 estagnar **e** houver dados para isso. Não é prioridade.

Aceite, medido no holdout final, na faixa de decisão:
- MAE e CRPS melhores que a persistência e que a tendência amortecida **em todas** as antecedências; onde não forem, documentar.
- Cobertura de P10–P90 entre 75% e 85%, medida na faixa conhecida na emissão: cota publicada ou mediana prevista entre 600 e 1000 cm (decisão do usuário em 08/12/2026). A cobertura na faixa que inclui a cota observada aparece ao lado. As subidas inesperadas (cota abaixo de 600 cm na emissão e rio a 800 cm ou mais depois) são contadas à parte, com a P(> 800) que o modelo deu.
- Brier Skill Score > 0 para P(> 800) em 24 h e 48 h.
- Diagrama de confiabilidade próximo da diagonal.

---

### Fase 5: Produto

1. Um **JSON de saída** por emissão, que é o contrato da API: hora da emissão, idade de cada fonte, cota atual e tendência, quantis horários de 0–72 h, P(< 800) e P(< 720) horárias, melhor janela e modelo usado (principal ou reserva).
2. **Painel estático** (Netlify ou GitHub Pages), começando por uma frase simples: "Amanhã às 10h: 85% de chance de a balsa estar operando". Depois vêm:
   - a linha do tempo colorida de P(operando);
   - o gráfico de cota com faixas P10–P90;
   - as leituras a montante agora;
   - a idade dos dados.
3. **Página de verificação pública:** scorecard ao vivo dos últimos 30 e 90 dias contra a persistência e contra o SGB. Ela é o que convence autoridade.
4. **Alertas** por Telegram (bot gratuito) quando a categoria mudar ou P(< 800) nas próximas 24 h cruzar 50%.
5. **Falha visível:** se Porto Mauá estiver sem leitura há mais de 3 h, o painel diz "dados atrasados" e não emite veredito.

---

### Fase 6: Operação, verdade de campo e credibilidade

1. **Conferir a régua da balsa:** a operação paralisa em 800 cm na régua.
   - Confirmar que essa régua é a mesma da estação ANA 74720000, com o mesmo zero. Se for outra régua no porto, medir a diferença comparando leituras simultâneas.
   - Anotar algumas paralisações reais (data, hora, leitura) para confirmar que bate com a série da ANA.
   - Verificar se existe também um limite de **águas baixas**.
2. **Log de cada execução:** entradas usadas (com hash), versão do modelo e saída, para poder reproduzir qualquer previsão publicada.
3. **Monitoramento:** a Action avisa por Telegram se falhar duas vezes seguidas.
4. **Nota técnica** de 3–5 páginas: dados, método, verificação e limitações. É o documento que se entrega à prefeitura, à Defesa Civil e ao SGB.
5. **Aproximação institucional**, só depois de **uma temporada inteira de previsões ao vivo verificadas**:
   - Prefeitura de Porto Mauá e operador da balsa: valor direto.
   - Defesa Civil RS (coordenadoria regional): usar os limiares de alerta e inundação do SGB além do da balsa.
   - SGB, equipe do SAH Uruguai: retorno técnico e possível parceria.
   - Mostrar o scorecard, não o código.
   - Sempre com o aviso: "ferramenta complementar; a referência oficial é o SGB / Defesa Civil".
6. **Expansão**, se fizer sentido: o mesmo pipeline para outros postos do Alto Uruguai (Iraí, Itapiranga, Porto Lucena, Porto Xavier). Isso multiplica o interesse público.

## 4. Enquanto o modelo novo não fica pronto (opcional e barato)

Trocar o veredito atual por um **painel de observação honesto**:
- cota atual e tendência;
- leituras agora em Alto Uruguai, Itapiranga e Foz;
- uma frase do tipo "a água que passou em Itapiranga há 2 h chega aqui por volta das 23h".

Sem probabilidade. Se quiser manter o modelo antigo no ar, aplicar só duas correções:
- manter o resíduo constante (τ infinito);
- marcar o painel como "experimental".

## 5. Pontos de checagem com o Claude (revisão de cabeça)

Ao fim das fases 1, 2 e 4, e antes do lançamento público, mandar ao Claude **só**:
- `docs/STATUS.md`;
- o relatório da fase (`reports/inventario_dados.md` ou `reports/scorecard.md`).

Não mandar código, salvo se for pedido. É barato em tokens e pega erros de método cedo.

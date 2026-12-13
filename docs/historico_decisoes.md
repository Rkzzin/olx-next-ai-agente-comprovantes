# Histórico de decisões

Como o trabalho foi conduzido, em ordem. O planejamento ficou num repositório privado de planejamento, com um ticket por decisão: a IA levantava os fatos medidos e uma recomendação, e o Rick decidia. Testes e construção só entravam depois que as decisões que os bloqueavam estavam fechadas. Os tickets completos (pergunta, fatos, respostas e resolução) podem ser mostrados se pedirem; aqui fica uma linha por ticket, sem dados da base.

Tipos: **decisão** = pergunta respondida pelo Rick com os fatos na mão; **teste** = protótipo medido antes de decidir; **tarefa** = construção ou medição, com as escolhas feitas sem perguntar listadas como vetáveis na resolução.

| # | Data | Tipo | Pergunta | O que foi decidido ou medido |
| --- | --- | --- | --- | --- |
| 3 | 10/12 | decisão | Prazo, esforço e orçamento de IA | Repo até domingo 13/12 12h (margem sobre o limite das 14h), ~22 h de trabalho, R$ 0 de IA. A escolha da IA dentro do agente ficou para depois de um teste. |
| 4 | 10/12 | tarefa | Como é a base: formatos, volumes e defeitos? | ~150 mil registros, 17 defeitos medidos; o XML quebrado sozinho perderia 1.422 registros. |
| 5 | 10/12 | decisão | Contrato do `predicoes.csv` | Colunas do CSV de treino mais `resposta_rascunho`; 7.800 linhas, com os 200 do treino à parte; resposta numa linha só. |
| 13 | 10/12 | teste | LLM (`claude -p`, Haiku) ou parser em código para ler os pedidos, em 1.000 pedidos? | Empate: 199/200 no treino nos dois e 800 de 800 decisões iguais fora dele. O parser basta; o papel da IA foi para a arquitetura. |
| 6 | 10/12 | decisão | Arquitetura: o que é código, o que é LLM e onde entra o humano | Leitura e regras em código; LLM só como reserva desligada; resposta por modelo de texto; segunda trava; humano em todo escalar e nos envios de sinal fraco. |
| 7 | 10/12 | decisão | Regras de busca: fornecedor, data, valor e precedência | Nome idêntico, depois grafia, depois nome-base exato; nome de uma palavra só procura, não envia; dia exato (±1 só com valor aproximado); 2ª via é o mesmo pagamento. |
| 8 | 10/12 | decisão | Defeitos de dados: tratar, sinalizar ou descartar? | Normalizar só a representação, nunca o conteúdo; recuperar o XML quebrado; sinalizar e manter campos ruins; descartar só linha de total e registro sem protocolo. |
| 9 | 10/12 | decisão | Como medir e quando a entrega está boa | Erro grave = envio indevido (tolerância 0); ação >= 199/200 e completo >= 192/200 no treino; checagens nos 8.000; conferência à mão fora do treino. |
| 11 | 10/12 | decisão | Estrutura do repositório, testes e README | Pastas por etapa, dois comandos (`run`, `evaluate`), só predições e relatórios no git, testes sintéticos, CI, README curto apontando para `docs/`. |
| 20 | 11/12 | teste | Desenho do código antes de construir | Esqueleto aprovado: módulos por etapa, tipos imutáveis, valores em `Decimal`; data impossível fica vazia (nunca troca dia e mês); o harness não importa o motor. |
| 15 | 11/12 | tarefa | Construir a higienização e o relatório de qualidade | 150.000 registros fecham com o relatório; XML malformado lido registro a registro; 147.208 pagamentos. |
| 16 | 11/12 | tarefa | Construir a leitura do pedido, a busca, as regras e a segunda trava | Treino: ação 200/200, completo 196/200 (4 por limite dos dados), 0 envio indevido. |
| 17 | 11/12 | tarefa | Construir a resposta, as saídas e a fila de revisão | 7.800 + 200 gravados; fila de revisão com 507; a reserva LLM mudou 0 decisões em 300 pedidos. |
| 18 | 11/12 | tarefa | Construir o harness e o gate de entrega | Gate passa; a checagem de injeção achou um envio indevido da folha (55 de 8.000), corrigido. |
| 21 | 11/12 | tarefa | O agente aguenta uma base nova? | O ano 2026 escrito no código virou uma janela de 5 anos (0 decisões mudaram); cabeçalho desconhecido para o run com erro claro; 4 testes de base nova. |
| 19 | 11/12 | tarefa | Conferir à mão 50 decisões fora do treino | 50 de 50 certas; a justificativa passou a dizer "Múltiplos pagamentos" com mais de 2 candidatos. |
| 14 | 12/12 | teste | Resposta escrita pelo LLM ou pelo modelo de texto? | Modelo de texto mantido: o LLM repetiu uma frase, perdeu o motivo no escalar e no pedir, e levaria ~85 min contra ~11 s. |
| 10 | 12/12 | decisão | Como registrar o uso de IA e o custo | Ferramentas, prompts, propostas aceitas e rejeitadas e erros da IA; custo R$ 0 desembolsado, com o equivalente de API calculado. |
| 23 | 12/12 | tarefa | Escrever `uso_ia.md` e `custo.md` | Documentos escritos com os números medidos. |
| 12 | 12/12 | decisão | Apresentação: história, números e premissas de horas | 10 slides abrindo com a resposta; premissa de 10 min por pedido e R$ 50/h (Indeed, CAGED, Glassdoor), com tabela de sensibilidade. |
| 26 | 12/12 | tarefa | Roteiro dos slides e cola do Q&A | Roteiro slide a slide com fala e uma cola de perguntas com resposta e fonte. |
| 27 | 12/12 | tarefa | Revisão da apresentação por um conselho de 5 IAs | 3 erros da cola corrigidos e 15 propostas aceitas. |
| 22 | 12/12 | tarefa | Ampliar a conferência à mão | 200 de 200 certas (80 enviar, 60 escalar, 60 pedir); teto de erro de 1,5% com 95% de confiança. |
| 28 | 12/12 | tarefa | Outro modelo (ChatGPT) decide os mesmos 200 às cegas | 199 de 200 iguais; no PED-5951 (registro danificado) o agente continua escalando por decisão ativa: corrige-se na fonte. |
| 24 | 12/12 | tarefa | README final | README conferido num clone limpo; o teste num clone limpo achou e corrigiu uma falha de instalação do pytest. |
| 34 | 12/12 | tarefa | Auditoria final por 4 revisores de IA independentes (decisões, dados, docs, testes) | 0 erros nas decisões (checador próprio nas 7.800 e 45 conferidas à mão), base reconciliada registro a registro, 15 mutações das guardas graves. Corrigido: a permissão vem antes da pergunta do nome de uma palavra (PED-5060 passou de pedir para escalar), conferência da conta com dígito verificador, 7 testes novos (inclusive o controle negativo da checagem de injeção) e números desatualizados nos docs. |

## Ideias descartadas ou deixadas fora de escopo

- Perguntar ao solicitante se uma data impossível estava invertida (ideia do Rick): o defeito está no registro, que ele não conhece, e a pergunta exporia a data antes da checagem de permissão.
- Somar os pagamentos do mês quando o pedido cita só o mês (ideia do Rick): o gabarito pede `pedir_informacao` com a lista; fica como próximo passo.
- Integração real com Drive, Slack e e-mail: a base é um arquivo local.
- Interface web e aprovação em um clique: só o fluxo foi desenhado.

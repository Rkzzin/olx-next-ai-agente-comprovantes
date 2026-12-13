# Custo

Dois números diferentes: o que este exercício custou e o que o agente custaria em produção. Os preços são os públicos da Anthropic (platform.claude.com/docs/en/about-claude/pricing, lidos em 2026-12-11), em US$ por milhão de tokens. Dólar convertido pela PTAX de venda do Banco Central de 11/12/2026: R$ 5,7407.

| Modelo | Entrada | Saída | Escrita de cache (5 min / 1 h) | Leitura de cache |
| --- | --- | --- | --- | --- |
| Claude Opus 5.5 | 4,00 | 20,00 | 5,00 / 8,00 | 0,20 |
| Claude Sonnet 5.5 | 2,00 | 10,00 | 2,50 / 4,00 | 0,10 |
| Claude Haiku 5.5 | 0,10 | 0,50 | 0,125 / 0,20 | 0,01 |

A Batch API (resposta em até 24 h) cobra metade da entrada e da saída.

## 1. Custo do exercício

**Desembolso: R$ 0.** Todo o uso de IA rodou em assinaturas que já existiam, sem chave de API e sem uso extra: o Claude no plano Pro e o ChatGPT (GPT-5.6 Sol, modo Ultra, só no double check externo) no plano do Rick (ver [`uso_ia.md`](uso_ia.md)). A fração da assinatura e as horas de trabalho não entram aqui.

Se o mesmo uso fosse pago por API, pelos tokens medidos:

| Uso | Medido | Equivalente de API |
| --- | --- | --- |
| Desenvolvimento (Hermes Agent, Opus 5.5 e um pouco de Sonnet 5.5) | 30 sessões de 10 a 12/12 (19 de trabalho e 11 subagentes da revisão da apresentação), 1.125 chamadas | US$ 83,09 a 97,66 (R$ 477 a 561) |
| Teste de extração pelo LLM (1.000 pedidos, Haiku) | 21 chamadas | US$ 0,129 |
| Teste de resposta pelo LLM (60 pedidos, Haiku) | 1 chamada | US$ 0,005 |
| Reserva de extração ligada (300 pedidos, Haiku) | 6 chamadas | US$ 0,010 |
| Double check externo (ChatGPT, GPT-5.6 Sol no modo Ultra, 200 pedidos) | 1 conversa | não medido: a interface não mostra tokens |
| **Total** (sem o ChatGPT) | | **US$ ~83 a 98 (R$ ~478 a 561)** |

Como foi medido:
- Desenvolvimento: tokens por sessão e modelo gravados pelo Hermes Agent no banco local (`~/.hermes/state.db`, tabela `session_model_usage`), lido em 2026-12-12 às 15h33 pelo `scripts/custo_dev.py` do repositório de planejamento; o que veio depois desse horário (revisão final, auditoria e entrega) não entra. Opus 5.5: 1,26 milhão de tokens de saída, 166,6 milhões de leitura de cache, 4,81 milhões de escrita de cache e quase nenhuma entrada sem cache. A faixa existe porque a escrita de cache tem dois preços (5 min ou 1 h) e o registro não separa as duas. A leitura de cache é a maior parte: cada chamada relê o contexto inteiro da conversa.
- Testes: `total_cost_usd` devolvido pelo `claude -p --output-format json`, que já é o equivalente de API. Conferência no teste de extração: os tokens dele pelo preço do Haiku 5.5 (escrita de cache de 1 h) dão US$ 0,1294, o mesmo valor.

## 2. Custo em produção

Premissa de volume: **8.000 pedidos por mês**. A base do case cobre de 02 a 27/11/2026, 20 dias úteis, cerca de 400 pedidos por dia (máximo 443). Como a base é fictícia, o volume é premissa, não medida.

| Cenário | LLM por mês | Tempo por rodada de 8.000 | Origem do número |
| --- | --- | --- | --- |
| **Entregue**: parser e regras em código, resposta por modelo de texto | **US$ 0** | ~11 s (leitura e higienização da base, 8.000 decisões e textos) | medido em 2026-12-11, notebook i7 de 4 núcleos |
| Entregue com a reserva de extração ligada (`--llm-fallback`, ~300 pedidos) | ~US$ 0,01 | +43 s | medido: US$ 0,00988 nos 300 |
| LLM extraindo os campos de todos os pedidos (testado e rejeitado) | ~US$ 0,63 (Batch: ~0,31) | ~1 h em série | estimativa, ver abaixo |
| LLM redigindo todas as respostas (testado e rejeitado) | ~US$ 0,69 (Batch: ~0,35) | ~85 min em série | regra de três dos 60 pedidos medidos |

Leitura:
- O agente entregue não chama LLM, então o custo de máquina é desprezível e ele pode rodar em tempo real, pedido a pedido. A Batch API só faria sentido se um LLM fosse ligado, e aí a resposta deixaria de ser imediata.
- Os dois cenários com LLM foram rejeitados pelo resultado, não pelo preço: na extração o Haiku empatou com o parser (1.000 de 1.000 campos iguais), e na resposta perdeu informação no escalar e no pedir. Detalhe em [`uso_ia.md`](uso_ia.md).
- Estimativa da extração pelo LLM: no teste de 1.000 pedidos, cada chamada levava ~28 mil tokens de contexto do próprio Claude Code, que uma API direta não teria. Sem esse contexto ficam a saída (140.104 tokens por 1.000 pedidos, raciocínio incluído) e a entrada dos pedidos (~3.900 tokens por lote de 50, a diferença medida entre uma chamada de 3 e uma de 50 pedidos): US$ ~0,078 por 1.000, ~US$ 0,63 por 8.000. Com o contexto do Claude Code, como foi medido: US$ 1,03 por 8.000.
- Plano Pro, só como referência de cota: o teste de extração de 1.000 pedidos consumiu 2 pontos da janela de 5 h (de 29% para 31%, lido no `/usage`); nos outros testes a cota não foi lida.
- Modelo local não foi testado: a máquina de desenvolvimento não tem CUDA, e o agente entregue não precisa de modelo. Infraestrutura (servidor, armazenamento, integração com Drive, Slack e e-mail) não foi estimada.
- O custo que pesa em produção é humano, não de máquina: por mês, ~2.000 escalar e ~2.000 pedir_informacao (estes voltam ao solicitante), mais ~500 enviar com sinal fraco na fila de revisão. Premissas de horas da apresentação: 10 min por pedido tratado à mão hoje e R$ 50 por hora (Indeed, CAGED e Glassdoor).

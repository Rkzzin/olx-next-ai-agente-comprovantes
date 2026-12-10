# Agente de comprovantes

Atendimento de pedidos de comprovante de pagamento feitos ao financeiro pelas áreas internas.

## Language

**Base limpa**:
Comprovantes e pedidos já normalizados num esquema único, com as flags dos defeitos de cada registro, recriada do zero em toda rodada. É saída para auditoria, nunca fonte.
_Avoid_: base tratada, dataset limpo

**Sinal fraco**:
Indício de que um enviar pode estar errado mesmo passando nas regras: nome do fornecedor com erro de grafia ou parcial, valor aproximado, CC padrão usado no lugar do CC do comprovante, favorecido diferente do cadastro.
_Avoid_: baixa confiança

**Fila de revisão**:
Os enviar com sinal fraco, que em produção só saem depois da aprovação de um humano do financeiro.
_Avoid_: fila de aprovação

**Segunda trava**:
Verificação independente de cada enviar contra a política, feita antes de gravar; na falha, o pedido vira escalar.
_Avoid_: validador, guard

**Reserva de extração**:
Uso do LLM só para ler um pedido em que o parser não achou fornecedor nem folha; o resultado passa pelas mesmas regras de matching.
_Avoid_: fallback de IA

**Erro grave**:
Enviar um comprovante quando a ação certa não era enviar, ou enviar o comprovante de outro pagamento.
_Avoid_: erro crítico

**Erro seguro**:
Escalar ou pedir informação quando a ação certa era enviar; custa tempo de um humano, não expõe nada.

**Acerto no treino**:
Acerto medido nos 200 pedidos com gabarito, que também serviram para escrever as regras; não é estimativa do acerto nos 7.800.
_Avoid_: acurácia esperada

**Acerto completo**:
Ação, protocolo, arquivo e lista de protocolos iguais ao gabarito, em contraste com o acerto só de ação.

**Divergência intencional**:
Decisão que difere do gabarito de propósito, por segurança, registrada com o motivo.

**Amostra conferida**:
Decisões sorteadas entre os 7.800 sem gabarito e conferidas à mão.

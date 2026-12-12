# Prompt do double check externo (ChatGPT)

Enviado ao ChatGPT em 2026-12-12 junto com o `base_candidato.zip` original (sem ajuste) e a lista dos 200 ids conferidos à mão (`pedidos_para_decidir.txt`). Nenhuma decisão do agente ou do Rick foi junto. Resultado e o que fizemos com ele: [`../uso_ia.md`](../uso_ia.md).

---

## Instruções

Você vai fazer o papel de um agente que atende pedidos de comprovante de pagamento do time financeiro. Todos os dados são fictícios.

## Arquivos

- `base_candidato.zip`: a base completa, exatamente como foi entregue no case, sem nenhum ajuste. Dentro dela:
  - `README.md`: descrição da base.
  - `politica_atendimento.md`: as regras que você deve seguir.
  - `centros_de_custo.xlsx`: centros de custo, fornecedores e solicitantes.
  - `dicionario_layouts.md`: formato dos arquivos de comprovantes.
  - `comprovantes/`: 175 arquivos (XML, TXT e XLSX) com os pagamentos.
  - `pedidos/`: os pedidos, que chegam por CSV, Slack (JSON) e e-mail (.eml).
  - `treino/respostas_treino.csv`: respostas corretas de 200 outros pedidos, que servem de exemplo do formato e do critério.
- `pedidos_para_decidir.txt`: os 200 pedidos (um id por linha) que você deve decidir.

## Tarefa

Para cada um dos 200 pedidos de `pedidos_para_decidir.txt`, decida uma ação, seguindo `politica_atendimento.md`:

- `enviar`: o pedido identifica um pagamento e o solicitante pode recebê-lo;
- `pedir_informacao`: falta informação para identificar o pagamento;
- `escalar`: o caso vai para um humano do financeiro.

Como trabalhar:

1. Leia o README, a política, o dicionário de layouts e o exemplo de treino antes de começar.
2. Leia todos os arquivos de comprovantes e de pedidos com código Python, não por amostragem. Os dados têm defeitos de qualidade (formatos diferentes, nomes grafados de jeitos diferentes, campos faltando, registros repetidos, entre outros): identifique e trate você mesmo.
3. Decida cada pedido aplicando a política. Não pule nenhum: são 200 linhas na saída.
4. Quando estiver em dúvida num pedido, decida mesmo assim e anote o id e o motivo da dúvida.

## Saída

1. `decisoes_chatgpt.csv`, UTF-8, com exatamente estas colunas e 200 linhas:

   `id_pedido,acao,protocolo,arquivo,justificativa`

   - `acao`: `enviar`, `pedir_informacao` ou `escalar`.
   - `protocolo` e `arquivo`: o pagamento identificado, no mesmo padrão de `treino/respostas_treino.csv` (vários protocolos separados por ` | `; vazio quando não houver).
   - `justificativa`: uma frase curta com o motivo.

2. `notas.md`, curto: os defeitos de dados que você encontrou e como tratou, e a lista dos pedidos em que ficou em dúvida, com o motivo.

Gere os dois arquivos para download.

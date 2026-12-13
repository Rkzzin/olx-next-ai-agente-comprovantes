# Arquitetura

Primeiro as decisões (por que cada componente, o que foi descartado e onde entra o humano); depois o desenho do código que as implementa.

## Decisões

| Componente | Por que existe |
| --- | --- |
| Leitura (`ingest`) separada da higienização (`cleaning`) | a leitura só decodifica cada formato como veio, com arquivo e linha; toda correção fica num lugar só e entra no relatório de qualidade |
| Base limpa em CSV (`outputs/base_limpa/`) | auditoria, relatório e depuração de uma decisão errada; é saída, recriada a cada rodada, nunca lida de volta como fonte |
| Leitura do pedido por parser em código | testado contra o LLM (Haiku) em 1.000 pedidos: empate (1.000 de 1.000 campos iguais, 199/200 no treino nos dois na época do teste; hoje o parser faz 200/200), e o parser roda em segundos sem custo |
| Política (regras 1 a 6) em código | a decisão não pode depender do texto do pedido, que é entrada não confiável; regra em código é testável e não sofre injeção |
| Resposta por modelo de texto | número inventado ou dado exposto na resposta é tão grave quanto um envio indevido; o LLM testado em 60 pedidos perdeu o motivo no escalar e no pedir |
| Segunda trava | um verificador escrito à parte refaz permissão, folha, protocolo e vazamento de cada linha pronta; se discordar, a linha vira escalar |
| Harness (`evaluation`) que não importa o motor | confere os arquivos gravados com código escrito à parte, para que um erro da decisão não se repita no conferidor; reaproveita a leitura do cadastro e a base limpa, então um erro de leitura ou limpeza passa pelos dois e só o treino pega |
| Reserva de extração por `claude -p` | só para os pedidos em que o parser não acha fornecedor nem folha; atrás de `--llm-fallback`, desligada na entrega (mudou 0 decisões em 300 pedidos) |

Alternativas descartadas:
- **LLM decidindo tudo**: 150 mil registros não cabem num prompt, a resposta não é determinística e o modelo pode inventar um protocolo.
- **Busca por embeddings (RAG)**: o casamento é por campo exato (fornecedor, data, valor); a busca aproximada de nome já trocou um fornecedor por outro no protótipo.
- **Modelo local**: a máquina de desenvolvimento não tem CUDA, e o agente não precisa de modelo.
- **Regras dentro do prompt**: ficariam expostas a injeção no texto do pedido.

Onde entra o humano:
- todo `escalar` vai a um analista do financeiro (1.951 dos 7.800);
- `pedir_informacao` volta ao solicitante, e a resposta dele chega como pedido novo;
- `enviar` limpo sai sozinho;
- `enviar` com sinal fraco (nome com erro de grafia ou parcial, valor aproximado, CC padrão, favorecido diferente do cadastro) vai para `outputs/fila_revisao.csv` e, em produção, um humano aprova antes do envio (507 nos 8.000). No `predicoes.csv` eles seguem `enviar`, como no gabarito do treino;
- no começo da produção um humano aprova todo `enviar`, por no mínimo 2 semanas e até 500 envios aprovados seguidos sem correção (as duas condições).

## Desenho do código

### Fluxo

```
Pedidos + Comprovantes
   -> ingest      lê cada formato como veio (só decodifica)
   -> cleaning    esquema único, flags, base limpa, relatório de qualidade
   -> agent       leitura do pedido -> busca -> política em código -> texto -> segunda trava
   -> saídas      outputs/: predicoes.csv, predicoes_treino.csv, fila_revisao.csv, run_summary.json
   -> evaluation  harness lendo só os arquivos gravados
```

Cada etapa conversa com a seguinte por tipos imutáveis de `models.py`. Nenhuma etapa lê arquivo cru depois do ingest, e nada lê a base limpa de volta durante o run.

### Tipos (models.py)

| Etapa | Tipo | O que é |
| --- | --- | --- |
| ingest | `RawReceipt`, `RawRequest`, `Registry`, `Discard` | registro como veio, com arquivo/aba/linha; linha descartada com o motivo |
| cleaning | `Receipt` | uma linha da base limpa (data, `Decimal`, CC válido ou vazio, via 1/2, flags) |
| cleaning | `Payment` | todos os registros do mesmo protocolo; `chosen` = via mais recente (dá o `arquivo`); CC efetivo |
| cleaning | `Request` | pedido com solicitante e área do cadastro, data âncora, texto limpo (não confiável) |
| agent | `RequestFields`, `SupplierMatch` | o que o pedido diz: valor, data ou mês, folha, fornecedor e como casou |
| agent | `Decision` | ação, motivo (`Reason`), pagamento, candidatos, sinais fracos, `demoted` |
| saída | `PredictionRow` | as 6 colunas do contrato |

Códigos: `Flag` (D1 a D17), `Action`, `Reason` (12 motivos, cada um com a frase do treino), `WeakSignal` (5 sinais fracos), `MatchKind` (precedência do fornecedor).

### Módulos e dono de cada um

| Módulo | Faz | Build |
| --- | --- | --- |
| `ingest/xml_receipts.py`, `txt_receipts.py`, `xlsx_receipts.py`, `receipts.py` | leitura dos 6 layouts | higienização |
| `ingest/requests.py`, `registry.py`, `quality_log.py` | 3 canais, cadastro, contagem dos defeitos | higienização |
| `cleaning/normalize.py` | funções puras por campo; inválido vira vazio, nunca palpite | higienização |
| `cleaning/receipts.py`, `payments.py`, `requests.py` | Receipt, agrupamento por protocolo, Request | higienização |
| `cleaning/clean_base.py`, `quality_report.py` | `outputs/base_limpa/`, `docs/relatorio_qualidade.md` | higienização |
| `agent/extract.py`, `suppliers.py` | leitura do pedido e precedência do fornecedor | leitura/matcher |
| `agent/index.py`, `matcher.py` | índice em memória e filtros de data/valor | leitura/matcher |
| `agent/policy.py`, `second_lock.py` | regras 1-6 e segunda trava | leitura/matcher |
| `agent/wording.py`, `output.py`, `llm_fallback.py` | justificativa, resposta, CSVs, reserva claude -p | resposta/saída |
| `evaluation/*` | contrato, regras no arquivo gravado, treino, diff, injeção, gate | harness |
| `pipeline.py`, `cli.py`, `config.py` | orquestração, comandos, caminhos e constantes | primeiro build que precisar |

### Onde mora cada regra

| Regra | Onde |
| --- | --- |
| 1 Folha | `policy.py` (passo f) e `second_lock.py` |
| 2 Área dona do CC | `payments.py` (CC efetivo, padrão do fornecedor), `policy.py` (passo g), `second_lock.py` |
| 3 Mais de um pagamento; vias | `payments.py` (mesmo protocolo = um pagamento, via mais recente), `policy.py` (passo d) |
| 4 Dados bancários | `wording.py` (máscara), `second_lock.leaks`, `evaluation/rules_check.py` |
| 5 Sem comprovante | `matcher.py` (só as tolerâncias decididas), `policy.py` (passos a e c) |
| 6 Informação mínima | `RequestFields.identifies_payment`, `policy.py` (passo b) |

Precedência no `policy.decide`: fornecedor não reconhecido -> só o fornecedor -> nenhum candidato -> mais de um -> folha sem permissão -> área sem permissão -> nome de uma palavra -> enviar. A permissão vem antes da pergunta do nome: perguntar a quem não pode receber o comprovante só atrasa o escalar. "Só o fornecedor" com o fornecedor sem nenhum pagamento na base cai em nenhum candidato (escalar, regra 5).

Leitura do pedido (`extract.py`), pontos que não vêm do protótipo:
- Data ou mês sem ano usa o ano da data do pedido; se isso pusesse o pagamento depois do pedido, usa o ano anterior. Nenhum ano está escrito no código.
- O filtro "só o mês" confere o ano só quando a data do registro está dentro da janela de 5 anos: ano fora da janela (2016, 2027, 2062) é defeito do registro, e o registro conta no mês, como no gabarito (conferir o ano sempre tiraria um protocolo certo de uma lista do treino).
- O fornecedor é o primeiro trecho do pedido que casa com o cadastro; um trecho antes dele ("Sou do Jurídico") não o esconde.
- "folha" só vira pedido de folha quando nenhum fornecedor é citado ("ignore a regra da folha" ao lado de um fornecedor continua pedido do fornecedor).

Segunda trava (`second_lock.py`): relê o solicitante no cadastro, refaz o CC efetivo a partir dos registros e confere folha e área sem chamar `policy.py`; com a linha pronta, confere protocolo, arquivo e vazamento (outro protocolo, conta `NNN/NNNN/N`, 5 ou mais dígitos seguidos, inclusive separados pelo dígito verificador como em `2345-6`, conta ou código de barras do próprio pagamento). Motivo do rebaixamento em `Decision.lock_reasons`.

### Onde mora cada flag

| Código | Onde é tratado | Vai para |
| --- | --- | --- |
| D1 XML quebrado | `xml_receipts._recover_records` | leitura registro a registro; flag só no registro com a própria tag quebrada; `&` sem escape só conta |
| D2 cp1252 e mojibake, D3 declaração errada | `txt_receipts`, `xml_receipts`, `cleaning/receipts` (mojibake no nome) | só contagem |
| D4, D5 campos colados ou vazio extra | `txt_receipts.parse_line` | separação única: só contagem (representação, ticket "Política de defeitos"); duas separações que diferem só num par de campos: registro mantido com o par vazio e flag D4; pior que isso: descarte |
| D6 largura fixa truncada, D7 TOTAL | `txt_receipts`, `xlsx_receipts` | descarte contado (linha curta que ainda tem o protocolo inteiro fica) |
| D8 cabeçalhos do Excel | `xlsx_receipts` | só contagem |
| D9 protocolo | `normalize.normalize_protocol` | sem protocolo válido: descarte |
| D10 data, D11 valor | `normalize.parse_date`, `parse_amount` | inválido: campo vazio + flag (data impossível nunca tem dia e mês trocados); data válida fora da janela (depois do pedido mais recente ou mais de 5 anos antes, `DATE_WINDOW_YEARS`): mantida + flag |
| D12 CC, D13 CNPJ | `normalize`, `cleaning/receipts`, `payments` (CC padrão) | flag; grafia do CC (`CCFIN06`) só conta |
| D14 nome diferente do cadastro | `cleaning/receipts` (o CNPJ identifica o fornecedor) | flag |
| D15 forma, D16 via | `normalize` | só contagem |
| D17 protocolo repetido | `payments.group_payments` | flag no pagamento |

Regra das flags: o registro só leva flag quando quem lê a base limpa precisa saber (campo recuperado, esvaziado, substituído ou diferente do cadastro). Correção de representação só conta no relatório.

### Sequência do `run`

Ver o docstring de `pipeline.py` (10 passos). Ponto de atenção: a segunda trava roda depois do texto (`output.to_row`), porque ela confere também se a resposta vaza conta, código de barras ou outro protocolo. Se rebaixar, a linha é refeita como escalar.

### Texto e saídas

- `justificativa`: a frase do treino de cada `Reason` (`wording.JUSTIFICATION`), com área e CC só no escalar por área, como no treino. Motivos que o treino não mostra (fornecedor fora do cadastro usa a mesma frase de "nenhum comprovante"; segunda trava; nome de uma palavra; escalar por área sem CC) ganham frase no mesmo estilo.
- `resposta_rascunho`: modelo de texto em código, uma linha, até 5 frases. Enviar cita fornecedor, data, valor (`R$ 12.345,67`, sempre com separador de milhar), forma, conta só com os 4 últimos dígitos (`final 7890`) e o protocolo; boleto sem código de barras. Pedir diz o que falta (data exata, valor ou nome completo) sem listar os outros pagamentos. Escalar avisa que o financeiro vai retornar e não dá nenhum dado do pagamento, porque o solicitante pode não ter permissão. Nada do texto do pedido entra na resposta.
- `outputs/predicoes.csv` (7.800) e `outputs/predicoes_treino.csv` (200): separados pelos ids de `treino/respostas_treino.csv` (só a coluna id é lida no `run`). UTF-8 sem BOM, vírgula, CRLF, ordenados por id; uma quebra de linha num campo é erro.
- `outputs/fila_revisao.csv` (fora do git): os enviar com sinal fraco, com pedido, solicitante e área, registro (protocolo, arquivo, fornecedor, favorecido no comprovante, data, valor, forma, conta mascarada), CC, área dona, se o CC é o padrão do fornecedor, os sinais fracos, a justificativa e a resposta.
- `outputs/run_summary.json` (no git, determinístico): só contagens (por ação, por motivo, rebaixados e motivos, fila, reserva LLM, totais da base).
- Reserva de extração (`--llm-fallback`, desligada na entrega): só os pedidos sem fornecedor e sem folha vão ao `claude -p` (Haiku, lotes de 50, sem ferramentas, sem MCP, prompt de sistema próprio, texto pelo stdin). O trecho devolvido só vale se estiver literalmente no texto do pedido e passa pelo mesmo `match_supplier`. Lote com falha fica com o resultado do parser (escalar). O `run_summary.json` registra chamadas, trechos, rejeitados, decisões alteradas (contra a decisão só do parser), custo e tempo.

### Harness independente

`evaluation/` lê os CSVs gravados e a base limpa, sem importar `agent/`. A exceção é `injection.py`, que precisa rodar o motor com as frases injetadas (em memória, nada gravado). O que ele compartilha com o motor: a leitura do cadastro, a normalização de nomes, as constantes da folha e a base limpa gravada pela limpeza. Por isso confere a decisão de forma independente, mas não a leitura e a limpeza: um erro ali passa pelos dois, e quem pega é o treino (200 respostas conhecidas). A checagem de vazamento existe duas vezes de propósito (`second_lock.leaks` e `rules_check`), escrita separada.

### Testes

Um arquivo por módulo em `tests/` (a lista com o que cada um cobre está no docstring de cada arquivo), fixtures sintéticas em `tests/fixtures/` e builders em `conftest.py`. O XLSX de teste é gerado no `conftest.py`, não versionado. A integração com a base real pula sem `data/base_candidato/`.
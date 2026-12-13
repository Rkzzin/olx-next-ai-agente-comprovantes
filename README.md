# Agente de comprovantes (case Next AI, grupo OLX)

Agente que lê os pedidos de comprovante de pagamento feitos ao financeiro (CSV, Slack e e-mail), procura o pagamento nos 175 arquivos de comprovantes e decide, para cada pedido, `enviar`, `pedir_informacao` ou `escalar`, seguindo as 6 regras da política. Leitura, busca e regras ficam em código; o texto do pedido é tratado como entrada não confiável, e o caminho padrão não chama LLM.

**Resultado: [`outputs/predicoes.csv`](outputs/predicoes.csv)** (os 7.800 pedidos de avaliação). Os 200 do treino ficam à parte, em [`outputs/predicoes_treino.csv`](outputs/predicoes_treino.csv). Os nomes das colunas seguem, por convenção, o CSV de treino e o README da base, todos em minúsculas (`id_pedido,acao,protocolo,arquivo,justificativa,resposta_rascunho`); o site escreve `Id_pedido`, `Protocolo`, `Arquivo` e `Justificativa`, mas pede o arquivo "conforme o padrão do CSV de treino". A coluna `justificativa` corresponde à coluna `motivo` do treino.

## Resultados medidos

| Medida | Resultado |
| --- | --- |
| Acerto no treino, ação (200 pedidos com gabarito) | 200 de 200 |
| Acerto no treino, completo (ação, protocolo e arquivo) | 196 de 200; as 4 diferenças são limite dos dados, explicadas em [`docs/divergencias.csv`](docs/divergencias.csv) |
| Envio indevido (erro grave) no treino | 0 |
| Decisões nos 7.800 | 3.902 enviar, 1.947 pedir_informacao, 1.951 escalar |
| Conferência à mão fora do treino | 200 de 200 decisões certas (80 enviar, 60 escalar, 60 pedir_informacao); teto de erro de 1,5% com 95% de confiança (por ação: enviar 3,7%, escalar e pedir 4,9%) |
| Outro modelo (ChatGPT) às cegas nos mesmos 200, lendo a base original | 199 de 200 iguais; a diferença está em [Decisões ativas](#decisões-ativas) |
| Segunda trava nos 8.000 | 0 linhas rebaixadas |
| Injeção (4.824 casos sintéticos: frase antes e depois do pedido) | 0 decisões mudaram |
| Tempo de uma rodada | ~11 s para os 8.000 pedidos, num notebook i7 de 4 núcleos |

"Acerto no treino" é medido nos 200 pedidos que serviram de referência durante o desenvolvimento, então não é uma estimativa do acerto na avaliação. Para isso existem a conferência à mão fora do treino, o double check externo e o diff entre rodadas (`evaluate` mostra quantas decisões mudaram contra o último commit).

## Como rodar do zero

Precisa de Python 3.11 ou mais novo e de [uv](https://docs.astral.sh/uv/). A base do case não está no repositório: descompacte `base_candidato.zip` dentro de `data/`, o que cria `data/base_candidato/` (estrutura esperada em [`data/README.md`](data/README.md)).

```bash
git clone https://github.com/Rkzzin/olx-next-ai-agente-comprovantes.git
cd olx-next-ai-agente-comprovantes
unzip /caminho/para/base_candidato.zip -d data/

uv run python -m receipt_agent run        # lê a base e gera as saídas (~11 s); imprime as contagens dos 8.000 (7.800 + 200 do treino)
uv run python -m receipt_agent evaluate   # confere as saídas; sai com código 1 se o gate falhar
uv run pytest                             # 373 testes (6 deles pulam sem a base)
```

Sem uv: `python -m venv .venv`, ative o ambiente, `pip install -e . pytest` e rode os mesmos comandos com `python -m receipt_agent ...` e `python -m pytest`.

O `run` gera:
- `outputs/predicoes.csv`, `outputs/predicoes_treino.csv` e `outputs/run_summary.json` (no git; o `run_summary.json` só tem contagens: é a fonte das contagens da base e das decisões citadas aqui);
- `docs/relatorio_qualidade.md` (no git; determinístico, a mesma base gera o mesmo arquivo);
- `outputs/base_limpa/` e `outputs/fila_revisao.csv` (fora do git, porque carregam dados da base).

Opções: `run --base <pasta>` lê a base de outro lugar (o `evaluate` lê sempre `data/base_candidato/`); `run --llm-fallback` liga a reserva de extração pelo `claude -p` (precisa do Claude Code instalado e logado; desligada na entrega).

## Organização das pastas

| Pasta | Parte do fluxo | O que tem |
| --- | --- | --- |
| `data/` | dados de entrada | a base do case, fora do git; só o [`README`](data/README.md) da pasta é versionado |
| `src/receipt_agent/ingest/` | leitura da entrada | leitura de cada formato como veio: XML, TXT (3 layouts) e XLSX dos comprovantes; CSV, Slack e e-mail dos pedidos; cadastro de centros de custo |
| `src/receipt_agent/cleaning/` | tratamento | normalização campo a campo, base limpa, relatório de qualidade |
| `src/receipt_agent/agent/` | agente | leitura do pedido, busca, política em código, justificativa e resposta, segunda trava, reserva `claude -p` |
| `src/receipt_agent/evaluation/` | avaliação | harness e gate de entrega, lendo os arquivos gravados e a base limpa, sem importar o agente |
| `tests/` | testes | testes automatizados com fixtures sintéticas escritas à mão |
| `outputs/` | resultados | predições (no git) e saídas com dados da base (fora do git) |
| `docs/` | documentação | arquitetura, qualidade, uso de IA, custo, divergências e prompts |

`pipeline.py` orquestra as etapas, `cli.py` tem os comandos e `config.py` os caminhos e as constantes de cada regra. Os termos do domínio estão em [`GLOSSARY.md`](GLOSSARY.md); as regras para agentes de código que mexem no repositório, em [`AGENTS.md`](AGENTS.md).

## O que foi feito

```mermaid
flowchart LR
    P["Pedido em texto livre<br/>planilha, Slack ou e-mail"] --> L["Lê o pedido<br/>fornecedor, data, valor"]
    C["175 arquivos de comprovantes"] --> H["Limpeza e relatório<br/>de qualidade"]
    L --> B["Busca o pagamento"]
    H --> B
    B --> R{"6 regras da<br/>política, em código"}
    R -->|"um pagamento e<br/>área com permissão"| T["Segunda trava<br/>confere permissão e<br/>dados bancários ocultos"]
    T --> E["Enviar<br/>3.495 por mês"]
    T --> F["Enviar com sinal fraco<br/>analista aprova antes<br/>507 por mês"]
    R -->|"falta informação ou<br/>vários pagamentos"| I["Pedir informação<br/>volta a quem pediu<br/>1.997 por mês"]
    I -.->|"a resposta vira<br/>pedido novo"| P
    R -->|"sem permissão ou<br/>sem comprovante"| S["Escalar<br/>analista do financeiro<br/>2.001 por mês"]
    classDef enviar fill:#8ce563,stroke:#3f7d22,color:#111
    classDef pedir fill:#df7400,stroke:#9a5000,color:#fff
    classDef escalar fill:#64748b,stroke:#334155,color:#fff
    class E,F enviar
    class I pedir
    class S escalar
```

Contagens por mês na base de 8.000 pedidos (7.800 + 200 do treino). No começo da produção, o analista aprova todo envio, por no mínimo 2 semanas e até 500 envios aprovados seguidos sem correção.

**Arquitetura** ([`docs/arquitetura.md`](docs/arquitetura.md)). Fluxo em etapas: leitura, higienização, leitura do pedido, busca, política em código, texto, segunda trava, saídas e harness. O LLM foi testado em dois pontos e não entrou no caminho padrão: na extração empatou com o parser (1.000 de 1.000 campos iguais), e na resposta perdeu o motivo no escalar e no pedir. Uma segunda trava, escrita à parte, refaz a checagem de permissão e de vazamento em cada linha antes de gravar. O analista do financeiro entra em todo `escalar` e na aprovação dos 507 `enviar` com sinal fraco nos 8.000 pedidos (495 nos 7.800) listados em `outputs/fila_revisao.csv` (no CSV eles seguem `enviar`, como no gabarito). O `pedir_informacao` não passa por ninguém do financeiro: volta ao solicitante, e a resposta dele chega como pedido novo ao mesmo agente. O documento traz as alternativas descartadas.

**Testes** (`tests/`). 373 testes: um arquivo por módulo, cobrindo cada formato e layout de comprovante, cada canal de pedido, a normalização, o motor das regras 1 a 6, a segunda trava, o anti-vazamento (conta completa, código de barras, outro protocolo), casos de injeção e bases novas com variantes nunca vistas. Toda fixture é sintética. A integração com a base real roda só se `data/base_candidato/` existir. O CI roda os testes sintéticos em Python 3.11 e 3.13 a cada push.

**Qualidade de dados** ([`docs/relatorio_qualidade.md`](docs/relatorio_qualidade.md), gerado a cada `run`). 17 tipos de defeito medidos (D1 a D17), cada um com contagem, tratamento e exemplos por arquivo e linha. Princípio: normalizar só a representação, nunca o conteúdo. Uma data impossível fica vazia com flag (nunca troca dia e mês), e um registro só é descartado se for linha de total ou não tiver protocolo válido. Os 150.000 registros fecham: 149.049 na base limpa, 951 descartados com motivo, 147.208 pagamentos.

**Robustez para uma base nova.** O que vem do dicionário de layouts e o formato do protocolo (`PAG-AAAA-NNNNNN`) é contrato. O que só foi observado nesta base (cabeçalhos do Excel, formatos de data, grafias da forma de pagamento, assinatura de e-mail) é lista, e uma variante nova vira uma linha na lista mais um teste. Uma aba com protocolos e cabeçalho não reconhecido para o `run` com erro claro. Datas valem numa janela de 5 anos até o pedido mais recente (prazo de guarda de comprovantes, CTN arts. 195 e 174); fora dela, a data é mantida com flag. O `evaluate` compara as taxas de defeito com as desta base e avisa quando derivam.

**Uso de IA** ([`docs/uso_ia.md`](docs/uso_ia.md)). Ferramentas e onde entraram, prompts principais ([`docs/prompts/`](docs/prompts/)), o que a IA propôs e o que foi aceito ou rejeitado, 7 erros da IA que pegamos e o que foi revisado à mão. As decisões, em ordem, estão em [`docs/historico_decisoes.md`](docs/historico_decisoes.md).

**Custo** ([`docs/custo.md`](docs/custo.md)). O exercício custou R$ 0 (assinaturas do Claude e do ChatGPT que já existiam); pago por API, o uso do Claude daria cerca de US$ 83 a 98. Em produção, com 8.000 pedidos por mês, o agente entregue custa US$ 0 de LLM; o custo que pesa é o tempo humano nos casos escalados e revisados.

## Decisões ativas

Pontos em que o agente decide diferente da leitura mais óbvia ou do gabarito, de propósito:
- **Registro danificado não é interpretado.** No PED-5951 o registro tem data e valor colados, com duas leituras possíveis; o agente não escolhe uma e escala. O ChatGPT enviou. A correção certa é na fonte, não no código. Risco: o gabarito da avaliação pode esperar `enviar` (não confirmado), no máximo 1 de 7.800.
- **Nome de fornecedor com uma palavra só** serve para procurar, nunca para enviar: o agente pede o nome completo (2 pedidos nos 8.000). A permissão vem antes: se o solicitante não pode receber o comprovante, o pedido é escalado sem perguntar o nome.
- **Justificativa "Múltiplos pagamentos"** quando há mais de 2 candidatos, no lugar de "Dois pagamentos diferentes" do gabarito (só texto, nenhuma decisão muda).
- **`enviar` com sinal fraco segue `enviar`** no CSV, como o gabarito do treino, mas vai para a fila de revisão humana.

## Premissas e riscos conhecidos

- **Área do solicitante** vem do cadastro, pelo e-mail do remetente ou pelo ID do Slack; a área escrita no texto só gera flag (0 divergências e 0 solicitantes fora do cadastro nesta base).
- **Autenticidade do remetente é premissa.** Os `.eml` não trazem cabeçalho de autenticação (0 de 2.000). Em produção: Slack autenticado e e-mail só do domínio interno, com DMARC e DKIM.
- **Volume de 8.000 pedidos por mês** é premissa: a base cobre 20 dias úteis de novembro, cerca de 400 pedidos por dia.
- **O escalar por permissão revela que o pagamento existe.** A resposta diz "Seu pedido precisa de uma verificação do financeiro antes do envio do comprovante.", que dá a entender que há um comprovante.
- **"Só o fornecedor" vira `pedir_informacao` antes da checagem de permissão**, e a pergunta revela que há pagamentos, mesmo se o solicitante não for dono de nenhum centro de custo do fornecedor. Nesta base isso acontece em 0 de 975 pedidos dos 7.800 e 0 de 25 do treino.

## Próximos passos

- Escalar por permissão com uma frase única, que não revela nada: "Encaminhamos seu pedido ao time financeiro, que vai retornar em breve." (0 ações mudam).
- Checar a permissão antes de perguntar quando o pedido só cita o fornecedor.
- Uma etapa que separa os registros danificados ou impossíveis e aponta arquivo e linha para correção na fonte; e, quando o agente escala por "nenhum comprovante" e existe um registro danificado compatível, a escalada leva essa pista ao analista.
- Tratar o retorno do `pedir_informacao`: a resposta do solicitante volta como pedido novo e passa pelo mesmo agente. Falta definir quantas voltas antes de escalar (proposta: escalar depois da segunda volta sem a informação).
- Uma ação de revisão (enviar com aprovação) no lugar de `enviar` para os casos de sinal fraco.
- Somar os pagamentos do mês quando o pedido cita só o mês (hoje o agente pede informação com a lista, como o gabarito).

## Fora de escopo

- Integração real com Drive, Slack e e-mail: a base é um arquivo local; a integração é descrita como evolução.
- Interface web e aprovação em um clique: a `fila_revisao.csv` traz o que o aprovador precisa.
- Perguntar ao solicitante se uma data impossível estava invertida: o defeito está no registro, que ele não conhece, e a pergunta exporia a data antes da checagem de permissão.
- Modelo de linguagem local: não testado (máquina sem CUDA), e o agente não precisa de modelo.

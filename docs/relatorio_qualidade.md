# Relatório de qualidade dos dados

Gerado por `uv run python -m receipt_agent run` a partir de `data/base_candidato/` (fora do git). Não editar à mão. Exemplos citam só arquivo, aba e linha, nunca valores da base.

Princípio (ticket "Política de defeitos de dados"): normalizar só a representação, nunca o conteúdo. Um registro só é descartado quando é linha TOTAL ou não tem protocolo válido. Flag no registro (coluna `flags` da base limpa) só quando quem lê precisa saber; correção de representação só conta aqui.

## Resumo

| Item | Quantidade |
| --- | ---: |
| Arquivos de comprovantes lidos | 175 |
| Registros encontrados (lidos + descartados na leitura; sem linhas TOTAL) | 150.000 |
| Registros lidos | 149.935 |
| Registros lidos de XML malformado, registro a registro (D1) | 4.999 |
| Desses, com a própria tag quebrada (lidos em modo tolerante, marcados D1) | 8 |
| Linhas TOTAL descartadas (não são registros) | 48 |
| Registros descartados (truncados ou sem protocolo válido) | 951 |
| Registros na base limpa | 149.049 |
| Pagamentos (protocolos únicos) | 147.208 |
| Pagamentos com mais de um registro (cópia ou 2ª via) | 1.841 |
| Pagamentos sem fornecedor identificado (CNPJ e nome não batem com o cadastro) | 1.303 |
| Pagamentos sem centro de custo efetivo (sem CC e sem fornecedor) | 32 |
| Pedidos | 8.000 |
| Pedidos de solicitante fora do cadastro | 0 |
| Pedidos com área declarada diferente do cadastro | 0 |

## Defeitos

| Código | Defeito | Ocorrências | Detalhe | Tratamento | Exemplos |
| --- | --- | ---: | --- | --- | --- |
| D1 | XML malformado: `&` sem escape, tag não fechada, arquivo truncado | 441 | `&` sem escape 422; arquivos malformados 10; tag não fechada (recuperado) 6; registro truncado (recuperado) 2; truncado sem protocolo (descartado) 1 | leitura registro a registro; `&` escapado só conta; registro com tag quebrada é lido em modo tolerante e marcado D1 | `export_banco_011.xml`, `export_banco_011.xml:124`, `export_banco_011.xml:135` |
| D2 | Encoding: TXT em cp1252 | 8.000 | registros em TXT cp1252 8.000 | decodifica UTF-8 e, se falhar, cp1252; o conserto de mojibake (UTF-8 lido como latin-1) existe no código, mas esta base não tem nenhum caso; só contagem | `CNAB_0806.txt:2`, `CNAB_0806.txt:3`, `CNAB_0806.txt:4` |
| D3 | XML declara ISO-8859-1, mas os bytes são UTF-8 | 2.500 | - | lê como UTF-8 ignorando a declaração; só contagem | `export_banco_091.xml:3`, `export_banco_091.xml:14`, `export_banco_091.xml:25` |
| D4 | TXT `;` com delimitador faltando (campos colados) | 93 | separados 87; ambíguos, par vazio 6 | separa quando só uma posição serve; se duas servem só no mesmo par de campos, mantém o registro com o par vazio e marca D4; senão descarta | `CNAB_0806.txt:119`, `CNAB_0806.txt:140`, `CNAB_0806.txt:305` |
| D5 | TXT `\|` com campo vazio extra | 68 | removidos 68 | remove o campo vazio quando só uma remoção serve | `CNAB_0207.txt:45`, `CNAB_0207.txt:479`, `CNAB_0207.txt:680` |
| D6 | Largura fixa com menos de 103 caracteres | 64 | descartados 64 | sem protocolo completo: descarta | `CNAB_1410.txt:368`, `CNAB_1410.txt:603`, `CNAB_1410.txt:810` |
| D7 | Linha TOTAL no TXT ou no Excel | 48 | descartados 48 | descarta | `CNAB_0207.txt:1001`, `CNAB_2001.txt:1001`, `extrato_202603_12.txt:1001` |
| D8 | Excel: cabeçalho nas linhas 1 a 5, nomes e ordem variados, abas `aux`, linhas em branco | 123 | linhas em branco 65; abas com cabeçalho na linha 5 17; abas com cabeçalho na linha 1 10; abas com cabeçalho na linha 4 10; abas sem cabeçalho 9; abas com cabeçalho na linha 2 7; abas com cabeçalho na linha 3 5 | acha o cabeçalho por sinônimos; abas sem cabeçalho (e sem protocolo) e linhas em branco só contam; aba com protocolos e cabeçalho não reconhecido para o run | `Controle de pagamentos v10.xlsx [Abr-26]:3`, `Controle de pagamentos v10.xlsx [Abr-26']:3`, `Controle de pagamentos v16.xlsx [Jul-26]:1` |
| D9 | Protocolo sem hífen, ausente ou truncado | 15.744 | sem hífen 14.858; ausente 886 | sem hífen: corrige a representação; ausente ou truncado: descarta | `export_banco_003.xml:1201`, `export_banco_003.xml:1913`, `export_banco_003.xml:5364` |
| D10 | Data ausente, impossível (mês 13, 31/04, `xxx`) ou fora da janela (depois do pedido mais recente da base ou mais de 5 anos antes dele) | 2.235 | ausente 1.198; impossível 539; fora da janela (mantida) 460; ilegível (ex.: mês `xxx`) 32; vazio por campo colado ambíguo 6 | ausente ou impossível: campo vazio e D10, nunca troca dia e mês; fora da janela: mantém a data e marca D10 | `export_banco_003.xml:80`, `export_banco_003.xml:431`, `export_banco_003.xml:474` |
| D11 | Valor ausente, zero, negativo ou ilegível | 1.919 | ausente 1.140; zero ou negativo 773; vazio por campo colado ambíguo 6 | campo vazio e D11 | `export_banco_003.xml:255`, `export_banco_003.xml:2111`, `export_banco_003.xml:2232` |
| D12 | Centro de custo ausente ou fora da tabela; grafia variante (`CCFIN06`, `FIN-06`) | 7.473 | pagamentos com CC padrão do fornecedor 2.963; ausente 1.557; grafia corrigida 1.482; fora da tabela 1.471 | grafia: corrige; ausente ou fora da tabela: campo vazio e D12, e o pagamento usa o CC padrão do fornecedor (regra 2) | `export_banco_003.xml:58`, `export_banco_003.xml:409`, `export_banco_003.xml:760` |
| D13 | CNPJ ausente, com tamanho errado, com letra O ou fora do cadastro | 4.382 | ausente 1.709; fora do cadastro 1.263; tamanho inválido 777; letra O 633 | letra O lida como zero (marca D13); tamanho errado: campo vazio e D13; fora do cadastro: mantém e marca D13 | `export_banco_003.xml:376`, `export_banco_003.xml:782`, `export_banco_003.xml:992` |
| D14 | Nome do favorecido difere do cadastro do CNPJ | 2.346 | difere do cadastro 2.344; ausente 2 | mantém o nome escrito e marca D14 | `export_banco_003.xml:485`, `export_banco_003.xml:573`, `export_banco_003.xml:584` |
| D15 | Forma de pagamento em grafias variadas | 97.273 | grafia variante 97.271; ausente 2 | normaliza para PIX, TED ou BOL | `export_banco_003.xml:14`, `export_banco_003.xml:25`, `export_banco_003.xml:36` |
| D16 | Via em grafias variadas (`1ª via`, `2`) | 49.711 | grafia variante 49.711 | normaliza para 1 ou 2 | `Controle de pagamentos v10.xlsx [Abr-26]:4`, `Controle de pagamentos v10.xlsx [Abr-26]:5`, `Controle de pagamentos v10.xlsx [Abr-26]:6` |
| D17 | Mesmo protocolo em mais de um registro (cópia ou 2ª via) | 1.841 | cópias da mesma via 1.341; grupos com 2ª via 500 | um pagamento só; vale a via mais recente (regra 3); D17 no pagamento | `export_banco_003.xml:222`, `export_banco_003.xml:409`, `export_banco_003.xml:672` |

## Data impossível: por que não trocamos dia e mês

539 registros têm data impossível (mês 13 ou 00, 31/04, 30/02). Só 47 ficariam válidos trocando dia e mês. Não trocamos: a troca é um palpite sobre o conteúdo (só dá certo por acaso quando o dia é até 12), uma data errada pode casar o pedido com outro pagamento (envio indevido) e iria para a resposta ao solicitante, enquanto a data vazia só deixa de casar (erro seguro). Decidido no ticket "Desenho do código" (V4). Gatilho para rever: uma origem inteira com padrão mm/dd consistente vira regra de representação daquela origem.

Pendência para o financeiro corrigir na origem (arquivo e linha, sem valores):

- `CNAB_0207.txt:824`
- `Controle de pagamentos v10.xlsx [Abr-26']:931`
- `Controle de pagamentos v16.xlsx [Jul-26]:140`
- `Controle de pagamentos v19.xlsx [Ago-26]:695`
- `Controle de pagamentos v4.xlsx [Fev-26]:211`
- `Pagamentos 03-2026 (cópia).xlsx [Mar-26]:199`
- `Pagamentos 03-2026 (cópia).xlsx [Mar-26'']:181`
- `Pagamentos 04-2026 (cópia).xlsx [Abr-26]:11`
- `Pagamentos 09-2026 (cópia).xlsx [Set-26]:135`
- `Pagamentos_jan_01.xlsx [Jan-26]:525`
- `Pagamentos_jan_01.xlsx [Jan-26]:533`
- `Pagamentos_jan_01.xlsx [Jan-26]:634`
- `Pagamentos_mai_11.xlsx [Mai-26]:657`
- `Pagamentos_mai_11.xlsx [Mai-26']:628`
- `Pagamentos_mai_11.xlsx [Mai-26'']:17`
- `Pagamentos_out_24.xlsx [Out-26]:295`
- `Pagamentos_out_24.xlsx [Out-26]:445`
- `export_banco_003.xml:474`
- `export_banco_031.xml:315`
- `export_banco_074.xml:357`
- `extrato_202602_10.txt:749`
- `extrato_202605_22.txt:123`
- `lote_202604_32.xml:4002`
- `lote_202604_32.xml:5036`
- `lote_202608_73.xml:375`
- `pagamentos_007.txt:794`
- `pagamentos_020.txt:968`
- `pagamentos_020.txt:978`
- `pagamentos_021.txt:448`
- `pagamentos_021.txt:972`
- `pagamentos_037.txt:511`
- `pagamentos_037.txt:519`
- `pagamentos_046.txt:202`
- `pagamentos_046.txt:983`
- `relatorio_tesouraria_8.xlsx [Abr-26]:567`
- `remessa_1002_1202.xml:115`
- `remessa_1002_1202.xml:377`
- `remessa_1002_1202.xml:397`
- `remessa_1206_1606.xml:92`
- `remessa_2906_0107.xml:2868`
- `retorno_0081.xml:2190`
- `saida_banco_40.txt:996`
- `saida_banco_42.txt:6`
- `saida_banco_42.txt:770`
- `saida_banco_42.txt:796`
- `saida_banco_42.txt:869`
- `tesouraria_0104_0804.txt:95`

## XML malformado e linhas perdidas na leitura, por arquivo

Só arquivos lidos registro a registro (XML malformado) ou com registro truncado ou ambíguo descartado na leitura. Linhas TOTAL e registros sem protocolo (D9) estão nas linhas D7 e D9 acima.

| Arquivo | Lidos | Lidos registro a registro | Descartados na leitura |
| --- | ---: | ---: | ---: |
| `CNAB_1410.txt` | 997 | 0 | 3 |
| `CNAB_2001.txt` | 992 | 0 | 8 |
| `CNAB_2509.txt` | 995 | 0 | 5 |
| `export_banco_011.xml` | 500 | 500 | 0 |
| `extrato_202605_22.txt` | 997 | 0 | 3 |
| `lote_202602_19.xml` | 500 | 500 | 0 |
| `lote_202606_58.xml` | 500 | 500 | 0 |
| `pagamentos_015.txt` | 995 | 0 | 5 |
| `pagamentos_046.txt` | 994 | 0 | 6 |
| `pagamentos_jul_71.xml` | 499 | 499 | 1 |
| `pagamentos_set_83.xml` | 500 | 500 | 0 |
| `remessa_0705_1105.xml` | 500 | 500 | 0 |
| `remessa_1206_1606.xml` | 500 | 500 | 0 |
| `remessa_2403_2703.xml` | 500 | 500 | 0 |
| `retorno_0013.xml` | 500 | 500 | 0 |
| `retorno_0056.xml` | 500 | 500 | 0 |
| `saida_banco_13.txt` | 996 | 0 | 4 |
| `saida_banco_14.txt` | 998 | 0 | 2 |
| `saida_banco_25.txt` | 993 | 0 | 7 |
| `saida_banco_38.txt` | 995 | 0 | 5 |
| `saida_banco_40.txt` | 995 | 0 | 5 |
| `tesouraria_1306_1906.txt` | 996 | 0 | 4 |
| `tesouraria_2005_2705.txt` | 997 | 0 | 3 |
| `tesouraria_2601_3001.txt` | 996 | 0 | 4 |

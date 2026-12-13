# Dados de entrada

Pasta dos dados de entrada do agente. A base do case não é versionada (o case proíbe republicá-la): só este arquivo entra no git.

Para rodar, descompacte `base_candidato.zip` aqui:

```bash
unzip /caminho/para/base_candidato.zip -d data/
```

Estrutura esperada:

```
data/base_candidato/
  comprovantes/         175 arquivos (XML, TXT e XLSX)
  pedidos/              pedidos.csv, slack_export.json e emails/*.eml
  centros_de_custo.xlsx centros de custo, fornecedores e solicitantes
  politica_atendimento.md
  dicionario_layouts.md
  treino/respostas_treino.csv
```

Outra pasta: `uv run python -m receipt_agent run --base <pasta>` (só o `run`; o `evaluate` lê sempre `data/base_candidato/`).

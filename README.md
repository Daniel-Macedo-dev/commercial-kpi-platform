# Commercial KPI Platform

[English version](README.en.md)

Uma plataforma que responde à pergunta de fechamento do mês de um gerente comercial, com dados de CRM, ERP e planilha
de metas em um data warehouse PostgreSQL, mostrados em um dashboard, no Power BI e em um relatório Excel.
**Todos os dados são fictícios:** a empresa, os clientes, os vendedores e os valores foram inventados.

**Ver primeiro:**
[vídeo de demonstração (demo-pt.mp4, na versão mais recente)](https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/releases/latest)
· [relatório Excel (arquivo da versão mais recente)](https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/releases/latest)
· [imagens do relatório do Power BI](#relatório-do-power-bi)

## A pergunta de negócio e a resposta

No fechamento do mês: quanto vendemos de verdade contra a meta, por região, canal e vendedor, e por que o CRM e o ERP
mostram números diferentes?

Março de 2026, no [exemplo de referência](docs/definitions.md) calculado à mão:

| | Março de 2026 |
|---|---|
| Venda líquida (bruto − desconto − imposto − devoluções) | R$ 2.656,80 |
| Meta | R$ 2.100,00 |
| Atingimento (venda líquida com meta ÷ meta) | R$ 1.918,80 ÷ R$ 2.100,00 = 91,37% |
| Diferença para a meta | −R$ 181,20 |
| Venda líquida sem meta, mostrada à parte | R$ 738,00 |
| CRM menos ERP | R$ 1.045,00: R$ 1.025,00 explicados por motivo e R$ 20,00 sem explicação |

O exemplo é pequeno para poder ser conferido à mão. As imagens abaixo mostram o conjunto simulado maior, com outros
valores.

## Dashboard

![Dashboard sobre o data warehouse: situação dos dados e indicadores](assets/screenshot.png)

## Relatório do Power BI

![Power BI: resultado contra a meta](powerbi/screenshots/result-against-target.png)

As outras duas páginas: [CRM contra ERP](powerbi/screenshots/crm-against-erp.png) e
[posso confiar neste mês?](powerbi/screenshots/month-trust.png)

## Fluxo dos dados

```mermaid
%%{init: {"flowchart": {"rankSpacing": 30, "nodeSpacing": 16, "padding": 8}}}%%
flowchart TB
    sim[Simulator]
    sim --> api[CRM API]
    sim --> erp[ERP files]
    sim --> xlsx[Target<br>workbook]
    sim -.-> truth[Truth file]

    api --> load[Load<br>raw, ops]
    erp --> load
    xlsx --> load
    load --> dbt[dbt<br>staging,<br>intermediate]
    dbt --> build[marts_build]
    build --> checks[Checks]
    checks -->|swap| marts[marts]
    checks -->|fail| kept[Published<br>marts stay]

    marts --> dash[Dashboard]
    marts --> report[Excel report]
    marts --> page[Public page]
    marts --> pbi[Power BI]

    truth -.-> tests[Tests]
    truth -.->|fault table| page
```

A explicação de cada etapa está em [docs/architecture.md](docs/architecture.md).

## O que o projeto mostra

- **SQL:** [conciliação CRM contra ERP com um motivo por diferença](warehouse/models/marts/fct_crm_erp_match.sql)
- **Power BI:** [medidas DAX](powerbi/commercial-kpi.SemanticModel/definition/tables/Key%20Measures.tmdl),
  [comparadas com SQL](powerbi/checks.md)
- **dbt:** [modelo em camadas, com testes declarados](warehouse/models/marts/schema.yml)
- **Python:** [publicação das tabelas em uma transação](pipeline/publish.py)
- **Testes:** [resultados esperados do exemplo de referência](tests/fixtures/worked_example/expected.json)
- **Automação:** [execução semanal](.github/workflows/weekly.yml) e
  [verificação do Power BI em cada pull request](.github/workflows/powerbi.yml)

## Como executar

É preciso ter Git, Python 3.12 e Docker com Docker Compose.

Windows (PowerShell):

```powershell
git clone https://github.com/Daniel-Macedo-dev/commercial-kpi-platform.git
cd commercial-kpi-platform
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Linux e macOS:

```bash
git clone https://github.com/Daniel-Macedo-dev/commercial-kpi-platform.git
cd commercial-kpi-platform
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Depois, nos dois sistemas, inicie o banco, escreva os arquivos de origem e inicie o CRM simulado (ele fica rodando):

```
docker compose up -d --wait
python -m simulator --faults all
python -m simulator.crm_api --faults all
```

Em um segundo terminal, na mesma pasta e com o ambiente ativado, carregue o warehouse e abra o dashboard em
`http://localhost:8501`:

```
python -m pipeline
streamlit run app.py
```

Os detalhes, as opções e como parar estão em [docs/running-locally.md](docs/running-locally.md).

### Projeto do Power BI

Com o banco rodando e o warehouse carregado, abra `powerbi/commercial-kpi.pbip` no Power BI Desktop (Windows) e
atualize os dados. O acesso ao banco e a planilha de simulação de metas estão em [docs/power-bi.md](docs/power-bi.md).

### Página de resumo, no seu computador

A página resume a resposta e oferece o relatório Excel. Para montá-la no seu computador, depois do `python -m pipeline`:

```
python -m report --output report-files
python -m public_page --truth simulation/truth/truth.json --output site --report report-files/commercial-kpi-report_2026-12-21.xlsx
```

Abra `site/index.html` no navegador (a versão em inglês é `site/en/index.html`). A
[execução semanal](docs/weekly-run.md) também monta a página e a guarda como artefato da execução.

### Enviar sua própria planilha Excel

Na barra lateral do dashboard, escolha **Arquivo Excel** e envie um `.xlsx` com estas 12 colunas, com os nomes em
inglês:

| Coluna | Conteúdo |
|---|---|
| `Date` | data |
| `Region` | região |
| `Channel` | canal |
| `Product Line` | linha de produto |
| `Product` | produto |
| `Sales Representative` | vendedor |
| `Revenue` | receita |
| `Target` | meta |
| `Opportunities` | oportunidades |
| `Conversions` | conversões |
| `Units Sold` | unidades vendidas |
| `Discount` | taxa de desconto, de 0 a 1 |

## Documentos

Em inglês: [definições de negócio](docs/definitions.md) · [fontes](docs/sources.md) · [warehouse](docs/warehouse.md) ·
[falhas plantadas](docs/faults.md) · [registros de decisão](docs/decisions/README.md) ·
[execução semanal](docs/weekly-run.md) · [Power BI](docs/power-bi.md)

## Limites conhecidos

- O GitHub desliga a execução agendada depois de 60 dias sem atividade no repositório.
- Um arquivo entregue como A, depois B, depois A de novo, com o mesmo número de versão, mantém B como o atual.
- Não há arquivo do Power BI com dados para baixar, porque o Power BI Desktop grava nele o nome do usuário do
  computador. O projeto abre com o banco rodando.

## Licença

[MIT](LICENSE).

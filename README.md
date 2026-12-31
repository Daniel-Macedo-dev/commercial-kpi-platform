<h1 align="center">Commercial KPI Platform</h1>

<p align="center">
  <b>Quanto a empresa vendeu de verdade contra a meta, e por que o CRM e o ERP mostram números diferentes?</b><br>
  Pipeline de dados completo: da API e dos arquivos até o Power BI, com cada número conferido.
</p>

<p align="center">
  <a href="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/actions/workflows/weekly.yml"><img alt="Weekly run" src="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/actions/workflows/weekly.yml/badge.svg?branch=main"></a>
  <br>
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="PostgreSQL 18" src="https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white">
  <img alt="dbt 1.12" src="https://img.shields.io/badge/dbt-1.12-FF694B?logo=dbt&logoColor=white">
  <img alt="Power BI DAX" src="https://img.shields.io/badge/Power_BI-DAX-D9A400">
  <img alt="Streamlit 1.69" src="https://img.shields.io/badge/Streamlit-1.69-FF4B4B?logo=streamlit&logoColor=white">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white">
</p>

<p align="center">
  <a href="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/releases/latest">Vídeo e relatório Excel</a> ·
  <a href="#power-bi">Power BI</a> ·
  <a href="#como-funciona">Como funciona</a> ·
  <a href="#como-executar">Como executar</a> ·
  <a href="README.en.md">English</a>
</p>

![Demonstração: o dashboard filtrado por região, a venda mês a mês contra a meta e a diferença entre CRM e ERP separada por motivo](assets/demo-pt.gif)

<p align="center"><sub>Todos os dados são fictícios: a empresa, os clientes, os vendedores e os valores foram inventados.</sub></p>

## O problema

No fechamento do mês, o CRM diz um valor, o ERP diz outro, e a meta está em uma planilha. O gerente comercial precisa de
um número em que possa confiar.

Esta plataforma junta as três fontes em um data warehouse, dá **um motivo para cada diferença** entre CRM e ERP e só
publica os números quando as verificações passam. O que não tem explicação aparece na tela, em vez de ficar escondido.

## Destaques

- **Conciliação CRM × ERP:** nota cancelada, venda faturada em outro mês, faturamento parcial e outros motivos,
  calculados em [SQL](warehouse/models/marts/fct_crm_erp_match.sql).
- **Publicação segura:** 7 verificações bloqueantes. Se uma falha, os números já publicados continuam no ar; se todas
  passam, as tabelas trocam em [uma transação](pipeline/publish.py).
- **13 tipos de problema plantados de propósito:** arquivo atrasado, linha duplicada, vírgula decimal, API que
  responde 429 e outros. Um gabarito à parte permite [testar se o processo acerta](docs/faults.md).
- **DAX conferido contra SQL:** as principais medidas do Power BI são [comparadas com o warehouse](powerbi/checks.md), sem nenhuma diferença.
- **Mais de 1.700 testes automatizados**, executados no GitHub Actions a cada pull request.
- **Execução semanal automática**, que refaz o processo do zero e gera o relatório Excel.

## Power BI

![Power BI: resultado contra a meta, por mês, região, canal e vendedor](powerbi/screenshots/result-against-target.png)

| CRM contra ERP | Posso confiar neste mês? |
|---|---|
| [![Power BI: diferença entre CRM e ERP por motivo](powerbi/screenshots/crm-against-erp.png)](powerbi/screenshots/crm-against-erp.png) | [![Power BI: estado das verificações do mês](powerbi/screenshots/month-trust.png)](powerbi/screenshots/month-trust.png) |

## Como funciona

```mermaid
flowchart LR
    api[API do CRM] --> raw
    erp[Arquivos do ERP] --> raw
    xlsx[Planilha de metas] --> raw
    raw[Carga em Python<br>dados como chegaram] --> dbt[Modelos dbt<br>limpeza e regras]
    dbt --> checks{Verificações}
    checks -->|passam| marts[(Tabelas publicadas<br>PostgreSQL)]
    checks -->|falham| kept[Nada muda]
    marts --> pbi[Power BI]
    marts --> dash[Dashboard]
    marts --> report[Relatório Excel]
```

| Etapa | Tecnologia | Onde ver |
|---|---|---|
| Ingestão com novas tentativas e quarentena de linhas ruins | Python, API REST, CSV, Excel | [pipeline/](pipeline) |
| Modelagem em camadas, com testes declarados | dbt, SQL, PostgreSQL | [warehouse/models](warehouse/models) |
| Medidas e relatório | Power BI, DAX | [powerbi/](powerbi) |
| Dashboard em português e inglês | Streamlit, Pandas, Plotly | [app.py](app.py) |
| Integração contínua e execução semanal | GitHub Actions, Docker | [.github/workflows](.github/workflows) |

A explicação de cada etapa está em [docs/architecture.md](docs/architecture.md).

## Um exemplo conferido à mão

Março de 2026, no [exemplo de referência](docs/definitions.md), pequeno de propósito para qualquer pessoa refazer a conta:

| | Março de 2026 |
|---|---|
| Venda líquida (bruto − desconto − imposto − devoluções) | R$ 2.656,80 |
| Meta | R$ 2.100,00 |
| Atingimento (só a venda que tem meta) | R$ 1.918,80 ÷ R$ 2.100,00 = 91,37% |
| CRM menos ERP | R$ 1.045,00: R$ 1.025,00 explicados por motivo e R$ 20,00 sem explicação |

## Como executar

<details>
<summary><b>Passo a passo</b> (Git, Python 3.12 e Docker)</summary>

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

</details>

<details>
<summary><b>Power BI, página de resumo e planilha própria</b></summary>

**Projeto do Power BI**

Com o banco rodando e o warehouse carregado, abra `powerbi/commercial-kpi.pbip` no Power BI Desktop (Windows) e
atualize os dados. O acesso ao banco e a planilha de simulação de metas estão em [docs/power-bi.md](docs/power-bi.md).

**Página de resumo, no seu computador**

A página resume a resposta e oferece o relatório Excel. Para montá-la no seu computador, depois do `python -m pipeline`:

```
python -m report --output report-files
python -m public_page --truth simulation/truth/truth.json --output site --report report-files/commercial-kpi-report_2026-12-21.xlsx
```

Abra `site/index.html` no navegador (a versão em inglês é `site/en/index.html`). A
[execução semanal](docs/weekly-run.md) também monta a página e a guarda como artefato da execução.

**Enviar sua própria planilha Excel**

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

</details>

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

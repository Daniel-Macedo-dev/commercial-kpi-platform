# Commercial KPI Platform

> Dashboard interativo de análise comercial desenvolvido com Python e Streamlit.
> Todos os dados são **fictícios e gerados aleatoriamente** — projeto de portfólio, sem dados reais de nenhuma empresa.

[![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](https://python.org)
[![Streamlit](https://img.shields.io/badge/streamlit-1.x-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io)
[![Plotly](https://img.shields.io/badge/plotly-charts-3F4F75?logo=plotly&logoColor=white)](https://plotly.com)
[![pytest](https://img.shields.io/badge/testes-pytest-brightgreen?logo=pytest&logoColor=white)](tests/)
[![dados](https://img.shields.io/badge/dados-apenas%20fictícios-orange)](data/)

> **Aviso importante:** todos os dados, nomes de produtos, regiões, representantes e resultados presentes neste projeto são **completamente fictícios e gerados aleatoriamente**. Este projeto **não é afiliado, patrocinado nem representativo** de nenhuma empresa real.

---

## Capturas do Dashboard

As imagens abaixo mostram o dashboard em português rodando com dados fictícios.

O dashboard tem duas fontes, escolhidas na barra lateral:

- **Data warehouse** (padrão): os dados publicados pelo pipeline no PostgreSQL, com os mesmos números do relatório Excel e da página pública.
- **Arquivo Excel**: o dataset de exemplo ou o seu próprio `.xlsx`.

### Data warehouse: situação dos dados e indicadores

Meses mostrados (abertos ou fechados), data dos dados, falhas que bloqueiam a publicação e avisos da última execução e os indicadores: venda líquida, meta, atingimento, diferença para a meta, venda sem meta, acumulado do ano, mesmo mês do ano anterior, crescimento, taxa de desconto, devoluções, ticket médio e preço médio por unidade.

![Data warehouse: situação dos dados e indicadores](assets/screenshot.png)

### Data warehouse: resultados por mês e por região

Venda líquida e meta dos 13 meses até o último selecionado, e as tabelas por região, canal, linha de produto e representante.

![Data warehouse: resultados por mês e por região](assets/screenshot2.png)

### Data warehouse: CRM contra ERP

Valor ganho no CRM, valor faturado, a diferença explicada e a sem explicação, a diferença por motivo e as linhas que a formam, com negócio e nota.

![Data warehouse: CRM contra ERP](assets/screenshot3.png)

### Data warehouse: fechamento do mês e verificações

Venda líquida no fechamento, hoje e a mudança após o fechamento, seguidas de todas as verificações da última execução.

![Data warehouse: fechamento do mês e verificações](assets/screenshot4.png)

### Arquivo Excel

A segunda fonte: indicadores, sumário executivo, gráficos, diagnósticos, insights e exportações do arquivo Excel.

![Modo de arquivo Excel](assets/screenshot5.png)

---

## Início Rápido

Para recrutadores e entrevistadores — coloque o dashboard em funcionamento em menos de dois minutos:

```powershell
pip install -r requirements-dev.txt       # 1. instalar dependências
python src/sample_data_generator.py       # 2. gerar dataset fictício
streamlit run app.py                      # 3. abrir http://localhost:8501
python -m pytest -v                       # 4. rodar os testes
```

Sem o banco de dados, o dashboard abre, informa que o banco não responde e mostra o exemplo em Excel. Para abrir com o data warehouse, siga [docs/running-locally.md](docs/running-locally.md):

```powershell
docker compose up -d --wait                  # 1. iniciar o PostgreSQL
python -m simulator --faults all             # 2. escrever os arquivos de origem
python -m simulator.crm_api --faults all     # 3. iniciar o CRM simulado (deixe rodando)
python -m pipeline                           # 4. em outro terminal: carregar, verificar e publicar
streamlit run app.py                         # 5. abrir o dashboard
```

O que explorar no dashboard:
- No data warehouse, filtre por **mês, região, canal, representante, linha de produto e produto**
- Compare o **CRM com o ERP** e veja o motivo de cada diferença
- No modo Arquivo Excel, leia o **Resumo Executivo** com diagnósticos em cores (verde/amarelo/vermelho)
- No modo Arquivo Excel, acesse as abas de **Diagnóstico de Performance** e os **botões de exportação** em CSV
- Envie seu próprio arquivo `.xlsx` pela barra lateral (veja o [esquema esperado](#usando-seu-próprio-arquivo-excel) abaixo)

---

## Por que este projeto é relevante para recrutadores?

Este projeto foi desenvolvido para demonstrar competências práticas aplicadas a um contexto comercial e de vendas — habilidades diretamente relevantes para vagas de **analista de dados, analista de BI, analista comercial, analista de vendas** e posições similares.

| Competência demonstrada | Como aparece no projeto |
|------------------------|------------------------|
| Organização e tratamento de dados | Limpeza de planilha Excel, validação de schema, derivação de colunas |
| Análise baseada em Excel | Leitura de `.xlsx` com Pandas e OpenPyXL, suporte a upload de arquivo próprio |
| Cálculo de KPIs comerciais | Receita vs. meta, atingimento, conversão, preço médio por unidade, taxa de desconto |
| Desenvolvimento de dashboard | Interface interativa com Streamlit e filtros reativos |
| Interpretação de negócio | Resumo executivo com classificação automática (bom/alerta/ruim) |
| Análise de suporte à decisão | Diagnósticos de desempenho por região, canal e linha de produto |
| Python limpo e testável | Lógica de negócio separada da interface, testes unitários com pytest |
| Comunicação de insights | Geração automática de comentários de negócio a partir dos dados |

---

## O Problema de Negócio

Equipes comerciais frequentemente trabalham com planilhas Excel estáticas e precisam responder a perguntas como:

- A receita está batendo a meta? Qual é o gap?
- Qual região ou canal está puxando ou travando os resultados?
- A taxa de conversão de oportunidades está dentro do esperado?
- A taxa de desconto está controlada ou está corroendo a margem?
- Quais produtos ou linhas têm melhor desempenho?

Este dashboard transforma uma planilha Excel em uma ferramenta de análise interativa — todos os KPIs, gráficos, diagnósticos e insights se atualizam em tempo real conforme os filtros são aplicados.

---

## O que o Dashboard Analisa

No modo Arquivo Excel:

- **Receita vs. Meta** — performance total e gap para qualquer subconjunto filtrado
- **% de Atingimento de Meta** — visão geral, por região, por canal e por linha de produto
- **Taxa de Conversão** — de oportunidade para venda fechada, por canal
- **Comportamento de Desconto** — taxa de desconto e alerta quando ultrapassa limites seguros
- **Top Produtos e Regiões** — ranking por contribuição de receita
- **Segmentos com Baixo Desempenho** — identificados e sinalizados automaticamente no resumo executivo

---

## Funcionalidades

As linhas sobre cards, resumo, gráficos, insights, exportação e tabela descrevem o modo Arquivo Excel.

| Funcionalidade | Descrição |
|----------------|-----------|
| Duas fontes de dados | Data warehouse (padrão) e Arquivo Excel; sem banco, o app informa o motivo e mostra o exemplo |
| Cards de KPI | 8 métricas principais com moeda formatada (R$), percentuais e delta colorido no Atingimento de Meta; um nono card aparece quando há vendas sem meta |
| Resumo Executivo | Diagnósticos narrativos com cores (receita, motores, conversão, desconto) |
| 8 gráficos Plotly | Tendência mensal, Receita vs. Meta, breakdowns por Região/Canal/Linha, Top Produtos, Conversão por Canal |
| Diagnóstico de Performance | Tabelas por abas com Receita, Meta, Atingimento % e Gap por Região, Canal e Linha de Produto |
| Insights automáticos | 5–6 comentários de negócio gerados por regras a partir dos dados filtrados |
| Filtros na barra lateral | Período, Região, Canal, Linha de Produto, Produto — todos reativos |
| Upload de Excel | Use seu próprio arquivo `.xlsx`; o dataset fictício é carregado por padrão neste modo |
| Exportação CSV | Dados filtrados, resumo de KPIs e diagnósticos — todos refletem os filtros aplicados |
| Tabela formatada | Desconto, Atingimento % e Taxa de Conversão exibidos como percentual |
| Interface bilíngue | Alternância completa entre Inglês e Português — rótulos, filtros, gráficos, diagnósticos e insights |

---

## Stack Tecnológica

| Camada | Biblioteca |
|--------|-----------|
| Dashboard | Streamlit |
| Dados | Pandas, OpenPyXL |
| Gráficos | Plotly |
| Numérico | NumPy |
| Testes | Pytest |

---

## Estrutura do Projeto

```
commercial-kpi-platform/
├── app.py                           # Ponto de entrada Streamlit (orquestração)
├── requirements.txt
├── requirements-dev.txt             # Dependências de teste e lint
├── pyproject.toml                   # Configuração do Ruff e do pytest
├── LICENSE
├── README.md
├── .github/
│   └── workflows/
│       └── ci.yml                   # Lint e testes em pull requests e na main
├── .streamlit/
│   └── config.toml                  # Tema visual
├── data/
│   └── sample_commercial_data.xlsx  # Dataset fictício gerado (400 linhas)
├── src/
│   ├── sample_data_generator.py     # Gera o dataset Excel fictício
│   ├── data_loader.py               # Carrega Excel de arquivo ou upload Streamlit
│   ├── data_cleaning.py             # Limpeza de dados e adição de colunas derivadas
│   ├── kpi_calculator.py            # Funções puras de KPI (sem dependência do Streamlit)
│   ├── charts.py                    # Construtores de gráficos Plotly
│   ├── display_map.py               # Mapeamento de nomes para interface bilíngue
│   ├── i18n.py                      # Strings de internacionalização (EN / PT)
│   ├── insights.py                  # Insights, resumo executivo e diagnósticos
│   ├── warehouse_source.py          # Leituras do data warehouse (somente leitura)
│   └── warehouse_view.py            # Tela do data warehouse
├── tests/
│   ├── test_kpi_calculator.py       # Testes unitários para lógica de KPI
│   ├── test_insights.py             # Testes para resumo executivo e diagnósticos
│   ├── test_i18n.py                 # Testes para traduções i18n
│   ├── test_display_map.py          # Testes para mapeamento de exibição
│   ├── test_data_cleaning.py        # Testes para limpeza e colunas derivadas
│   ├── test_data_loader.py          # Testes para carga e validação do schema
│   ├── test_charts.py               # Testes para os gráficos
│   ├── test_warehouse_source.py     # Dashboard sobre o data warehouse
│   └── test_baseline.py             # KPIs de referência e inicialização do app
├── assets/
│   ├── screenshot.png               # Captura 1 — data warehouse: situação e indicadores
│   ├── screenshot2.png              # Captura 2 — resultados por mês e região
│   ├── screenshot3.png              # Captura 3 — CRM contra ERP
│   ├── screenshot4.png              # Captura 4 — fechamento do mês e verificações
│   └── screenshot5.png              # Captura 5 — modo Arquivo Excel
└── docs/
```

---

## Configuração do Ambiente

### 1. Criar e ativar o ambiente virtual

```powershell
# Windows — PowerShell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

> **Nota PowerShell:** se aparecer um erro de política de execução, execute `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` uma vez e tente novamente.

```bash
# Windows — Prompt de Comando / Git Bash
python -m venv .venv
.venv\Scripts\activate

# macOS / Linux
python -m venv .venv
source .venv/bin/activate
```

### 2. Instalar dependências

```powershell
pip install -r requirements.txt
```

### 3. Gerar o dataset de exemplo

```powershell
python src/sample_data_generator.py
```

Isso cria `data/sample_commercial_data.xlsx` com 400 linhas de dados comerciais fictícios.

### 4. Rodar o dashboard

```powershell
streamlit run app.py
```

Abra `http://localhost:8501` no navegador. O dashboard abre no data warehouse. Sem o banco de dados (veja [docs/running-locally.md](docs/running-locally.md)), ele informa o motivo e mostra o dataset fictício; a opção **Arquivo Excel** na barra lateral usa só o Excel.

### 5. Rodar os testes

```powershell
pip install -r requirements-dev.txt
python -m pytest -v
```

---

## Usando o Dataset de Exemplo

No modo Arquivo Excel, quando nenhum arquivo é enviado, o dashboard carrega `data/sample_commercial_data.xlsx` automaticamente. Esse dataset contém:

- ~17 meses de registros fictícios de vendas (jan/2025 – mai/2026)
- 5 regiões, 5 canais, 5 linhas de produto, 20 produtos, 10 representantes fictícios
- 400 linhas com receita, metas, oportunidades, conversões e descontos aleatórios, mas realistas

---

## Usando Seu Próprio Arquivo Excel

Selecione **Arquivo Excel** no painel **Fonte de Dados** da barra lateral e envie qualquer arquivo `.xlsx`. O arquivo deve conter estas colunas (nomes exatos, sensíveis a maiúsculas/minúsculas):

> Os nomes das colunas devem estar **em inglês** exatamente como listados abaixo, pois o aplicativo valida o schema automaticamente.

| Coluna | Tipo | Descrição |
|--------|------|-----------|
| Date | Data | Data da transação ou período |
| Region | Texto | Nome da região de vendas |
| Channel | Texto | Canal de vendas (ex: Hospital, Varejo) |
| Product Line | Texto | Categoria do produto |
| Product | Texto | Nome do produto |
| Sales Representative | Texto | Nome ou ID do representante |
| Revenue | Número | Valor de receita |
| Target | Número | Meta de receita |
| Opportunities | Inteiro | Número de oportunidades no período |
| Conversions | Inteiro | Número de conversões |
| Units Sold | Inteiro | Unidades vendidas |
| Discount | Número | Taxa de desconto (0,0 a 1,0 — ex: 0,15 para 15%) |

Se alguma coluna obrigatória estiver ausente, o aplicativo exibe um erro listando exatamente quais colunas faltam.

---

## Validação e Testes

O projeto inclui testes unitários com pytest, entre eles:

- **`tests/test_kpi_calculator.py`** — as funções de KPI, incluindo casos extremos de divisão por zero
- **`tests/test_insights.py`** — `build_dimension_diagnostics` (agregação, atingimento, gap, ordenação) e `generate_executive_summary` (estrutura, lógica de status, caso extremo de região única)
- **`tests/test_i18n.py`** — busca de tradução, fallback de idioma, interpolação com kwargs e paridade de chaves PT/EN
- **`tests/test_display_map.py`** — mapeamento de valores (regiões, canais, linhas de produto), mapeamento reverso, fallback para valor desconhecido, round-trip de filtro e tradução de cabeçalhos de coluna
- **`tests/test_data_cleaning.py`** — limpeza dos dados e colunas derivadas
- **`tests/test_data_loader.py`** — carga do Excel e validação das colunas obrigatórias
- **`tests/test_charts.py`** — os gráficos Plotly
- **`tests/test_warehouse_source.py`** — os três estados do banco e os números da tela do data warehouse
- **`tests/test_baseline.py`** — KPIs de referência do dataset de exemplo e inicialização do app em inglês e português

A lógica de negócio do modo Excel vive em módulos de `src/` sem dependência do Streamlit — pode ser importada, testada e reutilizada de forma independente.

```powershell
pip install -r requirements-dev.txt
python -m pytest -v
```

---

## Status do Projeto

O dashboard está funcional e pronto para portfólio:

- KPIs exibidos com moeda formatada (R$), percentuais e separadores de milhar
- Card de Atingimento de Meta com delta colorido em relação ao objetivo de 100%
- Tabela de dados formata Desconto, Taxa de Conversão e Atingimento como percentuais
- Os 8 gráficos Plotly incluem eixos formatados (prefixo R$) e tooltips no hover
- Resumo Executivo fornece diagnósticos narrativos com código de cores (verde/amarelo/vermelho)
- Abas de Diagnóstico de Performance mostram breakdown dimensional por Região, Canal e Linha de Produto
- 3 botões de exportação CSV refletem o estado atual dos filtros
- Tema visual neutro e profissional — não baseado na identidade visual de nenhuma empresa real

---

## Licença

Distribuído sob a licença MIT. Veja [LICENSE](LICENSE).

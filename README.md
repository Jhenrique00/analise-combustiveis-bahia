# Análise de Preços de Combustíveis na Bahia (ANP)

> **App online (Streamlit):** https://combustiveis-bahia.streamlit.app  
> **Dados até:** `30/11/2026`  
> **Última verificação:** `29/12/2026 23:33 (BRT)`

Projeto de portfólio em **Python, Pandas, SQL (MySQL), Matplotlib e Streamlit** que acompanha automaticamente os preços de combustíveis automotivos na Bahia usando os dados abertos oficiais da **ANP**, sempre recortando os **últimos 12 meses de calendário fechados**.

---

## Objetivo
Responder, com base em dados públicos reais e auditados, a 3 perguntas práticas para o consumidor baiano — além de oferecer um painel interativo com **Calculadora de Viagem** em Streamlit:
1. Como o preço médio de cada combustível mudou mês a mês?
2. Quais municípios da Bahia têm a gasolina comum mais cara e mais barata?
3. Em quais municípios o etanol compensa financeiramente (preço médio de até 70% do da gasolina)?

---

## Principais conclusões (últimos 12 meses fechados: `2025-12` a `2026-11`)
- **Evolução da Gasolina Comum:** saiu de **R$ 6.34** em `2025-12` para **R$ 6.71** em `2026-11`. O maior preço médio mensal foi em **`2026-04` (R$ 7.42)** e o menor em **`2025-12` (R$ 6.34)**.
- **Diferença entre municípios:** a gasolina comum mais cara foi registrada em **LIVRAMENTO DE NOSSA SENHORA (R$ 7.52)** e a mais barata em **ALAGOINHAS (R$ 6.47)** — uma diferença média de **R$ 1.05 por litro**.
- **Etanol vs. Gasolina (regra dos 70%):** O etanol compensou (<= 70% da gasolina) em **2 de 27 municípios** pesquisados na Bahia: **BARREIRAS** (66.52%), **GUANAMBI** (69.05%).
- **Base analisada:** `60,121` coletas no banco cobrindo `28` municípios e `659` postos na Bahia.

---

## Gráficos gerados automaticamente

### 1. Evolução mensal dos preços médios (`R$ / litro`)
![Evolução mensal dos preços médios na Bahia](docs/graficos/01_evolucao_mensal_combustiveis.png)

### 2. Ranking municipal da Gasolina e regra dos 70% do Etanol
![Ranking municipal da gasolina e relação etanol/gasolina](docs/graficos/02_ranking_gasolina_e_etanol_70.png)

---

## Tabelas de resumo (últimos 12 meses fechados)

### Top 5 — Gasolina Comum mais cara
| Posição | Município | Preço Médio | Coletas |
| :---: | :--- | :---: | :---: |
| 1 | LIVRAMENTO DE NOSSA SENHORA | R$ 7.52 | 217 |
| 2 | PORTO SEGURO | R$ 7.33 | 239 |
| 3 | CAETITE | R$ 7.24 | 392 |
| 4 | JUAZEIRO | R$ 7.20 | 318 |
| 5 | BRUMADO | R$ 7.18 | 664 |

### Top 5 — Gasolina Comum mais barata
| Posição | Município | Preço Médio | Coletas |
| :---: | :--- | :---: | :---: |
| 1 | ALAGOINHAS | R$ 6.47 | 406 |
| 2 | FEIRA DE SANTANA | R$ 6.51 | 722 |
| 3 | SALVADOR | R$ 6.59 | 1,041 |
| 4 | IPIRA | R$ 6.60 | 331 |
| 5 | PAULO AFONSO | R$ 6.64 | 410 |

### Top 10 — Menor relação Etanol / Gasolina (`<= 70%` compensa)
| Município | Etanol Médio | Gasolina Média | Relação | Compensa? |
| :--- | :---: | :---: | :---: | :---: |
| BARREIRAS | R$ 4.58 | R$ 6.89 | 66.52% | **Sim** |
| GUANAMBI | R$ 4.74 | R$ 6.87 | 69.05% | **Sim** |
| CAETITE | R$ 5.08 | R$ 7.24 | 70.11% | **Não** |
| SERRINHA | R$ 4.69 | R$ 6.69 | 70.17% | **Não** |
| ITAMARAJU | R$ 4.95 | R$ 7.05 | 70.21% | **Não** |
| IRECE | R$ 4.85 | R$ 6.88 | 70.55% | **Não** |
| TEIXEIRA DE FREITAS | R$ 5.05 | R$ 7.15 | 70.63% | **Não** |
| ALAGOINHAS | R$ 4.58 | R$ 6.47 | 70.79% | **Não** |
| JACOBINA | R$ 4.88 | R$ 6.89 | 70.82% | **Não** |
| POCOES | R$ 4.79 | R$ 6.74 | 71.11% | **Não** |

---

## Fonte dos dados
- **ANP — Série Histórica de Preços de Combustíveis e de GLP (Dados Abertos):**  
  https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis

## Como rodar o painel Streamlit localmente (sem precisar de banco)
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\streamlit.exe run app.py
```

## Como rodar a atualização completa com MySQL
```powershell
# Configure .env a partir de .env.example com seu MySQL 8.0
.\.venv\Scripts\python.exe src\02_carregar_banco.py
.\.venv\Scripts\python.exe src\03_gerar_relatorio.py
```

## Como o painel funciona (caminho de um clique até o resultado)
O aplicativo Streamlit segue uma organização **MVC adaptada** (separando dados/cálculos, validação e tela) para ficar fácil de manter e explicar:

1. **Clique na View (`views/calculadora_view.py`):** você escolhe o trajeto, o carro, os dados da viagem e os preços, e clica em **Calcular**. A View apenas desenha a tela e não faz contas matemáticas.
2. **Validação no Controller (`controllers/viagem_controller.py`):** o Controller recebe os valores digitados, verifica se há campo vazio, zero, negativo ou inconsistência (como minutos `>= 60` ou origem igual ao destino) e devolve mensagens claras dizendo o que está errado e como corrigir.
3. **Consulta e cálculo no Model (`models/dados_model.py` e `models/calculadora_model.py`):** o Model lê os preços médios gerados a partir do MySQL (em `docs/`) e calcula distância, litros, custo total, custo por hora (quando há tempo) e diferença entre origem e destino, sem nenhum código de interface.
4. **Retorno para a View:** o Controller entrega o resultado pronto (incluindo a conta usada em linguagem simples) e a View destaca o custo total na tela. Se você mudar qualquer entrada depois, o resultado antigo é removido automaticamente para evitar confusão.

> O carregamento dos dados no MySQL (`src/02_carregar_banco.py` + `src/03_gerar_relatorio.py`) fica separado do `app.py`. Assim, o app publicado lê apenas os arquivos já gerados em `docs/` — **sem precisar de banco nem senha**.

## Estrutura do projeto
- `app.py` — ponto de entrada enxuto que apenas inicia a aplicação Streamlit.
- `models/` — leitura dos arquivos em `docs/` (`dados_model.py`) e regras puras de cálculo da viagem (`calculadora_model.py`), sem nada de tela.
- `controllers/` — validação das entradas e orquestração entre View e Model (`viagem_controller.py` e `precos_controller.py`).
- `views/` — componentes visuais do Streamlit sem cálculos (`layout_view.py`, `calculadora_view.py` e `precos_bahia_view.py`).
- `sql/01_schema.sql` — tabelas MySQL `precos_combustiveis_ba` e `arquivos_carregados`.
- `sql/02_consultas_e_views.sql` — 3 views MySQL dos últimos 12 meses de calendário fechados.
- `src/anp_client.py` — descoberta dinâmica de links na ANP, validação de colunas e limpeza da Bahia.
- `src/02_carregar_banco.py` — carga idempotente no MySQL (`ON DUPLICATE KEY UPDATE`).
- `src/03_gerar_relatorio.py` — gera os 2 gráficos PNG, `docs/dados/*.csv`, `docs/resumo.json` e este `README.md`.
- `.github/workflows/atualizar_dados.yml` — rotina diária no GitHub Actions com MySQL 8.0 temporário.
- `tests/` — testes da calculadora (todos os modos) e simulação de cenários da ANP.

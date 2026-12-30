"""
Geração dos 2 gráficos PNG, arquivos leves em docs/dados/, resumo JSON e README.md a partir do MySQL.

O app Streamlit publicado (app.py) lê exclusivamente os arquivos gerados em docs/,
sem precisar de conexão com banco nem senha.
"""

from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from importlib import import_module


PASTA_PROJETO = Path(__file__).resolve().parent.parent
PASTA_DOCS = PASTA_PROJETO / "docs"
PASTA_GRAFICOS = PASTA_DOCS / "graficos"
PASTA_DADOS = PASTA_DOCS / "dados"
ARQUIVO_RESUMO = PASTA_DOCS / "resumo.json"
ARQUIVO_APP_URL = PASTA_DOCS / "app_url.txt"
ARQUIVO_README = PASTA_PROJETO / "README.md"

FUSO_BRT = timezone(timedelta(hours=-3))


def formatar_data_br(data_iso: str) -> str:
    return datetime.strptime(str(data_iso)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")


def _query_para_df(conn, sql: str) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql)
        colunas = [desc[0] for desc in cur.description]
        linhas = cur.fetchall()
    return pd.DataFrame(linhas, columns=colunas)


def carregar_dados_views_mysql() -> dict:
    carregar_mod = import_module("02_carregar_banco")
    conn = carregar_mod.conectar_mysql()
    try:
        df_mensal = _query_para_df(conn, "SELECT * FROM vw_preco_medio_mensal;")
        df_ranking = _query_para_df(conn, "SELECT * FROM vw_ranking_gasolina_municipios;")
        df_etanol = _query_para_df(conn, "SELECT * FROM vw_etanol_compensa_municipios;")

        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    CASE
                        WHEN combustivel IN ('GASOLINA', 'GASOLINA ADITIVADA', 'ETANOL') THEN 'gasolina_etanol'
                        ELSE 'diesel_gnv'
                    END AS grupo,
                    MIN(data_coleta) AS inicio,
                    MAX(data_coleta) AS fim,
                    COUNT(*) AS qtd
                FROM precos_combustiveis_ba
                GROUP BY 1
                ORDER BY 1;
            """)
            grupos_rows = cur.fetchall()

            cur.execute("SELECT COUNT(*) FROM precos_combustiveis_ba;")
            total_banco = cur.fetchone()[0]
            cur.execute("SELECT COUNT(DISTINCT municipio) FROM precos_combustiveis_ba;")
            qtd_municipios = cur.fetchone()[0]
            cur.execute("SELECT COUNT(DISTINCT cnpj_posto) FROM precos_combustiveis_ba;")
            qtd_postos = cur.fetchone()[0]

            cur.execute("""
                WITH ultimo_mes_cidade_comb AS (
                    SELECT municipio, combustivel, MAX(ano_mes) AS ultimo_ano_mes
                    FROM precos_combustiveis_ba
                    GROUP BY municipio, combustivel
                )
                SELECT
                    p.municipio,
                    p.combustivel,
                    p.unidade_medida,
                    ROUND(AVG(p.preco_venda), 2) AS preco_medio,
                    MAX(p.data_coleta) AS data_mais_recente,
                    COUNT(*) AS qtd_coletas,
                    u.ultimo_ano_mes
                FROM precos_combustiveis_ba p
                JOIN ultimo_mes_cidade_comb u
                    ON u.municipio = p.municipio
                   AND u.combustivel = p.combustivel
                   AND u.ultimo_ano_mes = p.ano_mes
                GROUP BY p.municipio, p.combustivel, p.unidade_medida, u.ultimo_ano_mes
                ORDER BY p.municipio, p.combustivel;
            """)
            recentes_rows = cur.fetchall()
    finally:
        conn.close()

    if df_mensal.empty or df_ranking.empty or df_etanol.empty:
        raise RuntimeError(
            "Uma ou mais views retornaram vazias. Abortando para não sobrescrever os resultados bons."
        )

    # Garante tipos numéricos limpos (DECIMAL do MySQL -> float)
    for col in ("preco_medio_reais",):
        if col in df_mensal.columns:
            df_mensal[col] = df_mensal[col].astype(float)
    for col in ("preco_medio_reais", "preco_minimo", "preco_maximo"):
        if col in df_ranking.columns:
            df_ranking[col] = df_ranking[col].astype(float)
    for col in ("preco_medio_etanol", "preco_medio_gasolina", "relacao_percentual"):
        if col in df_etanol.columns:
            df_etanol[col] = df_etanol[col].astype(float)

    datas_grupos = {
        grupo: {"inicio": str(ini), "fim": str(fim), "qtd_coletas": int(qtd)}
        for grupo, ini, fim, qtd in grupos_rows
    }

    precos_recentes_por_cidade: dict[str, dict] = {}
    for mun, comb, unid, med, dt_max, qtd, ult_mes in recentes_rows:
        precos_recentes_por_cidade.setdefault(mun, {})[comb] = {
            "preco_medio": float(med),
            "unidade_medida": unid,
            "data_mais_recente": str(dt_max),
            "mes_referencia": str(ult_mes),
            "qtd_coletas": int(qtd),
        }

    return {
        "df_mensal": df_mensal,
        "df_ranking": df_ranking,
        "df_etanol": df_etanol,
        "datas_grupos": datas_grupos,
        "precos_recentes_por_cidade": precos_recentes_por_cidade,
        "total_banco": int(total_banco),
        "qtd_municipios": int(qtd_municipios),
        "qtd_postos": int(qtd_postos),
    }


def gerar_grafico_evolucao_mensal(df_mensal: pd.DataFrame, destino: Path) -> None:
    df_litro = df_mensal[df_mensal["unidade_medida"] == "R$ / litro"].copy()
    tabela = df_litro.pivot(index="ano_mes", columns="combustivel", values="preco_medio_reais")

    ordem_colunas = [
        c for c in ["GASOLINA ADITIVADA", "GASOLINA", "DIESEL S10", "DIESEL", "ETANOL"]
        if c in tabela.columns
    ]
    cores = {
        "GASOLINA ADITIVADA": "#1d4ed8",
        "GASOLINA": "#dc2626",
        "DIESEL S10": "#374151",
        "DIESEL": "#6b7280",
        "ETANOL": "#16a34a",
    }

    fig, ax = plt.subplots(figsize=(11, 5.5), dpi=150)
    for col in ordem_colunas:
        ax.plot(
            tabela.index,
            tabela[col],
            marker="o",
            linewidth=2.2,
            markersize=5,
            label=col.title(),
            color=cores.get(col),
        )

    ax.set_title(
        "Evolução Mensal dos Preços Médios de Combustíveis na Bahia (Últimos 12 Meses Fechados)",
        fontsize=12,
        fontweight="bold",
        pad=14,
    )
    ax.set_xlabel("Mês (AAAA-MM)", fontsize=10)
    ax.set_ylabel("Preço Médio (R$ / litro)", fontsize=10)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="best", frameon=True, fontsize=9)
    plt.xticks(rotation=35, ha="right")

    fig.text(
        0.01,
        0.01,
        "Fonte: ANP (Dados Abertos) | Nota: GNV (R$ / m³) não entra neste gráfico por ter unidade diferente.",
        fontsize=8,
        color="#4b5563",
    )
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino)
    plt.close(fig)


def gerar_grafico_ranking_e_etanol(
    df_ranking: pd.DataFrame,
    df_etanol: pd.DataFrame,
    destino: Path,
) -> None:
    top_caras = df_ranking.nsmallest(5, "posicao_mais_cara").sort_values("preco_medio_reais", ascending=True)
    top_baratas = df_ranking.nsmallest(5, "posicao_mais_barata").sort_values("preco_medio_reais", ascending=True)
    df_comp = pd.concat([top_baratas, top_caras], ignore_index=True)
    cores_gas = ["#16a34a"] * len(top_baratas) + ["#dc2626"] * len(top_caras)

    top_etanol = df_etanol.sort_values("relacao_percentual", ascending=True).head(10).iloc[::-1]
    cores_eta = ["#16a34a" if c == "Sim" else "#9ca3af" for c in top_etanol["etanol_compensa"]]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.8), dpi=150)

    barras1 = ax1.barh(df_comp["municipio"], df_comp["preco_medio_reais"], color=cores_gas)
    ax1.set_title("Gasolina Comum: 5 Mais Baratas vs 5 Mais Caras", fontsize=11, fontweight="bold")
    ax1.set_xlabel("Preço Médio (R$ / litro)", fontsize=9.5)
    ax1.set_xlim(0, df_comp["preco_medio_reais"].max() * 1.18)
    ax1.grid(axis="x", linestyle="--", alpha=0.35)
    for barra in barras1:
        largura = barra.get_width()
        ax1.text(largura + 0.06, barra.get_y() + barra.get_height() / 2, f"R$ {largura:.2f}", va="center", fontsize=8.5)

    barras2 = ax2.barh(top_etanol["municipio"], top_etanol["relacao_percentual"], color=cores_eta)
    ax2.axvline(70.0, color="#dc2626", linestyle="--", linewidth=1.8, label="Limite 70%")
    ax2.set_title("Top 10 Menor Relação Etanol / Gasolina (%)", fontsize=11, fontweight="bold")
    ax2.set_xlabel("Etanol / Gasolina (%)", fontsize=9.5)
    ax2.set_xlim(0, max(top_etanol["relacao_percentual"].max(), 75) * 1.15)
    ax2.grid(axis="x", linestyle="--", alpha=0.35)
    ax2.legend(loc="lower right", fontsize=9)
    for barra in barras2:
        largura = barra.get_width()
        ax2.text(largura + 0.6, barra.get_y() + barra.get_height() / 2, f"{largura:.1f}%", va="center", fontsize=8.5)

    fig.suptitle(
        "Comparativo Municipal na Bahia — Últimos 12 Meses Fechados (Verde = Melhor Custo-Benefício)",
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.01,
        0.01,
        "Fonte: ANP (Dados Abertos) | Regra prática: etanol compensa quando custa até 70% do preço da gasolina comum.",
        fontsize=8,
        color="#4b5563",
    )
    plt.tight_layout(rect=[0, 0.04, 1, 0.94])
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino)
    plt.close(fig)


def montar_bloco_datas_topo(datas_grupos: dict, agora_brt: str) -> tuple[str, str]:
    fim_ge = datas_grupos.get("gasolina_etanol", {}).get("fim")
    fim_dg = datas_grupos.get("diesel_gnv", {}).get("fim")

    if fim_ge and fim_dg and fim_ge != fim_dg:
        linha_dados = (
            f"**Dados até:** Gasolina/Etanol até `{formatar_data_br(fim_ge)}` "
            f"| Diesel/GNV até `{formatar_data_br(fim_dg)}`"
        )
        data_geral = max(fim_ge, fim_dg)
    else:
        data_geral = fim_ge or fim_dg or ""
        linha_dados = f"**Dados até:** `{formatar_data_br(data_geral)}`"

    linhas_topo = []
    if ARQUIVO_APP_URL.exists():
        url_app = ARQUIVO_APP_URL.read_text(encoding="utf-8").strip()
        if url_app:
            linhas_topo.append(f"> **App online (Streamlit):** {url_app}  ")
    linhas_topo.append(f"> {linha_dados}  ")
    linhas_topo.append(f"> **Última verificação:** `{agora_brt}`")
    bloco = "\n".join(linhas_topo)
    return bloco, data_geral


def gerar_readme_e_artefatos(
    dados: dict,
    pasta_dados: Path = PASTA_DADOS,
    caminho_resumo: Path = ARQUIVO_RESUMO,
    caminho_readme: Path = ARQUIVO_README,
) -> dict:
    agora_brt = datetime.now(FUSO_BRT).strftime("%d/%m/%Y %H:%M (BRT)")
    bloco_topo, data_geral = montar_bloco_datas_topo(dados["datas_grupos"], agora_brt)

    df_mensal = dados["df_mensal"]
    df_ranking = dados["df_ranking"]
    df_etanol = dados["df_etanol"]

    pasta_dados.mkdir(parents=True, exist_ok=True)
    df_mensal.to_csv(pasta_dados / "evolucao_mensal.csv", index=False, encoding="utf-8")
    df_ranking.to_csv(pasta_dados / "ranking_gasolina.csv", index=False, encoding="utf-8")
    df_etanol.to_csv(pasta_dados / "etanol_compensa.csv", index=False, encoding="utf-8")

    df_gas = df_mensal[df_mensal["combustivel"] == "GASOLINA"].sort_values("ano_mes")
    mes_ini_gas = df_gas.iloc[0]["ano_mes"]
    mes_fim_gas = df_gas.iloc[-1]["ano_mes"]
    preco_ini_gas = float(df_gas.iloc[0]["preco_medio_reais"])
    preco_fim_gas = float(df_gas.iloc[-1]["preco_medio_reais"])
    pico_gas = df_gas.loc[df_gas["preco_medio_reais"].idxmax()]
    min_gas = df_gas.loc[df_gas["preco_medio_reais"].idxmin()]

    mais_cara = df_ranking.nsmallest(1, "posicao_mais_cara").iloc[0]
    mais_barata = df_ranking.nsmallest(1, "posicao_mais_barata").iloc[0]
    diferenca_gas = float(mais_cara["preco_medio_reais"]) - float(mais_barata["preco_medio_reais"])

    etanol_sim = df_etanol[df_etanol["etanol_compensa"] == "Sim"]
    qtd_sim = len(etanol_sim)
    total_muns_etanol = len(df_etanol)

    if qtd_sim > 0:
        lista_etanol_sim = ", ".join(
            f"**{r.municipio}** ({r.relacao_percentual:.2f}%)"
            for r in etanol_sim.itertuples(index=False)
        )
        frase_etanol = (
            f"O etanol compensou (<= 70% da gasolina) em **{qtd_sim} de {total_muns_etanol} municípios** "
            f"pesquisados na Bahia: {lista_etanol_sim}."
        )
    else:
        melhor_eta = df_etanol.iloc[0]
        frase_etanol = (
            f"O etanol **não compensou** em nenhum dos {total_muns_etanol} municípios pesquisados "
            f"(menor relação: **{melhor_eta['municipio']}** com {melhor_eta['relacao_percentual']:.2f}%)."
        )

    linhas_caras = "\n".join(
        f"| {int(r.posicao_mais_cara)} | {r.municipio} | R$ {r.preco_medio_reais:.2f} | {int(r.qtd_coletas):,} |"
        for r in df_ranking.nsmallest(5, "posicao_mais_cara").itertuples(index=False)
    )
    linhas_baratas = "\n".join(
        f"| {int(r.posicao_mais_barata)} | {r.municipio} | R$ {r.preco_medio_reais:.2f} | {int(r.qtd_coletas):,} |"
        for r in df_ranking.nsmallest(5, "posicao_mais_barata").itertuples(index=False)
    )
    linhas_etanol = "\n".join(
        f"| {r.municipio} | R$ {r.preco_medio_etanol:.2f} | R$ {r.preco_medio_gasolina:.2f} | {r.relacao_percentual:.2f}% | **{r.etanol_compensa}** |"
        for r in df_etanol.head(10).itertuples(index=False)
    )

    readme_texto = f"""# Análise de Preços de Combustíveis na Bahia (ANP)

{bloco_topo}

Projeto de portfólio em **Python, Pandas, SQL (MySQL), Matplotlib e Streamlit** que acompanha automaticamente os preços de combustíveis automotivos na Bahia usando os dados abertos oficiais da **ANP**, sempre recortando os **últimos 12 meses de calendário fechados**.

---

## Objetivo
Responder, com base em dados públicos reais e auditados, a 3 perguntas práticas para o consumidor baiano — além de oferecer um painel interativo com **Calculadora de Viagem** em Streamlit:
1. Como o preço médio de cada combustível mudou mês a mês?
2. Quais municípios da Bahia têm a gasolina comum mais cara e mais barata?
3. Em quais municípios o etanol compensa financeiramente (preço médio de até 70% do da gasolina)?

---

## Principais conclusões (últimos 12 meses fechados: `{mes_ini_gas}` a `{mes_fim_gas}`)
- **Evolução da Gasolina Comum:** saiu de **R$ {preco_ini_gas:.2f}** em `{mes_ini_gas}` para **R$ {preco_fim_gas:.2f}** em `{mes_fim_gas}`. O maior preço médio mensal foi em **`{pico_gas['ano_mes']}` (R$ {pico_gas['preco_medio_reais']:.2f})** e o menor em **`{min_gas['ano_mes']}` (R$ {min_gas['preco_medio_reais']:.2f})**.
- **Diferença entre municípios:** a gasolina comum mais cara foi registrada em **{mais_cara['municipio']} (R$ {mais_cara['preco_medio_reais']:.2f})** e a mais barata em **{mais_barata['municipio']} (R$ {mais_barata['preco_medio_reais']:.2f})** — uma diferença média de **R$ {diferenca_gas:.2f} por litro**.
- **Etanol vs. Gasolina (regra dos 70%):** {frase_etanol}
- **Base analisada:** `{dados['total_banco']:,}` coletas no banco cobrindo `{dados['qtd_municipios']}` municípios e `{dados['qtd_postos']}` postos na Bahia.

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
{linhas_caras}

### Top 5 — Gasolina Comum mais barata
| Posição | Município | Preço Médio | Coletas |
| :---: | :--- | :---: | :---: |
{linhas_baratas}

### Top 10 — Menor relação Etanol / Gasolina (`<= 70%` compensa)
| Município | Etanol Médio | Gasolina Média | Relação | Compensa? |
| :--- | :---: | :---: | :---: | :---: |
{linhas_etanol}

---

## Fonte dos dados
- **ANP — Série Histórica de Preços de Combustíveis e de GLP (Dados Abertos):**  
  https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis

## Como rodar o painel Streamlit localmente (sem precisar de banco)
```powershell
python -m venv .venv
.\\.venv\\Scripts\\pip.exe install -r requirements.txt
.\\.venv\\Scripts\\streamlit.exe run app.py
```

## Como rodar a atualização completa com MySQL
```powershell
# Configure .env a partir de .env.example com seu MySQL 8.0
.\\.venv\\Scripts\\python.exe src\\02_carregar_banco.py
.\\.venv\\Scripts\\python.exe src\\03_gerar_relatorio.py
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
"""

    resumo = {
        "dados_ate_geral": data_geral,
        "datas_por_grupo": dados["datas_grupos"],
        "ultima_verificacao_brt": agora_brt,
        "periodo_12_meses_gasolina": {"inicio": mes_ini_gas, "fim": mes_fim_gas},
        "total_registros_banco": dados["total_banco"],
        "municipios_distintos": dados["qtd_municipios"],
        "postos_distintos": dados["qtd_postos"],
        "gasolina_mais_cara": {
            "municipio": str(mais_cara["municipio"]),
            "preco_medio": float(mais_cara["preco_medio_reais"]),
        },
        "gasolina_mais_barata": {
            "municipio": str(mais_barata["municipio"]),
            "preco_medio": float(mais_barata["preco_medio_reais"]),
        },
        "municipios_etanol_compensa": [
            {
                "municipio": str(r.municipio),
                "relacao_percentual": float(r.relacao_percentual),
            }
            for r in etanol_sim.itertuples(index=False)
        ],
        "precos_recentes_por_cidade": dados["precos_recentes_por_cidade"],
    }

    caminho_resumo.parent.mkdir(parents=True, exist_ok=True)
    caminho_resumo.write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    caminho_readme.write_text(readme_texto, encoding="utf-8")
    return resumo


def gerar_tudo() -> dict:
    dados = carregar_dados_views_mysql()
    gerar_grafico_evolucao_mensal(
        dados["df_mensal"],
        PASTA_GRAFICOS / "01_evolucao_mensal_combustiveis.png",
    )
    gerar_grafico_ranking_e_etanol(
        dados["df_ranking"],
        dados["df_etanol"],
        PASTA_GRAFICOS / "02_ranking_gasolina_e_etanol_70.png",
    )
    return gerar_readme_e_artefatos(dados)


if __name__ == "__main__":
    try:
        res = gerar_tudo()
        print("Relatório, 2 gráficos PNG, CSVs do painel e README.md gerados com sucesso!")
        print(f"  Dados até: {res['dados_ate_geral']} | Última verificação: {res['ultima_verificacao_brt']}")
    except Exception as erro:
        print(f"ERRO ao gerar relatório: {erro}", file=sys.stderr)
        sys.exit(1)

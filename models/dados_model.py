"""
Model de leitura de dados do painel.

Lê exclusivamente os arquivos já gerados a partir do MySQL em docs/
(resumo.json, dados/*.csv e graficos/*.png), sem depender de banco nem senha
e sem importar nada de interface (Streamlit).
"""

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import pandas as pd


PASTA_PROJETO = Path(__file__).resolve().parent.parent
PASTA_DOCS = PASTA_PROJETO / "docs"
ARQUIVO_RESUMO = PASTA_DOCS / "resumo.json"
PASTA_DADOS = PASTA_DOCS / "dados"
PASTA_GRAFICOS = PASTA_DOCS / "graficos"

COMBUSTIVEIS_LISTA = [
    "GASOLINA",
    "GASOLINA ADITIVADA",
    "ETANOL",
    "DIESEL",
    "DIESEL S10",
    "GNV",
]

ROTULOS_COMBUSTIVEIS = {
    "GASOLINA": "Gasolina comum",
    "GASOLINA ADITIVADA": "Gasolina aditivada",
    "ETANOL": "Etanol",
    "DIESEL": "Diesel",
    "DIESEL S10": "Diesel S10",
    "GNV": "GNV",
}


@dataclass(frozen=True)
class PrecoCidade:
    municipio: str
    combustivel: str
    preco_medio: float
    unidade_medida: str
    data_mais_recente: str
    mes_referencia: str
    qtd_coletas: int


def formatar_data_br(data_iso: str | None) -> str:
    if not data_iso:
        return "—"
    return datetime.strptime(str(data_iso)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")


def carregar_base_painel() -> dict:
    """Carrega resumo JSON, tabelas CSV e caminhos dos gráficos PNG."""
    resumo = json.loads(ARQUIVO_RESUMO.read_text(encoding="utf-8"))
    df_mensal = pd.read_csv(PASTA_DADOS / "evolucao_mensal.csv")
    df_ranking = pd.read_csv(PASTA_DADOS / "ranking_gasolina.csv")
    df_etanol = pd.read_csv(PASTA_DADOS / "etanol_compensa.csv")
    graficos = {
        "evolucao_mensal": PASTA_GRAFICOS / "01_evolucao_mensal_combustiveis.png",
        "ranking_e_etanol": PASTA_GRAFICOS / "02_ranking_gasolina_e_etanol_70.png",
    }
    return {
        "resumo": resumo,
        "df_mensal": df_mensal,
        "df_ranking": df_ranking,
        "df_etanol": df_etanol,
        "graficos": graficos,
    }


def listar_cidades(resumo: dict) -> list[str]:
    return sorted(resumo.get("precos_recentes_por_cidade", {}).keys())


def obter_preco_cidade(resumo: dict, municipio: str, combustivel: str) -> PrecoCidade | None:
    """
    Retorna a média mais recente de um combustível em uma cidade.
    Se não houver dado na ANP para aquela cidade/combustível, retorna None (nunca inventa).
    """
    info = resumo.get("precos_recentes_por_cidade", {}).get(municipio, {}).get(combustivel)
    if not info:
        return None
    return PrecoCidade(
        municipio=municipio,
        combustivel=combustivel,
        preco_medio=float(info["preco_medio"]),
        unidade_medida=str(info["unidade_medida"]),
        data_mais_recente=str(info["data_mais_recente"]),
        mes_referencia=str(info["mes_referencia"]),
        qtd_coletas=int(info["qtd_coletas"]),
    )


def obter_resumo_topo(resumo: dict) -> dict:
    """Monta as datas legíveis do topo, separando os grupos quando terminarem em datas diferentes."""
    grupos = resumo.get("datas_por_grupo", {})
    fim_ge = grupos.get("gasolina_etanol", {}).get("fim")
    fim_dg = grupos.get("diesel_gnv", {}).get("fim")

    if fim_ge and fim_dg and fim_ge != fim_dg:
        texto_dados = (
            f"Gasolina/Etanol até {formatar_data_br(fim_ge)} | "
            f"Diesel/GNV até {formatar_data_br(fim_dg)}"
        )
    else:
        texto_dados = f"dados até {formatar_data_br(resumo.get('dados_ate_geral'))}"

    return {
        "texto_dados": texto_dados,
        "ultima_verificacao_brt": str(resumo.get("ultima_verificacao_brt", "—")),
        "total_registros": int(resumo.get("total_registros_banco", 0)),
        "municipios_distintos": int(resumo.get("municipios_distintos", 0)),
        "postos_distintos": int(resumo.get("postos_distintos", 0)),
    }


def filtrar_tabelas_bahia(
    df_mensal: pd.DataFrame,
    df_ranking: pd.DataFrame,
    df_etanol: pd.DataFrame,
    combustiveis_sel: list[str],
    municipios_sel: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Aplica os filtros selecionados na aba 'Preços na Bahia'."""
    mensal = (
        df_mensal[df_mensal["combustivel"].isin(combustiveis_sel)].copy()
        if combustiveis_sel
        else df_mensal.iloc[0:0].copy()
    )
    ranking = (
        df_ranking[df_ranking["municipio"].isin(municipios_sel)].copy()
        if municipios_sel
        else df_ranking.copy()
    )
    etanol = (
        df_etanol[df_etanol["municipio"].isin(municipios_sel)].copy()
        if municipios_sel
        else df_etanol.copy()
    )
    return mensal, ranking, etanol

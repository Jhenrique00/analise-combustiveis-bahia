"""
Controller de preços e dados da Bahia.

Orquestra as chamadas ao models/dados_model.py para fornecer à View
as informações do topo, a lista de cidades, os preços mais recentes por
cidade/combustível e as tabelas filtradas da aba 'Preços na Bahia'.
"""

from models import dados_model


def obter_base_painel() -> dict:
    return dados_model.carregar_base_painel()


def obter_info_topo(resumo: dict) -> dict:
    return dados_model.obter_resumo_topo(resumo)


def obter_cidades(resumo: dict) -> list[str]:
    return dados_model.listar_cidades(resumo)


def obter_combustiveis() -> list[str]:
    return list(dados_model.COMBUSTIVEIS_LISTA)


def obter_rotulo_combustivel(combustivel: str) -> str:
    return dados_model.ROTULOS_COMBUSTIVEIS.get(combustivel, combustivel)


def consultar_preco_cidade(resumo: dict, municipio: str, combustivel: str) -> dados_model.PrecoCidade | None:
    return dados_model.obter_preco_cidade(resumo, municipio, combustivel)


def formatar_data_br(data_iso: str | None) -> str:
    return dados_model.formatar_data_br(data_iso)


def obter_tabelas_filtradas(
    base: dict,
    combustiveis_sel: list[str],
    municipios_sel: list[str],
):
    return dados_model.filtrar_tabelas_bahia(
        base["df_mensal"],
        base["df_ranking"],
        base["df_etanol"],
        combustiveis_sel,
        municipios_sel,
    )

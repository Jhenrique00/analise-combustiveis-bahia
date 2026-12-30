"""
Ponto de entrada do painel Streamlit (organização MVC adaptada).

- models/      : leitura dos arquivos gerados pelo MySQL (docs/) e cálculos puros.
- controllers/ : validação das entradas e ligação entre View e Model.
- views/       : interface Streamlit sem cálculos matemáticos.
"""

import streamlit as st
from controllers import precos_controller
from views import calculadora_view, layout_view, precos_bahia_view


@st.cache_data
def _carregar_dados_cache() -> dict:
    return precos_controller.obter_base_painel()


def main() -> None:
    layout_view.configurar_pagina()
    base = _carregar_dados_cache()
    info_topo = precos_controller.obter_info_topo(base["resumo"])
    layout_view.renderizar_cabecalho(info_topo)

    aba_calc, aba_precos = st.tabs(["Calcular viagem", "Preços na Bahia"])
    with aba_calc:
        calculadora_view.renderizar_calculadora(base["resumo"])
    with aba_precos:
        precos_bahia_view.renderizar_precos_bahia(base)


if __name__ == "__main__":
    main()

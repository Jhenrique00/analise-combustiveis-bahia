"""View da aba 'Preços na Bahia' (gráficos PNG, filtros na área principal e tabelas)."""

import streamlit as st
from controllers import precos_controller


def renderizar_precos_bahia(base: dict) -> None:
    st.subheader("Evolução e comparativo nos últimos 12 meses fechados")
    st.image(str(base["graficos"]["evolucao_mensal"]), width="stretch")
    st.image(str(base["graficos"]["ranking_e_etanol"]), width="stretch")

    st.divider()
    st.subheader("Explorar tabelas com filtros")

    comb_opcoes = sorted(base["df_mensal"]["combustivel"].unique().tolist())
    mun_opcoes = sorted(base["df_ranking"]["municipio"].unique().tolist())

    comb_sel = st.multiselect(
        "Combustíveis (evolução mensal)",
        options=comb_opcoes,
        default=[c for c in ("GASOLINA", "ETANOL") if c in comb_opcoes],
        key="filtro_combustiveis_ba",
    )
    mun_sel = st.multiselect(
        "Municípios (ranking e etanol 70%)",
        options=mun_opcoes,
        default=[],
        key="filtro_municipios_ba",
    )

    df_mensal, df_ranking, df_etanol = precos_controller.obter_tabelas_filtradas(
        base, comb_sel, mun_sel
    )

    st.markdown("**Evolução mensal filtrada (R$)**")
    if df_mensal.empty:
        st.info("Selecione pelo menos um combustível acima para ver a evolução mensal.")
    else:
        st.dataframe(
            df_mensal[["ano_mes", "combustivel", "unidade_medida", "preco_medio_reais", "qtd_coletas"]],
            width="stretch",
            hide_index=True,
        )

    st.markdown("**Ranking da gasolina comum (R$/L)**")
    st.dataframe(
        df_ranking[["posicao_mais_cara", "municipio", "preco_medio_reais", "qtd_coletas"]],
        width="stretch",
        hide_index=True,
    )

    st.markdown("**Etanol vs. gasolina (regra dos 70%)**")
    st.dataframe(
        df_etanol[["municipio", "preco_medio_etanol", "preco_medio_gasolina", "relacao_percentual", "etanol_compensa"]],
        width="stretch",
        hide_index=True,
    )

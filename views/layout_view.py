"""View de layout geral, estilos responsivos (sem barra lateral) e cabeçalho."""

import streamlit as st


def configurar_pagina() -> None:
    st.set_page_config(
        page_title="Combustíveis na Bahia (ANP)",
        layout="centered",
        initial_sidebar_state="collapsed",
    )
    st.markdown(
        """
        <style>
          [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {
            display: none !important;
          }
          .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 820px;
          }
          .passo-titulo {
            font-size: 1.05rem;
            font-weight: 700;
            margin: 0.85rem 0 0.3rem 0;
            color: var(--text-color, inherit);
            border-bottom: 1px solid rgba(148, 163, 184, 0.35);
            padding-bottom: 0.2rem;
          }
          .card-destaque {
            background: #eff6ff;
            border: 2px solid #1d4ed8;
            border-radius: 12px;
            padding: 18px 20px;
            text-align: center;
            margin: 12px 0 14px 0;
          }
          .card-destaque .rotulo {
            font-size: 0.92rem;
            color: #1e3a8a;
            font-weight: 600;
          }
          .card-destaque .valor {
            font-size: 2.15rem;
            font-weight: 800;
            color: #1e40af;
            margin-top: 2px;
            line-height: 1.15;
          }
          .card-destaque .sub {
            font-size: 0.85rem;
            color: #334155;
            margin-top: 4px;
          }
          .card-comparacao {
            background: #f0fdf4;
            border: 1px solid #86efac;
            border-radius: 10px;
            padding: 14px 16px;
            margin: 12px 0;
            font-size: 0.95rem;
            color: #14532d;
          }
          .conta-box {
            background: #f8fafc;
            border: 1px solid #cbd5e1;
            border-radius: 8px;
            padding: 12px 14px;
            margin: 10px 0 12px 0;
            font-size: 0.9rem;
            color: #1e293b;
            word-wrap: break-word;
          }
          @media (max-width: 600px) {
            .block-container {
              padding-left: 0.9rem;
              padding-right: 0.9rem;
            }
            .card-destaque .valor {
              font-size: 1.8rem;
            }
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


def renderizar_cabecalho(info_topo: dict) -> None:
    st.title("Combustíveis na Bahia (ANP)")
    st.markdown(
        f"Compare preços reais de combustíveis na Bahia e estime o gasto da sua viagem — "
        f"**{info_topo['texto_dados']}** (última verificação: `{info_topo['ultima_verificacao_brt']}`)."
    )

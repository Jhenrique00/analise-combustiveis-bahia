"""
View da aba 'Calcular viagem' (5 passos guiados, sem lógica de cálculo).

- Sem barra lateral; tudo empilhado e legível também no celular.
- Unidade explícita em todo campo (R$, km, km/L, L/h, horas, minutos, km/h).
- Ao mudar qualquer entrada, o resultado antigo sai imediatamente da tela.
- Sem dado na cidade: avisa e deixa o campo vazio para digitação manual.
"""

import streamlit as st
from controllers import precos_controller
from controllers.viagem_controller import EntradaViagem, RespostaViagem, processar_viagem


def _formatar_brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _formatar_num(valor: float, casas: int = 2) -> str:
    return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _renderizar_campo_preco(
    resumo: dict,
    papel: str,
    cidade: str,
    combustivel: str,
) -> float | None:
    unidade_preco = "R$/m³" if combustivel == "GNV" else "R$/L"
    info = precos_controller.consultar_preco_cidade(resumo, cidade, combustivel)
    chave_widget = f"preco_{papel}_{cidade}_{combustivel}"

    if info is not None:
        dt_br = precos_controller.formatar_data_br(info.data_mais_recente)
        st.caption(
            f"Média ANP em **{cidade}** ({info.mes_referencia}): "
            f"**{_formatar_brl(info.preco_medio)}** ({info.unidade_medida}) • "
            f"última coleta em **{dt_br}** ({info.qtd_coletas} coletas). Você pode editar abaixo."
        )
        return st.number_input(
            f"Preço em {cidade} ({unidade_preco})",
            min_value=0.0,
            value=float(info.preco_medio),
            step=0.01,
            format="%.2f",
            key=chave_widget,
        )

    rotulo_comb = precos_controller.obter_rotulo_combustivel(combustivel)
    st.warning(
        f"Sem dado recente de **{rotulo_comb}** em **{cidade}** na ANP. "
        f"Nenhum preço foi inventado — digite o valor em {unidade_preco} abaixo."
    )
    return st.number_input(
        f"Preço em {cidade} ({unidade_preco}) — digite manualmente",
        min_value=0.0,
        value=None,
        step=0.01,
        format="%.2f",
        placeholder=f"Ex.: 6.00 ({unidade_preco})",
        key=chave_widget,
    )


def _renderizar_resultado(resposta: RespostaViagem) -> None:
    if not resposta.ok:
        for msg in resposta.erros:
            st.error(msg)
        return

    res = resposta.resultado
    assert res is not None

    sub_destaque = f"Abastecendo em {res.cidade_origem}"
    if res.ida_e_volta:
        sub_destaque += " • ida e volta incluídas"

    st.markdown(
        f"""
        <div class="card-destaque">
          <div class="rotulo">Custo total estimado</div>
          <div class="valor">{_formatar_brl(res.custo_total_origem)}</div>
          <div class="sub">{sub_destaque}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Métricas abaixo do custo total (custo por hora só aparece quando houver tempo)
    metricas: list[tuple[str, str]] = [
        (
            "Combustível estimado",
            f"{_formatar_num(res.quantidade_combustivel, 2)} {res.unidade_volume}",
        )
    ]
    if res.distancia_total_km is not None:
        metricas.append(("Distância total", f"{_formatar_num(res.distancia_total_km, 1)} km"))
    if res.custo_por_hora_origem is not None:
        metricas.append(("Custo por hora", f"{_formatar_brl(res.custo_por_hora_origem)}/h"))

    cols = st.columns(len(metricas))
    for col, (rotulo, valor) in zip(cols, metricas):
        col.metric(rotulo, valor)

    # Comparação origem vs destino quando o trajeto for entre duas cidades
    if res.tipo_trajeto == "entre_cidades" and res.cidade_destino and res.custo_total_destino is not None:
        if res.mais_barato_em == "origem":
            linha_melhor = (
                f"Mais barato abastecendo na <strong>origem ({res.cidade_origem})</strong> — "
                f"economia de <strong>{_formatar_brl(res.diferenca_origem_destino or 0.0)}</strong>."
            )
        elif res.mais_barato_em == "destino":
            linha_melhor = (
                f"Mais barato abastecendo no <strong>destino ({res.cidade_destino})</strong> — "
                f"economia de <strong>{_formatar_brl(res.diferenca_origem_destino or 0.0)}</strong>."
            )
        else:
            linha_melhor = "Os dois preços resultam no <strong>mesmo custo total</strong>."

        st.markdown(
            f"""
            <div class="card-comparacao">
              <strong>Comparação entre cidades</strong><br/>
              • Origem ({res.cidade_origem} — {_formatar_brl(res.preco_origem)}/{res.unidade_volume}):
                <strong>{_formatar_brl(res.custo_total_origem)}</strong><br/>
              • Destino ({res.cidade_destino} — {_formatar_brl(res.preco_destino or 0.0)}/{res.unidade_volume}):
                <strong>{_formatar_brl(res.custo_total_destino)}</strong><br/>
              • Diferença: <strong>{_formatar_brl(res.diferenca_origem_destino or 0.0)}</strong> — {linha_melhor}
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown(
        f'<div class="conta-box"><strong>Conta usada:</strong> {res.conta_usada}</div>',
        unsafe_allow_html=True,
    )
    st.warning(f"**Aviso:** {res.aviso_estimativa}")


def renderizar_calculadora(resumo: dict) -> None:
    cidades = precos_controller.obter_cidades(resumo)
    combustiveis = precos_controller.obter_combustiveis()
    idx_salvador = cidades.index("SALVADOR") if "SALVADOR" in cidades else 0

    # -------------------------------------------------------------------------
    # PASSO 1 — TRAJETO
    # -------------------------------------------------------------------------
    st.markdown('<div class="passo-titulo">1. Trajeto</div>', unsafe_allow_html=True)
    tipo_label = st.radio(
        "Tipo de trajeto",
        options=["Dentro de uma cidade", "Entre duas cidades"],
        horizontal=True,
        label_visibility="collapsed",
        key="calc_tipo_trajeto",
    )
    tipo_trajeto = "entre_cidades" if tipo_label == "Entre duas cidades" else "dentro_cidade"

    cidade_origem = st.selectbox("Cidade de origem (BA)", cidades, index=idx_salvador, key="calc_origem")
    cidade_destino: str | None = None
    if tipo_trajeto == "entre_cidades":
        idx_dest_padrao = next(
            (i for i, c in enumerate(cidades) if c != cidade_origem and c == "FEIRA DE SANTANA"),
            1 if idx_salvador == 0 and len(cidades) > 1 else 0,
        )
        cidade_destino = st.selectbox(
            "Cidade de destino (BA)",
            cidades,
            index=idx_dest_padrao,
            key="calc_destino",
        )

    ida_e_volta = st.checkbox("Ida e volta (dobra a distância ou o tempo informado)", value=False, key="calc_ida_volta")

    # -------------------------------------------------------------------------
    # PASSO 2 — CARRO
    # -------------------------------------------------------------------------
    st.markdown('<div class="passo-titulo">2. Carro</div>', unsafe_allow_html=True)
    combustivel = st.selectbox(
        "Combustível",
        combustiveis,
        index=0,
        format_func=precos_controller.obter_rotulo_combustivel,
        key="calc_combustivel",
    )

    unidade_cons = "km/m³" if combustivel == "GNV" else "km/L"
    unidade_cons_h = "m³/h" if combustivel == "GNV" else "L/h"

    modo_cons_label = st.radio(
        "Como você sabe o consumo do carro?",
        options=[f"Por distância ({unidade_cons})", f"Por tempo ({unidade_cons_h})"],
        horizontal=True,
        key="calc_modo_consumo",
    )
    modo_consumo = "km_l" if modo_cons_label.startswith("Por distância") else "l_h"

    st.caption(
        f"**Entenda:** **{unidade_cons}** indica quantos km o carro anda com 1 unidade "
        f"(ex.: `12 {unidade_cons}` = 12 km por litro). "
        f"**{unidade_cons_h}** indica quantas unidades gasta por hora "
        f"(ex.: `4 {unidade_cons_h}` = 4 litros por hora)."
    )

    consumo_km_l: float | None = None
    consumo_l_h: float | None = None
    if modo_consumo == "km_l":
        consumo_km_l = st.number_input(
            f"Consumo do carro ({unidade_cons})",
            min_value=0.0,
            value=12.0,
            step=0.5,
            format="%.2f",
            key="calc_consumo_kml",
        )
    else:
        consumo_l_h = st.number_input(
            f"Consumo do carro ({unidade_cons_h})",
            min_value=0.0,
            value=4.0,
            step=0.5,
            format="%.2f",
            key="calc_consumo_lh",
        )

    # -------------------------------------------------------------------------
    # PASSO 3 — VIAGEM
    # -------------------------------------------------------------------------
    st.markdown('<div class="passo-titulo">3. Viagem</div>', unsafe_allow_html=True)
    distancia_km: float | None = None
    horas: int | None = None
    minutos: int | None = None
    velocidade_kmh: float | None = None

    if modo_consumo == "km_l":
        modo_viagem_label = st.radio(
            "O que você sabe sobre a viagem?",
            options=["Sei a distância (km)", "Sei o tempo"],
            horizontal=True,
            key="calc_modo_viagem",
        )
        modo_viagem = "distancia" if modo_viagem_label == "Sei a distância (km)" else "tempo"
    else:
        st.caption(f"No modo **{unidade_cons_h}**, informe a duração da viagem (horas e minutos).")
        modo_viagem = "tempo"

    if modo_viagem == "distancia":
        distancia_km = st.number_input(
            "Distância do trecho (km)",
            min_value=0.0,
            value=100.0,
            step=1.0,
            format="%.1f",
            key="calc_distancia_km",
        )
    else:
        c_h, c_m = st.columns(2)
        with c_h:
            horas = st.number_input("Duração — Horas (horas)", min_value=0, value=3, step=1, key="calc_horas")
        with c_m:
            minutos = st.number_input(
                "Duração — Minutos (minutos, 0 a 59)",
                min_value=0,
                max_value=59,
                value=0,
                step=1,
                key="calc_minutos",
            )
        if modo_consumo == "km_l":
            velocidade_kmh = st.number_input(
                "Velocidade média (km/h)",
                min_value=0.0,
                value=80.0,
                step=1.0,
                format="%.1f",
                key="calc_velocidade",
            )

    # -------------------------------------------------------------------------
    # PASSO 4 — PREÇO
    # -------------------------------------------------------------------------
    st.markdown('<div class="passo-titulo">4. Preço</div>', unsafe_allow_html=True)
    preco_origem = _renderizar_campo_preco(resumo, "origem", cidade_origem, combustivel)
    preco_destino: float | None = None
    if tipo_trajeto == "entre_cidades" and cidade_destino:
        preco_destino = _renderizar_campo_preco(resumo, "destino", cidade_destino, combustivel)

    # -------------------------------------------------------------------------
    # PASSO 5 — BOTÃO CALCULAR + LIMPEZA AUTOMÁTICA DE RESULTADO ANTIGO
    # -------------------------------------------------------------------------
    st.markdown('<div class="passo-titulo">5. Calcular</div>', unsafe_allow_html=True)
    assinatura_atual = (
        tipo_trajeto,
        cidade_origem,
        cidade_destino,
        ida_e_volta,
        combustivel,
        modo_consumo,
        modo_viagem,
        consumo_km_l,
        consumo_l_h,
        distancia_km,
        horas,
        minutos,
        velocidade_kmh,
        preco_origem,
        preco_destino,
    )

    if st.button("Calcular", type="primary", width="stretch", key="btn_calcular_viagem"):
        entrada = EntradaViagem(
            tipo_trajeto=tipo_trajeto,
            cidade_origem=cidade_origem,
            cidade_destino=cidade_destino,
            ida_e_volta=ida_e_volta,
            combustivel=combustivel,
            modo_consumo=modo_consumo,
            modo_viagem=modo_viagem,
            consumo_km_l=consumo_km_l,
            consumo_l_h=consumo_l_h,
            distancia_km=distancia_km,
            horas=horas,
            minutos=minutos,
            velocidade_kmh=velocidade_kmh,
            preco_origem=preco_origem,
            preco_destino=preco_destino,
        )
        st.session_state["calc_assinatura"] = assinatura_atual
        st.session_state["calc_resposta"] = processar_viagem(entrada)
    elif st.session_state.get("calc_assinatura") != assinatura_atual:
        # Ao mudar qualquer entrada, limpa imediatamente o resultado anterior
        st.session_state.pop("calc_resposta", None)
        st.session_state.pop("calc_assinatura", None)

    resposta_salva = st.session_state.get("calc_resposta")
    if resposta_salva is not None:
        _renderizar_resultado(resposta_salva)

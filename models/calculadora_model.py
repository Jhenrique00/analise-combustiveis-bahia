"""
Model de cálculo puro da Calculadora de Viagem (ZERO dependência de interface).

Modos suportados:
- Trajeto: 'dentro_cidade' ou 'entre_cidades' (com opção ida_e_volta).
- Consumo: 'km_l' (distância por litro) ou 'l_h' (litros por hora).
- Viagem:
  * No modo 'km_l': 'distancia' (km) OU 'tempo' (horas, minutos e velocidade média km/h).
  * No modo 'l_h': sempre 'tempo' (horas e minutos; não calcula distância).
- Custo por hora: calculado SOMENTE quando houver tempo informado.
"""

from dataclasses import dataclass


AVISO_ESTIMATIVA_PADRAO = (
    "Esta é uma estimativa e não considera o combustível que já está no tanque. "
    "O gasto real varia conforme trânsito, relevo, carga, velocidade e uso do ar-condicionado."
)


def _fmt_br(valor: float, casas: int = 2) -> str:
    return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


@dataclass(frozen=True)
class ResultadoViagemMVC:
    tipo_trajeto: str               # "dentro_cidade" ou "entre_cidades"
    cidade_origem: str
    cidade_destino: str | None
    combustivel: str
    unidade_volume: str             # "L" ou "m³" (GNV)
    ida_e_volta: bool
    modo_consumo: str               # "km_l" ou "l_h"
    modo_viagem: str                # "distancia" ou "tempo"
    distancia_total_km: float | None
    duracao_total_horas: float | None
    quantidade_combustivel: float
    preco_origem: float
    custo_total_origem: float
    custo_por_hora_origem: float | None
    preco_destino: float | None
    custo_total_destino: float | None
    diferenca_origem_destino: float | None
    mais_barato_em: str | None      # "origem", "destino" ou "empate"
    conta_usada: str
    aviso_estimativa: str = AVISO_ESTIMATIVA_PADRAO


def calcular_orcamento_viagem(
    *,
    tipo_trajeto: str,
    cidade_origem: str,
    combustivel: str,
    ida_e_volta: bool,
    modo_consumo: str,
    modo_viagem: str,
    preco_origem: float,
    cidade_destino: str | None = None,
    preco_destino: float | None = None,
    distancia_km: float | None = None,
    horas: int | float | None = None,
    minutos: int | float | None = None,
    velocidade_kmh: float | None = None,
    consumo_km_l: float | None = None,
    consumo_l_h: float | None = None,
) -> ResultadoViagemMVC:
    """
    Executa os cálculos da viagem a partir de valores já validados pelo Controller.
    """
    fator = 2 if ida_e_volta else 1
    etiqueta_ida_volta = " × 2 (ida e volta)" if ida_e_volta else ""
    unidade_vol = "m³" if combustivel == "GNV" else "L"
    unidade_cons = "km/m³" if combustivel == "GNV" else "km/L"
    unidade_cons_h = "m³/h" if combustivel == "GNV" else "L/h"

    distancia_total: float | None = None
    duracao_total: float | None = None
    passos_conta: list[str] = []

    if modo_consumo == "km_l":
        if consumo_km_l is None or consumo_km_l <= 0:
            raise ValueError(f"O consumo ({unidade_cons}) deve ser maior que zero.")

        if modo_viagem == "distancia":
            if distancia_km is None or distancia_km <= 0:
                raise ValueError("A distância (km) deve ser maior que zero.")
            distancia_total = distancia_km * fator
            litros = distancia_total / consumo_km_l
            passos_conta.append(
                f"Distância: {_fmt_br(distancia_km, 1)} km{etiqueta_ida_volta} = {_fmt_br(distancia_total, 1)} km"
            )
            passos_conta.append(
                f"Volume: {_fmt_br(distancia_total, 1)} km ÷ {_fmt_br(consumo_km_l, 2)} {unidade_cons} = {_fmt_br(litros, 2)} {unidade_vol}"
            )
        elif modo_viagem == "tempo":
            if velocidade_kmh is None or velocidade_kmh <= 0:
                raise ValueError("A velocidade média (km/h) deve ser maior que zero.")
            h = 0.0 if horas is None else float(horas)
            m = 0.0 if minutos is None else float(minutos)
            duracao_base = h + (m / 60.0)
            if duracao_base <= 0:
                raise ValueError("A duração total deve ser maior que zero.")
            duracao_total = duracao_base * fator
            distancia_total = velocidade_kmh * duracao_total
            litros = distancia_total / consumo_km_l
            passos_conta.append(
                f"Tempo: {_fmt_br(duracao_base, 2)} h{etiqueta_ida_volta} = {_fmt_br(duracao_total, 2)} h"
            )
            passos_conta.append(
                f"Distância: {_fmt_br(velocidade_kmh, 1)} km/h × {_fmt_br(duracao_total, 2)} h = {_fmt_br(distancia_total, 1)} km"
            )
            passos_conta.append(
                f"Volume: {_fmt_br(distancia_total, 1)} km ÷ {_fmt_br(consumo_km_l, 2)} {unidade_cons} = {_fmt_br(litros, 2)} {unidade_vol}"
            )
        else:
            raise ValueError("Modo de viagem inválido. Use 'distancia' ou 'tempo'.")

    elif modo_consumo == "l_h":
        if consumo_l_h is None or consumo_l_h <= 0:
            raise ValueError(f"O consumo ({unidade_cons_h}) deve ser maior que zero.")
        h = 0.0 if horas is None else float(horas)
        m = 0.0 if minutos is None else float(minutos)
        duracao_base = h + (m / 60.0)
        if duracao_base <= 0:
            raise ValueError("A duração total deve ser maior que zero.")
        duracao_total = duracao_base * fator
        distancia_total = None
        litros = consumo_l_h * duracao_total
        passos_conta.append(
            f"Tempo: {_fmt_br(duracao_base, 2)} h{etiqueta_ida_volta} = {_fmt_br(duracao_total, 2)} h"
        )
        passos_conta.append(
            f"Volume: {_fmt_br(consumo_l_h, 2)} {unidade_cons_h} × {_fmt_br(duracao_total, 2)} h = {_fmt_br(litros, 2)} {unidade_vol}"
        )
    else:
        raise ValueError("Modo de consumo inválido. Use 'km_l' ou 'l_h'.")

    if preco_origem <= 0:
        raise ValueError("O preço na origem (R$) deve ser maior que zero.")

    custo_origem = litros * preco_origem
    passos_conta.append(
        f"Custo ({cidade_origem}): {_fmt_br(litros, 2)} {unidade_vol} × R$ {_fmt_br(preco_origem, 2)} = R$ {_fmt_br(custo_origem, 2)}"
    )

    custo_hora_origem: float | None = None
    if duracao_total is not None and duracao_total > 0:
        custo_hora_origem = custo_origem / duracao_total
        passos_conta.append(
            f"Custo por hora ({cidade_origem}): R$ {_fmt_br(custo_origem, 2)} ÷ {_fmt_br(duracao_total, 2)} h = R$ {_fmt_br(custo_hora_origem, 2)}/h"
        )

    custo_destino: float | None = None
    diferenca: float | None = None
    mais_barato: str | None = None
    destino_final: str | None = None

    if tipo_trajeto == "entre_cidades":
        if not cidade_destino:
            raise ValueError("Selecione a cidade de destino.")
        if preco_destino is None or preco_destino <= 0:
            raise ValueError("O preço no destino (R$) deve ser maior que zero.")
        destino_final = cidade_destino
        custo_destino = litros * preco_destino
        diferenca = abs(round(custo_origem, 2) - round(custo_destino, 2))
        if round(custo_origem, 2) < round(custo_destino, 2):
            mais_barato = "origem"
        elif round(custo_destino, 2) < round(custo_origem, 2):
            mais_barato = "destino"
        else:
            mais_barato = "empate"
        passos_conta.append(
            f"Custo ({cidade_destino}): {_fmt_br(litros, 2)} {unidade_vol} × R$ {_fmt_br(preco_destino, 2)} = R$ {_fmt_br(custo_destino, 2)}"
        )

    return ResultadoViagemMVC(
        tipo_trajeto=tipo_trajeto,
        cidade_origem=cidade_origem,
        cidade_destino=destino_final,
        combustivel=combustivel,
        unidade_volume=unidade_vol,
        ida_e_volta=ida_e_volta,
        modo_consumo=modo_consumo,
        modo_viagem=modo_viagem if modo_consumo == "km_l" else "tempo",
        distancia_total_km=round(distancia_total, 2) if distancia_total is not None else None,
        duracao_total_horas=round(duracao_total, 4) if duracao_total is not None else None,
        quantidade_combustivel=round(litros, 2),
        preco_origem=round(preco_origem, 2),
        custo_total_origem=round(custo_origem, 2),
        custo_por_hora_origem=round(custo_hora_origem, 2) if custo_hora_origem is not None else None,
        preco_destino=round(preco_destino, 2) if preco_destino is not None else None,
        custo_total_destino=round(custo_destino, 2) if custo_destino is not None else None,
        diferenca_origem_destino=round(diferenca, 2) if diferenca is not None else None,
        mais_barato_em=mais_barato,
        conta_usada=" • ".join(passos_conta),
    )

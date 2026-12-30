"""
Lógica pura da Calculadora de Viagem (reutilizável e testável).

Regras:
- Modo 'km_l': exige velocidade média (> 0) e consumo em km/L (> 0); retorna distância, litros, custo total e custo/hora.
- Modo 'l_h': exige consumo em L/h (> 0); NÃO calcula distância estimada (retorna None), retorna litros, custo total e custo/hora.
- Duração em horas e minutos: não aceita negativos, nem duração total igual a zero, nem minutos >= 60.
- Preço do combustível: deve ser > 0.
- Comparação Gasolina vs Etanol: só calcula quando ambos os consumos (gasolina e etanol) forem informados e > 0.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ResultadoViagem:
    duracao_horas: float
    distancia_km: float | None  # Somente no modo km/L
    litros: float
    custo_total: float
    custo_por_hora: float
    aviso: str = "Valores aproximados: o consumo real varia conforme trânsito, relevo, carga e ar-condicionado."


def _validar_numero_positivo(valor: float | None, nome: str) -> float:
    if valor is None:
        raise ValueError(f"O campo '{nome}' é obrigatório.")
    if valor <= 0:
        raise ValueError(f"O campo '{nome}' deve ser maior que zero.")
    return float(valor)


def calcular_duracao_horas(horas: int | float | None, minutos: int | float | None) -> float:
    if horas is None and minutos is None:
        raise ValueError("Informe a duração da viagem (horas e/ou minutos).")
    h = 0.0 if horas is None else float(horas)
    m = 0.0 if minutos is None else float(minutos)
    if h < 0 or m < 0:
        raise ValueError("Horas e minutos não podem ser negativos.")
    if m >= 60:
        raise ValueError("Minutos devem ficar entre 0 e 59.")
    total_horas = h + (m / 60.0)
    if total_horas <= 0:
        raise ValueError("A duração total da viagem deve ser maior que zero.")
    return total_horas


def calcular_viagem(
    *,
    modo: str,
    horas: int | float | None,
    minutos: int | float | None,
    preco_litro: float | None,
    velocidade_kmh: float | None = None,
    consumo_km_l: float | None = None,
    consumo_l_h: float | None = None,
) -> ResultadoViagem:
    duracao_horas = calcular_duracao_horas(horas, minutos)
    preco = _validar_numero_positivo(preco_litro, "preço do combustível")

    if modo == "km_l":
        vel = _validar_numero_positivo(velocidade_kmh, "velocidade média (km/h)")
        cons = _validar_numero_positivo(consumo_km_l, "consumo (km/L)")
        distancia = vel * duracao_horas
        litros = distancia / cons
    elif modo == "l_h":
        cons_h = _validar_numero_positivo(consumo_l_h, "consumo (L/h)")
        distancia = None
        litros = cons_h * duracao_horas
    else:
        raise ValueError("Modo inválido. Use 'km_l' ou 'l_h'.")

    custo_total = litros * preco
    custo_por_hora = custo_total / duracao_horas

    return ResultadoViagem(
        duracao_horas=round(duracao_horas, 4),
        distancia_km=round(distancia, 2) if distancia is not None else None,
        litros=round(litros, 2),
        custo_total=round(custo_total, 2),
        custo_por_hora=round(custo_por_hora, 2),
    )


def comparar_gasolina_etanol(
    *,
    modo: str,
    horas: int | float | None,
    minutos: int | float | None,
    preco_gasolina: float | None,
    preco_etanol: float | None,
    velocidade_kmh: float | None = None,
    consumo_gasolina: float | None = None,
    consumo_etanol: float | None = None,
) -> dict | None:
    """
    Só compara gasolina e etanol quando os dois consumos do carro forem informados.
    Se um deles estiver vazio (None), retorna None sem inventar valor.
    """
    if consumo_gasolina is None or consumo_etanol is None:
        return None
    if preco_gasolina is None or preco_etanol is None:
        raise ValueError("Não há preço disponível para gasolina e etanol nesta cidade.")

    kwargs_base = {"modo": modo, "horas": horas, "minutos": minutos, "velocidade_kmh": velocidade_kmh}
    if modo == "km_l":
        res_gas = calcular_viagem(**kwargs_base, preco_litro=preco_gasolina, consumo_km_l=consumo_gasolina)
        res_eta = calcular_viagem(**kwargs_base, preco_litro=preco_etanol, consumo_km_l=consumo_etanol)
    else:
        res_gas = calcular_viagem(**kwargs_base, preco_litro=preco_gasolina, consumo_l_h=consumo_gasolina)
        res_eta = calcular_viagem(**kwargs_base, preco_litro=preco_etanol, consumo_l_h=consumo_etanol)

    diferenca = round(abs(res_gas.custo_total - res_eta.custo_total), 2)
    if res_eta.custo_total < res_gas.custo_total:
        mais_barato = "ETANOL"
    elif res_gas.custo_total < res_eta.custo_total:
        mais_barato = "GASOLINA"
    else:
        mais_barato = "EMPATE"

    return {
        "gasolina": res_gas,
        "etanol": res_eta,
        "mais_barato": mais_barato,
        "economia_reais": diferenca,
    }

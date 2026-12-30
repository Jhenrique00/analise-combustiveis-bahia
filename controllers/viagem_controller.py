"""
Controller da Calculadora de Viagem.

Recebe os valores brutos da View, valida todos os campos aplicáveis ao modo
escolhido (dizendo o que está errado e como corrigir), chama o Model e devolve
o resultado pronto para exibição. Não importa nada de interface (Streamlit).
"""

from dataclasses import dataclass
from models.calculadora_model import ResultadoViagemMVC, calcular_orcamento_viagem


@dataclass(frozen=True)
class EntradaViagem:
    tipo_trajeto: str               # "dentro_cidade" ou "entre_cidades"
    cidade_origem: str
    cidade_destino: str | None
    ida_e_volta: bool
    combustivel: str
    modo_consumo: str               # "km_l" ou "l_h"
    modo_viagem: str                # "distancia" ou "tempo"
    consumo_km_l: float | None
    consumo_l_h: float | None
    distancia_km: float | None
    horas: int | float | None
    minutos: int | float | None
    velocidade_kmh: float | None
    preco_origem: float | None
    preco_destino: float | None


@dataclass(frozen=True)
class RespostaViagem:
    ok: bool
    erros: list[str]
    resultado: ResultadoViagemMVC | None


def _validar_positivo(valor: float | int | None, nome_campo: str, exemplo: str, erros: list[str]) -> None:
    if valor is None:
        erros.append(f"{nome_campo} está vazio. Preencha com um número maior que zero (ex.: {exemplo}).")
    elif valor <= 0:
        erros.append(f"{nome_campo} deve ser maior que zero. Informe um valor positivo (ex.: {exemplo}).")


def _validar_tempo(horas: int | float | None, minutos: int | float | None, erros: list[str]) -> None:
    if horas is None and minutos is None:
        erros.append("Duração da viagem está vazia. Preencha horas e/ou minutos (ex.: 1 hora e 30 minutos).")
        return

    h = 0.0 if horas is None else float(horas)
    m = 0.0 if minutos is None else float(minutos)

    if h < 0:
        erros.append("Horas não podem ser negativas. Informe 0 ou mais horas.")
    if m < 0 or m >= 60:
        erros.append("Minutos devem ficar entre 0 e 59. Se passar de 59, converta o excesso para horas.")
    if h >= 0 and 0 <= m < 60 and (h + m / 60.0) <= 0:
        erros.append("A duração total da viagem está zerada. Informe pelo menos 1 minuto ou 1 hora.")


def processar_viagem(entrada: EntradaViagem) -> RespostaViagem:
    """Valida a entrada da View e, se estiver correta, executa o cálculo no Model."""
    erros: list[str] = []

    if not entrada.cidade_origem:
        erros.append("Selecione a cidade de origem na Bahia.")

    if entrada.tipo_trajeto == "entre_cidades":
        if not entrada.cidade_destino:
            erros.append("Selecione a cidade de destino para comparar os preços entre duas cidades.")
        elif entrada.cidade_destino == entrada.cidade_origem:
            erros.append(
                "A cidade de destino está igual à origem. Escolha uma cidade diferente ou mude o trajeto para 'Dentro de uma cidade'."
            )

    unidade_cons = "km/m³" if entrada.combustivel == "GNV" else "km/L"
    unidade_cons_h = "m³/h" if entrada.combustivel == "GNV" else "L/h"
    unidade_preco = "R$/m³" if entrada.combustivel == "GNV" else "R$/L"

    if entrada.modo_consumo == "km_l":
        _validar_positivo(entrada.consumo_km_l, f"Consumo ({unidade_cons})", "12", erros)
        if entrada.modo_viagem == "distancia":
            _validar_positivo(entrada.distancia_km, "Distância (km)", "100", erros)
        elif entrada.modo_viagem == "tempo":
            _validar_tempo(entrada.horas, entrada.minutos, erros)
            _validar_positivo(entrada.velocidade_kmh, "Velocidade média (km/h)", "80", erros)
        else:
            erros.append("Escolha se você sabe a distância (km) ou o tempo da viagem.")
    elif entrada.modo_consumo == "l_h":
        _validar_positivo(entrada.consumo_l_h, f"Consumo ({unidade_cons_h})", "4,5", erros)
        _validar_tempo(entrada.horas, entrada.minutos, erros)
    else:
        erros.append("Escolha um modo de consumo válido: km/L ou L/h.")

    _validar_positivo(
        entrada.preco_origem,
        f"Preço em {entrada.cidade_origem or 'origem'} ({unidade_preco})",
        "6,00",
        erros,
    )
    if entrada.tipo_trajeto == "entre_cidades":
        _validar_positivo(
            entrada.preco_destino,
            f"Preço em {entrada.cidade_destino or 'destino'} ({unidade_preco})",
            "6,50",
            erros,
        )

    if erros:
        return RespostaViagem(ok=False, erros=erros, resultado=None)

    resultado = calcular_orcamento_viagem(
        tipo_trajeto=entrada.tipo_trajeto,
        cidade_origem=entrada.cidade_origem,
        cidade_destino=entrada.cidade_destino if entrada.tipo_trajeto == "entre_cidades" else None,
        combustivel=entrada.combustivel,
        ida_e_volta=entrada.ida_e_volta,
        modo_consumo=entrada.modo_consumo,
        modo_viagem=entrada.modo_viagem if entrada.modo_consumo == "km_l" else "tempo",
        preco_origem=float(entrada.preco_origem),
        preco_destino=float(entrada.preco_destino) if entrada.tipo_trajeto == "entre_cidades" else None,
        distancia_km=entrada.distancia_km,
        horas=entrada.horas,
        minutos=entrada.minutos,
        velocidade_kmh=entrada.velocidade_kmh,
        consumo_km_l=entrada.consumo_km_l,
        consumo_l_h=entrada.consumo_l_h,
    )
    return RespostaViagem(ok=True, erros=[], resultado=resultado)

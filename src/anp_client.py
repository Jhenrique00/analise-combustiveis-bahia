"""
Cliente simples para descobrir, baixar e limpar arquivos da Série Histórica da ANP.

Regras principais:
- Descobre os links diretamente no HTML oficial da ANP (sem anos fixos no código).
- Seleciona os 2 semestrais mais recentes de Combustíveis Automotivos (/dsas/ca/)
  para garantir base de 12 meses de calendário fechados.
- Seleciona arquivos mensais (/dsan/) de gasolina-etanol e diesel-gnv APENAS para
  os meses que o semestral mais recente ainda não cobre.
- Valida colunas obrigatórias antes de aceitar qualquer CSV (nunca deixa passar
  erro silencioso se a ANP mudar o formato).
"""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import re
import urllib.error
import urllib.request
import zipfile
import pandas as pd


URL_PAGINA_ANP = (
    "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/"
    "serie-historica-de-precos-de-combustiveis"
)

COLUNAS_OBRIGATORIAS = {
    "Estado - Sigla",
    "Municipio",
    "Revenda",
    "CNPJ da Revenda",
    "Produto",
    "Data da Coleta",
    "Valor de Venda",
    "Unidade de Medida",
    "Bandeira",
}

ENCODINGS_TENTATIVA = ("utf-8-sig", "utf-8", "cp1252", "latin-1")

HEADERS_HTTP = {
    "User-Agent": "Mozilla/5.0 (compatible; analise-combustiveis-bahia/1.0)"
}


@dataclass(frozen=True)
class ArquivoANP:
    url: str
    tipo: str               # "semestral" ou "mensal"
    periodo_ref: str        # Ex.: "2026-S1" ou "2026-11"
    grupo_combustivel: str  # "automotivos", "gasolina-etanol" ou "diesel-gnv"
    ano: int
    mes_final: int          # 6 ou 12 para semestral; 1..12 para mensal


class ErroFonteANP(RuntimeError):
    """Erro claro quando a página da ANP está indisponível ou mudou de estrutura."""


class ErroSchemaANP(ValueError):
    """Erro claro quando o CSV da ANP mudou de colunas ou veio sem dados válidos."""


def baixar_bytes(url: str, timeout: int = 45) -> bytes:
    """Baixa o conteúdo bruto de uma URL com tratamento claro de erros de rede."""
    req = urllib.request.Request(url, headers=HEADERS_HTTP)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status != 200:
                raise ErroFonteANP(f"Site da ANP retornou HTTP {status} em {url}")
            return resp.read()
    except urllib.error.URLError as erro:
        raise ErroFonteANP(f"Falha ao acessar a ANP ({url}): {erro}") from erro
    except TimeoutError as erro:
        raise ErroFonteANP(f"Tempo esgotado ao acessar a ANP ({url})") from erro


def extrair_links_anp(html: str) -> list[ArquivoANP]:
    """Extrai links semestrais (/dsas/ca/) e mensais automotivos (/dsan/) do HTML."""
    urls_encontradas = re.findall(
        r'href=["\']([^"\']*arquivos/shpc/[^"\']+)["\']',
        html,
        flags=re.IGNORECASE,
    )
    if not urls_encontradas:
        raise ErroFonteANP(
            "Nenhum link de dados da ANP ('arquivos/shpc/') foi encontrado na página. "
            "A estrutura da página pode ter mudado."
        )

    arquivos: list[ArquivoANP] = []
    vistas: set[str] = set()

    for url in urls_encontradas:
        if url in vistas:
            continue
        vistas.add(url)

        # 1) Semestrais de Combustíveis Automotivos: .../dsas/ca/ca-2026-01.zip (ou .csv)
        match_sem = re.search(r"/dsas/ca/ca-(\d{4})-0([12])\.(?:zip|csv)$", url, re.IGNORECASE)
        if match_sem:
            ano = int(match_sem.group(1))
            sem = int(match_sem.group(2))
            arquivos.append(
                ArquivoANP(
                    url=url,
                    tipo="semestral",
                    periodo_ref=f"{ano}-S{sem}",
                    grupo_combustivel="automotivos",
                    ano=ano,
                    mes_final=6 if sem == 1 else 12,
                )
            )
            continue

        # 2) Mensais automotivos: .../dsan/2026/...gasolina-etanol... ou ...diesel-gnv...
        match_mes_dir = re.search(r"/dsan/(\d{4})/([^/]+)$", url, re.IGNORECASE)
        if match_mes_dir:
            ano = int(match_mes_dir.group(1))
            nome = match_mes_dir.group(2).lower()

            if "gasolina-etanol" in nome:
                grupo = "gasolina-etanol"
            elif "diesel-gnv" in nome:
                grupo = "diesel-gnv"
            else:
                continue  # Ignora GLP (gás de cozinha) e outros arquivos

            # Extrai o mês (pode estar no início "11-diesel-gnv.csv", no meio "2026-09" ou no fim "-12.csv")
            mes = _extrair_mes_nome_arquivo(nome, ano)
            if mes is None:
                continue

            arquivos.append(
                ArquivoANP(
                    url=url,
                    tipo="mensal",
                    periodo_ref=f"{ano}-{mes:02d}",
                    grupo_combustivel=grupo,
                    ano=ano,
                    mes_final=mes,
                )
            )

    return arquivos


def _extrair_mes_nome_arquivo(nome: str, ano: int) -> int | None:
    """Identifica o mês (1..12) a partir dos formatos usados pela ANP nos arquivos mensais."""
    padroes = [
        rf"{ano}-(\d{{2}})",        # ex.: precos-2026-09-diesel-gnv.csv
        r"^(\d{2})-",               # ex.: 11-diesel-gnv.csv ou 07-dados-abertos-...
        r"-(\d{2})(?:\.csv)?$",     # ex.: precos-diesel-gnv-12.csv
    ]
    for padrao in padroes:
        m = re.search(padrao, nome)
        if m:
            valor = int(m.group(1))
            if 1 <= valor <= 12:
                return valor
    return None


def selecionar_arquivos_alvo(
    todos_arquivos: list[ArquivoANP],
    qtd_semestrais: int = 2,
) -> list[ArquivoANP]:
    """
    Seleciona:
    - Os `qtd_semestrais` arquivos semestrais mais recentes (2 semestrais = 12 meses de base);
    - Os arquivos mensais APENAS dos meses posteriores ao último mês coberto pelo semestral mais recente.
    """
    semestrais = sorted(
        [a for a in todos_arquivos if a.tipo == "semestral"],
        key=lambda a: (a.ano, a.mes_final),
        reverse=True,
    )
    if not semestrais:
        raise ErroFonteANP(
            "Nenhum arquivo semestral de Combustíveis Automotivos (/dsas/ca/) encontrado."
        )

    selecionados_sem = semestrais[:qtd_semestrais]
    corte_ano, corte_mes = selecionados_sem[0].ano, selecionados_sem[0].mes_final

    mensais_posteriores = [
        a
        for a in todos_arquivos
        if a.tipo == "mensal" and (a.ano, a.mes_final) > (corte_ano, corte_mes)
    ]

    # Ordena do mais antigo para o mais recente
    resultado = sorted(
        selecionados_sem + mensais_posteriores,
        key=lambda a: (a.ano, a.mes_final, a.grupo_combustivel),
    )
    return resultado


def descobrir_arquivos_anp(url_pagina: str = URL_PAGINA_ANP) -> list[ArquivoANP]:
    """Busca a página oficial da ANP e retorna os arquivos necessários para os últimos 12 meses."""
    html_bytes = baixar_bytes(url_pagina)
    html = html_bytes.decode("utf-8", errors="ignore")
    todos = extrair_links_anp(html)
    return selecionar_arquivos_alvo(todos, qtd_semestrais=2)


def ler_csv_de_bytes(conteudo: bytes, nome_origem: str) -> pd.DataFrame:
    """Lê bytes de CSV (ou ZIP contendo CSV) testando encodings comuns."""
    if zipfile.is_zipfile(BytesIO(conteudo)):
        with zipfile.ZipFile(BytesIO(conteudo)) as zf:
            csvs = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if not csvs:
                raise ErroSchemaANP(f"Arquivo ZIP '{nome_origem}' não contém nenhum .csv.")
            conteudo = zf.read(csvs[0])

    ultimo_erro = None
    for enc in ENCODINGS_TENTATIVA:
        try:
            df = pd.read_csv(
                BytesIO(conteudo),
                sep=";",
                encoding=enc,
                dtype=str,
                keep_default_na=False,
            )
            return df
        except UnicodeDecodeError as erro:
            ultimo_erro = erro
    raise ErroSchemaANP(f"Não foi possível decodificar '{nome_origem}': {ultimo_erro}")


def limpar_dataframe_bahia(df_bruto: pd.DataFrame, nome_origem: str) -> tuple[pd.DataFrame, dict]:
    """
    Valida colunas obrigatórias, filtra Bahia (BA), padroniza tipos/períodos
    e retorna (df_limpo, resumo_auditoria).
    """
    faltando = COLUNAS_OBRIGATORIAS - set(df_bruto.columns)
    if faltando:
        raise ErroSchemaANP(
            f"Colunas obrigatórias ausentes em '{nome_origem}': {sorted(faltando)}. "
            f"Colunas recebidas: {list(df_bruto.columns)}"
        )

    total_brasil = len(df_bruto)
    uf_limpa = df_bruto["Estado - Sigla"].str.strip().str.upper()
    df_ba = df_bruto.loc[uf_limpa == "BA"].copy()
    n_inicial_ba = len(df_ba)

    if n_inicial_ba == 0:
        raise ErroSchemaANP(
            f"Arquivo '{nome_origem}' não trouxe nenhuma linha da Bahia (BA)."
        )

    df_limpo = df_ba[
        [
            "Municipio",
            "Revenda",
            "CNPJ da Revenda",
            "Bandeira",
            "Produto",
            "Data da Coleta",
            "Valor de Venda",
            "Unidade de Medida",
        ]
    ].rename(
        columns={
            "Municipio": "municipio",
            "Revenda": "nome_posto",
            "CNPJ da Revenda": "cnpj_posto",
            "Bandeira": "bandeira",
            "Produto": "combustivel",
            "Data da Coleta": "data_coleta_raw",
            "Valor de Venda": "preco_venda_raw",
            "Unidade de Medida": "unidade_medida",
        }
    )

    # Limpa espaços extras nas bordas
    espacos_corrigidos = 0
    for col in df_limpo.columns:
        limpo = df_limpo[col].str.strip()
        espacos_corrigidos += int((df_limpo[col] != limpo).sum())
        df_limpo[col] = limpo

    # Descarta campos essenciais vazios
    essenciais = [
        "municipio",
        "nome_posto",
        "cnpj_posto",
        "combustivel",
        "data_coleta_raw",
        "preco_venda_raw",
        "unidade_medida",
    ]
    mascara_vazio = (df_limpo[essenciais] == "").any(axis=1)
    qtd_vazios = int(mascara_vazio.sum())
    df_limpo = df_limpo.loc[~mascara_vazio].copy()

    # Converte data
    datas = pd.to_datetime(df_limpo["data_coleta_raw"], format="%d/%m/%Y", errors="coerce")
    qtd_datas_invalidas = int(datas.isna().sum())
    df_limpo["data_dt"] = datas
    df_limpo = df_limpo.loc[df_limpo["data_dt"].notna()].copy()

    # Converte preço
    precos = pd.to_numeric(
        df_limpo["preco_venda_raw"].str.replace(",", ".", regex=False),
        errors="coerce",
    )
    qtd_precos_invalidos = int(precos.isna().sum())
    df_limpo["preco_venda"] = precos
    df_limpo = df_limpo.loc[df_limpo["preco_venda"].notna()].copy()

    mascara_le_zero = df_limpo["preco_venda"] <= 0
    qtd_precos_le_zero = int(mascara_le_zero.sum())
    df_limpo = df_limpo.loc[~mascara_le_zero].copy()

    # Colunas explícitas de período para facilitar leitura do cliente
    df_limpo["ano"] = df_limpo["data_dt"].dt.year.astype(int)
    num_semestre = ((df_limpo["data_dt"].dt.month - 1) // 6) + 1
    df_limpo["semestre"] = df_limpo["ano"].astype(str) + "-S" + num_semestre.astype(str)
    df_limpo["ano_mes"] = df_limpo["data_dt"].dt.strftime("%Y-%m")
    df_limpo["data_coleta"] = df_limpo["data_dt"].dt.date

    # Remove duplicatas pela chave natural antes de enviar ao banco
    antes_dedup = len(df_limpo)
    df_limpo = df_limpo.drop_duplicates(
        subset=["cnpj_posto", "combustivel", "data_coleta"],
        keep="first",
    ).copy()
    qtd_duplicatas = antes_dedup - len(df_limpo)

    if len(df_limpo) == 0:
        raise ErroSchemaANP(
            f"Arquivo '{nome_origem}' ficou com 0 linhas válidas após limpeza."
        )

    colunas_finais = [
        "semestre",
        "ano",
        "ano_mes",
        "data_coleta",
        "municipio",
        "nome_posto",
        "cnpj_posto",
        "bandeira",
        "combustivel",
        "preco_venda",
        "unidade_medida",
    ]
    df_limpo = df_limpo[colunas_finais]

    resumo = {
        "origem": nome_origem,
        "linhas_brasil": total_brasil,
        "linhas_bahia_bruto": n_inicial_ba,
        "espacos_corrigidos": espacos_corrigidos,
        "descartados_vazio": qtd_vazios,
        "descartados_data_invalida": qtd_datas_invalidas,
        "descartados_preco_invalido": qtd_precos_invalidos,
        "descartados_preco_le_zero": qtd_precos_le_zero,
        "duplicatas_removidas": qtd_duplicatas,
        "linhas_finais": len(df_limpo),
    }
    return df_limpo, resumo

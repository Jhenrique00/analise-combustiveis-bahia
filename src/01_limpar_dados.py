"""
Passo 2 - Limpeza e padronização dos dados de combustíveis da ANP (Bahia).

O que este script faz:
1. Lê todos os arquivos .csv em data/raw/ (permite adicionar outros semestres sem mudar código).
2. Valida se as colunas esperadas da ANP existem antes de processar.
3. Filtra apenas registros da Bahia (Estado - Sigla == 'BA').
4. Remove espaços extras, converte datas (DD/MM/YYYY -> DATE) e preços (vírgula -> ponto).
5. Cria colunas amigáveis para o cliente: semestre (ex.: 2026-S1), ano e ano_mes (ex.: 2026-01).
6. Remove duplicatas pela chave natural (cnpj_posto, combustivel, data_coleta).
7. Salva o CSV limpo em data/processed/combustiveis_bahia_limpo.csv e imprime um resumo de auditoria.
"""

from pathlib import Path
import sys
import pandas as pd


PASTA_PROJETO = Path(__file__).resolve().parent.parent
PASTA_RAW = PASTA_PROJETO / "data" / "raw"
PASTA_PROCESSED = PASTA_PROJETO / "data" / "processed"
ARQUIVO_SAIDA = PASTA_PROCESSED / "combustiveis_bahia_limpo.csv"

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


def ler_csv_anp(caminho: Path) -> tuple[pd.DataFrame, str]:
    """Lê um CSV da ANP testando encodings comuns e sempre como texto bruto primeiro."""
    ultimo_erro = None
    for enc in ENCODINGS_TENTATIVA:
        try:
            df = pd.read_csv(
                caminho,
                sep=";",
                encoding=enc,
                dtype=str,
                keep_default_na=False,
            )
            return df, enc
        except UnicodeDecodeError as erro:
            ultimo_erro = erro
    raise RuntimeError(f"Não foi possível decodificar {caminho.name}: {ultimo_erro}")


def limpar_dados_bahia() -> None:
    arquivos_csv = sorted(PASTA_RAW.glob("*.csv"))
    if not arquivos_csv:
        print(f"Erro: nenhum arquivo .csv encontrado em {PASTA_RAW}")
        sys.exit(1)

    partes_ba = []
    total_linhas_brasil = 0
    total_valor_compra_vazio = 0
    total_espacos_corrigidos = 0

    print("=== AUDITORIA DE LEITURA ===")
    for arquivo in arquivos_csv:
        df, encoding_usado = ler_csv_anp(arquivo)

        faltando = COLUNAS_OBRIGATORIAS - set(df.columns)
        if faltando:
            raise ValueError(
                f"Arquivo {arquivo.name} sem colunas obrigatórias: {sorted(faltando)}"
            )

        linhas_arquivo = len(df)
        total_linhas_brasil += linhas_arquivo

        # Filtra somente Bahia (BA)
        uf_limpa = df["Estado - Sigla"].str.strip().str.upper()
        df_ba = df.loc[uf_limpa == "BA"].copy()

        print(
            f"  - {arquivo.name} (encoding={encoding_usado}): "
            f"{linhas_arquivo:,} linhas Brasil -> {len(df_ba):,} linhas Bahia"
        )

        if "Valor de Compra" in df_ba.columns:
            total_valor_compra_vazio += int((df_ba["Valor de Compra"].str.strip() == "").sum())

        partes_ba.append(df_ba)

    df_ba = pd.concat(partes_ba, ignore_index=True)
    n_inicial_ba = len(df_ba)
    if n_inicial_ba == 0:
        print("Erro: nenhuma linha com Estado - Sigla == 'BA' encontrada.")
        sys.exit(1)

    # Seleciona apenas as colunas úteis para a análise e renomeia para nomes claros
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

    # Remove espaços sobrando nas bordas de todos os campos de texto (ex.: espaço antes do CNPJ)
    colunas_texto = [
        "municipio",
        "nome_posto",
        "cnpj_posto",
        "bandeira",
        "combustivel",
        "data_coleta_raw",
        "preco_venda_raw",
        "unidade_medida",
    ]
    for col in colunas_texto:
        limpo = df_limpo[col].str.strip()
        total_espacos_corrigidos += int((df_limpo[col] != limpo).sum())
        df_limpo[col] = limpo

    # Descarta registros com campos essenciais vazios
    campos_obrigatorios_limpos = [
        "municipio",
        "nome_posto",
        "cnpj_posto",
        "combustivel",
        "data_coleta_raw",
        "preco_venda_raw",
        "unidade_medida",
    ]
    mascara_vazio = (df_limpo[campos_obrigatorios_limpos] == "").any(axis=1)
    qtd_vazios_descartados = int(mascara_vazio.sum())
    df_limpo = df_limpo.loc[~mascara_vazio].copy()

    # Converte data (DD/MM/YYYY -> datetime) medindo falhas explicitamente
    datas = pd.to_datetime(df_limpo["data_coleta_raw"], format="%d/%m/%Y", errors="coerce")
    qtd_datas_invalidas = int(datas.isna().sum())
    if qtd_datas_invalidas > 0:
        amostra_ruins = df_limpo.loc[datas.isna(), "data_coleta_raw"].head(5).tolist()
        print(f"  Aviso: {qtd_datas_invalidas} datas inválidas descartadas (ex.: {amostra_ruins})")
    df_limpo["data_dt"] = datas
    df_limpo = df_limpo.loc[df_limpo["data_dt"].notna()].copy()

    # Converte preço (vírgula decimal -> ponto) medindo falhas e valores <= 0
    preco_texto = df_limpo["preco_venda_raw"].str.replace(",", ".", regex=False)
    precos = pd.to_numeric(preco_texto, errors="coerce")
    qtd_precos_invalidos = int(precos.isna().sum())
    if qtd_precos_invalidos > 0:
        amostra_ruins = df_limpo.loc[precos.isna(), "preco_venda_raw"].head(5).tolist()
        print(f"  Aviso: {qtd_precos_invalidos} preços inválidos descartados (ex.: {amostra_ruins})")
    df_limpo["preco_venda"] = precos
    df_limpo = df_limpo.loc[df_limpo["preco_venda"].notna()].copy()

    mascara_preco_nao_positivo = df_limpo["preco_venda"] <= 0
    qtd_precos_le_zero = int(mascara_preco_nao_positivo.sum())
    df_limpo = df_limpo.loc[~mascara_preco_nao_positivo].copy()

    # Cria colunas de período explícitas e fáceis de ler para o cliente
    df_limpo["ano"] = df_limpo["data_dt"].dt.year.astype(int)
    num_semestre = ((df_limpo["data_dt"].dt.month - 1) // 6) + 1
    df_limpo["semestre"] = df_limpo["ano"].astype(str) + "-S" + num_semestre.astype(str)
    df_limpo["ano_mes"] = df_limpo["data_dt"].dt.strftime("%Y-%m")
    df_limpo["data_coleta"] = df_limpo["data_dt"].dt.strftime("%Y-%m-%d")

    # Remove duplicatas pela chave natural (cnpj_posto, combustivel, data_coleta)
    antes_dedup = len(df_limpo)
    df_limpo = df_limpo.drop_duplicates(
        subset=["cnpj_posto", "combustivel", "data_coleta"],
        keep="first",
    ).copy()
    qtd_duplicatas = antes_dedup - len(df_limpo)

    # Ordena e organiza colunas finais exatamente na ordem da tabela do PostgreSQL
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
    df_limpo = df_limpo[colunas_finais].sort_values(
        by=["data_coleta", "municipio", "cnpj_posto", "combustivel"]
    )

    PASTA_PROCESSED.mkdir(parents=True, exist_ok=True)
    df_limpo.to_csv(ARQUIVO_SAIDA, index=False, encoding="utf-8")

    # Resumo de auditoria (n_in -> descartes -> n_out)
    n_final = len(df_limpo)
    print("\n=== RESUMO DA LIMPEZA (BAHIA) ===")
    print(f"  Arquivos lidos:                {len(arquivos_csv)}")
    print(f"  Linhas totais (Brasil):        {total_linhas_brasil:,}")
    print(f"  Linhas filtradas (Bahia):      {n_inicial_ba:,}")
    print(f"  Campos com espaços corrigidos: {total_espacos_corrigidos:,}")
    print(f"  Coluna 'Valor de Compra' vazia:{total_valor_compra_vazio:,} (coluna removida)")
    print(f"  Descartados por campo vazio:   {qtd_vazios_descartados:,}")
    print(f"  Descartados por data inválida: {qtd_datas_invalidas:,}")
    print(f"  Descartados por preço inválido:{qtd_precos_invalidos:,}")
    print(f"  Descartados por preço <= 0:    {qtd_precos_le_zero:,}")
    print(f"  Duplicatas removidas (chave):  {qtd_duplicatas:,}")
    print(f"  Linhas finais salvas (Bahia):  {n_final:,}")
    print(f"  Semestres presentes:           {sorted(df_limpo['semestre'].unique().tolist())}")
    print(f"  Período exato:                 {df_limpo['data_coleta'].min()} até {df_limpo['data_coleta'].max()}")
    print(f"  Municípios distintos:          {df_limpo['municipio'].nunique()}")
    print(f"  Postos (CNPJs) distintos:      {df_limpo['cnpj_posto'].nunique()}")
    print(f"  Arquivo gerado:                {ARQUIVO_SAIDA}")


if __name__ == "__main__":
    limpar_dados_bahia()

"""
Carga idempotente dos dados da ANP (Bahia) no MySQL 8.0.

Como funciona:
1. Lê as variáveis MYSQL_* do .env (ou do ambiente no GitHub Actions).
2. Aplica sql/01_schema.sql e sql/02_consultas_e_views.sql no MySQL.
3. Descobre os links reais na página oficial da ANP (2 semestrais mais recentes + mensais
   apenas dos meses que o semestral ainda não cobre).
4. Consulta arquivos_carregados no MySQL e baixa SOMENTE os arquivos ainda não carregados.
5. Faz UPSERT (INSERT ... ON DUPLICATE KEY UPDATE) parametrizado dentro de uma transação.
"""

from decimal import Decimal
import os
from pathlib import Path
import re
import sys
from dotenv import load_dotenv
import pymysql

from anp_client import (
    ArquivoANP,
    baixar_bytes,
    descobrir_arquivos_anp,
    ler_csv_de_bytes,
    limpar_dataframe_bahia,
)


PASTA_PROJETO = Path(__file__).resolve().parent.parent
SQL_SCHEMA = PASTA_PROJETO / "sql" / "01_schema.sql"
SQL_VIEWS = PASTA_PROJETO / "sql" / "02_consultas_e_views.sql"

UPSERT_SQL = """
INSERT INTO precos_combustiveis_ba (
    semestre, ano, ano_mes, data_coleta, municipio,
    nome_posto, cnpj_posto, bandeira, combustivel, preco_venda, unidade_medida
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE
    semestre       = VALUES(semestre),
    ano            = VALUES(ano),
    ano_mes        = VALUES(ano_mes),
    municipio      = VALUES(municipio),
    nome_posto     = VALUES(nome_posto),
    bandeira       = VALUES(bandeira),
    preco_venda    = VALUES(preco_venda),
    unidade_medida = VALUES(unidade_medida);
"""

REGISTRAR_ARQUIVO_SQL = """
INSERT INTO arquivos_carregados (
    url_arquivo, tipo_arquivo, periodo_ref, grupo_combustivel, qtd_linhas_ba
)
VALUES (%s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE
    qtd_linhas_ba = VALUES(qtd_linhas_ba),
    carregado_em  = CURRENT_TIMESTAMP;
"""


def conectar_mysql() -> pymysql.Connection:
    load_dotenv(PASTA_PROJETO / ".env")
    host = os.getenv("MYSQL_HOST", "127.0.0.1").strip()
    port = int(os.getenv("MYSQL_PORT", "3306").strip())
    user = os.getenv("MYSQL_USER", "root").strip()
    password = os.getenv("MYSQL_PASSWORD", "")
    database = os.getenv("MYSQL_DATABASE", "combustiveis_bahia").strip() or "combustiveis_bahia"
    if not re.fullmatch(r"[A-Za-z0-9_]+", database):
        raise ValueError(
            f"Nome de database inválido em MYSQL_DATABASE: '{database}'. Use apenas letras, números e sublinhado."
        )
    usar_ssl = os.getenv("MYSQL_SSL", "false").strip().lower() in ("1", "true", "yes")

    kwargs = {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "charset": "utf8mb4",
        "connect_timeout": 15,
        "autocommit": False,
    }
    if usar_ssl:
        kwargs["ssl"] = {"ssl": {}}

    conn = pymysql.connect(**kwargs)
    with conn.cursor() as cur:
        cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{database}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
        )
    conn.commit()
    conn.select_db(database)
    return conn


def _executar_script_sql(conn: pymysql.Connection, caminho_sql: Path) -> None:
    conteudo = caminho_sql.read_text(encoding="utf-8")
    # Remove comentários de linha e executa cada comando separado por ';'
    linhas_limpas = [
        linha for linha in conteudo.splitlines()
        if not linha.strip().startswith("--")
    ]
    comandos = [c.strip() for c in "\n".join(linhas_limpas).split(";") if c.strip()]
    with conn.cursor() as cur:
        for cmd in comandos:
            cur.execute(cmd)
    conn.commit()


def aplicar_sql_inicial(conn: pymysql.Connection) -> None:
    _executar_script_sql(conn, SQL_SCHEMA)
    _executar_script_sql(conn, SQL_VIEWS)


def listar_urls_carregadas(conn: pymysql.Connection) -> set[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT url_arquivo FROM arquivos_carregados;")
        return {row[0] for row in cur.fetchall()}


def contar_linhas_tabela(conn: pymysql.Connection) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM precos_combustiveis_ba;")
        return int(cur.fetchone()[0])


def carregar_arquivo_no_banco(conn: pymysql.Connection, arquivo: ArquivoANP) -> dict[str, int]:
    print(f"\nBaixando [{arquivo.tipo} | {arquivo.periodo_ref} | {arquivo.grupo_combustivel}]: {arquivo.url}")
    conteudo = baixar_bytes(arquivo.url)
    df_bruto = ler_csv_de_bytes(conteudo, arquivo.url)
    df_limpo, resumo = limpar_dataframe_bahia(df_bruto, arquivo.url)

    print(
        f"  Limpeza BA: {resumo['linhas_brasil']:,} Brasil -> {resumo['linhas_finais']:,} BA "
        f"(espaços={resumo['espacos_corrigidos']:,}, vazios={resumo['descartados_vazio']}, "
        f"duplicatas={resumo['duplicatas_removidas']})"
    )

    registros = [
        (
            row.semestre,
            int(row.ano),
            row.ano_mes,
            row.data_coleta.isoformat(),
            row.municipio,
            row.nome_posto,
            row.cnpj_posto,
            row.bandeira,
            row.combustivel,
            Decimal(f"{row.preco_venda:.3f}"),
            row.unidade_medida,
        )
        for row in df_limpo.itertuples(index=False)
    ]

    antes_arq = contar_linhas_tabela(conn)
    affected_total = 0
    with conn.cursor() as cur:
        # Envia em lotes de 2.000 linhas para manter a carga rápida e estável
        for i in range(0, len(registros), 2000):
            affected_total += int(cur.executemany(UPSERT_SQL, registros[i : i + 2000]))
        cur.execute(
            REGISTRAR_ARQUIVO_SQL,
            (
                arquivo.url,
                arquivo.tipo,
                arquivo.periodo_ref,
                arquivo.grupo_combustivel,
                len(registros),
            ),
        )
    conn.commit()
    depois_arq = contar_linhas_tabela(conn)

    # No MySQL (ON DUPLICATE KEY UPDATE sem CLIENT.FOUND_ROWS):
    # linha inserida = 1, atualizada com mudança = 2, idêntica = 0.
    inseridas_arq = depois_arq - antes_arq
    atualizadas_arq = max(0, (affected_total - inseridas_arq) // 2)
    print(f"  MySQL: lidas={len(registros):,} | inseridas={inseridas_arq:,} | atualizadas={atualizadas_arq:,}")
    return {
        "lidas_ba": len(registros),
        "inseridas": inseridas_arq,
        "atualizadas": atualizadas_arq,
    }


def main() -> None:
    reprocessar = "--reprocessar" in sys.argv[1:]
    print("1) Descobrindo arquivos na página oficial da ANP...")
    arquivos_alvo = descobrir_arquivos_anp()
    print(f"   Arquivos selecionados ({len(arquivos_alvo)}):")
    for arq in arquivos_alvo:
        print(f"   - [{arq.tipo:9s}] {arq.periodo_ref} | {arq.grupo_combustivel:15s} | {arq.url.split('/')[-1]}")

    print("\n2) Conectando ao MySQL...")
    conn = conectar_mysql()
    try:
        aplicar_sql_inicial(conn)
        print("   Schema e 3 views aplicados com sucesso.")

        total_antes = contar_linhas_tabela(conn)
        ja_carregados = listar_urls_carregadas(conn)
        if reprocessar:
            novos = arquivos_alvo
            print(f"   Modo --reprocessar ativo: reexecutando UPSERT em todos os {len(novos)} arquivos.")
        else:
            novos = [a for a in arquivos_alvo if a.url not in ja_carregados]
            print(f"   Já carregados no banco: {len(ja_carregados)} | Novos para baixar: {len(novos)}")

        total_lidas = 0
        total_inseridas = 0
        total_atualizadas = 0
        for arq in novos:
            stats = carregar_arquivo_no_banco(conn, arq)
            total_lidas += stats["lidas_ba"]
            total_inseridas += stats["inseridas"]
            total_atualizadas += stats["atualizadas"]

        total_depois = contar_linhas_tabela(conn)
        if novos:
            print(f"\nCarga concluída: {len(novos)} arquivo(s) processado(s), {total_lidas:,} linhas lidas (BA).")
        else:
            print("\nNenhum arquivo novo para carregar. Banco já está atualizado.")

        print("\n=== CONTAGEM MYSQL ===")
        print(f"  Total antes da carga:  {total_antes:,}")
        print(f"  Linhas inseridas:      {total_inseridas:,}")
        print(f"  Linhas atualizadas:    {total_atualizadas:,}")
        print(f"  Total depois da carga: {total_depois:,}")
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:
        print(f"\nERRO: {erro}", file=sys.stderr)
        sys.exit(1)

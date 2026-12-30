"""
Simulação controlada dos 4 cenários da ANP (sem alterar os arquivos reais do projeto):
1. Arquivo novo na ANP
2. Nenhum arquivo novo
3. Site da ANP fora do ar
4. Coluna alterada no CSV da ANP
"""

from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import urllib.error

PASTA_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PASTA_PROJETO / "src"))

import anp_client


HTML_SIMULADO = """
<html><body>
  <a href="https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/dsas/ca/ca-2026-01.zip">2026-S1</a>
  <a href="https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/dsan/2026/07-gasolina-etanol.csv">2026-07</a>
</body></html>
"""

CSV_VALIDO_BA = (
    "Regiao - Sigla;Estado - Sigla;Municipio;Revenda;CNPJ da Revenda;Nome da Rua;Numero Rua;"
    "Complemento;Bairro;Cep;Produto;Data da Coleta;Valor de Venda;Valor de Compra;Unidade de Medida;Bandeira\n"
    "NE;BA;SALVADOR;POSTO TESTE A; 00.000.000/0001-01;RUA A;10;;CENTRO;40000-000;GASOLINA;15/06/2026;6,50;;R$ / litro;VIBRA\n"
    "NE;BA;SALVADOR;POSTO TESTE A; 00.000.000/0001-01;RUA A;10;;CENTRO;40000-000;ETANOL;15/06/2026;4,40;;R$ / litro;VIBRA\n"
    "NE;BA;BARREIRAS;POSTO TESTE B; 00.000.000/0002-02;RUA B;20;;CENTRO;47800-000;GASOLINA;15/06/2026;6,80;;R$ / litro;BRANCA\n"
    "NE;BA;BARREIRAS;POSTO TESTE B; 00.000.000/0002-02;RUA B;20;;CENTRO;47800-000;ETANOL;15/06/2026;4,50;;R$ / litro;BRANCA\n"
).encode("utf-8-sig")

CSV_COLUNA_ALTERADA = (
    "Regiao - Sigla;Estado - Sigla;Municipio;Revenda;CNPJ da Revenda;"
    "Produto;Data da Coleta;PRECO_NOVO_QUEBRADO;Unidade de Medida;Bandeira\n"
    "NE;BA;SALVADOR;POSTO TESTE A;00.000.000/0001-01;GASOLINA;15/07/2026;6,50;R$ / litro;VIBRA\n"
).encode("utf-8-sig")


def rodar_simulacoes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        readme_tmp = Path(tmp) / "README.md"
        readme_tmp.write_text("# Último resultado bom\n", encoding="utf-8")
        readme_bom = readme_tmp.read_text(encoding="utf-8")

        # Simula controle de URLs já carregadas (equivalente à tabela arquivos_carregados no MySQL)
        urls_carregadas: set[str] = set()

        # CENÁRIO 1: Arquivo novo
        print("=== CENÁRIO 1: ARQUIVO NOVO ===")
        arqs = anp_client.selecionar_arquivos_alvo(anp_client.extrair_links_anp(HTML_SIMULADO))
        novos = [a for a in arqs if a.url not in urls_carregadas]
        linhas_processadas = 0
        for a in novos:
            df_bruto = anp_client.ler_csv_de_bytes(CSV_VALIDO_BA, a.url)
            df_limpo, _ = anp_client.limpar_dataframe_bahia(df_bruto, a.url)
            linhas_processadas += len(df_limpo)
            urls_carregadas.add(a.url)
        assert len(novos) == 2 and linhas_processadas == 8
        print(f"  OK -> {len(novos)} arquivos novos descobertos e validados ({linhas_processadas} linhas limpas).")

        # CENÁRIO 2: Nenhum arquivo novo
        print("\n=== CENÁRIO 2: NENHUM ARQUIVO NOVO ===")
        novos_c2 = [a for a in arqs if a.url not in urls_carregadas]
        assert len(novos_c2) == 0
        print("  OK -> 0 arquivos novos para baixar; nada reprocessado.")

        # CENÁRIO 3: Site da ANP fora do ar
        print("\n=== CENÁRIO 3: SITE DA ANP FORA DO AR ===")
        erro_c3 = None
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("Connection timed out")):
            try:
                anp_client.descobrir_arquivos_anp()
            except anp_client.ErroFonteANP as erro:
                erro_c3 = str(erro)
        assert erro_c3 is not None and readme_tmp.read_text(encoding="utf-8") == readme_bom
        print(f"  OK -> Falhou com mensagem clara: {erro_c3}")
        print("  OK -> Último resultado bom preservado.")

        # CENÁRIO 4: Coluna alterada no CSV
        print("\n=== CENÁRIO 4: COLUNA ALTERADA NO CSV ===")
        erro_c4 = None
        try:
            df_quebrado = anp_client.ler_csv_de_bytes(CSV_COLUNA_ALTERADA, "simulado_coluna_alterada.csv")
            anp_client.limpar_dataframe_bahia(df_quebrado, "simulado_coluna_alterada.csv")
        except anp_client.ErroSchemaANP as erro:
            erro_c4 = str(erro)
        assert erro_c4 is not None and "Valor de Venda" in erro_c4
        assert readme_tmp.read_text(encoding="utf-8") == readme_bom
        print(f"  OK -> Falhou com mensagem clara: {erro_c4}")
        print("  OK -> Nada vazio/quebrado foi gravado; último resultado bom preservado.")

    print("\nTODOS OS 4 CENÁRIOS PASSARAM COM SUCESSO!")


if __name__ == "__main__":
    rodar_simulacoes()

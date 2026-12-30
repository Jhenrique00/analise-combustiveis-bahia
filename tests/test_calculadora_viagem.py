"""
Testes unitários da Calculadora de Viagem (legado + arquitetura MVC).

Cobre todos os modos exigidos:
- Dentro de uma cidade + 'Sei a distância (km)' (ida simples e ida e volta; sem custo/hora).
- Dentro de uma cidade + 'Sei o tempo' em km/L (inclui 3 h, 80 km/h, 12 km/L, R$ 6,00 = 240 km, 20 L, R$ 120,00, R$ 40,00/h).
- Modo L/h (pede tempo, sem distância estimada, calcula litros, custo total e custo/hora).
- Entre duas cidades (origem, destino, diferença e onde sai mais barato; bloqueia origem == destino).
- Cidade sem dado na ANP (GNV em BARREIRAS retorna None; controller exige digitar preço).
- Validações de zero, negativos, campos vazios e minutos >= 60 com mensagens claras.
"""

from pathlib import Path
import sys
import unittest

PASTA_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PASTA_PROJETO))
sys.path.insert(0, str(PASTA_PROJETO / "src"))

from calculadora_viagem import calcular_viagem, comparar_gasolina_etanol
from controllers.viagem_controller import EntradaViagem, processar_viagem
from models import dados_model


class TestCalculadoraLegado(unittest.TestCase):
    def test_caso_obrigatorio_3h_80kmh_12kml_6reais(self):
        res = calcular_viagem(
            modo="km_l",
            horas=3,
            minutos=0,
            velocidade_kmh=80,
            consumo_km_l=12,
            preco_litro=6.00,
        )
        self.assertEqual(res.distancia_km, 240.0)
        self.assertEqual(res.litros, 20.0)
        self.assertEqual(res.custo_total, 120.0)
        self.assertEqual(res.custo_por_hora, 40.0)

    def test_comparacao_so_quando_informa_dois_consumos(self):
        sem_etanol = comparar_gasolina_etanol(
            modo="km_l",
            horas=3,
            minutos=0,
            velocidade_kmh=80,
            preco_gasolina=6.00,
            preco_etanol=4.50,
            consumo_gasolina=12,
            consumo_etanol=None,
        )
        self.assertIsNone(sem_etanol)


class TestCalculadoraMVC(unittest.TestCase):
    def test_dentro_cidade_tempo_kml_caso_obrigatorio(self):
        entrada = EntradaViagem(
            tipo_trajeto="dentro_cidade",
            cidade_origem="SALVADOR",
            cidade_destino=None,
            ida_e_volta=False,
            combustivel="GASOLINA",
            modo_consumo="km_l",
            modo_viagem="tempo",
            consumo_km_l=12.0,
            consumo_l_h=None,
            distancia_km=None,
            horas=3,
            minutos=0,
            velocidade_kmh=80.0,
            preco_origem=6.00,
            preco_destino=None,
        )
        resp = processar_viagem(entrada)
        self.assertTrue(resp.ok)
        res = resp.resultado
        self.assertEqual(res.distancia_total_km, 240.0)
        self.assertEqual(res.quantidade_combustivel, 20.0)
        self.assertEqual(res.custo_total_origem, 120.0)
        self.assertEqual(res.custo_por_hora_origem, 40.0)
        self.assertIsNone(res.custo_total_destino)
        self.assertIn("não considera o combustível que já está no tanque", res.aviso_estimativa)

    def test_dentro_cidade_distancia_ida_simples_e_ida_volta(self):
        base = EntradaViagem(
            tipo_trajeto="dentro_cidade",
            cidade_origem="SALVADOR",
            cidade_destino=None,
            ida_e_volta=False,
            combustivel="GASOLINA",
            modo_consumo="km_l",
            modo_viagem="distancia",
            consumo_km_l=10.0,
            consumo_l_h=None,
            distancia_km=100.0,
            horas=None,
            minutos=None,
            velocidade_kmh=None,
            preco_origem=6.00,
            preco_destino=None,
        )
        resp_ida = processar_viagem(base)
        self.assertTrue(resp_ida.ok)
        self.assertEqual(resp_ida.resultado.distancia_total_km, 100.0)
        self.assertEqual(resp_ida.resultado.quantidade_combustivel, 10.0)
        self.assertEqual(resp_ida.resultado.custo_total_origem, 60.0)
        self.assertIsNone(resp_ida.resultado.custo_por_hora_origem)  # Sem tempo -> sem custo/hora

        ida_volta = EntradaViagem(**{**base.__dict__, "ida_e_volta": True})
        resp_iv = processar_viagem(ida_volta)
        self.assertTrue(resp_iv.ok)
        self.assertEqual(resp_iv.resultado.distancia_total_km, 200.0)
        self.assertEqual(resp_iv.resultado.quantidade_combustivel, 20.0)
        self.assertEqual(resp_iv.resultado.custo_total_origem, 120.0)
        self.assertIn("ida e volta", resp_iv.resultado.conta_usada)

    def test_modo_l_h_com_tempo_sem_distancia(self):
        entrada = EntradaViagem(
            tipo_trajeto="dentro_cidade",
            cidade_origem="FEIRA DE SANTANA",
            cidade_destino=None,
            ida_e_volta=True,
            combustivel="ETANOL",
            modo_consumo="l_h",
            modo_viagem="tempo",
            consumo_km_l=None,
            consumo_l_h=4.0,
            distancia_km=None,
            horas=1,
            minutos=30,  # 1.5 h * 2 = 3 h -> 12 L * R$ 4,50 = R$ 54,00 -> R$ 18,00/h
            velocidade_kmh=None,
            preco_origem=4.50,
            preco_destino=None,
        )
        resp = processar_viagem(entrada)
        self.assertTrue(resp.ok)
        res = resp.resultado
        self.assertIsNone(res.distancia_total_km)
        self.assertEqual(res.quantidade_combustivel, 12.0)
        self.assertEqual(res.custo_total_origem, 54.0)
        self.assertEqual(res.custo_por_hora_origem, 18.0)

    def test_entre_duas_cidades_comparacao_e_origem_igual_destino(self):
        entrada = EntradaViagem(
            tipo_trajeto="entre_cidades",
            cidade_origem="SALVADOR",
            cidade_destino="LIVRAMENTO DE NOSSA SENHORA",
            ida_e_volta=True,
            combustivel="GASOLINA",
            modo_consumo="km_l",
            modo_viagem="distancia",
            consumo_km_l=12.0,
            consumo_l_h=None,
            distancia_km=300.0,  # ida e volta = 600 km / 12 = 50 L
            horas=None,
            minutos=None,
            velocidade_kmh=None,
            preco_origem=6.40,   # 320.00
            preco_destino=7.40,  # 370.00 -> dif 50.00
        )
        resp = processar_viagem(entrada)
        self.assertTrue(resp.ok)
        res = resp.resultado
        self.assertEqual(res.quantidade_combustivel, 50.0)
        self.assertEqual(res.custo_total_origem, 320.0)
        self.assertEqual(res.custo_total_destino, 370.0)
        self.assertEqual(res.diferenca_origem_destino, 50.0)
        self.assertEqual(res.mais_barato_em, "origem")

        mesma_cidade = EntradaViagem(**{**entrada.__dict__, "cidade_destino": "SALVADOR"})
        resp_erro = processar_viagem(mesma_cidade)
        self.assertFalse(resp_erro.ok)
        self.assertTrue(any("igual à origem" in e for e in resp_erro.erros))

    def test_cidade_sem_dado_e_validacoes_claras(self):
        # Mock de resumo sem GNV em BARREIRAS
        resumo_fake = {"precos_recentes_por_cidade": {"BARREIRAS": {"GASOLINA": {"preco_medio": 6.80, "unidade_medida": "R$ / litro", "data_mais_recente": "2026-11-30", "mes_referencia": "2026-11", "qtd_coletas": 10}}}}
        self.assertIsNone(dados_model.obter_preco_cidade(resumo_fake, "BARREIRAS", "GNV"))

        # Preço vazio, consumo zero e minutos >= 60
        entrada_ruim = EntradaViagem(
            tipo_trajeto="dentro_cidade",
            cidade_origem="BARREIRAS",
            cidade_destino=None,
            ida_e_volta=False,
            combustivel="GNV",
            modo_consumo="km_l",
            modo_viagem="tempo",
            consumo_km_l=0.0,
            consumo_l_h=None,
            distancia_km=None,
            horas=1,
            minutos=60,
            velocidade_kmh=-10.0,
            preco_origem=None,
            preco_destino=None,
        )
        resp = processar_viagem(entrada_ruim)
        self.assertFalse(resp.ok)
        self.assertTrue(len(resp.erros) >= 4)
        self.assertTrue(any("vazio" in e.lower() for e in resp.erros))
        self.assertTrue(any("maior que zero" in e.lower() for e in resp.erros))
        self.assertTrue(any("0 e 59" in e for e in resp.erros))


if __name__ == "__main__":
    unittest.main(verbosity=2)

import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import purrfil as gata
from purrfil import Dia


def dias_de(contagens, inicio=date(2026, 1, 4)):  # um domingo
    return [Dia(inicio + timedelta(days=i), c) for i, c in enumerate(contagens)]


class TestDados(unittest.TestCase):
    def test_demo_eh_deterministica(self):
        a = gata.dados_demo("exemplo", fim=date(2026, 12, 29))
        b = gata.dados_demo("exemplo", fim=date(2026, 12, 29))
        self.assertEqual(a, b)
        self.assertGreater(len(a), 360)
        self.assertEqual(a[-1].data, date(2026, 12, 29))

    def test_demo_muda_com_o_usuario(self):
        a = gata.dados_demo("ana", fim=date(2026, 12, 29))
        b = gata.dados_demo("bia", fim=date(2026, 12, 29))
        self.assertNotEqual([d.contribuicoes for d in a],
                            [d.contribuicoes for d in b])

    def test_extrair_dias_da_api(self):
        resposta = {"data": {"user": {"contributionsCollection": {
            "contributionCalendar": {"weeks": [
                {"contributionDays": [
                    {"date": "2026-01-04", "contributionCount": 3},
                    {"date": "2026-01-05", "contributionCount": 0},
                    {"date": "2027-01-01", "contributionCount": 9},
                ]},
            ]}}}}}
        dias = gata.extrair_dias(resposta, hoje=date(2026, 1, 5))
        self.assertEqual([d.contribuicoes for d in dias], [3, 0])

    def test_extrair_dias_resposta_quebrada(self):
        with self.assertRaises(ValueError):
            gata.extrair_dias({"data": None})

    def test_carregar_arquivo_lista(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "dias.json"
            caminho.write_text(json.dumps([
                {"data": "2026-01-05", "contribuicoes": 2},
                {"data": "2026-01-04", "contribuicoes": 1},
            ]), encoding="utf-8")
            dias = gata.carregar_arquivo(caminho)
        self.assertEqual([d.contribuicoes for d in dias], [1, 2])


class TestEstatisticas(unittest.TestCase):
    def test_totais_e_sequencias(self):
        stats = gata.estatisticas(dias_de([1, 2, 0, 3, 3, 3, 0, 5, 5]))
        self.assertEqual(stats.total, 22)
        self.assertEqual(stats.dias_ativos, 7)
        self.assertEqual(stats.maior_sequencia, 3)
        self.assertEqual(stats.sequencia_atual, 2)
        self.assertEqual(stats.melhor_dia.contribuicoes, 5)

    def test_hoje_zerado_nao_quebra_a_sequencia(self):
        stats = gata.estatisticas(dias_de([1, 1, 1, 0]))
        self.assertEqual(stats.sequencia_atual, 3)

    def test_ano_vazio(self):
        stats = gata.estatisticas(dias_de([0, 0, 0]))
        self.assertEqual(stats.total, 0)
        self.assertEqual(stats.sequencia_atual, 0)
        self.assertIsNone(stats.ultimo_dia_ativo)

    def test_humor_de_barriga_cheia(self):
        dias = dias_de([0, 0, 0, 0])
        agora = datetime(2026, 1, 8, 12, tzinfo=timezone.utc)
        estado = {"ultima_refeicao": "2026-01-08T11:00:00+00:00"}
        self.assertIn("barriga cheia",
                      gata.humor(gata.estatisticas(dias), dias, estado, agora))

    def test_humor_dormindo(self):
        dias = dias_de([1] + [0] * 20)
        self.assertIn("dormindo",
                      gata.humor(gata.estatisticas(dias), dias, {}))


class TestGrade(unittest.TestCase):
    def test_rota_visita_todos_os_dias(self):
        dias = gata.dados_demo("exemplo", fim=date(2026, 12, 29))
        rota = gata.rota_da_gata(dias)
        self.assertEqual(len(rota), len(dias))
        self.assertEqual({d.data for d in rota}, {d.data for d in dias})

    def test_rota_anda_so_para_vizinhos(self):
        dias = dias_de([1] * 28)  # quatro semanas completas
        grade = gata.posicoes(dias)
        rota = gata.rota_da_gata(dias)
        for a, b in zip(rota, rota[1:]):
            ca, la = grade[a.data]
            cb, lb = grade[b.data]
            self.assertEqual(abs(ca - cb) + abs(la - lb), 1)

    def test_rota_com_ultima_semana_incompleta(self):
        # A semana atual ainda não acabou: a gata dá no máximo um pulinho.
        dias = gata.dados_demo("exemplo", fim=date(2026, 12, 29))
        grade = gata.posicoes(dias)
        rota = gata.rota_da_gata(dias)
        pulos = 0
        for a, b in zip(rota, rota[1:]):
            ca, la = grade[a.data]
            cb, lb = grade[b.data]
            if abs(ca - cb) + abs(la - lb) != 1:
                pulos += 1
        self.assertLessEqual(pulos, 1)

    def test_niveis(self):
        dias = dias_de([0, 1, 2, 4, 8, 16, 32, 64])
        nivel = gata.niveis(dias)
        self.assertEqual(nivel[dias[0].data], 0)
        self.assertEqual(nivel[dias[-1].data], 4)
        self.assertTrue(all(0 <= v <= 4 for v in nivel.values()))

    def test_cama_no_trecho_vazio(self):
        dias = dias_de([5, 0, 0, 0, 0, 0, 5])
        cama = gata.trecho_vazio_mais_longo(dias)
        self.assertIsNotNone(cama)
        self.assertEqual(cama.contribuicoes, 0)
        self.assertIsNone(gata.trecho_vazio_mais_longo(dias_de([1, 0, 1])))


class TestSvg(unittest.TestCase):
    def setUp(self):
        self.dias = gata.dados_demo("exemplo", fim=date(2026, 12, 29))

    def test_svg_valido_nos_dois_temas(self):
        for tema in ("claro", "escuro"):
            svg = gata.gerar_svg(self.dias, "exemplo", tema=tema)
            raiz = ET.fromstring(svg)
            self.assertTrue(raiz.tag.endswith("svg"))
            self.assertIn("animateMotion", svg)
            self.assertIn("no perfil de @exemplo", svg)
            self.assertIn("gata do Purrfil", svg)

    def test_svg_escapa_texto(self):
        svg = gata.gerar_svg(self.dias, "exemplo", nome_gata="<script>")
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;", svg)
        ET.fromstring(svg)

    def test_svg_mostra_peixes_e_campeao(self):
        estado = {"peixes": 7, "alimentadores": {"ana": 4, "bia": 3}}
        svg = gata.gerar_svg(self.dias, "exemplo", estado=estado)
        self.assertIn("7 peixes recebidos", svg)
        self.assertIn("@ana (4)", svg)
        um = gata.gerar_svg(
            self.dias, "exemplo",
            estado={"peixes": 1, "alimentadores": {"ana": 1}},
        )
        self.assertIn("1 peixe recebido ·", um)

    def test_svg_sem_peixes_convida(self):
        svg = gata.gerar_svg(self.dias, "exemplo")
        self.assertIn("nenhum peixe ainda", svg)

    def test_tema_invalido(self):
        with self.assertRaises(ValueError):
            gata.gerar_svg(self.dias, "exemplo", tema="roxo")


class TestPeixes(unittest.TestCase):
    def test_alimentar_conta_e_ranqueia(self):
        agora = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        estado, contou = gata.alimentar(gata.estado_vazio(), "ana", agora)
        self.assertTrue(contou)
        estado, contou = gata.alimentar(
            estado, "bia", agora + timedelta(minutes=5))
        self.assertTrue(contou)
        self.assertEqual(estado["peixes"], 2)
        self.assertEqual(gata.maior_alimentador(estado), ("ana", 1))

    def test_um_peixe_por_hora_por_pessoa(self):
        agora = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        estado, _ = gata.alimentar(gata.estado_vazio(), "ana", agora)
        estado, contou = gata.alimentar(
            estado, "ana", agora + timedelta(minutes=30))
        self.assertFalse(contou)
        self.assertEqual(estado["peixes"], 1)
        estado, contou = gata.alimentar(
            estado, "ana", agora + timedelta(hours=2))
        self.assertTrue(contou)
        self.assertEqual(estado["peixes"], 2)

    def test_usuario_invalido_nao_come(self):
        with self.assertRaises(ValueError):
            gata.alimentar(gata.estado_vazio(), "ana; rm -rf /")
        with self.assertRaises(ValueError):
            gata.validar_usuario("-comeca-com-hifen")
        self.assertEqual(gata.validar_usuario("@ana-dev"), "ana-dev")

    def test_titulos_de_pedido(self):
        self.assertTrue(gata.eh_pedido_de_peixe("🐟 Alimentar a gata"))
        self.assertTrue(gata.eh_pedido_de_peixe("um peixe pra gata, por favor"))
        self.assertTrue(gata.eh_pedido_de_peixe("Feed the cat"))
        self.assertFalse(gata.eh_pedido_de_peixe("bug no gerador"))

    def test_estado_salva_e_carrega(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "data" / "estado.json"
            estado, _ = gata.alimentar(gata.estado_vazio(), "ana")
            gata.salvar_estado(caminho, estado)
            lido = gata.carregar_estado(caminho)
        self.assertEqual(lido["peixes"], 1)
        self.assertEqual(lido["alimentadores"], {"ana": 1})


class TestCli(unittest.TestCase):
    def test_gerar_demo(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo = gata.main([
                "gerar", "--demo", "--usuario", "exemplo",
                "--fim", "2026-12-29", "--pasta-saida", pasta,
            ])
            self.assertEqual(codigo, 0)
            self.assertTrue((Path(pasta) / "purrfil-claro.svg").exists())
            self.assertTrue((Path(pasta) / "purrfil-escuro.svg").exists())

    def test_alimentar_pela_cli(self):
        with tempfile.TemporaryDirectory() as pasta:
            estado = str(Path(pasta) / "estado.json")
            resumo = str(Path(pasta) / "resumo.md")
            codigo = gata.main([
                "alimentar", "--usuario", "ana", "--estado", estado,
                "--resumo", resumo, "--agora", "2026-01-01T12:00:00+00:00",
            ])
            self.assertEqual(codigo, 0)
            self.assertIn("Obrigado, @ana", Path(resumo).read_text("utf-8"))
            self.assertEqual(
                json.loads(Path(estado).read_text("utf-8"))["peixes"], 1)

    def test_eh_pedido_pela_cli(self):
        self.assertEqual(
            gata.main(["eh-pedido", "--titulo", "🐟 peixe"]), 0)
        self.assertEqual(
            gata.main(["eh-pedido", "--titulo", "outra coisa"]), 1)

    def test_modelo_de_perfil_esta_em_dia(self):
        raiz = Path(__file__).resolve().parent.parent
        self.assertEqual(
            (raiz / "purrfil.py").read_bytes(),
            (raiz / "modelo-perfil" / "purrfil.py").read_bytes(),
        )
        self.assertTrue(
            (raiz / "modelo-perfil" / ".github" / "workflows" / "purrfil.yml").exists()
        )

    def test_cor_invalida(self):
        with self.assertRaises(ValueError):
            gata.validar_cor("laranja")
        self.assertEqual(gata.validar_cor("#F59E0B"), "#f59e0b")


if __name__ == "__main__":
    unittest.main()

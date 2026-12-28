"""
Vírgula decimal em todas as máquinas: no Vida, ponto é separador de milhar.
Um "1.012" enviado com ponto seria lido como 1012.

Rode na raiz do projeto: python3 -m unittest discover -s tests
"""

import importlib.util
import os
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from bh5100 import bh5100  # noqa: E402
from ca150 import ca150  # noqa: E402
from mek7300 import mek7300  # noqa: E402
from shared.base_analisador import format_thousands, valor_com_virgula  # noqa: E402
from vidas1600 import vidas1600  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "urit5160_virgula", os.path.join(RAIZ, "urit-5160", "urit5160.py")
)
urit5160 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(urit5160)


def oru(*resultados) -> str:
    linhas = ["MSH|^~\\&|X|X|LIS||20261228||ORU^R01|1|P|2.3.1||||0", "OBR|1|151020262929|151020262929|"]
    for i, (codigo, valor, flag) in enumerate(resultados, 1):
        linhas.append(f"OBX|{i}|NM|{codigo}|{codigo}|{valor}|u|0-0|{flag}|||F")
    return "\r".join(linhas)


class TestFuncoes(unittest.TestCase):
    def test_valor_com_virgula(self):
        casos = {
            "182.4": "182,4", "1.012": "1,012", "*13.4L": "*13,4L", "<0.5": "<0,5", "-1.5": "-1,5", "13.6*": "13,6*",
            "131": "131", "27,5": "27,5", "*****L": "*****L", "1:160": "1:160", "Negativo": "Negativo",
            "1.234.567": "1.234.567", "": "",
        }
        for valor, esperado in casos.items():
            with self.subTest(valor=valor):
                self.assertEqual(valor_com_virgula(valor), esperado)

    def test_milhar_com_sobra_decimal(self):
        casos = {"4090.0": "4.090", "4090.5": "4.090,5", "45.5": "45,5", "1234567": "1.234.567", "*224000": "*224.000"}
        for valor, esperado in casos.items():
            with self.subTest(valor=valor):
                self.assertEqual(format_thousands(valor), esperado)


class TestMaquinas(unittest.TestCase):
    def test_hemograma_hl7(self):
        for maquina in (bh5100, urit5160):
            with self.subTest(maquina=maquina.MACHINE_NAME):
                campos = maquina.parse_hl7_to_dict(
                    oru(("WBC", "4.0905", "N"), ("RBC", "4.51", "N"), ("HGB", "13.44", "L"), ("BASO#", "0.04", "N"))
                )
                self.assertEqual(campos["WBC"], "4.090,5")
                self.assertEqual(campos["RBC"], "4,51")
                self.assertEqual(campos["HGB"], "13,44L")

    def test_hemograma_mantem_as_casas_da_maquina(self):
        casos = [("HGB", "HGB", "13.40", "13,40"), ("PCT", "PCT", "0.184", "0,184"), ("HCT", "HCT", "40", "40"),
                 ("WBC", "WBC", "4.09055", "4.090,55"), ("PLT", "PLT", "224", "224.000"), ("BASO#", "BA", "0.04", "40")]
        for maquina in (bh5100, urit5160):
            for codigo, campo, valor, esperado in casos:
                with self.subTest(maquina=maquina.MACHINE_NAME, codigo=codigo, valor=valor):
                    self.assertEqual(maquina.parse_hl7_to_dict(oru((codigo, valor, "N")))[campo], esperado)

    def test_percentual_calculado_tem_uma_casa(self):
        for maquina in (bh5100, urit5160):
            campos = maquina.parse_hl7_to_dict(oru(("WBC", "4.09", "N"), ("LYM#", "1.23", "N")))
            self.assertEqual(campos["LY_Percent"], "30,1")

    def test_branco_continua_reconhecido(self):
        for maquina in (bh5100, urit5160):
            campos = maquina.parse_hl7_to_dict(oru(*((c, "0.00", "L") for c in ("WBC", "RBC", "HGB", "PLT"))))
            for campo, valor in campos.items():
                with self.subTest(maquina=maquina.MACHINE_NAME, campo=campo, valor=valor):
                    self.assertTrue(maquina._valor_zerado(valor))

    def test_ca150(self):
        dados = ca150.parse_resultado(oru(("CRE", "1.012", "N"), ("TRI", "131", "N")))
        self.assertEqual([r["value"] for r in dados["results"]], ["1,012", "131"])

    def test_vidas1600(self):
        dados = vidas1600.parse_hl7_to_dict(oru(("Crea", "1.012", "H"), ("HDL", "51.2", "N"), ("GGT", "33", "N")))
        self.assertEqual((dados["Crea"], dados["HDL"], dados["GGT"]), ("1,012H", "51,2", "33"))
        self.assertEqual(dados["results_by_exam"]["LIP"], {"HDL": "51,2"})

    def test_mek7300(self):
        linhas = ["28/12/2026", "0151020262929", "*6.3", "30.1", "6.2", "60.4*", "2.3", "1.0", "1.005", "0.4", "3.8",
                  "0.1", "0.0455", "4.73", "14.2L", "42.1", "89.0", "30.0", "33.7", "13.1", "242*", "0.20", "8.4", "16.1"]
        with tempfile.TemporaryDirectory() as pasta:
            self.assertTrue(mek7300.create_initialization_file("\r\n".join(linhas), pasta))
            with open(os.path.join(pasta, "151020262929.txt"), encoding="utf-8", newline="") as arquivo:
                campos = mek7300.parse_txt_to_dict(arquivo.read())
        esperado = {"WBC": "*6.300", "LY": "1.005", "BA": "45,5", "NE_Percent": "60,4*", "RBC": "4,73", "HGB": "14,2L",
                    "PLT": "242.000*", "PCT": "0,20", "PDW": "16,1"}
        self.assertEqual({k: campos[k] for k in esperado}, esperado)
        # Fora das contagens absolutas, nenhum campo sai com ponto.
        absolutos = {"WBC", "LY", "MO", "NE", "EO", "BA", "PLT"}
        self.assertEqual([k for k, v in campos.items() if k not in absolutos and "." in v], [])


if __name__ == "__main__":
    unittest.main()

"""
Testes das marcas (*, H e L) nos resultados de hemograma da BH5100 e da URIT-5160.

O '*' na frente do valor não pode impedir a conversão: '*4.09' (10^9/L) tem que
sair '*4.090', e não '*4.09'.

Rode na raiz do projeto: python3 -m unittest discover -s tests
"""

import importlib.util
import os
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from bh5100 import bh5100  # noqa: E402
from shared.base_analisador import separar_marcas  # noqa: E402

# A pasta do fonte tem hífen (urit-5160); importa pelo caminho do arquivo.
_spec = importlib.util.spec_from_file_location(
    "urit5160_marcas", os.path.join(RAIZ, "urit-5160", "urit5160.py")
)
urit5160 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(urit5160)

MAQUINAS = (bh5100, urit5160)


def oru(*resultados) -> str:
    """ORU^R01 com um OBX por (código, valor, flag)."""
    linhas = ["MSH|^~\\&|X|X|LIS||20261223||ORU^R01|1|P|2.3.1", "OBR|1||151020262929|"]
    for i, (codigo, valor, flag) in enumerate(resultados, 1):
        linhas.append(f"OBX|{i}|NM|{codigo}||{valor}|10^9/L|0-0|{flag}|||F")
    return "\r".join(linhas)


class TestSepararMarcas(unittest.TestCase):
    def test_separa(self):
        casos = {
            "4.09": ("", "4.09", ""),
            "*4.09": ("*", "4.09", ""),
            "*4.09L": ("*", "4.09", "L"),
            "224*": ("", "224", "*"),
            "224*H": ("", "224", "*H"),
            "*****L": ("*****", "", "L"),
            "": ("", "", ""),
        }
        for valor, esperado in casos.items():
            with self.subTest(valor=valor):
                self.assertEqual(separar_marcas(valor), esperado)


class TestMarcasNoHemograma(unittest.TestCase):
    def test_absoluto_e_convertido_e_mantem_as_marcas(self):
        casos = [
            ("4.09", "N", "4.090"),
            ("4.09", "L", "4.090L"),
            ("*4.09", "N", "*4.090"),
            ("*4.09", "", "*4.090"),
            ("*4.09", "L", "*4.090L"),
            ("*14.5", "H", "*14.500H"),
            ("4.09*", "N", "4.090*"),
            ("*0.45", "L", "*450L"),
        ]
        for maquina in MAQUINAS:
            for valor, flag, esperado in casos:
                with self.subTest(maquina=maquina.MACHINE_NAME, valor=valor, flag=flag):
                    campos = maquina.parse_hl7_to_dict(oru(("WBC", valor, flag)))
                    self.assertEqual(campos["WBC"], esperado)

    def test_plaquetas_e_diferencial(self):
        for maquina in MAQUINAS:
            with self.subTest(maquina=maquina.MACHINE_NAME):
                campos = maquina.parse_hl7_to_dict(oru(("PLT", "*224", "N"), ("NEU#", "*2.51", "N")))
                self.assertEqual(campos["PLT"], "*224.000")
                self.assertEqual(campos["NE"], "*2.510")

    def test_demais_campos_mantem_as_casas_da_maquina(self):
        for maquina in MAQUINAS:
            with self.subTest(maquina=maquina.MACHINE_NAME):
                campos = maquina.parse_hl7_to_dict(oru(("HGB", "*13.44", "L")))
                self.assertEqual(campos["HGB"], "*13,44L")

    def test_valor_sem_numero_continua_como_veio(self):
        for maquina in MAQUINAS:
            with self.subTest(maquina=maquina.MACHINE_NAME):
                campos = maquina.parse_hl7_to_dict(oru(("WBC", "*****", "L"), ("LYM#", "1.2", "N")))
                self.assertEqual(campos["WBC"], "*****L")
                self.assertNotIn("LY_Percent", campos)

    def test_percentual_calculado_leva_o_asterisco(self):
        casos = [("*4.00", "1.00", "*25,0"), ("4.00", "*1.00", "*25,0"), ("*4.00", "*1.00", "*25,0"),
                 ("4.00", "1.00", "25,0")]
        for maquina in MAQUINAS:
            for wbc, lym, esperado in casos:
                with self.subTest(maquina=maquina.MACHINE_NAME, wbc=wbc, lym=lym):
                    campos = maquina.parse_hl7_to_dict(oru(("WBC", wbc, "N"), ("LYM#", lym, "N")))
                    self.assertEqual(campos["LY_Percent"], esperado)

    def test_zero_com_asterisco_e_zero(self):
        for maquina in MAQUINAS:
            with self.subTest(maquina=maquina.MACHINE_NAME):
                self.assertTrue(maquina._valor_zerado("*0,0L"))
                self.assertFalse(maquina._valor_zerado("*4.090"))
                self.assertFalse(maquina._valor_zerado("*****L"))


if __name__ == "__main__":
    unittest.main()

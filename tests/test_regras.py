"""
Regras que valem para o leitor universal e para todas as máquinas (CLAUDE.md):

- a pasta Analisador<MAQUINA> fica sempre na Área de Trabalho;
- o .exe e o JSON de apoio (config_<maquina>.json) ficam sempre juntos.

As cores do log (verde no envio correto, vermelho no erro) ficam em test_painel.py, porque
precisam do Qt.
"""

import os
import re
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from shared import config_loader, maquinas  # noqa: E402
from shared.base_analisador import BaseAnalisador  # noqa: E402
from shared.config_loader import VARIAVEL_PASTA_CONFIG, pasta_dados  # noqa: E402

BUILD = os.path.join(RAIZ, "build")


class TestPastaNaAreaDeTrabalho(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="regras_home_")
        self.addCleanup(shutil.rmtree, self.home, True)
        patcher = mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_todas_as_maquinas_na_area_de_trabalho(self):
        desktop = os.path.join(self.home, "Desktop")
        outra = os.path.join(self.home, "pasta_raiz")
        # Com e sem pasta raiz do painel: a raiz só muda onde ficam os configs.
        for ambiente in ({}, {VARIAVEL_PASTA_CONFIG: outra}):
            with mock.patch.dict(os.environ, ambiente):
                self.assertEqual(pasta_dados(), desktop)
                for m in maquinas.MAQUINAS:
                    with self.subTest(maquina=m.id, raiz=bool(ambiente)):
                        nome = maquinas.nome_maquina(m.id)
                        analisador = SimpleNamespace(machine_name=nome, machine_id=m.id)
                        BaseAnalisador._setup_dirs(analisador)
                        esperado = os.path.join(desktop, f"Analisador{nome}")
                        self.assertEqual(analisador.BASE_DIR, esperado)
                        for pasta in (analisador.GERADOS_DIR, analisador.ENVIADOS_DIR,
                                      analisador.REQUISICOES_NAO_ENVIADAS_DIR, analisador.LOGS_DIR,
                                      analisador.LOG_FILE):
                            self.assertTrue(pasta.startswith(esperado + os.sep), pasta)
                        self.assertEqual(maquinas.pasta_base(m.id), esperado)

    def test_area_de_trabalho_real_do_windows(self):
        """OneDrive ou pasta redirecionada: vale a Área de Trabalho que o Windows informa."""
        onedrive = os.path.join(self.home, "OneDrive", "Área de Trabalho")
        conhecidas = {config_loader._FOLDERID_PROFILE: self.home, config_loader._FOLDERID_DESKTOP: onedrive}
        with mock.patch.object(config_loader.sys, "platform", "win32"), \
                mock.patch.object(config_loader, "_pasta_conhecida", side_effect=conhecidas.get):
            self.assertEqual(pasta_dados(), onedrive)
            # Perfil diferente do "~" (testes, HOME trocado): fica ~/Desktop.
            conhecidas[config_loader._FOLDERID_PROFILE] = os.path.join(self.home, "outro")
            self.assertEqual(pasta_dados(), os.path.join(self.home, "Desktop"))
            # Sem resposta do Windows: ~/Desktop.
            conhecidas[config_loader._FOLDERID_DESKTOP] = ""
            self.assertEqual(pasta_dados(), os.path.join(self.home, "Desktop"))


class TestExeEJsonJuntos(unittest.TestCase):
    def test_exe_compilado_le_o_json_da_propria_pasta(self):
        exe = os.path.join(tempfile.gettempdir(), "algum_lugar", "ca150.exe")
        with mock.patch.object(config_loader.sys, "frozen", True, create=True), \
                mock.patch.object(config_loader.sys, "executable", exe), \
                mock.patch.object(config_loader.sys, "platform", "win32"), \
                mock.patch.dict(os.environ, {VARIAVEL_PASTA_CONFIG: ""}):
            self.assertEqual(config_loader._get_app_dir("ca150"), os.path.dirname(exe))

    @unittest.skipUnless(os.path.isdir(BUILD), "sem a pasta build/")
    def test_cada_exe_de_maquina_tem_o_json_na_mesma_pasta(self):
        pastas = [p for p in os.listdir(BUILD) if os.path.isdir(os.path.join(BUILD, p))]
        # Duas pastas que só mudam maiúscula/minúscula viram uma só no Windows e separam o .exe do JSON.
        minusculas = [p.lower() for p in pastas]
        self.assertEqual(len(minusculas), len(set(minusculas)), pastas)
        for pasta in pastas:
            arquivos = os.listdir(os.path.join(BUILD, pasta))
            exes = [a for a in arquivos if a.endswith(".exe") and not a.startswith(("leitor", "test_get_only"))]
            for exe in exes:
                with self.subTest(pasta=pasta, exe=exe):
                    maquina = re.sub(r" v\d+\.\d+\.\d+$", "", exe[:-4])
                    jsons = [a for a in arquivos if re.fullmatch(rf"config_{maquina}(\.example)?\.json", a)]
                    self.assertTrue(jsons, f"build/{pasta}/{exe} sem config_{maquina}.json ao lado")

    @unittest.skipUnless(os.path.isdir(BUILD), "sem a pasta build/")
    def test_exes_tem_a_versao_no_nome(self):
        # "<nome> vX.Y.Z.exe" (Comandos/_lib_build.ps1); test_get_only é ferramenta, não máquina.
        for pasta in os.listdir(BUILD):
            caminho = os.path.join(BUILD, pasta)
            if not os.path.isdir(caminho):
                continue
            for exe in (a for a in os.listdir(caminho) if a.endswith(".exe") and a != "test_get_only.exe"):
                with self.subTest(pasta=pasta, exe=exe):
                    self.assertRegex(exe, r"^[A-Za-z0-9_]+ v\d+\.\d+\.\d+\.exe$")

    def test_build_da_coagmaster_vai_para_a_pasta_do_json(self):
        with open(os.path.join(RAIZ, "Comandos", "_lib_build.ps1"), encoding="utf-8") as f:
            texto = f.read()
        self.assertIn('$pastaBuild = @{ "coagmaster" = "Coagmaster" }', texto)
        self.assertTrue(os.path.isfile(os.path.join(RAIZ, "Coagmaster", "coagmaster.spec")))


if __name__ == "__main__":
    unittest.main()

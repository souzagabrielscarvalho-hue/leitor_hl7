"""
leitor_unidade.json (pacote baixado no Vida Exame): o franchise_credential_id dele preenche a máquina nova no
painel, e nunca troca o de um config que já existe.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.painel import config  # noqa: E402

UNIDADE = "11111111-2222-3333-4444-555555555555"
OUTRA = "99999999-8888-7777-6666-555555555555"


class TestUnidadeDoPacote(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.pasta, ignore_errors=True)

    def _gravar(self, nome, dados):
        with open(os.path.join(self.pasta, nome), "w", encoding="utf-8") as f:
            json.dump(dados, f)

    def test_maquina_nova_vem_com_a_unidade_do_pacote(self):
        self._gravar(config.ARQUIVO_UNIDADE, {"franchise_credential_id": UNIDADE})

        dados = config.ler("ca150", self.pasta)

        self.assertFalse(dados["existe"])
        self.assertEqual(dados["valores"]["franchise_credential_id"], UNIDADE)
        self.assertNotIn("franchise_credential_id", dados["erros"])

    def test_config_existente_nao_e_trocado(self):
        self._gravar(config.ARQUIVO_UNIDADE, {"franchise_credential_id": UNIDADE})
        self._gravar("config_ca150.json", {"franchise_credential_id": OUTRA})

        self.assertEqual(config.ler("ca150", self.pasta)["valores"]["franchise_credential_id"], OUTRA)

    def test_sem_arquivo_ou_uuid_invalido_fica_vazio(self):
        self.assertEqual(config.ler("bh5100", self.pasta)["valores"]["franchise_credential_id"], "")

        self._gravar(config.ARQUIVO_UNIDADE, {"franchise_credential_id": "XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX"})
        self.assertEqual(config.ler("bh5100", self.pasta)["valores"]["franchise_credential_id"], "")

    def test_tokens_da_unidade_continuam_vazios(self):
        self._gravar(config.ARQUIVO_UNIDADE, {"franchise_credential_id": UNIDADE, "pkl_machine_id": "abc"})

        valores = config.ler("pkl", self.pasta)["valores"]

        self.assertEqual(valores["pkl_machine_id"], "")


if __name__ == "__main__":
    unittest.main()

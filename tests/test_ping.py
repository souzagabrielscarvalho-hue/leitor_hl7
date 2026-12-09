"""
Ping do painel (shared/painel/ping.py): consulta a etiqueta na rota centralizada (/interfacing/tag) e simula o envio
de um exame pela rota da própria máquina, no formato que o leitor dela manda. Servidor HTTP local; nada sai da
máquina.
"""

import json
import logging
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared import maquinas  # noqa: E402
from shared.painel import ping  # noqa: E402

UNIDADE = "XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX"


def _valores(webhook: str, **extra) -> dict:
    return {"franchise_credential_id": UNIDADE, "webhook_url": webhook, **extra}


class TestFormatos(unittest.TestCase):
    def test_toda_maquina_do_registro_tem_formato(self):
        for m in maquinas.MAQUINAS:
            self.assertIsNotNone(ping.formato(m.id), m.id)

    def test_url_envio_preenche_a_unidade(self):
        url = ping.url_envio(_valores("http://h/api/integration/ca-150?franchise_credential_id={franchise_credential_id}"))
        self.assertEqual(url, f"http://h/api/integration/ca-150?franchise_credential_id={UNIDADE}")

    def test_hemograma_no_formato_da_bh5100(self):
        corpo = ping.montar("bh5100", _valores(""), "123456")
        self.assertEqual(corpo, {"franchise_credential_id": UNIDADE, "FileName": "123456", "ExamCode": "HEMO",
                                 "WBC": "1"})

    def test_ca150_manda_o_codigo_do_item(self):
        corpo = ping.montar("ca150", _valores(""), "123456", item="GLU", valor="98")
        self.assertEqual(corpo, {"franchise_credential_id": UNIDADE, "tag_id": "123456",
                                 "results": [{"code": "GLU", "value": "98", "unit": ""}]})

    def test_coagmaster_kptt_vai_como_ttpa(self):
        corpo = ping.montar("coagmaster", _valores(""), "123456", exame="KPTT")
        self.assertEqual(corpo["ExamType"], "TTPA")
        self.assertEqual(corpo["TimeValue"], "1")
        self.assertEqual(ping.montar("coagmaster", _valores(""), "123456")["ExamType"], "TP")

    def test_pkl_leva_o_id_da_maquina_quando_configurado(self):
        corpo = ping.montar("pkl", _valores("", pkl_machine_id="XXXX"), "123456", exame="GLI", item="GLI")
        self.assertEqual(corpo["results"], [{"exam_code": "GLI", "test": "GLI", "value": "1"}])
        self.assertEqual(corpo["pkl_machine_id"], "XXXX")
        self.assertNotIn("pkl_machine_id", ping.montar("pkl", _valores(""), "1", exame="GLI", item="GLI"))


class TestEnviar(unittest.TestCase):
    def setUp(self):
        self.recebidos = []
        self.resposta = (200, {"message": "Resultado de procedimento cadastrado com sucesso!", "data": {"ok": 1}})
        teste = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                tamanho = int(self.headers.get("Content-Length") or 0)
                teste.recebidos.append({
                    "path": urlsplit(self.path).path,
                    "query": parse_qs(urlsplit(self.path).query),
                    "corpo": json.loads(self.rfile.read(tamanho) or b"{}"),
                })
                status, corpo = teste.resposta
                dados = json.dumps(corpo).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.http.server_address[1]}/api/integration"
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)
        self.http.shutdown()
        self.http.server_close()

    def _webhook(self, rota: str) -> str:
        return f"{self.base}/{rota}?franchise_credential_id={{franchise_credential_id}}"

    def test_envia_pela_rota_da_maquina(self):
        r = ping.enviar("urit5160", _valores(self._webhook("urit-5160")), "123456", item="HGB", valor="13,5")
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(self.recebidos), 1)
        rec = self.recebidos[0]
        self.assertEqual(rec["path"], "/api/integration/urit-5160")
        self.assertEqual(rec["query"]["franchise_credential_id"], [UNIDADE])
        self.assertEqual(rec["corpo"], {"franchise_credential_id": UNIDADE, "FileName": "123456",
                                        "ExamCode": "HEMO", "HGB": "13,5"})
        self.assertIn("Resultado de procedimento", r["mensagem"])

    def test_200_sem_dados_e_recusa(self):
        self.resposta = (200, {"message": "Procedimento não encontrado", "data": None})
        r = ping.enviar("ca150", _valores(self._webhook("ca-150")), "123456", item="GLU")
        self.assertFalse(r["ok"])
        self.assertIn("Procedimento não encontrado", r["mensagem"])

    def test_erro_do_servidor(self):
        self.resposta = (422, {"message": "x", "errors": {"franchise_credential_id": ["Unidade inválida."]}})
        r = ping.enviar("bh5100", _valores(self._webhook("bh5100")), "123456")
        self.assertFalse(r["ok"])
        self.assertIn("422", r["mensagem"])
        self.assertIn("Unidade inválida.", r["mensagem"])

    def test_campos_obrigatorios_nem_tentam(self):
        url = self._webhook("ca-150")
        self.assertFalse(ping.enviar("ca150", _valores(url), "", item="GLU")["ok"])
        self.assertFalse(ping.enviar("ca150", _valores(url), "123")["ok"])  # sem código do item
        self.assertFalse(ping.enviar("pkl", _valores(url), "123", item="GLI")["ok"])  # sem exame
        self.assertFalse(ping.enviar("ca150", {"webhook_url": url}, "123", item="GLU")["ok"])
        self.assertFalse(ping.enviar("ca150", _valores(""), "123", item="GLU")["ok"])
        self.assertEqual(self.recebidos, [])

    def test_sem_conexao(self):
        r = ping.enviar("ca150", _valores("http://127.0.0.1:9/api/integration/ca-150"), "123", item="GLU")
        self.assertFalse(r["ok"])
        self.assertIn("Sem conexão", r["mensagem"])


CONSULTA_OK = {
    "message": "Exames da etiqueta encontrados com sucesso!",
    "data": {
        "tag_id": "123456",
        "patient": {"name": "PACIENTE TESTE", "birth_date": "1990-01-01", "age": 36, "gender": "F"},
        "exams": [{
            "procedure_id": "p1", "exam_code": "GLI", "exam_name": "Glicose", "status": "PENDING",
            "materials": ["Soro"],
            "attributes": [{"code": "GLU", "name": "Glicose", "unit": "mg/dL"}],
        }],
    },
}


class TestUrlConsulta(unittest.TestCase):
    def test_usa_o_consult_url_quando_ja_e_a_rota_centralizada(self):
        url = ping.url_consulta(_valores(
            "http://h/api/integration/ca-150?franchise_credential_id={franchise_credential_id}",
            consult_url="http://local:8039/api/interfacing/tag?franchise_credential_id={franchise_credential_id}"))
        self.assertEqual(url, f"http://local:8039/api/interfacing/tag?franchise_credential_id={UNIDADE}")

    def test_sem_consult_url_sai_do_webhook(self):
        url = ping.url_consulta(_valores("https://h/api/integration/bh5100?franchise_credential_id=x"))
        self.assertEqual(url, f"https://h/api/interfacing/tag?franchise_credential_id={UNIDADE}")

    def test_consult_url_da_pkl_nao_serve_e_cai_no_webhook(self):
        url = ping.url_consulta(_valores("http://h/api/integration/pkl-125",
                                         consult_url="http://h/api/integration/pkl-125"))
        self.assertEqual(url, f"http://h/api/interfacing/tag?franchise_credential_id={UNIDADE}")

    def test_sem_url_valida(self):
        self.assertEqual(ping.url_consulta(_valores("")), "")
        self.assertEqual(ping.url_consulta(_valores("http://h/outra/rota")), "")


class TestConsultar(unittest.TestCase):
    def setUp(self):
        self.recebidos = []
        self.resposta = (200, CONSULTA_OK)
        teste = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                teste.recebidos.append({"path": urlsplit(self.path).path, "query": parse_qs(urlsplit(self.path).query)})
                status, corpo = teste.resposta
                dados = json.dumps(corpo).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

            def do_POST(self):
                teste.fail("A consulta não pode fazer POST (não grava nada).")

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.webhook = (f"http://127.0.0.1:{self.http.server_address[1]}/api/integration/bh5100"
                        "?franchise_credential_id={franchise_credential_id}")
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)
        self.http.shutdown()
        self.http.server_close()

    def test_traz_exames_e_atributos(self):
        r = ping.consultar(_valores(self.webhook), " 123456 ")
        self.assertTrue(r["ok"], r)
        rec = self.recebidos[0]
        self.assertEqual(rec["path"], "/api/interfacing/tag")
        self.assertEqual(rec["query"]["franchise_credential_id"], [UNIDADE])
        self.assertEqual(rec["query"]["tag_id"], ["123456"])
        self.assertEqual(r["dados"]["exams"][0]["attributes"][0]["code"], "GLU")
        texto = "\n".join(ping.descrever_consulta(r["dados"]))
        self.assertIn("Paciente: PACIENTE TESTE, 36 anos, F", texto)
        self.assertIn("GLI - Glicose (PENDING; Soro)", texto)
        self.assertIn("GLU: Glicose [mg/dL]", texto)

    def test_etiqueta_sem_procedimento_e_404_com_conexao_ok(self):
        self.resposta = (404, {"message": "Nenhum procedimento encontrado com a etiqueta informada.", "data": None})
        r = ping.consultar(_valores(self.webhook), "999")
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], 404)
        self.assertIn("Nenhum procedimento", r["mensagem"])

    def test_etiqueta_sem_exames_interfaceados(self):
        self.resposta = (200, {"message": "Etiqueta encontrada, mas sem exames pendentes por interfaceamento.",
                               "data": {"tag_id": "1", "patient": {}, "exams": []}})
        r = ping.consultar(_valores(self.webhook), "1")
        self.assertTrue(r["ok"])
        self.assertIn("Nenhum exame pendente", "\n".join(ping.descrever_consulta(r["dados"])))

    def test_unidade_invalida(self):
        self.resposta = (422, {"message": "x", "errors": {"franchise_credential_id": ["Unidade inválida."]}})
        r = ping.consultar(_valores(self.webhook), "1")
        self.assertFalse(r["ok"])
        self.assertIn("422", r["mensagem"])
        self.assertIn("Unidade inválida.", r["mensagem"])

    def test_obrigatorios_nem_tentam(self):
        self.assertFalse(ping.consultar(_valores(self.webhook), "")["ok"])
        self.assertFalse(ping.consultar({"webhook_url": self.webhook}, "1")["ok"])
        self.assertFalse(ping.consultar(_valores(""), "1")["ok"])
        self.assertEqual(self.recebidos, [])

    def test_sem_conexao(self):
        r = ping.consultar(_valores("http://127.0.0.1:9/api/integration/ca-150"), "1")
        self.assertFalse(r["ok"])
        self.assertIn("Sem conexão", r["mensagem"])

    def test_atributo_da_consulta_so_preenche_onde_a_maquina_manda_o_codigo_do_vida(self):
        self.assertTrue(ping.formato("ca150").item_da_consulta)
        self.assertTrue(ping.formato("pkl").exame_da_consulta)
        self.assertFalse(ping.formato("bh5100").item_da_consulta)


class TestDescrever(unittest.TestCase):
    def test_mostra_o_enviado_sem_a_unidade_e_o_destino(self):
        linhas = ping.descrever({"url": f"http://h/api/integration/ca-150?franchise_credential_id={UNIDADE}",
                                 "corpo": {"franchise_credential_id": UNIDADE, "tag_id": "1"}})
        texto = "\n".join(linhas)
        self.assertNotIn(UNIDADE, texto)
        self.assertIn("Rota: http://h/api/integration/ca-150", texto)
        self.assertIn("/laboratory/integration-activity", texto)


if __name__ == "__main__":
    unittest.main()

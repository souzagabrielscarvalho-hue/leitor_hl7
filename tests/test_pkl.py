"""
PKL 125 (PPC 125): protocolo ASTM E1381/E1394 nos dois sentidos.

Uma PPC 125 simulada conecta por TCP no programa e conversa como no manual:
ENQ/ACK, um ACK por frame, NAK quando o checksum não confere e EOT no fim.
- resultados (H, P, O, R, L) viram um arquivo em gerados/ e vão ao lab-apoio
  com o exame de cada teste, tirado da consulta pkl-125;
- pergunta (Q) recebe o pedido de exames (H, P, um O por teste, L) numa
  transmissão do computador, ou só ENQ e EOT quando a etiqueta não tem pedido.

O lab-apoio é o servidor HTTP falso de test_interfaceamento; nada sai da máquina.
"""

import json
import os
import socket
import sys
import unittest
from typing import List, Optional, Tuple
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_tcp_generico import BaseTCP  # noqa: E402

from pkl.pkl import (  # noqa: E402
    checksum,
    descritor_amostra,
    montar_frames,
    etiqueta_do_especime,
    montar_pedido,
    teste_do_resultado,
    valor_com_virgula,
)

STX, ETX, EOT, ENQ, ACK, NAK, ETB = b"\x02", b"\x03", b"\x04", b"\x05", b"\x06", b"\x15", b"\x17"
ETIQUETA = "081220260012"


def frame(numero: int, texto: str, checksum_errado: bool = False) -> bytes:
    corpo = f"{numero}{texto}\r".encode("ascii") + ETX
    soma = sum(corpo) % 256
    if checksum_errado:
        soma = (soma + 1) % 256
    return STX + corpo + f"{soma:02X}".encode("ascii") + b"\r\n"


class PPC125:
    """O lado da máquina, conectado por TCP no programa."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.sock.settimeout(10)
        self.pendente = b""

    def _byte(self) -> bytes:
        while not self.pendente:
            dados = self.sock.recv(4096)
            if not dados:
                raise ConnectionError("o programa fechou a conexão")
            self.pendente += dados
        primeiro, self.pendente = self.pendente[:1], self.pendente[1:]
        return primeiro

    def ler(self) -> bytes:
        """Próximo controle (ENQ, ACK...) ou frame inteiro, já sem o CR LF do fim."""
        atual = self._byte()
        while atual in (b"\r", b"\n"):
            atual = self._byte()
        if atual != STX:
            return atual
        dados = atual
        while True:
            atual = self._byte()
            dados += atual
            if atual in (ETX, ETB):
                dados += self._byte() + self._byte()
                if self._byte() + self._byte() != b"\r\n":
                    raise AssertionError(f"frame sem CR LF no fim: {dados!r}")
                return dados

    def transmitir(self, registros: List[str], checksum_errado_em: Optional[int] = None) -> List[bytes]:
        """Manda uma transmissão (ENQ, frames, EOT) e devolve as respostas do programa."""
        self.sock.sendall(ENQ)
        respostas = [self.ler()]
        for indice, registro in enumerate(registros):
            numero = (indice + 1) % 8
            self.sock.sendall(frame(numero, registro, checksum_errado=indice == checksum_errado_em))
            respostas.append(self.ler())
            if respostas[-1] == NAK:
                self.sock.sendall(frame(numero, registro))
                respostas.append(self.ler())
        self.sock.sendall(EOT)
        return respostas

    def receber(self, nak_no_registro: Optional[int] = None) -> Tuple[List[str], List[str]]:
        """Espera a transmissão do programa e confirma cada frame. Devolve (registros, FNs)."""
        if self.ler() != ENQ:
            raise AssertionError("o programa não começou com ENQ")
        self.sock.sendall(ACK)
        registros: List[str] = []
        numeros: List[str] = []
        nak_dado = False
        while True:
            mensagem = self.ler()
            if mensagem == EOT:
                return registros, numeros
            if mensagem[:1] != STX:
                raise AssertionError(f"esperava frame, veio {mensagem!r}")
            corpo, recebido = mensagem[1:-2], mensagem[-2:]
            if f"{sum(corpo) % 256:02X}".encode("ascii") != recebido:
                raise AssertionError(f"checksum errado no frame {mensagem!r}")
            if corpo[-2:] != b"\r" + ETX:
                raise AssertionError(f"registro sem CR antes do ETX: {mensagem!r}")
            if nak_no_registro == len(registros) and not nak_dado:
                nak_dado = True
                self.sock.sendall(NAK)
                continue
            numeros.append(chr(corpo[0]))
            registros.append(corpo[1:-2].decode("ascii"))
            self.sock.sendall(ACK)


ITENS_CONSULTA = [
    {
        "exam_code": "GLI", "test": "GLI", "patient_name": "Paciente Téste", "gender": "M",
        "age": 40, "position": None, "sample_type": {"0": "Soro"},
    },
    {
        "exam_code": "TGO", "test": "TGO", "patient_name": "Paciente Téste", "gender": "M",
        "age": 40, "position": None, "sample_type": ["Soro"],
    },
]

RESULTADOS = [
    "H|\\^&|||PPC 125|||||Host|||1|20261208101500",
    "P|1||||PACIENTE TESTE|||M||||||40^Y",
    f"O|1|{ETIQUETA}^^1^2^N|||R|20261208101000|||||||||1||||||||||O",
    "R|1|^^^GLU|98.5|mg/dL|70^99\\^|N||F||||20261208101200",
    "R|2|^^^TGO|20|U/L|^\\^|N||F||||20261208101200",
    "R|3|^^^XYZ|1.2|U/L|^\\^|N||F||||20261208101200",
    "L|1|N",
]

PERGUNTA = [
    "H|\\^&|||PPC 125|||||Host|||1|20261208101500",
    f"Q|1|{ETIQUETA}^^0^1^N||ALL||||||||O",
    "L|1|N",
]


class TestFuncoesASTM(unittest.TestCase):
    def test_checksum_dos_exemplos_do_manual(self) -> None:
        self.assertEqual(checksum("1Test\x03"), "D4")
        self.assertEqual(checksum("1H|\\^&\r\x03"), "E5")
        self.assertEqual(checksum("2P|1|||||||||||||^\r\x03"), "E9")
        self.assertEqual(
            checksum("3O|1|3977777^4^1^1^N||^^^AST|R|20090119100534|||||||||1||||||||||O\r\x03"), "51"
        )
        self.assertEqual(checksum("2Q|1|^130^5^45^N||ALL||||||||O\r\x03"), "B4")

    def test_frame_igual_ao_do_manual(self) -> None:
        frames, proximo = montar_frames(1, "H|\\^&")
        self.assertEqual(frames, [b"\x021H|\\^&\r\x03E5\r\n"])
        self.assertEqual(proximo, 2)

    def test_numero_do_frame_volta_a_zero_depois_do_sete(self) -> None:
        _, proximo = montar_frames(7, "L|1|N")
        self.assertEqual(proximo, 0)

    def test_registro_longo_vai_em_frames_etb(self) -> None:
        frames, proximo = montar_frames(1, "C|1|" + "A" * 300)
        self.assertEqual(len(frames), 2)
        self.assertEqual(frames[0][-5:-4], ETB)
        self.assertEqual(frames[1][-5:-4], ETX)
        self.assertEqual(frames[1][1:2], b"2")
        self.assertEqual(proximo, 3)

    def test_etiqueta_do_especime(self) -> None:
        # Sample ID no 1º componente (modo código de barras)
        self.assertEqual(etiqueta_do_especime(f"{ETIQUETA}^^0^1^N"), ETIQUETA)
        # "Receber" da tela Informação LIS: ID Paciente no 2º componente, como lia o PklBridge antigo
        self.assertEqual(etiqueta_do_especime(f"^{ETIQUETA}^0^1^N"), ETIQUETA)
        self.assertEqual(etiqueta_do_especime(f"{ETIQUETA}^7^0^1^N"), ETIQUETA)
        self.assertEqual(etiqueta_do_especime("^^0^1^N"), "")
        self.assertEqual(etiqueta_do_especime(""), "")

    def test_teste_do_resultado(self) -> None:
        self.assertEqual(teste_do_resultado("^^^GGT"), ("", "GGT"))
        self.assertEqual(teste_do_resultado("^^^HEMO^GLI"), ("HEMO", "GLI"))
        self.assertEqual(teste_do_resultado("GGT"), ("", "GGT"))

    def test_valor_vai_com_virgula(self) -> None:
        self.assertEqual(valor_com_virgula("4.96"), "4,96")
        self.assertEqual(valor_com_virgula("-2"), "-2")
        self.assertEqual(valor_com_virgula(">500.0"), ">500,0")
        self.assertEqual(valor_com_virgula("Positivo"), "Positivo")

    def test_descritor_da_amostra(self) -> None:
        self.assertEqual(descritor_amostra({"3": "Soro"}), "1")
        self.assertEqual(descritor_amostra(["Urina isolada"]), "2")
        self.assertEqual(descritor_amostra(["Líquor"]), "3")
        self.assertEqual(descritor_amostra([]), "1")
        self.assertEqual(descritor_amostra(["Fezes"]), "5")

    def test_pedido_no_formato_do_manual(self) -> None:
        registros, testes = montar_pedido(
            ETIQUETA, f"{ETIQUETA}^^0^1^N", ITENS_CONSULTA, {"GLI": "GLU"}, "20261208101530"
        )
        self.assertEqual(registros[0], "H|\\^&")
        self.assertEqual(registros[1], f"P|1||{ETIQUETA}||Paciente Teste|||M||||||40^Y")
        self.assertEqual(
            registros[2], f"O|1|{ETIQUETA}^^0^1^N||^^^GLU|R|20261208101530|||||||||1||||||||||O"
        )
        campos = registros[3].split("|")
        self.assertEqual((campos[4], campos[15], campos[25]), ("^^^TGO", "1", "O"))
        self.assertEqual(registros[-1], "L|1|N")
        self.assertEqual(testes, [("GLU", "GLI"), ("TGO", "TGO")])


class TestDeteccao(BaseTCP):
    def test_frame_em_pedacos_e_controles(self) -> None:
        analisador = self.criar("pkl")
        inteiro = frame(1, "H|\\^&").decode("ascii")
        self.assertEqual(analisador.detect_complete_message(inteiro[:4]), (None, inteiro[:4]))
        mensagem, resto = analisador.detect_complete_message("\r\n" + inteiro + "\x04")
        self.assertEqual(mensagem, inteiro[:-2])
        self.assertEqual(analisador.detect_complete_message(resto), ("\x04", ""))
        self.assertEqual(analisador.detect_complete_message("\x05"), ("\x05", ""))
        # Frame cortado por um ENQ: o pedaço é descartado e o ENQ vale.
        self.assertEqual(analisador.detect_complete_message("\x021H|\\^\x05"), ("\x05", ""))


class TestPKLBidirecional(BaseTCP):
    def iniciar_maquina(self, **extras) -> Tuple[object, PPC125]:
        analisador = self.criar(
            "pkl", modo="tcp", tcp_host="127.0.0.1", tcp_port=0, pkl_machine_id="maq-teste", **extras
        )
        self.addCleanup(lambda: analisador._porta_tcp and analisador._porta_tcp.encerrar())
        porta = self.iniciar_tcp(analisador)
        maquina = PPC125(self.conectar(porta))
        self.esperar(analisador._conexao_ativa)
        return analisador, maquina

    def posts(self) -> list:
        return [r for r in self.servidor.caminhos("/integration/pkl") if r["metodo"] == "POST"]

    def gets(self) -> list:
        return [r for r in self.servidor.caminhos("/integration/pkl") if r["metodo"] == "GET"]

    def log(self, analisador) -> str:
        with open(analisador.LOG_FILE, encoding="utf-8") as arquivo:
            return arquivo.read()

    def test_resultados_vao_com_o_exame_da_consulta(self) -> None:
        self.servidor.consultas[ETIQUETA] = ITENS_CONSULTA
        analisador, maquina = self.iniciar_maquina(depara_codigos={"GLU": "GLI"})

        self.assertEqual(maquina.transmitir(RESULTADOS), [ACK] * (len(RESULTADOS) + 1))
        self.esperar(self.posts)

        payload = json.loads(self.posts()[0]["corpo"])
        self.assertEqual(payload["tag_id"], ETIQUETA)
        self.assertEqual(payload["franchise_credential_id"], "unidade-teste")
        self.assertEqual(payload["pkl_machine_id"], "maq-teste")
        self.assertEqual(payload["results"], [
            {"exam_code": "GLI", "test": "GLI", "value": "98,5"},
            {"exam_code": "TGO", "test": "TGO", "value": "20"},
        ])
        consulta = parse_qs(urlsplit(self.gets()[0]["caminho"]).query)
        self.assertEqual(consulta["tag_id"], [ETIQUETA])
        self.assertEqual(consulta["pkl_machine_id"], ["maq-teste"])
        self.assertEqual(consulta["franchise_credential_id"], ["unidade-teste"])
        self.esperar(lambda: os.listdir(analisador.ENVIADOS_DIR))
        log = self.log(analisador)
        self.assertIn(f"✓ Recebido da máquina, etiqueta {ETIQUETA}: GLU=98,5, TGO=20, XYZ=1,2.", log)
        self.assertIn(f"✗ Etiqueta {ETIQUETA}: XYZ sem exame pedido nesta etiqueta", log)
        self.assertIn(f"(tag: {ETIQUETA}) enviado com sucesso", log)

    def test_checksum_errado_recebe_nak_e_o_reenvio_vale(self) -> None:
        self.servidor.consultas[ETIQUETA] = ITENS_CONSULTA
        analisador, maquina = self.iniciar_maquina()

        respostas = maquina.transmitir(RESULTADOS, checksum_errado_em=3)
        self.assertEqual(respostas[:4], [ACK, ACK, ACK, ACK])
        self.assertEqual(respostas[4:6], [NAK, ACK])
        self.esperar(self.posts)
        valores = [r["value"] for r in json.loads(self.posts()[0]["corpo"])["results"]]
        self.assertEqual(valores, ["20"])  # GLU sem de-para não é teste da etiqueta
        self.assertIn("checksum inválido", self.log(analisador))

    def test_etiqueta_sem_pedido_vai_para_nao_enviadas(self) -> None:
        analisador, maquina = self.iniciar_maquina()
        maquina.transmitir(RESULTADOS)
        self.esperar(lambda: os.listdir(analisador.REQUISICOES_NAO_ENVIADAS_DIR))
        self.assertEqual(self.posts(), [])
        log = self.log(analisador)
        self.assertIn(f"✗ Etiqueta {ETIQUETA} não encontrada no lab-apoio", log)
        self.assertIn("nenhum resultado corresponde a exame pedido", log)

    def test_pergunta_recebe_o_pedido_de_exames(self) -> None:
        self.servidor.consultas[ETIQUETA] = ITENS_CONSULTA
        analisador, maquina = self.iniciar_maquina(depara_codigos={"GLU": "GLI"})

        self.assertEqual(maquina.transmitir(PERGUNTA), [ACK] * (len(PERGUNTA) + 1))
        registros, numeros = maquina.receber()

        self.assertEqual(numeros, ["1", "2", "3", "4", "5"])
        self.assertEqual(registros[:2], ["H|\\^&", f"P|1||{ETIQUETA}||Paciente Teste|||M||||||40^Y"])
        pedidos = [r.split("|") for r in registros[2:4]]
        self.assertEqual([p[4] for p in pedidos], ["^^^GLU", "^^^TGO"])
        self.assertEqual({p[2] for p in pedidos}, {f"{ETIQUETA}^^0^1^N"})
        self.assertEqual(registros[-1], "L|1|N")
        self.esperar(lambda: "✓ Pedido da etiqueta" in self.log(analisador))
        self.assertIn(f"✓ Pedido da etiqueta {ETIQUETA} enviado à máquina e confirmado (ACK): GLU (=GLI), TGO.",
                      self.log(analisador))

    def test_pergunta_com_etiqueta_no_segundo_componente(self) -> None:
        # Q|1|^<etiqueta>^...: o "Receber" da tela Informação LIS (PKL 200, Siqueira Campos, 18/12/2026)
        self.servidor.consultas[ETIQUETA] = ITENS_CONSULTA
        analisador, maquina = self.iniciar_maquina()
        pergunta = [PERGUNTA[0], f"Q|1|^{ETIQUETA}^0^1^N||ALL||||||||O", PERGUNTA[2]]

        self.assertEqual(maquina.transmitir(pergunta), [ACK] * (len(pergunta) + 1))
        registros, _ = maquina.receber()

        self.assertEqual(registros[1], f"P|1||{ETIQUETA}||Paciente Teste|||M||||||40^Y")
        self.assertEqual({r.split("|")[2] for r in registros[2:4]}, {f"^{ETIQUETA}^0^1^N"})
        consulta = parse_qs(urlsplit(self.gets()[0]["caminho"]).query)
        self.assertEqual(consulta["tag_id"], [ETIQUETA])
        self.esperar(lambda: "✓ Pedido da etiqueta" in self.log(analisador))
        self.assertIn(f"Pergunta da máquina (Q): etiqueta {ETIQUETA} (Q.3 = ^{ETIQUETA}^0^1^N).", self.log(analisador))

    def test_nak_no_pedido_reenvia_o_mesmo_frame(self) -> None:
        self.servidor.consultas[ETIQUETA] = ITENS_CONSULTA
        _, maquina = self.iniciar_maquina()
        maquina.transmitir(PERGUNTA)
        registros, numeros = maquina.receber(nak_no_registro=2)
        self.assertEqual(numeros, ["1", "2", "3", "4", "5"])
        self.assertTrue(registros[2].startswith(f"O|1|{ETIQUETA}^^0^1^N||^^^GLI|R|"))

    def test_pergunta_sem_pedido_recebe_enq_e_eot(self) -> None:
        analisador, maquina = self.iniciar_maquina()
        maquina.transmitir(PERGUNTA)
        self.assertEqual(maquina.receber(), ([], []))
        self.esperar(lambda: "respondido sem pedido" in self.log(analisador))

    def test_resultado_e_pergunta_na_mesma_conexao(self) -> None:
        self.servidor.consultas[ETIQUETA] = ITENS_CONSULTA
        _, maquina = self.iniciar_maquina()
        maquina.transmitir(PERGUNTA)
        registros, _ = maquina.receber()
        self.assertEqual(len(registros), 5)
        maquina.transmitir(RESULTADOS)
        self.esperar(self.posts)
        self.assertEqual(len(self.gets()), 2)  # uma consulta para o pedido, outra para o envio


if __name__ == "__main__":
    unittest.main()

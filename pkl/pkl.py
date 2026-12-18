"""
Analisador PKL 125 (PPC 125): ASTM E1381/E1394, bidirecional.

Protocolo (manual "PPC 125 LIS"):
- Toda transmissão começa com ENQ e termina com EOT. Quem recebe responde ACK ao
  ENQ e a cada frame; com checksum errado responde NAK e o frame é reenviado.
- Frame: STX FN texto CR ETX CH CL CR LF. O FN vai de 1 a 7 e volta a 0, e o
  checksum é a soma (mod 256) de FN até ETX, em dois dígitos hexadecimais. Um
  registro maior que um frame segue em frames terminados por ETB.
- Da máquina para o computador vêm resultados (H, P, O, R..., L) e perguntas
  (H, Q..., L). Cada pergunta é a etiqueta de uma amostra que a máquina leu sem
  ter o pedido de exames.
- Do computador para a máquina vai o pedido de exames de cada etiqueta
  perguntada (H, P, um O por teste, L), numa transmissão própria, depois do EOT
  da pergunta. Etiqueta sem pedido recebe ENQ e EOT, sem frames.

Resultados: ao fim de cada mensagem (registro L), um arquivo por etiqueta vai
para gerados/ (JSON com os testes da máquina e os registros ASTM recebidos). No
envio, a consulta pkl-125 do lab-apoio diz o exame (exam_code) de cada teste, e
cada resultado vai ao lab-apoio com o seu exame.
"""

import datetime
import json
import logging
import os
import queue
import re
import sys
import threading
import time
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import requests

# Adiciona raiz do projeto ao path para importar shared
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shared import base_analisador  # noqa: E402
from shared.base_analisador import BaseAnalisador  # noqa: E402

# ═══════════════════════════════════════════════════════════
# CONSTANTES ASTM E1381
# ═══════════════════════════════════════════════════════════

STX = "\x02"
ETX = "\x03"
EOT = "\x04"
ENQ = "\x05"
ACK = "\x06"
NAK = "\x15"
ETB = "\x17"
CR = "\r"
LF = "\n"

NOMES_CONTROLE = {ENQ: "ENQ", ACK: "ACK", NAK: "NAK", EOT: "EOT"}
INICIOS = (STX, ENQ, EOT, ACK, NAK)

TEXTO_MAX_FRAME = 240        # E1381: até 240 caracteres de texto por frame
TIMEOUT_RESPOSTA = 15.0      # E1381: espera do ACK ao ENQ e a cada frame
TIMEOUT_RECEPCAO = 30.0      # E1381: sem frame por 30 s, a transmissão da máquina foi abandonada
MAX_REENVIOS_FRAME = 6       # E1381: NAK seguidos no mesmo frame antes de desistir
TENTATIVAS_ENQ = 3           # ENQ sem resposta antes de desistir do pedido
PAUSA_MAQUINA_OCUPADA = 10.0  # E1381: NAK ao ENQ (receptor ocupado)
PAUSA_ANTES_DO_ENQ = 0.3     # folga para a máquina passar a receber depois do EOT dela
TIMEOUT_CONSULTA = 10
LIMITE_BUFFER = 64 * 1024    # lixo sem STX/ETX não cresce para sempre

NUMERO_COM_PONTO = re.compile(r"^([<>]=?)?\s*-?\d+\.\d+$")


# ═══════════════════════════════════════════════════════════
# FRAMES E REGISTROS (funções puras, testadas em tests/test_pkl.py)
# ═══════════════════════════════════════════════════════════

def checksum(dados: str) -> str:
    """Soma dos caracteres (de FN até ETX/ETB) mod 256, em dois dígitos hex."""
    return f"{sum(ord(c) for c in dados) % 256:02X}"


def montar_frames(numero: int, registro: str) -> Tuple[List[bytes], int]:
    """
    Frames de um registro (sem o CR final). Devolve (frames, próximo FN).

    O texto vai em ASCII; registro maior que TEXTO_MAX_FRAME é dividido em
    frames ETB e o último termina em ETX.
    """
    texto = (registro + CR).encode("ascii", errors="replace")
    partes = [texto[i:i + TEXTO_MAX_FRAME] for i in range(0, len(texto), TEXTO_MAX_FRAME)]
    frames = []
    for indice, parte in enumerate(partes):
        fim = ETX if indice == len(partes) - 1 else ETB
        corpo = str(numero).encode("ascii") + parte + fim.encode("ascii")
        soma = f"{sum(corpo) % 256:02X}".encode("ascii")
        frames.append(STX.encode("ascii") + corpo + soma + b"\r\n")
        numero = (numero + 1) % 8
    return frames, numero


def ler_frame(frame: str) -> Optional[Dict[str, Any]]:
    """
    Frame recebido (de STX até o checksum) -> número, texto, se é o último
    (ETX) e os checksums. "calculado" fica None quando o frame tem caractere que
    não veio em ASCII (o byte original se perdeu e não dá para conferir).
    """
    if len(frame) < 5 or frame[0] != STX:
        return None
    fim = next((i for i in range(1, len(frame)) if frame[i] in (ETX, ETB)), -1)
    if fim < 2:
        return None
    corpo = frame[1:fim + 1]
    return {
        "fn": frame[1],
        "texto": frame[2:fim],
        "final": frame[fim] == ETX,
        "checksum": frame[fim + 1:fim + 3].upper(),
        "calculado": checksum(corpo) if all(ord(c) < 256 for c in corpo) else None,
    }


def campo(campos: List[str], indice: int) -> str:
    return campos[indice].strip() if indice < len(campos) else ""


def componente(valor: str, indice: int) -> str:
    partes = valor.split("^")
    return partes[indice].strip() if indice < len(partes) else ""


def etiqueta_do_especime(especime: str) -> str:
    """
    O.3 e Q.3: <Sample ID>^<Sample No>^<disco>^<posição>^<diluente>. A etiqueta é
    o Sample ID; quando ele vem vazio, vale o 2º componente. No "Receber" da tela
    Informação LIS, a PKL 200 manda o ID Paciente digitado nesse 2º componente
    ("^181220262843^..."), e o PklBridge antigo já lia a etiqueta dali.
    """
    return componente(especime, 0) or componente(especime, 1)


def teste_do_resultado(id_teste: str) -> Tuple[str, str]:
    """
    R.3 -> (exame, teste). A PPC 125 manda "^^^GGT" (só o teste; o exame vem da
    consulta no envio). O formato antigo "^^^EXAME^TESTE" continua aceito.
    """
    partes = id_teste.split("^")
    if len(partes) >= 5 and partes[4].strip():
        return partes[3].strip(), partes[4].strip()
    codigo = partes[3].strip() if len(partes) >= 4 else ""
    if not codigo:
        codigo = next((p.strip() for p in reversed(partes) if p.strip()), "")
    return "", codigo


def valor_com_virgula(valor: str) -> str:
    """"4.96" -> "4,96": no Vida só a vírgula é decimal. Texto que não é número fica como está."""
    if NUMERO_COM_PONTO.match(valor):
        return valor.replace(".", ",")
    return valor


def texto_ascii(texto: Any, limite: int = 0) -> str:
    """Sem acento, sem delimitador ASTM (| \\ ^ &) e sem quebra de linha."""
    sem_acento = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode("ascii")
    limpo = " ".join(re.sub(r"[|\\^&\r\n\x00-\x1f]", " ", sem_acento).split())
    return limpo[:limite] if limite else limpo


def sexo_astm(sexo: Any) -> str:
    inicial = str(sexo or "").strip().upper()[:1]
    return inicial if inicial in ("M", "F") else "U"


def idade_astm(idade: Any) -> str:
    """P.15: <idade>^Y (1 a 200 anos); vazio quando não há idade."""
    try:
        anos = int(idade)
    except (TypeError, ValueError):
        return ""
    return f"{anos}^Y" if 1 <= anos <= 200 else ""


def descritor_amostra(materiais: Any) -> str:
    """
    O.16 a partir dos materiais do exame: 1 soro/plasma/sangue, 2 urina, 3 LCR,
    5 outros. Sem material cadastrado vai 1 (a PPC 125 é de bioquímica).
    """
    if isinstance(materiais, dict):
        materiais = list(materiais.values())
    if not isinstance(materiais, (list, tuple)):
        materiais = [materiais] if materiais else []
    texto = texto_ascii(" ".join(str(m) for m in materiais if m)).upper()
    if not texto:
        return "1"
    if "URINA" in texto:
        return "2"
    if "LIQUOR" in texto or "LCR" in texto or "CEFALO" in texto:
        return "3"
    if any(nome in texto for nome in ("SORO", "PLASMA", "SANGUE")):
        return "1"
    return "5"


def montar_pedido(
    etiqueta: str,
    especime: str,
    itens: List[Dict[str, Any]],
    depara_vida_maq: Dict[str, str],
    agora: str,
) -> Tuple[List[str], List[Tuple[str, str]]]:
    """
    Registros do pedido (H, P, um O por teste, L) e a lista (teste da máquina,
    código do Vida) enviada. O espécime da pergunta volta igual em cada O, como
    no exemplo do manual.
    """
    primeiro = itens[0] if itens else {}
    nome = texto_ascii(primeiro.get("patient_name"), 30)
    paciente = (
        f"P|1||{texto_ascii(etiqueta, 22)}||{nome}|||{sexo_astm(primeiro.get('gender'))}"
        f"||||||{idade_astm(primeiro.get('age'))}"
    )
    registros = ["H|\\^&", paciente]
    testes: List[Tuple[str, str]] = []
    vistos = set()
    for item in itens:
        vida = str(item.get("test") or "").strip()
        if not vida:
            continue
        maquina = texto_ascii(depara_vida_maq.get(vida, vida))
        if not maquina or maquina in vistos:
            continue
        vistos.add(maquina)
        testes.append((maquina, vida))
        registros.append(
            f"O|{len(testes)}|{especime}||^^^{maquina}|R|{agora}|||||||||"
            f"{descritor_amostra(item.get('sample_type'))}||||||||||O"
        )
    registros.append("L|1|N")
    return registros, testes


def _nome_seguro(texto: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", texto) or "sem_etiqueta"


def _resumo_testes(testes: List[Tuple[str, str]]) -> str:
    return ", ".join(maq if maq == vida else f"{maq} (={vida})" for maq, vida in testes)


# ═══════════════════════════════════════════════════════════
# CLASSE DO ANALISADOR
# ═══════════════════════════════════════════════════════════

class AnalisadorPKL125(BaseAnalisador):
    """PPC 125 (PKL) via ASTM E1381/E1394, bidirecional, por serial ou TCP."""

    # Atributos de classe para os testes encurtarem as esperas.
    TIMEOUT_RESPOSTA = TIMEOUT_RESPOSTA
    TIMEOUT_RECEPCAO = TIMEOUT_RECEPCAO
    PAUSA_MAQUINA_OCUPADA = PAUSA_MAQUINA_OCUPADA
    PAUSA_ANTES_DO_ENQ = PAUSA_ANTES_DO_ENQ
    # Em TCP, o programa da PPC 125 conecta só no "Enviar dados" (RELATÓRIO) e no
    # "Receber" (PROGRAMAÇÃO > LIS) e fecha no fim: isso não é queda.
    TCP_CONEXAO_POR_TRANSMISSAO = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # A consulta usa a mesma rota do envio (GET); sem consult_url, vale o webhook_url.
        bruta = self.CONFIG.get("consult_url") or self.CONFIG.get("webhook_url") or ""
        try:
            self.CONSULT_URL = bruta.format(franchise_credential_id=self.FRANCHISE_CREDENTIAL_ID)
        except (KeyError, IndexError, ValueError):
            self.CONSULT_URL = bruta
        self.PKL_MACHINE_ID = str(self.PKL_MACHINE_ID or "").strip()

        self._lock_estado = threading.RLock()
        self._lock_escrita = threading.Lock()
        self._lock_pedidos = threading.Lock()
        self._respostas: "queue.Queue[str]" = queue.Queue()
        self._enviando = False
        self._recebendo = False
        self._ultimo_frame_em = 0.0
        self._fila_pedidos: List[Tuple[str, str]] = []
        self._thread_pedidos: Optional[threading.Thread] = None
        self._zerar_recepcao()

        if not self.CONSULT_URL:
            logging.error("✗ consult_url e webhook_url vazios no config: perguntas e resultados da PKL vão falhar.")

    # ── HOOKS DO BASEANALISADOR ───────────────────────────────

    def get_file_extension(self) -> str:
        return ".astm"

    def _banner(self) -> None:
        super()._banner()
        logging.info(
            f"Consulta pkl-125: {self.CONSULT_URL or '(vazia)'} | "
            f"pkl_machine_id: {'configurado' if self.PKL_MACHINE_ID else 'vazio'}"
        )

    def detect_complete_message(self, buffer: str) -> Tuple[Optional[str], str]:
        """
        Uma mensagem por vez: ENQ, EOT, ACK e NAK sozinhos, ou um frame inteiro
        (STX ... ETX/ETB + 2 dígitos do checksum; o CR LF do fim é descartado).
        """
        inicio = next((i for i, c in enumerate(buffer) if c in INICIOS), -1)
        if inicio < 0:
            return None, ""  # só sobras entre frames (CR, LF)
        buffer = buffer[inicio:]
        if buffer[0] != STX:
            return buffer[0], buffer[1:]
        for i in range(1, len(buffer)):
            c = buffer[i]
            if c in (ETX, ETB):
                if len(buffer) < i + 3:
                    return None, buffer  # falta o checksum
                return buffer[:i + 3], buffer[i + 3:]
            if c in (STX, ENQ, EOT):
                logging.warning(f"⚠ Frame interrompido descartado: {buffer[:i][:80]!r}")
                return self.detect_complete_message(buffer[i:])
        if len(buffer) > LIMITE_BUFFER:
            logging.error(f"✗ {len(buffer)} bytes sem fim de frame descartados.")
            return None, ""
        return None, buffer

    def _on_serial_message(self, raw_message: str) -> None:
        """Roda na thread de leitura: responde rápido e nunca deixa exceção escapar."""
        try:
            if raw_message == ENQ:
                self._ao_receber_enq()
            elif raw_message == EOT:
                self._ao_receber_eot()
            elif raw_message in (ACK, NAK):
                if self._enviando:
                    self._respostas.put(raw_message)
                else:
                    logging.debug(f"{NOMES_CONTROLE[raw_message]} fora de envio; ignorado.")
            elif raw_message.startswith(STX):
                self._ao_receber_frame(raw_message)
        except Exception:
            logging.exception("✗ Erro ao tratar mensagem da PKL")

    # ── RECEPÇÃO (máquina -> computador) ─────────────────────

    def _zerar_recepcao(self) -> None:
        self._texto_parcial = ""
        self._ultimo_frame: Optional[Tuple[str, str]] = None
        self._perguntas: List[Tuple[str, str]] = []
        self._zerar_mensagem()

    def _zerar_mensagem(self) -> None:
        self._registros: List[str] = []
        self._etiqueta = ""
        self._resultados: Dict[str, List[Dict[str, str]]] = {}

    def _ao_receber_enq(self) -> None:
        with self._lock_estado:
            if self._enviando:
                # Os dois mandaram ENQ juntos: a máquina tem prioridade (E1381).
                self._enviando = False
                self._respostas.put(ENQ)
            if self._recebendo and (self._resultados or self._texto_parcial):
                logging.warning("⚠ A máquina recomeçou a transmissão (ENQ) sem EOT; a mensagem incompleta foi descartada.")
            self._zerar_recepcao()
            self._recebendo = True
            self._ultimo_frame_em = time.monotonic()
        if self._escrever(ACK):
            logging.info("Máquina iniciou transmissão (ENQ); respondido ACK.")
        else:
            logging.error("✗ ENQ da máquina recebido, mas o ACK não pôde ser enviado.")

    def _ao_receber_frame(self, frame: str) -> None:
        dados = ler_frame(frame)
        if dados is None:
            logging.error(f"✗ Frame inválido recebido: {frame[:80]!r}; pedido reenvio (NAK).")
            self._escrever(NAK)
            return
        if dados["calculado"] is None:
            logging.warning(f"⚠ Frame {dados['fn']} com caractere fora do ASCII: checksum não conferido.")
        elif dados["checksum"] != dados["calculado"]:
            logging.error(
                f"✗ Frame {dados['fn']} com checksum inválido (recebido {dados['checksum'] or '?'}, "
                f"calculado {dados['calculado']}); pedido reenvio (NAK)."
            )
            self._escrever(NAK)
            return

        with self._lock_estado:
            if not self._recebendo:
                logging.warning("⚠ Frame recebido sem ENQ antes; aceito como início de transmissão.")
                self._zerar_recepcao()
                self._recebendo = True
            self._ultimo_frame_em = time.monotonic()
            repetido = (dados["fn"], dados["texto"]) == self._ultimo_frame
            self._ultimo_frame = (dados["fn"], dados["texto"])

        if not self._escrever(ACK):
            logging.error(f"✗ Frame {dados['fn']} recebido, mas o ACK não pôde ser enviado.")
        if repetido:
            logging.info(f"Frame {dados['fn']} repetido (a máquina não viu o ACK); confirmado de novo.")
            return

        with self._lock_estado:
            self._texto_parcial += dados["texto"]
            if not dados["final"]:
                return
            texto, self._texto_parcial = self._texto_parcial, ""
            for linha in texto.split(CR):
                linha = linha.strip()
                if linha:
                    self._processar_registro(linha)

    def _processar_registro(self, linha: str) -> None:
        logging.debug(f"Registro recebido: {linha}")
        campos = linha.split("|")
        tipo = campos[0][:1].upper()
        if tipo == "H":
            if self._resultados:
                logging.warning("⚠ Nova mensagem (H) antes do fim (L) da anterior; resultados anteriores gravados.")
                self._fechar_mensagem()
            self._zerar_mensagem()
        self._registros.append(linha)

        if tipo == "O":
            especime = campo(campos, 2)
            self._etiqueta = etiqueta_do_especime(especime)
            if not self._etiqueta:
                logging.error(
                    f"✗ Amostra sem etiqueta (O.3 = {especime or '(vazio)'}): os resultados desta amostra "
                    f"ficam de fora."
                )
        elif tipo == "R":
            self._guardar_resultado(campos)
        elif tipo == "Q":
            especime = campo(campos, 2)
            etiqueta = etiqueta_do_especime(especime)
            self._perguntas.append((etiqueta, especime))
            logging.info(f"Pergunta da máquina (Q): etiqueta {etiqueta or '(vazia)'} (Q.3 = {especime or '(vazio)'}).")
        elif tipo == "L":
            self._fechar_mensagem()

    def _guardar_resultado(self, campos: List[str]) -> None:
        exame, teste = teste_do_resultado(campo(campos, 2))
        valor = campo(campos, 3)
        if not self._etiqueta:
            logging.error(f"✗ Resultado {teste or '?'}={valor} sem etiqueta; fica de fora.")
            return
        if not teste:
            logging.error(f"✗ Etiqueta {self._etiqueta}: resultado sem código de teste ({'|'.join(campos)}); fica de fora.")
            return
        if not valor:
            logging.error(f"✗ Etiqueta {self._etiqueta}: teste {teste} veio sem valor; fica de fora.")
            return
        resultado = {"test": teste, "value": valor_com_virgula(valor)}
        if exame:
            resultado["exam_code"] = exame
        for nome, indice in (("unit", 4), ("flag", 6), ("status", 8), ("datetime", 12)):
            if campo(campos, indice):
                resultado[nome] = campo(campos, indice)
        self._resultados.setdefault(self._etiqueta, []).append(resultado)

    def _fechar_mensagem(self) -> None:
        """Fim da mensagem (L): um arquivo por etiqueta em gerados/."""
        for etiqueta, resultados in self._resultados.items():
            resumo = ", ".join(f"{r['test']}={r['value']}" for r in resultados)
            agora = datetime.datetime.now()
            nome = f"exame_{agora.strftime('%Y%m%d_%H%M%S_%f')}_{_nome_seguro(etiqueta)}.astm"
            caminho = os.path.join(self.GERADOS_DIR, nome)
            conteudo = {
                "tag_id": etiqueta,
                "results": resultados,
                "recebido_em": agora.isoformat(timespec="seconds"),
                "astm": list(self._registros),
            }
            try:
                # Grava com outro nome e renomeia: o envio só vê o arquivo completo.
                with open(caminho + ".tmp", "w", encoding="utf-8") as arquivo:
                    json.dump(conteudo, arquivo, ensure_ascii=False, indent=2)
                os.replace(caminho + ".tmp", caminho)
            except OSError as e:
                logging.error(f"✗ Etiqueta {etiqueta}: resultados ({resumo}) não gravados em gerados/: {e}")
                continue
            logging.info(f"✓ Recebido da máquina, etiqueta {etiqueta}: {resumo}. Gravado para envio: {nome}")
        self._zerar_mensagem()

    def _ao_receber_eot(self) -> None:
        with self._lock_estado:
            if not self._recebendo:
                if self._enviando:
                    self._respostas.put(EOT)  # a máquina pediu para parar o nosso envio
                else:
                    logging.debug("EOT fora de transmissão; ignorado.")
                return
            if self._resultados:
                logging.warning("⚠ Transmissão encerrada (EOT) sem o registro L; resultados recebidos gravados.")
                self._fechar_mensagem()
            if self._texto_parcial:
                logging.warning(f"⚠ Registro incompleto descartado no EOT: {self._texto_parcial[:80]!r}")
            perguntas = self._perguntas
            self._zerar_recepcao()
            self._recebendo = False
        if perguntas:
            logging.info(f"Máquina encerrou a transmissão (EOT): {len(perguntas)} pergunta(s) a responder.")
            self._enfileirar_pedidos(perguntas)
        else:
            logging.info("Máquina encerrou a transmissão (EOT).")

    # ── CONSULTA AO LAB-APOIO ─────────────────────────────────

    def _consultar(self, etiqueta: str, motivo: str) -> Optional[List[Dict[str, Any]]]:
        """
        GET pkl-125: itens (exam_code, test, paciente...) da etiqueta. Devolve
        [] quando a etiqueta não existe e None em erro (vale tentar de novo).
        """
        params = {"tag_id": etiqueta}
        if self.PKL_MACHINE_ID:
            params["pkl_machine_id"] = self.PKL_MACHINE_ID
        try:
            resp = requests.get(self.CONSULT_URL, params=params, timeout=TIMEOUT_CONSULTA)
        except requests.RequestException as e:
            logging.error(f"✗ Consulta da etiqueta {etiqueta} ({motivo}) falhou: {type(e).__name__}: {e}")
            return None
        if resp.status_code == 404:
            logging.error(f"✗ Etiqueta {etiqueta} não encontrada no lab-apoio ({motivo}).")
            return []
        if resp.status_code != 200:
            logging.error(f"✗ Consulta da etiqueta {etiqueta} ({motivo}): status {resp.status_code}: {resp.text[:300]}")
            return None
        try:
            corpo = resp.json()
        except ValueError:
            logging.error(f"✗ Consulta da etiqueta {etiqueta} ({motivo}): resposta sem JSON.")
            return None
        dados = corpo.get("data") if isinstance(corpo, dict) else None
        if isinstance(dados, dict):
            dados = list(dados.values())
        if not isinstance(dados, list):
            # O lab-apoio responde 200 com data nulo quando recusa (credencial, máquina...).
            mensagem = corpo.get("message") if isinstance(corpo, dict) else resp.text
            logging.error(f"✗ Consulta da etiqueta {etiqueta} ({motivo}) recusada pelo lab-apoio: {str(mensagem)[:300]}")
            return None
        itens = [item for item in dados if isinstance(item, dict) and str(item.get("test") or "").strip()]
        exames = sorted({str(item.get("exam_code") or "?") for item in itens})
        logging.info(
            f"✓ Consulta da etiqueta {etiqueta} ({motivo}): exames {', '.join(exames) or '(nenhum)'}; "
            f"testes {', '.join(str(item['test']) for item in itens) or '(nenhum)'}."
        )
        return itens

    # ── PEDIDO (computador -> máquina) ────────────────────────

    def _enfileirar_pedidos(self, perguntas: List[Tuple[str, str]]) -> None:
        with self._lock_pedidos:
            self._fila_pedidos.extend(perguntas)
            if self._thread_pedidos is None or not self._thread_pedidos.is_alive():
                self._thread_pedidos = threading.Thread(target=self._laco_pedidos, daemon=True, name="pkl-pedidos")
                self._thread_pedidos.start()

    def _laco_pedidos(self) -> None:
        while True:
            with self._lock_pedidos:
                if not self._fila_pedidos:
                    self._thread_pedidos = None
                    return
                etiqueta, especime = self._fila_pedidos.pop(0)
            try:
                self._responder_pergunta(etiqueta, especime)
            except Exception:
                logging.exception(f"✗ Erro ao responder a pergunta da etiqueta {etiqueta}")

    def _responder_pergunta(self, etiqueta: str, especime: str) -> None:
        itens = self._consultar(etiqueta, "pergunta da máquina") if etiqueta else []
        if not itens:
            motivo = "sem etiqueta" if not etiqueta else ("sem exames" if itens == [] else "consulta falhou")
            if self._transmitir(None, etiqueta or "(vazia)"):
                logging.info(f"✓ Etiqueta {etiqueta or '(vazia)'}: respondido sem pedido à máquina (ENQ, EOT): {motivo}.")
            return
        agora = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        registros, testes = montar_pedido(etiqueta, especime, itens, self.DEPARA_VIDA_MAQ, agora)
        if not testes:
            if self._transmitir(None, etiqueta):
                logging.info(f"✓ Etiqueta {etiqueta}: respondido sem pedido à máquina (ENQ, EOT): nenhum teste.")
            return
        if self._transmitir(registros, etiqueta):
            logging.info(
                f"✓ Pedido da etiqueta {etiqueta} enviado à máquina e confirmado (ACK): {_resumo_testes(testes)}."
            )

    def _escrever(self, dados: Any) -> bool:
        porta = self._listener._serial_port if self._listener else None
        if porta is None:
            return False
        if isinstance(dados, str):
            dados = dados.encode("ascii")
        try:
            with self._lock_escrita:
                porta.write(dados)
            return True
        except Exception as e:
            logging.error(f"✗ Falha ao escrever na conexão com a máquina: {type(e).__name__}: {e}")
            return False

    def _esperar_resposta(self) -> Optional[str]:
        try:
            return self._respostas.get(timeout=self.TIMEOUT_RESPOSTA)
        except queue.Empty:
            return None

    def _esperar_linha_livre(self) -> None:
        """Espera a máquina terminar a transmissão dela (EOT ou 30 s sem frame)."""
        while True:
            with self._lock_estado:
                if not self._recebendo:
                    return
                if time.monotonic() - self._ultimo_frame_em > self.TIMEOUT_RECEPCAO:
                    logging.warning("⚠ A transmissão da máquina parou sem EOT; linha liberada para o pedido.")
                    self._zerar_recepcao()
                    self._recebendo = False
                    return
            time.sleep(0.05)

    def _abrir_envio(self, etiqueta: str, sem_pedido: bool) -> bool:
        """ENQ até a máquina aceitar (ACK). Respeita a prioridade da máquina na disputa."""
        for tentativa in range(1, TENTATIVAS_ENQ + 1):
            time.sleep(self.PAUSA_ANTES_DO_ENQ)
            self._esperar_linha_livre()
            with self._lock_estado:
                if self._recebendo:
                    continue
                while not self._respostas.empty():
                    self._respostas.get_nowait()
                self._enviando = True
            if not self._escrever(ENQ):
                self._enviando = False
                logging.error(f"✗ Etiqueta {etiqueta}: sem conexão com a máquina para responder à pergunta.")
                return False
            resposta = self._esperar_resposta()
            if resposta == ACK:
                return True
            self._enviando = False
            if resposta == ENQ:
                logging.info(f"Etiqueta {etiqueta}: a máquina começou a transmitir junto (ENQ); ela tem prioridade, o pedido vai depois.")
                continue
            if resposta == NAK:
                logging.warning(
                    f"⚠ Etiqueta {etiqueta}: máquina ocupada (NAK ao ENQ); nova tentativa em "
                    f"{self.PAUSA_MAQUINA_OCUPADA:.0f} s ({tentativa}/{TENTATIVAS_ENQ})."
                )
                time.sleep(self.PAUSA_MAQUINA_OCUPADA)
                continue
            self._escrever(EOT)
            logging.error(
                f"✗ Etiqueta {etiqueta}: a máquina não respondeu ao ENQ em {self.TIMEOUT_RESPOSTA:.0f} s "
                f"({tentativa}/{TENTATIVAS_ENQ}); enviado EOT."
            )
            if sem_pedido:
                return False  # ENQ e EOT já foram: é a resposta "sem pedido" do manual
        logging.error(f"✗ Etiqueta {etiqueta}: a máquina não aceitou a transmissão após {TENTATIVAS_ENQ} tentativas.")
        return False

    def _transmitir(self, registros: Optional[List[str]], etiqueta: str) -> bool:
        """
        Uma transmissão completa: ENQ, frames (cada um confirmado com ACK) e EOT.
        Sem registros, só ENQ e EOT ("sem pedido", como pede o manual).
        """
        if not self._abrir_envio(etiqueta, sem_pedido=registros is None):
            return False
        try:
            numero = 1
            for registro in registros or []:
                frames, numero = montar_frames(numero, registro)
                for frame in frames:
                    if not self._enviar_frame(frame, etiqueta):
                        if self._enviando:  # se a máquina tomou a linha (ENQ), EOT atrapalharia a transmissão dela
                            self._escrever(EOT)
                        return False
            if not self._escrever(EOT):
                logging.error(f"✗ Etiqueta {etiqueta}: EOT do pedido não pôde ser enviado.")
                return False
            return True
        finally:
            self._enviando = False

    def _enviar_frame(self, frame: bytes, etiqueta: str) -> bool:
        registro = frame[2:].split(b"\r")[0].decode("ascii", errors="replace")
        for tentativa in range(1, MAX_REENVIOS_FRAME + 2):
            if not self._escrever(frame):
                logging.error(f"✗ Etiqueta {etiqueta}: conexão caiu no envio do registro {registro[:40]!r}.")
                return False
            resposta = self._esperar_resposta()
            if resposta in (ACK, EOT):
                logging.debug(f"Frame confirmado ({NOMES_CONTROLE[resposta]}): {registro}")
                return True
            if resposta == NAK:
                logging.warning(f"⚠ Etiqueta {etiqueta}: a máquina pediu reenvio (NAK) do registro {registro[:40]!r} ({tentativa}).")
                continue
            logging.error(
                f"✗ Etiqueta {etiqueta}: a máquina não confirmou o registro {registro[:40]!r} "
                f"em {self.TIMEOUT_RESPOSTA:.0f} s ({'ENQ' if resposta == ENQ else 'sem resposta'})."
            )
            return False
        logging.error(f"✗ Etiqueta {etiqueta}: registro {registro[:40]!r} recusado {MAX_REENVIOS_FRAME + 1} vezes (NAK).")
        return False

    # ── ENVIO AO LAB-APOIO ────────────────────────────────────

    def _consultar_com_retentativas(self, etiqueta: str) -> Optional[List[Dict[str, Any]]]:
        for tentativa in range(1, base_analisador.MAX_RETRY + 1):
            itens = self._consultar(etiqueta, f"envio, tentativa {tentativa}/{base_analisador.MAX_RETRY}")
            if itens is not None:
                return itens
            if tentativa < base_analisador.MAX_RETRY:
                time.sleep(base_analisador.RETRY_INTERVAL)
        return None

    def process_file(self, filepath: str, nome_arquivo: str) -> Optional[List[Dict[str, Any]]]:
        """
        Arquivo de gerados/ -> payload da rota pkl-125. Resultado sem exam_code
        ganha o exame pela consulta (um resultado por exame que tem o teste).
        Exceção manda o arquivo para "requisições não enviadas", com o motivo no log.
        """
        with open(filepath, "r", encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        etiqueta = str(dados.get("tag_id") or "").strip()
        if not etiqueta:
            raise ValueError("arquivo sem etiqueta (tag_id)")
        resultados = [r for r in dados.get("results") or [] if isinstance(r, dict) and r.get("test")]
        if not resultados:
            raise ValueError(f"etiqueta {etiqueta}: arquivo sem resultados")

        prontos = [
            {"exam_code": str(r["exam_code"]).strip(), "test": str(r["test"]).strip(), "value": r.get("value")}
            for r in resultados if str(r.get("exam_code") or "").strip()
        ]
        pendentes = [r for r in resultados if not str(r.get("exam_code") or "").strip()]
        if pendentes:
            itens = self._consultar_com_retentativas(etiqueta)
            if itens is None:
                raise RuntimeError(f"etiqueta {etiqueta}: consulta pkl-125 falhou em {base_analisador.MAX_RETRY} tentativas")
            exames_do_teste: Dict[str, List[str]] = {}
            for item in itens:
                exames = exames_do_teste.setdefault(str(item.get("test")).strip(), [])
                codigo = str(item.get("exam_code") or "").strip()
                if codigo and codigo not in exames:
                    exames.append(codigo)
            fora = []
            for resultado in pendentes:
                maquina = str(resultado["test"]).strip()
                vida = self.DEPARA_MAQ_VIDA.get(maquina, maquina)
                exames = exames_do_teste.get(vida) or []
                if not exames:
                    fora.append(maquina if maquina == vida else f"{maquina} (={vida})")
                for exame in exames:
                    # 'test' fica com o código da máquina: a base aplica o de-para no envio.
                    prontos.append({"exam_code": exame, "test": maquina, "value": resultado.get("value")})
            if fora:
                logging.error(
                    f"✗ Etiqueta {etiqueta}: {', '.join(fora)} sem exame pedido nesta etiqueta (ou bloqueado "
                    f"para a máquina PKL no lab-apoio); fica de fora do envio."
                )
        if not prontos:
            raise ValueError(f"etiqueta {etiqueta}: nenhum resultado corresponde a exame pedido na etiqueta")

        logging.info(
            f"Etiqueta {etiqueta}: enviando ao lab-apoio "
            + ", ".join(f"{p['exam_code']}/{p['test']}={p['value']}" for p in prontos) + "."
        )
        return [{
            "franchise_credential_id": self.FRANCHISE_CREDENTIAL_ID,
            "tag_id": etiqueta,
            "pkl_machine_id": self.PKL_MACHINE_ID,
            "results": prontos,
        }]


# ═══════════════════════════════════════════════════════════
# PONTO DE ENTRADA
# ═══════════════════════════════════════════════════════════
# Lidos também pelo leitor universal (universal/leitor.py), que abre a máquina
# com "leitor.exe --maquina pkl" e mostra o config no painel.

MACHINE_ID = 'pkl'
MACHINE_NAME = 'PKL125'
HEALTH_PORT = 8083
CONFIG_DEFAULTS = {
    # Conexão: "serial" (COM) ou "tcp" (a máquina conecta neste PC em tcp_host:tcp_port).
    'modo': 'serial',
    'com_port': 'COM3',
    'baud_rate': 19200,
    'tcp_host': '0.0.0.0',
    'tcp_port': 5125,
    'franchise_credential_id': '4e768395-1b2c-4d3e-8f9a-5c6d7e8f9a0b',
    'pkl_machine_id': '',
    'webhook_url': (
        'https://apoio.internal.vidaexame.com/api/integration/pkl-125'
        '?franchise_credential_id={franchise_credential_id}'
    ),
    # Pergunta da máquina e exame de cada resultado (GET na mesma rota do envio).
    'consult_url': (
        'https://apoio.internal.vidaexame.com/api/integration/pkl-125'
        '?franchise_credential_id={franchise_credential_id}'
    ),
    # De-para de códigos {código da máquina: código do Vida}, aplicado no envio
    # (campo 'test') e no pedido à máquina. Vazio de fábrica; edite por unidade.
    'depara_codigos': {},
}


def criar_analisador() -> AnalisadorPKL125:
    """Analisador com a configuração de produção (config_pkl.json ao lado do .exe)."""
    return AnalisadorPKL125(
        machine_id=MACHINE_ID,
        machine_name=MACHINE_NAME,
        config_defaults=CONFIG_DEFAULTS,
        health_port=HEALTH_PORT,
        console_logging=True,
        redirect_stdout=False,
        use_serial_listener=True,
    )


if __name__ == "__main__":
    criar_analisador().start()

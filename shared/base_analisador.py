"""
Classe base para todos os analisadores HL7.

Centraliza:
- Configuração de pastas, logging, cleanup, stdout redirect
- Thread de envio ao webhook (task_sender_to_webhook)
- Envio HTTP com retry (_enviar_payload_webhook)
- Servidor HTTP de health check
- SerialListener com keepalive (opcional)
- Loop serial simples (opcional)
- Modo TCP para qualquer máquina ("modo": "tcp" no config): o programa escuta
  em tcp_host:tcp_port e a máquina conecta (shared/conexao_tcp.py). Os mesmos
  laços seriais leem a conexão TCP, então o protocolo não muda.
- Utilitários compartilhados (format_thousands, extrair_imagens_de_hl7)

Cada máquina herda e implementa APENAS os hooks específicos do protocolo:
- detect_complete_message()
- process_file()
- generate_ack()
- get_file_extension()
"""

import os
import sys
import re
import json
import time
import shutil
import base64
import logging
import datetime
import threading
from threading import Thread
from typing import Any, Callable, Dict, List, Optional, Tuple

import serial
import requests

# Import dos módulos compartilhados
from shared.file_cleanup import FileCleanupConfig, start_cleanup_thread
from shared.config_loader import load_config, pasta_dados
from shared import conexao_tcp
from shared.conexao_tcp import ConexaoTCPEncerrada, PortaTCP
from shared.health_server import HealthServer
from shared.versao import VERSAO


# ═══════════════════════════════════════════════════════════════
# CONSTANTES PADRÃO
# ═══════════════════════════════════════════════════════════════

READ_INTERVAL = 0.1
CHECK_FILES_INTERVAL = 5
MAX_RETRY = 5
RETRY_INTERVAL = 60
MAX_ERROS_CONSECUTIVOS = 10
RECONNECT_INTERVAL = 10  # Segundos entre tentativas de reconexão da porta serial (runtime)
DEFAULT_HEALTH_PORT = 8080

# Tentativas de conexão serial no startup: 2 por minuto (a cada 30s)
STARTUP_RETRY_INTERVAL = 30
# Tempo máximo (segundos) sem a porta aberta E sem exames pendentes em gerados
# antes de encerrar o processo (5 min).
CONNECTION_DEADLINE = 300
# Intervalo de checagem do watchdog de conexão
WATCHDOG_POLL_INTERVAL = 5
# Porta caída e gerados sem diminuir por este tempo: encerra mesmo assim, para
# um arquivo preso não impedir o aviso. O que sobrar é enviado ao reabrir.
# Precisa ser maior que o pior caso de um envio (5 tentativas = 6,5 min).
DRAIN_STALL_TIMEOUT = 900

# Constantes para tratamento de erros ClearCommError na porta serial
MAX_COMM_ERRORS = 5          # Quantos erros ClearCommError antes de forçar reabertura
COMM_ERROR_RESET_INTERVAL = 60  # Segundos sem erro para resetar o contador


# ═══════════════════════════════════════════════════════════════
# UTILITÁRIOS COMPARTILHADOS
# ═══════════════════════════════════════════════════════════════

def _recusa_em_resposta_ok(resp: Any) -> Optional[str]:
    """
    Resposta 200/201 do lab-apoio que, na verdade, não gravou nada.

    As rotas de integração devolvem {"message": ..., "data": ...}; em erro,
    várias delas respondem 200 com "data" nulo, e sem resultado gravado o
    "data" vem vazio. Devolve o texto para o log nesses casos, ou None quando
    o envio foi aceito (inclusive resposta sem JSON ou sem a chave "data").
    """
    try:
        corpo = resp.json()
    except ValueError:
        return None
    if not isinstance(corpo, dict) or "data" not in corpo:
        return None
    if corpo["data"] in (None, [], {}):
        return str(corpo.get("message") or resp.text)[:300]
    return None


def format_thousands(value_str: str) -> str:
    """
    Formata valor numérico com separador de milhar.
    Ex: '5800' → '5.800', '224000' → '224.000', '1600L' → '1.600L'
    """
    if not value_str or not value_str.strip():
        return value_str

    trimmed = value_str.strip()
    suffix = ""
    while trimmed and (trimmed[-1].isalpha() or trimmed[-1] in ('*', '?')):
        suffix = trimmed[-1] + suffix
        trimmed = trimmed[:-1]

    has_asterisk = trimmed.startswith("*")
    if has_asterisk:
        trimmed = trimmed[1:]

    try:
        num = float(trimmed)
    except (ValueError, TypeError):
        return value_str

    if num == int(num):
        formatted = f"{int(num):,}".replace(",", ".")
    else:
        # Sobra decimal: 4090.5 → 4.090,5 (ponto é milhar, vírgula é decimal).
        formatted = f"{num:,}".replace(",", "_").replace(".", ",").replace("_", ".")

    if has_asterisk:
        formatted = "*" + formatted
    return formatted + suffix


# Número com ponto decimal, com ou sem marcas em volta (*, <, >, H, L...).
_NUMERO_COM_PONTO = re.compile(r"^([*<>]*\s*[-+]?\d+)\.(\d+\s*[*?A-Za-z]*)$")


def valor_com_virgula(valor: str) -> str:
    """
    Troca o ponto decimal da máquina por vírgula: no Vida, ponto é separador de
    milhar ("1.012" seria lido como 1012). Só para valor cru da máquina, nunca
    para o que já passou por format_thousands. Texto que não é número com ponto
    fica como está. Ex.: '182.4' → '182,4'; '*13.4L' → '*13,4L'
    """
    return _NUMERO_COM_PONTO.sub(r"\1,\2", valor or "")


def separar_marcas(valor: str) -> Tuple[str, str, str]:
    """
    Separa as marcas do número de um resultado de hemograma: '*' no início ou
    no fim e as flags H/L no fim. Devolve (prefixo, número, sufixo).
    Ex.: '*4.09L' → ('*', '4.09', 'L'); '224*' → ('', '224', '*')

    Só separa; quem chama faz a conta com o número e recoloca as marcas. Sem
    número (ex.: '*****L'), a parte do meio volta vazia e o float() falha.
    """
    texto = (valor or "").strip()
    sem_prefixo = texto.lstrip("*")
    prefixo = texto[:len(texto) - len(sem_prefixo)]
    numero = sem_prefixo.rstrip("*HL")
    return prefixo, numero.strip(), sem_prefixo[len(numero):]


def extrair_imagens_de_hl7_com_metadados(
    conteudo_hl7: str,
    pasta_destino: str,
    prefixo: str = "",
) -> List[Dict[str, str]]:
    """
    Extrai imagens Base64 de segmentos OBX com tipo ED (Encapsulated Data)
    e devolve, para cada imagem, o caminho salvo e o nome do OBX-3 (ex.:
    HISTO^RBCHistogram), usado para descobrir o código WBC/RBC/PLT.

    Comum a BH5100 e VIDAS1600.
    """
    if not conteudo_hl7 or not pasta_destino:
        return []

    os.makedirs(pasta_destino, exist_ok=True)
    imagens: List[Dict[str, str]] = []

    clean = conteudo_hl7.replace('\r\n', '\n').replace('\r', '\n')
    segments = clean.split('\n')

    for seg in segments:
        fields = seg.split('|')
        if fields[0] != 'OBX' or len(fields) < 6:
            continue
        if fields[2] != 'ED':
            continue

        obx5 = fields[5] if len(fields) > 5 else ""
        if not obx5:
            continue

        # O campo OBX-5 de imagens tem o formato:
        #   <origem>^Image^<formato>^Base64^<dados_base64>
        # Nem todo equipamento inclui o marcador "Base64" literalmente, então
        # tentamos primeiro o marcador (modo robusto, igual ao parser de
        # referência em makeimage.py) e caímos para subfields[4] (dados após o
        # campo de encoding) quando ele não existe.
        if 'Base64^' in obx5:
            _, _, dados_e_formato = obx5.partition('Base64^')
            b64_data = dados_e_formato
            mime_raw = obx5.split('^')[2] if len(obx5.split('^')) > 2 else ""
        else:
            subfields = obx5.split('^')
            if len(subfields) < 5:
                continue
            b64_data = subfields[4]
            mime_raw = subfields[2]

        b64_data = b64_data.strip()
        if not b64_data:
            continue

        # Base64 pode vir sem padding explícito ("Incorrect padding")
        padded = b64_data + "=" * (-len(b64_data) % 4)
        try:
            img_bytes = base64.b64decode(padded)
        except Exception as e:
            logging.warning(f"Erro ao decodificar Base64: {e}")
            continue

        # Extensão a partir do formato/mime (ex.: "BMP", "image/jpeg")
        ext = ".png"
        if mime_raw:
            ext_map = {
                "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png",
                "image/bmp": ".bmp", "jpeg": ".jpg", "jpg": ".jpg",
                "png": ".png", "bmp": ".bmp",
            }
            ext = ext_map.get(mime_raw.strip().lower(), ".png")

        nome_arquivo = f"{prefixo}obx_{len(imagens) + 1}{ext}"
        caminho_completo = os.path.join(pasta_destino, nome_arquivo)

        try:
            with open(caminho_completo, 'wb') as f:
                f.write(img_bytes)
            imagens.append({
                "arquivo": caminho_completo,
                "nome": fields[3] if len(fields) > 3 else "",
                "mime_type": mime_raw,
                "extensao": ext,
            })
        except OSError as e:
            logging.warning(f"Erro ao salvar imagem {nome_arquivo}: {e}")

    return imagens


def extrair_imagens_de_hl7(conteudo_hl7: str, pasta_destino: str, prefixo: str = "") -> int:
    """Compatibilidade: extrai as imagens e devolve apenas a quantidade."""
    return len(extrair_imagens_de_hl7_com_metadados(conteudo_hl7, pasta_destino, prefixo))


# ═══════════════════════════════════════════════════════════════
# SERIAL LISTENER (com keepalive opcional)
# ═══════════════════════════════════════════════════════════════

class SerialListener:
    """
    Listener de porta serial com suporte opcional a keepalive.

    Usado por MEK7300 e PKL. Máquinas mais simples (BH5100, Coagmaster,
    VIDAS1600) usam loop serial inline no BaseAnalisador.
    """

    def __init__(
        self,
        port_name: str,
        baud_rate: int,
        detect_complete_message: Callable[[str], Tuple[Optional[str], str]],
        on_message: Callable[[str], None],
        enable_keepalive: bool = False,
        keepalive_interval: int = 90,
        retry_interval_startup: int = STARTUP_RETRY_INTERVAL,
        retry_interval_runtime: int = RECONNECT_INTERVAL,
        on_serial_error: Optional[Callable[[BaseException, bool], None]] = None,
        abrir: Optional[Callable[[], Any]] = None,
    ) -> None:
        self.port_name = port_name
        # Abre a "porta": serial.Serial por padrão; em TCP, espera a máquina conectar.
        self._abrir = abrir or (lambda: serial.Serial(self.port_name, self.baud_rate, timeout=0.1))
        self.baud_rate = baud_rate
        self._detect_complete_message = detect_complete_message
        self._on_message = on_message
        self._enable_keepalive = enable_keepalive
        self._keepalive_interval = keepalive_interval
        self._retry_interval_startup = retry_interval_startup
        self._retry_interval_runtime = retry_interval_runtime
        # (erro, reconexao): reconexao=True quando a porta não abriu.
        self._on_serial_error = on_serial_error

        self._serial_port: Optional[serial.Serial] = None
        self._thread: Optional[Thread] = None
        self._running = False
        self._lock = threading.Lock()
        self._buffer = ""
        self._ever_connected = False

        # Métricas
        self.bytes_recebidos = 0
        self.mensagens_processadas = 0
        self.last_activity = 0.0

    @property
    def is_port_open(self) -> bool:
        return self._serial_port is not None and self._serial_port.is_open

    def _current_retry_interval(self) -> int:
        """30s enquanto nunca conectou (startup); 10s após a primeira conexão."""
        if self._ever_connected:
            return self._retry_interval_runtime
        return self._retry_interval_startup

    def _notify_serial_error(self, erro: BaseException, reconexao: bool) -> None:
        if self._on_serial_error:
            self._on_serial_error(erro, reconexao)

    def open_port(self) -> bool:
        if self.is_port_open:
            return True
        try:
            self._serial_port = self._abrir()
            logging.info(f"✓ Conectado à porta {self.port_name} com sucesso.")
            self.last_activity = time.time()
            self._ever_connected = True
            return True
        except serial.SerialException as e:
            logging.error(f"✗ Falha ao abrir porta serial {self.port_name}: {e}")
            self._notify_serial_error(e, True)
            return False
        except Exception as e:
            logging.critical(f"✗ Erro inesperado ao abrir porta serial: {type(e).__name__}: {e}")
            self._notify_serial_error(e, True)
            return False

    def start_listening(self) -> None:
        self._running = True
        self._thread = Thread(target=self._read_loop, daemon=True, name="serial-listener")
        self._thread.start()

    def stop_listening(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._serial_port and self._serial_port.is_open:
            self._serial_port.close()
            logging.info("Porta serial fechada.")

    def _read_loop(self) -> None:
        last_activity = time.time()
        comm_error_count = 0
        last_comm_error_time = 0.0

        while self._running:
            if not self.is_port_open:
                connected = self.open_port()
                if connected:
                    last_activity = time.time()
                    comm_error_count = 0
                    continue
                # Falhou: aguarda conforme o estágio (30s startup / 10s runtime)
                retry_interval = self._current_retry_interval()
                logging.error(
                    f"✗ Tentativa de reconexão falhou para {self.port_name}. "
                    f"Próxima tentativa em {retry_interval}s..."
                )
                time.sleep(retry_interval)
                continue

            try:
                if self._serial_port.in_waiting > 0:
                    last_activity = time.time()
                    incoming = self._serial_port.read(
                        self._serial_port.in_waiting
                    ).decode("ascii", errors="replace")
                    self.bytes_recebidos += len(incoming)
                    comm_error_count = 0  # Reset: dados recebidos com sucesso

                    with self._lock:
                        self._buffer += incoming
                        message, self._buffer = self._detect_complete_message(self._buffer)
                        while message is not None:
                            self._on_message(message)
                            self.mensagens_processadas += 1
                            message, self._buffer = self._detect_complete_message(self._buffer)

                time.sleep(READ_INTERVAL)

                # Keep-alive (opcional)
                if (
                    self._enable_keepalive
                    and self.is_port_open
                    and (time.time() - last_activity) > self._keepalive_interval
                ):
                    try:
                        byte = self._serial_port.read(1)
                        if byte:
                            with self._lock:
                                self._buffer += byte.decode("ascii", errors="replace")
                            self.bytes_recebidos += 1
                            last_activity = time.time()
                    except Exception:
                        pass

            except ConexaoTCPEncerrada as ex:
                # TCP: a máquina desconectou. Não é erro transitório; reabre (espera reconectar).
                logging.error(f"✗ Conexão {self.port_name} perdida: {ex}. Aguardando a máquina reconectar.")
                self._notify_serial_error(ex, False)
                self._buffer = ""
                try:
                    if self._serial_port:
                        self._serial_port.close()
                except Exception as close_ex:
                    logging.error(f"Erro ao fechar a conexão: {close_ex}")
                self._serial_port = None

            except OSError as ex:
                # ClearCommError: erro transitório do driver serial no Windows.
                # Em vez de fechar a porta imediatamente, conta erros consecutivos
                # e só força reabertura após MAX_COMM_ERRORS erros.
                now = time.time()
                if now - last_comm_error_time > COMM_ERROR_RESET_INTERVAL:
                    comm_error_count = 0
                comm_error_count += 1
                last_comm_error_time = now

                if comm_error_count < MAX_COMM_ERRORS:
                    logging.warning(
                        f"⚠ Erro transitório na porta serial ({comm_error_count}/{MAX_COMM_ERRORS}): "
                        f"{ex}. Continuando sem reabrir."
                    )
                    time.sleep(0.5)
                else:
                    logging.error(
                        f"✗ {MAX_COMM_ERRORS} erros ClearCommError consecutivos — "
                        f"forçando reabertura da porta."
                    )
                    self._notify_serial_error(ex, False)
                    self._buffer = ""
                    try:
                        if self._serial_port and self._serial_port.is_open:
                            self._serial_port.close()
                            logging.info("Porta serial fechada após erros consecutivos — será reaberta.")
                    except Exception as close_ex:
                        logging.error(f"Erro ao fechar porta serial: {close_ex}")
                    self._serial_port = None
                    comm_error_count = 0
                    time.sleep(2)  # Delay maior para evitar PermissionError

            except Exception as ex:
                self._buffer = ""
                logging.error(f"✗ Erro no read_loop: {ex}")
                self._notify_serial_error(ex, False)
                try:
                    if self._serial_port and self._serial_port.is_open:
                        self._serial_port.close()
                        logging.info("Porta serial fechada após erro — será reaberta.")
                except Exception as close_ex:
                    logging.error(f"Erro ao fechar porta serial: {close_ex}")
                self._serial_port = None
                time.sleep(2)  # Delay maior para evitar PermissionError

        self.last_activity = last_activity


# ═══════════════════════════════════════════════════════════════
# CLASSE BASE
# ═══════════════════════════════════════════════════════════════

class BaseAnalisador:
    """
    Classe base para todos os analisadores.

    Args:
        machine_id: Identificador usado no config JSON e webhook (ex: 'bh5100').
        machine_name: Nome legível (ex: 'BH5100').
        config_defaults: Dicionário com defaults para load_config.
        health_port: Porta do servidor HTTP de health check (0 = desabilitado).
        console_logging: Se True, adiciona StreamHandler ao logging.
        redirect_stdout: Se True, redireciona stdout/stderr para devnull.
        enable_keepalive: Se True, ativa keepalive no SerialListener.
        use_serial_listener: Se True, usa SerialListener; senão, loop inline.
    """

    # Gancho do TCP genérico: a máquina abre uma conexão para cada transmissão e
    # fecha no fim (a PPC 125 só conecta no "Enviar dados" / "Receber"). Assim o
    # fim da conexão não é queda (o watchdog não encerra) e a máquina conta como
    # conectada enquanto a porta escuta. Padrão: conexão permanente.
    TCP_CONEXAO_POR_TRANSMISSAO = False

    def __init__(
        self,
        machine_id: str,
        machine_name: str,
        config_defaults: Dict[str, Any],
        health_port: int = DEFAULT_HEALTH_PORT,
        console_logging: bool = False,
        redirect_stdout: bool = True,
        enable_keepalive: bool = False,
        use_serial_listener: bool = False,
    ) -> None:
        self.machine_id = machine_id
        self.machine_name = machine_name
        self._health_port = health_port
        self._console_logging = console_logging
        self._redirect_stdout = redirect_stdout
        self._enable_keepalive = enable_keepalive
        self._use_serial_listener = use_serial_listener

        # Configuração
        self._setup_config(config_defaults)

        # Pastas
        self._setup_dirs()

        # Redirecionar stdout/stderr
        if self._redirect_stdout:
            self._redirect_stdouterr()

        # Logging
        self._setup_logging()

        # Cleanup
        self._setup_cleanup()

        # Health server
        self._health: Optional[HealthServer] = None
        if self._health_port > 0:
            self._health = HealthServer(port=self._health_port, machine_name=self.machine_name)

        # Estado
        self._start_time = time.time()
        self._errors_consecutive = 0
        self._files_sent_today = 0
        self._last_webhook_status = -1

        # Serial listener (opcional)
        self._listener: Optional[SerialListener] = None
        # Modo TCP: criada no start()
        self._porta_tcp: Optional[PortaTCP] = None
        self._popup_aberto = threading.Event()

        # Controle de conexão serial (deadline de 5 min sem porta aberta)
        self._last_open_time = time.time()
        self._encerrando = False
        self._erro_queda: Optional[str] = None
        self._erro_reconexao: Optional[str] = None
        self._enviados_na_queda = 0
        self._nao_enviados_na_queda = 0

    # ── SETUP ──────────────────────────────────────────────────

    def _setup_config(self, defaults: Dict[str, Any]) -> None:
        _config, _config_status = load_config(self.machine_id, defaults)
        # Config completo, para as chaves que só uma máquina usa.
        self.CONFIG = _config
        self.COM_PORT = _config["com_port"]
        self.BAUD_RATE = _config["baud_rate"]
        # Conexão com a máquina: "serial" (COM) ou "tcp" (a máquina conecta neste PC).
        self.MODO = str(_config.get("modo") or "serial").strip().lower()
        if self.MODO not in ("serial", "tcp"):
            self.MODO = "serial"
        self.TCP_HOST = str(_config.get("tcp_host") or "0.0.0.0")
        try:
            self.TCP_PORT = int(_config.get("tcp_port") or 0)
        except (TypeError, ValueError):
            self.TCP_PORT = 0
        self.FRANCHISE_CREDENTIAL_ID = _config.get("franchise_credential_id", "")
        self.PKL_MACHINE_ID = _config.get("pkl_machine_id", "")
        self.EXAM_IMAGES_URL = _config.get("exam_images_url", "")
        self.EXAM_IMAGES_MACHINE_TOKEN = _config.get("exam_images_machine_token", "")
        # Só quem declara o token nos defaults envia imagens (hoje, o BH5100).
        self._envia_imagens = "exam_images_machine_token" in _config
        self._config_status = _config_status

        # De-para de códigos de exame (comum a todas as máquinas).
        self._carregar_depara(_config.get("depara_codigos"))

        # Webhook URL com tratamento robusto para evitar erros
        raw_webhook = _config.get("webhook_url", "")
        if raw_webhook:
            try:
                self.WEBHOOK_URL = raw_webhook.format(
                    franchise_credential_id=self.FRANCHISE_CREDENTIAL_ID
                )
            except (KeyError, IndexError, ValueError):
                self.WEBHOOK_URL = raw_webhook
        else:
            self.WEBHOOK_URL = ""

        # Se a URL de imagens não foi configurada, usa o mesmo host do webhook:
        # https://.../api/integration/bh5100 -> https://.../api/integration/images
        if self._envia_imagens and not self.EXAM_IMAGES_URL and '/integration/' in self.WEBHOOK_URL:
            self.EXAM_IMAGES_URL = (
                self.WEBHOOK_URL.split('/integration/')[0] + '/integration/images'
            )

        self._config_status = _config_status

    def _carregar_depara(self, bruto: Any) -> None:
        """
        Lê depara_codigos do config, no formato {código da máquina: código do Vida},
        ex.: {"HDLE": "HDL"}. Monta os dois sentidos:
        - DEPARA_MAQ_VIDA: resultado que vem da máquina -> código do Vida (envio);
        - DEPARA_VIDA_MAQ: código do Vida -> código da máquina (consulta).

        Roda antes do logging; avisos ficam em _depara_avisos e saem no banner.
        """
        self._depara_avisos: List[str] = []
        self.DEPARA_MAQ_VIDA: Dict[str, str] = {}
        if not bruto:
            bruto = {}
        if not isinstance(bruto, dict):
            self._depara_avisos.append(
                "depara_codigos no config não é um objeto {código_máquina: código_vida}; ignorado."
            )
            bruto = {}
        for maq, vida in bruto.items():
            if isinstance(maq, str) and isinstance(vida, str) and maq.strip() and vida.strip():
                self.DEPARA_MAQ_VIDA[maq.strip()] = vida.strip()
            else:
                self._depara_avisos.append(f"de-para ignorado (código inválido): {maq!r} -> {vida!r}.")

        self.DEPARA_VIDA_MAQ: Dict[str, str] = {}
        for maq, vida in self.DEPARA_MAQ_VIDA.items():
            if vida in self.DEPARA_VIDA_MAQ:
                self._depara_avisos.append(
                    f"de-para: o código do Vida {vida!r} aponta para mais de um código da máquina; "
                    f"a consulta continuará usando {self.DEPARA_VIDA_MAQ[vida]!r}."
                )
            else:
                self.DEPARA_VIDA_MAQ[vida] = maq

    def aplicar_depara_resultado(self, payload: Dict[str, Any]) -> None:
        """
        Envio: troca o código da máquina pelo código do Vida nos resultados, antes do POST.

        Cobre os payloads que trazem uma lista 'results' com o código do atributo em
        'code' (CA-150, URIT-8021) ou 'test' (PKL). Os códigos de exame ('exam_code',
        'ExamCode') não são tocados. Payloads de hemograma (BH5100, MEK7300, VIDAS),
        que não têm 'results' com código por item, passam inalterados.
        """
        if not self.DEPARA_MAQ_VIDA:
            return
        trocados = []
        for item in payload.get("results") or []:
            if not isinstance(item, dict):
                continue
            for chave in ("code", "test"):
                original = item.get(chave)
                if isinstance(original, str):
                    novo = self.DEPARA_MAQ_VIDA.get(original, original)
                    if novo != original:
                        item[chave] = novo
                        trocados.append(f"{original}→{novo}")
        if trocados:
            tag = payload.get("tag_id") or payload.get("FileName") or "(sem etiqueta)"
            logging.info(f"De-para aplicado no resultado ({tag}): {', '.join(trocados)}.")

    def _setup_dirs(self) -> None:
        # Área de Trabalho, ou a pasta raiz escolhida no painel do leitor universal.
        self.BASE_DIR = os.path.join(pasta_dados(), f"Analisador{self.machine_name}")
        self.GERADOS_DIR = os.path.join(self.BASE_DIR, "gerados")
        self.ENVIADOS_DIR = os.path.join(self.BASE_DIR, "enviados")
        self.REQUISICOES_NAO_ENVIADAS_DIR = os.path.join(
            self.BASE_DIR, "requisições não enviadas"
        )
        self.LOG_FILE = os.path.join(
            self.BASE_DIR, f"analisador_{self.machine_id}.log"
        )
        self.LOGS_DIR = os.path.join(self.BASE_DIR, "logs")

        for d in [
            self.GERADOS_DIR,
            self.ENVIADOS_DIR,
            self.REQUISICOES_NAO_ENVIADAS_DIR,
            self.LOGS_DIR,
        ]:
            os.makedirs(d, exist_ok=True)

    def _redirect_stdouterr(self) -> None:
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        if sys.stderr is None:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")

    def _setup_logging(self) -> None:
        handlers: List[logging.Handler] = [
            logging.FileHandler(self.LOG_FILE, encoding="utf-8")
        ]
        if self._console_logging:
            handlers.append(logging.StreamHandler())

        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(message)s",
            handlers=handlers,
            force=True,
        )
        logging.info(self._config_status)

    def _setup_cleanup(self) -> None:
        self._cleanup_config = FileCleanupConfig()
        self._cleanup_config.log_file_path = self.LOG_FILE
        self._cleanup_config.base_dir = self.BASE_DIR
        # gerados fica de fora: arquivá-la tiraria da fila exames ainda não
        # enviados, que nunca mais seriam enviados.
        self._cleanup_config.daily_rotation_dirs = [
            self.ENVIADOS_DIR,
            self.REQUISICOES_NAO_ENVIADAS_DIR,
        ]
        self._cleanup_config.cleanup_directories = [
            self.ENVIADOS_DIR,
            self.REQUISICOES_NAO_ENVIADAS_DIR,
        ]
        start_cleanup_thread(self._cleanup_config)

    # ── BANNER ─────────────────────────────────────────────────

    def _banner(self) -> None:
        logging.info("=" * 60)
        logging.info(
            f"Analisador {self.machine_name} - Serviço de Integração - versão {VERSAO}"
        )
        logging.info(
            f"Data/Hora de início: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        if self._em_tcp():
            logging.info(f"Conexão: TCP, porta {self.TCP_PORT} (a máquina conecta neste computador)")
        else:
            logging.info(f"Porta Serial: {self.COM_PORT} | Baud Rate: {self.BAUD_RATE}")
        logging.info(f"Webhook: {self.WEBHOOK_URL}")
        if self.FRANCHISE_CREDENTIAL_ID:
            logging.info(f"Franchise Credential ID: {self.FRANCHISE_CREDENTIAL_ID}")
        if self._envia_imagens:
            token_status = "configurado" if self.EXAM_IMAGES_MACHINE_TOKEN else "vazio (envio desligado)"
            logging.info(f"Imagens de exame: {self.EXAM_IMAGES_URL} | token: {token_status}")
        logging.info(
            f"Pastas: gerados={self.GERADOS_DIR} | enviados={self.ENVIADOS_DIR} | "
            f"não enviados={self.REQUISICOES_NAO_ENVIADAS_DIR} | logs={self.LOGS_DIR}"
        )
        logging.info(f"Reenvio: até {MAX_RETRY} tentativas com intervalo de {RETRY_INTERVAL}s")
        if self._health_port > 0:
            logging.info(f"Health Check: http://0.0.0.0:{self._health_port}/health")
        if self.DEPARA_MAQ_VIDA:
            logging.info(
                "De-para de códigos ativo (máquina↔Vida): "
                + ", ".join(f"{maq}↔{vida}" for maq, vida in self.DEPARA_MAQ_VIDA.items())
            )
        for aviso in getattr(self, "_depara_avisos", []):
            logging.warning(aviso)
        logging.info("=" * 60)

    # ── HEALTH CHECK ──────────────────────────────────────────

    def _start_health_server(self) -> None:
        if self._health:
            try:
                self._health.start()
            except OSError as e:
                # Health check é só diagnóstico: porta ocupada não pode impedir
                # a leitura da serial e o envio dos exames.
                logging.error(
                    f"Health check indisponível na porta {self._health_port}: {e}"
                )
            self._update_health_stats()

    def _update_health_stats(self) -> None:
        if not self._health:
            return
        self._health.update_stats(
            version=VERSAO,
            com_port=self.COM_PORT,
            baud_rate=self.BAUD_RATE,
            webhook_url=self.WEBHOOK_URL,
            errors_consecutive=self._errors_consecutive,
            files_sent_today=self._files_sent_today,
            last_webhook_status=self._last_webhook_status,
        )

    # ── WEBHOOK ───────────────────────────────────────────────

    def _enviar_payload_webhook(
        self, payload: Dict[str, Any], nome_arquivo: str, tag_identifier: str = ""
    ) -> bool:
        """
        Envia payload ao webhook com retry (até MAX_RETRY tentativas).

        Returns:
            True se enviado com sucesso, False caso contrário.
        """
        headers = {"Content-Type": "application/json"}

        for tentativa in range(1, MAX_RETRY + 1):
            try:
                resp = requests.post(
                    self.WEBHOOK_URL,
                    json=payload,
                    headers=headers,
                    timeout=30,
                )
                self._last_webhook_status = resp.status_code
                try:
                    self._on_webhook_response(resp, nome_arquivo, tag_identifier)
                except Exception as e:
                    # Só log: falha aqui não pode impedir o envio.
                    logging.warning(f"Erro ao registrar a resposta do webhook: {type(e).__name__}: {e}")

                if resp.status_code in (200, 201):
                    recusa = _recusa_em_resposta_ok(resp)
                    if recusa is not None:
                        # O lab-apoio responde 200 até em erro, com "data" nulo
                        # (ou vazio quando nada foi gravado): é rejeição de
                        # negócio, como o 400, e repetir não resolve.
                        logging.error(
                            f"✗ [{tentativa}/{MAX_RETRY}] {nome_arquivo} "
                            f"(tag: {tag_identifier}): status {resp.status_code}, "
                            f"mas nenhum resultado foi gravado. Resposta: {recusa}"
                        )
                        return False
                    logging.info(
                        f"✓ [{tentativa}/{MAX_RETRY}] {nome_arquivo} "
                        f"(tag: {tag_identifier}) enviado com sucesso. "
                        f"Status: {resp.status_code}"
                    )
                    self._files_sent_today += 1
                    return True

                elif resp.status_code == 404:
                    logging.warning(
                        f"⚠ [{tentativa}/{MAX_RETRY}] {nome_arquivo}: "
                        f"Webhook retornou 404 (não encontrado)."
                    )
                    if tentativa < MAX_RETRY:
                        time.sleep(RETRY_INTERVAL)

                elif resp.status_code == 400:
                    # 400 é rejeição de negócio (etiqueta/exame inexistente,
                    # procedimento já liberado, payload inválido): repetir não
                    # resolve e só atrasa o próximo exame.
                    logging.error(
                        f"✗ [{tentativa}/{MAX_RETRY}] {nome_arquivo}: "
                        f"Erro 400 (Bad Request). Resposta: {resp.text[:300]}"
                    )
                    return False

                elif resp.status_code in (401, 403):
                    logging.critical(
                        f"✗ [{tentativa}/{MAX_RETRY}] {nome_arquivo}: "
                        f"Erro {resp.status_code} (Autenticação/Autorização). "
                        f"Verifique franchise_credential_id."
                    )
                    return False

                elif resp.status_code in (500, 502, 503):
                    logging.error(
                        f"✗ [{tentativa}/{MAX_RETRY}] {nome_arquivo}: "
                        f"Erro {resp.status_code} (Servidor). "
                        f"Tentando novamente em {RETRY_INTERVAL}s..."
                    )
                    if tentativa < MAX_RETRY:
                        time.sleep(RETRY_INTERVAL)

                else:
                    logging.warning(
                        f"⚠ [{tentativa}/{MAX_RETRY}] {nome_arquivo}: "
                        f"Status inesperado: {resp.status_code}"
                    )
                    if tentativa < MAX_RETRY:
                        time.sleep(RETRY_INTERVAL)

            except requests.ConnectionError:
                logging.error(
                    f"✗ [{tentativa}/{MAX_RETRY}] {nome_arquivo}: "
                    f"Erro de conexão. Servidor indisponível?"
                )
                if tentativa < MAX_RETRY:
                    time.sleep(RETRY_INTERVAL)

            except requests.Timeout:
                logging.error(
                    f"✗ [{tentativa}/{MAX_RETRY}] {nome_arquivo}: "
                    f"Timeout (30s). Servidor não respondeu."
                )
                if tentativa < MAX_RETRY:
                    time.sleep(RETRY_INTERVAL)

            except requests.TooManyRedirects:
                logging.error(
                    f"✗ [{tentativa}/{MAX_RETRY}] {nome_arquivo}: "
                    f"Muitos redirecionamentos."
                )
                return False

            except requests.RequestException as e:
                logging.error(
                    f"✗ [{tentativa}/{MAX_RETRY}] {nome_arquivo}: "
                    f"Erro na requisição: {type(e).__name__}: {e}"
                )
                if tentativa < MAX_RETRY:
                    time.sleep(RETRY_INTERVAL)

        return False

    # ── TASK SENDER (thread de envio) ─────────────────────────

    def _task_sender_to_webhook(self) -> None:
        """
        Thread que monitora GERADOS_DIR e envia arquivos ao webhook.
        Usa o hook process_file() que cada máquina implementa.
        """
        extensao = self.get_file_extension()

        while True:
            try:
                arquivos = [
                    f for f in os.listdir(self.GERADOS_DIR)
                    if f.endswith(extensao)
                ]

                if arquivos:
                    self._errors_consecutive = 0

                for nome_arquivo in arquivos:
                    caminho_origem = os.path.join(self.GERADOS_DIR, nome_arquivo)
                    caminho_destino = os.path.join(self.ENVIADOS_DIR, nome_arquivo)
                    caminho_nao_enviado = os.path.join(
                        self.REQUISICOES_NAO_ENVIADAS_DIR, nome_arquivo
                    )

                    # Processa o arquivo → lista de payloads
                    try:
                        payloads = self.process_file(caminho_origem, nome_arquivo)
                    except Exception as e:
                        logging.error(
                            f"✗ Erro ao processar {nome_arquivo}: "
                            f"{type(e).__name__}: {e}. "
                            f"Movido para '{self.REQUISICOES_NAO_ENVIADAS_DIR}'."
                        )
                        # Tentar de novo daria o mesmo erro e prenderia a fila.
                        try:
                            shutil.move(caminho_origem, caminho_nao_enviado)
                            self._contar_envio_na_queda(enviado=False)
                        except OSError as move_error:
                            logging.error(f"✗ Falha ao mover arquivo: {move_error}")
                        continue

                    if payloads is None:
                        try:
                            shutil.move(caminho_origem, caminho_destino)
                        except OSError:
                            pass
                        continue

                    if not payloads:
                        try:
                            shutil.move(caminho_origem, caminho_destino)
                        except OSError:
                            pass
                        continue

                    # Envia cada payload
                    all_sent = True
                    tag_falha = nome_arquivo
                    for payload in payloads:
                        self.aplicar_depara_resultado(payload)
                        tag = payload.get("FileName", payload.get("tag_id", nome_arquivo))
                        sent = self._enviar_payload_webhook(payload, nome_arquivo, str(tag))
                        if not sent:
                            all_sent = False
                            tag_falha = str(tag)

                    if all_sent:
                        try:
                            shutil.move(caminho_origem, caminho_destino)
                            self._contar_envio_na_queda(enviado=True)
                        except OSError as e:
                            logging.error(f"✗ Falha ao mover arquivo {nome_arquivo}: {e}")
                    else:
                        if self._last_webhook_status == 400:
                            # Rejeição de negócio: não é falha de envio, e
                            # reenviar sem corrigir a etiqueta não resolve.
                            logging.error(
                                f"✗ {nome_arquivo} (tag: {tag_falha}) recusado pelo "
                                f"lab-apoio: etiqueta não cadastrada/inválida. "
                                f"Reenviar sem corrigir a etiqueta não resolve. "
                                f"Movido para '{self.REQUISICOES_NAO_ENVIADAS_DIR}'."
                            )
                        else:
                            logging.error(
                                f"✗ Falha definitiva: {nome_arquivo} (tag: {tag_falha}) "
                                f"não foi enviado após {MAX_RETRY} tentativas. "
                                f"Movido para '{self.REQUISICOES_NAO_ENVIADAS_DIR}'."
                            )
                        try:
                            shutil.move(caminho_origem, caminho_nao_enviado)
                            self._contar_envio_na_queda(enviado=False)
                        except OSError as e:
                            logging.error(f"✗ Falha ao mover arquivo: {e}")

                self._update_health_stats()

            except FileNotFoundError as e:
                logging.error(f"Erro no monitor de envio: diretório não encontrado: {e}")
                self._errors_consecutive += 1
            except PermissionError as e:
                logging.error(f"Erro no monitor de envio: permissão negada: {e}")
                self._errors_consecutive += 1
            except OSError as e:
                logging.error(f"Erro no monitor de envio (OS): {e}")
                self._errors_consecutive += 1
            except Exception as e:
                logging.error(
                    f"Erro inesperado no monitor de envio: {type(e).__name__}: {e}"
                )
                self._errors_consecutive += 1

            if self._errors_consecutive >= MAX_ERROS_CONSECUTIVOS:
                logging.critical(
                    f"⚠ ALERTA: {MAX_ERROS_CONSECUTIVOS} erros consecutivos "
                    f"no monitor de envio!"
                )
                self._errors_consecutive = 0

            self._update_health_stats()
            time.sleep(CHECK_FILES_INTERVAL)

    # ── SERIAL ─────────────────────────────────────────────────

    def _em_tcp(self) -> bool:
        """Modo TCP genérico da base (a CA-150 e a URIT têm o próprio)."""
        return self.MODO == "tcp"

    def _serial_is_open(self) -> bool:
        """
        Retorna True se a porta serial estiver aberta (qualquer modo). Em TCP,
        enquanto a máquina nunca conectou não é queda (o watchdog não encerra).
        """
        if self._em_tcp():
            porta = self._porta_tcp
            if self.TCP_CONEXAO_POR_TRANSMISSAO:
                return True
            return porta is None or not porta.ja_conectou or porta.is_open
        if self._use_serial_listener:
            return self._listener is not None and self._listener.is_port_open
        ser = getattr(self, "_serial", None)
        return ser is not None and ser.is_open

    def _conexao_ativa(self) -> bool:
        """
        Para o port_open do /health (o painel do leitor universal mostra): a
        máquina está ligada agora? Diferente de _serial_is_open, que em TCP
        considera aberto enquanto a máquina nunca conectou.
        """
        if self._em_tcp():
            porta = self._porta_tcp
            if self.TCP_CONEXAO_POR_TRANSMISSAO:
                # Sem conexão entre uma transmissão e outra: vale a porta escutando.
                return porta is not None and porta.escutando.is_set()
            return porta is not None and porta.is_open
        return self._serial_is_open()

    def _count_pending_files(self) -> int:
        """Quantos arquivos da máquina ainda estão em gerados."""
        try:
            extensao = self.get_file_extension()
            return sum(
                1 for nome in os.listdir(self.GERADOS_DIR)
                if nome.endswith(extensao)
            )
        except OSError:
            return 0

    def _registrar_erro_serial(self, erro: BaseException, reconexao: bool = False) -> None:
        """Guarda o erro para o popup: o da queda e o da última reconexão."""
        texto = f"{type(erro).__name__}: {erro}"
        if reconexao:
            self._erro_reconexao = texto
        else:
            self._erro_queda = texto

    def _contar_envio_na_queda(self, enviado: bool) -> None:
        """Conta o resultado de um arquivo enviado enquanto a porta está caída."""
        if self._serial_is_open():
            return
        if enviado:
            self._enviados_na_queda += 1
        else:
            self._nao_enviados_na_queda += 1

    def _limpar_estado_queda(self) -> None:
        self._erro_queda = None
        self._erro_reconexao = None
        self._enviados_na_queda = 0
        self._nao_enviados_na_queda = 0

    def _mensagem_queda(self, pendentes: int) -> str:
        """Texto do popup: o que caiu, qual o erro e como ficaram os exames."""
        erro = self._erro_queda or self._erro_reconexao or "não informado pelo driver"
        linhas = [
            f"A conexão com o analisador {self.machine_name} foi perdida.",
            "",
            self._linha_conexao(),
            f"Erro: {erro}",
        ]
        if self._erro_queda and self._erro_reconexao:
            linhas.append(f"Última tentativa de reconexão: {self._erro_reconexao}")
        linhas += [
            "",
            "Exames da pasta gerados:",
            f"- enviados durante a queda: {self._enviados_na_queda}",
            f'- não enviados (pasta "requisições não enviadas"): {self._nao_enviados_na_queda}',
            f"- ainda pendentes (serão enviados ao reabrir): {pendentes}",
            "",
            "O programa será encerrado. Verifique o cabo/porta e abra-o novamente."
            if not self._em_tcp() else
            "O programa será encerrado. Verifique a rede e a configuração LIS da máquina e abra-o novamente.",
        ]
        return "\n".join(linhas)

    def _linha_conexao(self) -> str:
        if self._em_tcp():
            endereco = self._porta_tcp.endereco if self._porta_tcp else ""
            return f"Conexão: TCP, porta {self._porta_tcp_atual()} (máquina: {endereco or 'não informada'})"
        return f"Porta: {self.COM_PORT}"

    def _porta_tcp_atual(self) -> int:
        """Porta TCP em uso (com tcp_port 0, a que o sistema escolheu)."""
        return self._porta_tcp.porta if self._porta_tcp else self.TCP_PORT

    def _popup_sem_travar(self, titulo: str, mensagem: str) -> None:
        """
        Popup que não encerra nem trava o programa (abre numa thread própria).
        Com um aviso já aberto, não empilha outro (fica só no log).
        """
        if self._popup_aberto.is_set():
            logging.info("Aviso já aberto na tela; novo aviso só no log.")
            return
        self._popup_aberto.set()

        def _mostrar() -> None:
            try:
                self._show_popup(titulo, mensagem)
            finally:
                self._popup_aberto.clear()

        Thread(target=_mostrar, daemon=True, name="popup-aviso").start()

    def _avisar_porta_tcp_ocupada(self, erro: OSError) -> None:
        self._popup_sem_travar(
            f"Porta ocupada - {self.machine_name}",
            f"O programa da {self.machine_name} não conseguiu abrir a porta TCP {self._porta_tcp_atual()}.\n\n"
            f"Erro: {erro}\n\n"
            f"Provável causa: outro leitor (ou outro programa) já está usando a porta.\n"
            f"Feche o programa duplicado ou troque a porta TCP no config. "
            f"Esta janela tenta de novo a cada {conexao_tcp.TCP_RETRY_INTERVAL}s.",
        )

    def _show_popup(self, titulo: str, mensagem: str) -> None:
        """Aviso visual no Windows; em outros sistemas fica só no log."""
        try:
            if sys.platform.startswith("win"):
                import ctypes

                MB_OK = 0x0
                MB_ICONERROR = 0x10
                MB_SETFOREGROUND = 0x10000
                MB_TOPMOST = 0x40000

                ctypes.windll.user32.MessageBoxW(
                    0,
                    mensagem,
                    titulo,
                    MB_OK | MB_ICONERROR | MB_SETFOREGROUND | MB_TOPMOST,
                )
            else:
                logging.warning(f"{titulo}: {mensagem}")
        except Exception as ex:
            logging.error(f"Não foi possível exibir o popup: {ex}")

    def _nome_conexao(self, maiuscula: bool = False) -> str:
        """
        Como a conexão aparece no log do watchdog: "COM6" no meio da frase e
        "Porta COM6" no começo dela. A CA-150 em TCP sobrescreve.
        """
        if self._em_tcp():
            return f"{'M' if maiuscula else 'a m'}áquina na porta TCP {self._porta_tcp_atual()}"
        return f"Porta {self.COM_PORT}" if maiuscula else self.COM_PORT

    def _die_no_connection(self, pendentes: int) -> None:
        """Avisa a queda da conexão com o erro e encerra o processo."""
        mensagem = self._mensagem_queda(pendentes)
        logging.critical(f"✗ Encerrando o programa. {mensagem!r}")

        # Solta a porta antes do popup: ele fica aberto até alguém clicar, e o
        # usuário pode reabrir o programa antes disso.
        self._encerrando = True
        if self._listener:
            self._listener.stop_listening()
        self._close_serial_handle(getattr(self, "_serial", None))
        if self._porta_tcp is not None:
            self._porta_tcp.encerrar()

        self._show_popup(f"Conexão perdida - {self.machine_name}", mensagem)

        logging.shutdown()
        os._exit(1)

    def _start_connection_watchdog(self) -> None:
        """
        Monitora a porta serial. Com a porta caída, a thread de envio segue
        esvaziando gerados e a reconexão continua. Se a porta não voltar em
        CONNECTION_DEADLINE, encerra assim que gerados esvaziar ou ficar
        DRAIN_STALL_TIMEOUT sem diminuir.
        """
        def _watchdog() -> None:
            queda_avisada = False
            pendentes_anterior = None
            ultimo_progresso = 0.0

            while True:
                # Espera primeiro: no início a porta ainda está sendo aberta.
                time.sleep(WATCHDOG_POLL_INTERVAL)
                try:
                    agora = time.time()

                    if self._health:
                        self._health.update_stats(port_open=self._conexao_ativa())

                    if self._serial_is_open():
                        if queda_avisada:
                            logging.info(f"✓ Conexão com {self._nome_conexao()} restabelecida.")
                        self._last_open_time = agora
                        self._limpar_estado_queda()
                        queda_avisada = False
                        pendentes_anterior = None
                        continue

                    if not queda_avisada:
                        logging.warning(
                            f"⚠ {self._nome_conexao(maiuscula=True)} sem conexão. Tentando "
                            f"reconectar por até {CONNECTION_DEADLINE // 60} min; "
                            f"os exames de gerados continuam sendo enviados."
                        )
                        queda_avisada = True

                    pendentes = self._count_pending_files()
                    if pendentes != pendentes_anterior:
                        pendentes_anterior = pendentes
                        ultimo_progresso = agora

                    if (agora - self._last_open_time) > CONNECTION_DEADLINE and (
                        pendentes == 0
                        or (agora - ultimo_progresso) > DRAIN_STALL_TIMEOUT
                    ):
                        self._die_no_connection(pendentes)
                except Exception as ex:
                    logging.error(f"Erro no watchdog de conexão: {ex}")

        Thread(
            target=_watchdog, daemon=True, name="connection-watchdog"
        ).start()

    def _open_serial_direct(self, retry_interval: int = RECONNECT_INTERVAL) -> serial.Serial:
        """
        Abre porta serial diretamente (modo simples).

        Fica tentando abrir a porta indefinidamente a cada `retry_interval`
        segundos (startup usa STARTUP_RETRY_INTERVAL = 30s; runtime usa
        RECONNECT_INTERVAL = 10s). O encerramento por deadline é responsabilidade
        do watchdog (_start_connection_watchdog), que encerra o processo se a
        porta ficar CONNECTION_DEADLINE segundos sem abrir.
        """
        if self._em_tcp():
            return self._aguardar_maquina_tcp()
        tentativas = 0
        while True:
            if self._encerrando:
                # O popup de encerramento está aberto: não retoma a porta.
                time.sleep(1)
                continue
            try:
                ser = serial.Serial(self.COM_PORT, self.BAUD_RATE, timeout=0.1)
                logging.info(f"✓ Conectado à porta {self.COM_PORT} com sucesso.")
                return ser
            except serial.SerialException as e:
                tentativas += 1
                self._registrar_erro_serial(e, reconexao=True)
                logging.error(
                    f"✗ Tentativa {tentativas}: Falha ao abrir porta serial "
                    f"{self.COM_PORT}: {e}. Tentando novamente em "
                    f"{retry_interval}s..."
                )
                time.sleep(retry_interval)
            except Exception as e:
                tentativas += 1
                self._registrar_erro_serial(e, reconexao=True)
                logging.critical(
                    f"✗ Erro inesperado ao abrir porta serial: "
                    f"{type(e).__name__}: {e}. Tentando novamente em "
                    f"{retry_interval}s..."
                )
                time.sleep(retry_interval)

    def _aguardar_maquina_tcp(self) -> Any:
        """Modo TCP: espera a máquina conectar (sem limite; a queda é do watchdog)."""
        while True:
            if self._encerrando:
                time.sleep(1)
                continue
            try:
                return self._porta_tcp.aguardar(lambda: self._encerrando)
            except ConexaoTCPEncerrada:
                time.sleep(1)

    def _criar_porta_tcp(self) -> None:
        if self._porta_tcp is None:
            self._porta_tcp = PortaTCP(
                self.TCP_HOST,
                self.TCP_PORT,
                ao_falhar_escuta=self._avisar_porta_tcp_ocupada,
                por_transmissao=self.TCP_CONEXAO_POR_TRANSMISSAO,
            )
        self._porta_tcp.iniciar()
        logging.info(f"Modo TCP: a máquina conecta neste computador em {self.TCP_HOST}:{self.TCP_PORT}.")
        if self.TCP_CONEXAO_POR_TRANSMISSAO:
            logging.info("A máquina conecta só para transmitir e fecha no fim: o fim da conexão não é queda.")

    def _close_serial_handle(self, ser: Optional[serial.Serial]) -> None:
        """Fecha o handle serial com segurança, ignorando erros."""
        if ser is None:
            return
        try:
            if ser.is_open:
                ser.close()
        except Exception:
            pass

    def _serial_read_loop_simple(self, ser: serial.Serial) -> None:
        """
        Loop serial inline para máquinas simples (BH5100, Coagmaster, VIDAS1600).
        Chama detect_complete_message() e on_message() como hooks.

        Em caso de queda da conexão (USB desconectado, driver, suspensão do
        Windows), fecha o handle, descarta o objeto e reconecta a cada
        RECONNECT_INTERVAL segundos (10s). O watchdog encerra o processo se a
        porta ficar CONNECTION_DEADLINE segundos sem abrir.
        """
        buffer = ""
        bytes_recebidos = 0
        mensagens_processadas = 0

        while True:
            try:
                if ser.in_waiting > 0:
                    data = ser.read(ser.in_waiting)
                    bytes_recebidos += len(data)
                    buffer += data.decode("utf-8", errors="ignore")

                    message, buffer = self.detect_complete_message(buffer)
                    while message is not None:
                        self._on_serial_message(message)
                        mensagens_processadas += 1
                        message, buffer = self.detect_complete_message(buffer)

                time.sleep(READ_INTERVAL)

            except (serial.SerialException, OSError) as e:
                tipo = "TCP" if self._em_tcp() else "serial"
                logging.error(
                    f"✗ Conexão {tipo} perdida ({type(e).__name__}: {e}). "
                    f"Reconectando..."
                )
                self._registrar_erro_serial(e)
                self._close_serial_handle(ser)
                buffer = ""
                ser = self._open_serial_direct()
                self._serial = ser
                logging.info(f"✓ Reconectado {'à ' + self._nome_conexao() if self._em_tcp() else 'à porta ' + self.COM_PORT}.")

            except Exception as e:
                logging.error(f"✗ Erro no loop serial: {type(e).__name__}: {e}")
                time.sleep(1)

    def _on_serial_message(self, raw_message: str) -> None:
        """
        Chamado quando uma mensagem completa é detectada.
        Salva em GERADOS_DIR e envia ACK se aplicável.
        """
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        extensao = self.get_file_extension()
        filename = f"{timestamp}{extensao}"
        filepath = os.path.join(self.GERADOS_DIR, filename)

        try:
            with open(filepath, "w", encoding="utf-8", newline="") as f:
                f.write(raw_message)
        except OSError as e:
            logging.error(f"✗ Erro ao salvar mensagem {filename}: {e}")
            return

        # Envia ACK se a máquina implementar
        ack = self.generate_ack(raw_message)
        if ack is not None:
            self._send_ack(ack)

    def _send_ack(self, ack_data: bytes) -> None:
        """Envia ACK pela porta serial. Sobrescreva se necessário."""
        pass  # Máquinas com serial direto implementam no loop

    # ── START (orquestrador) ──────────────────────────────────

    def start(self) -> None:
        """Inicia o analisador: threads, serial, health server, keep-alive."""
        self._banner()

        # Thread de envio ao webhook
        thread_envio = Thread(target=self._task_sender_to_webhook, daemon=True)
        thread_envio.start()

        # Health server
        self._start_health_server()

        # Serial (ou TCP pela mesma interface)
        if self._use_serial_listener:
            self._start_with_serial_listener()
        else:
            self._start_with_serial_direct()

    def _start_with_serial_listener(self) -> None:
        """Inicia usando SerialListener (MEK7300, PKL)."""
        # Watchdog de conexão (encerra após CONNECTION_DEADLINE sem porta aberta)
        self._start_connection_watchdog()

        tcp = self._em_tcp()
        if tcp:
            self._criar_porta_tcp()
        self._listener = SerialListener(
            port_name=f"TCP {self.TCP_PORT}" if tcp else self.COM_PORT,
            baud_rate=self.BAUD_RATE,
            detect_complete_message=self.detect_complete_message,
            on_message=self._on_serial_message,
            enable_keepalive=self._enable_keepalive and not tcp,
            on_serial_error=self._registrar_erro_serial,
            abrir=self._aguardar_maquina_tcp if tcp else None,
        )

        # Em TCP a primeira abertura espera a máquina: fica com a thread de leitura.
        if not tcp and not self._listener.open_port():
            logging.warning(
                f"Não foi possível abrir a porta serial {self.COM_PORT} agora. "
                f"O sistema continuará tentando reconectar automaticamente."
            )

        self._listener.start_listening()

        # Timer para atualizar métricas de health (a reconexão é feita pelo
        # _read_loop do SerialListener, que respeita o intervalo de retry).
        def check_port_timer() -> None:
            while True:
                try:
                    if self._health and self._listener:
                        self._health.update_stats(
                            port_open=self._conexao_ativa(),
                            bytes_received=self._listener.bytes_recebidos,
                            messages_processed=self._listener.mensagens_processadas,
                            buffer_size=0,
                            last_activity_seconds_ago=int(
                                time.time() - self._listener.last_activity
                            ) if self._listener.last_activity > 0 else -1,
                        )
                except Exception as ex:
                    logging.error(f"Erro ao verificar porta: {ex}")
                time.sleep(5)

        port_thread = Thread(target=check_port_timer, daemon=True)
        port_thread.start()

        logging.info(f"=== {self.machine_name} Service (Python) rodando ===")

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            logging.info("Interrompido pelo usuário. Encerrando...")
            if self._listener:
                self._listener.stop_listening()
            if self._health:
                self._health.stop()

    def _start_with_serial_direct(self) -> None:
        """Inicia com loop serial inline (BH5100, Coagmaster, VIDAS1600)."""
        # Watchdog de conexão (encerra após CONNECTION_DEADLINE sem porta aberta)
        self._start_connection_watchdog()

        if self._em_tcp():
            self._criar_porta_tcp()

        # Abre a porta com retry a cada 30s (2 tentativas/min) no startup;
        # o watchdog encerra o processo se o deadline for atingido.
        ser = self._open_serial_direct(retry_interval=STARTUP_RETRY_INTERVAL)

        # Armazena referência para _send_ack
        self._serial = ser

        logging.info(f"=== {self.machine_name} Service (Python) rodando ===")

        try:
            self._serial_read_loop_simple(ser)
        except KeyboardInterrupt:
            logging.info("Interrompido pelo usuário. Encerrando...")
            try:
                ser.close()
            except Exception:
                pass
            if self._health:
                self._health.stop()

    def _send_ack(self, ack_data: bytes) -> None:
        """Envia ACK pela porta serial (modo direto)."""
        if hasattr(self, "_serial") and self._serial and self._serial.is_open:
            try:
                self._serial.write(ack_data)
                logging.debug(f"ACK enviado: {ack_data!r}")
            except Exception as e:
                logging.error(f"Erro ao enviar ACK: {e}")

    # ═══════════════════════════════════════════════════════════
    # HOOKS ABSTRATOS (cada máquina DEVE implementar)
    # ═══════════════════════════════════════════════════════════

    def get_file_extension(self) -> str:
        """Extensão dos arquivos gerados (ex: '.hl7', '.log', '.txt', '.astm')."""
        raise NotImplementedError

    def detect_complete_message(self, buffer: str) -> Tuple[Optional[str], str]:
        """
        Detecta uma mensagem completa no buffer.
        Retorna (mensagem, buffer_restante) ou (None, buffer) se incompleta.
        """
        raise NotImplementedError

    def process_file(
        self, filepath: str, nome_arquivo: str
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Processa um arquivo de GERADOS_DIR e retorna lista de payloads
        para envio ao webhook.

        Retorna:
            - List[dict]: payloads a enviar
            - []: nada a enviar (move para enviados/)
            - None: arquivo inválido (move para enviados/ sem processar)
        """
        raise NotImplementedError

    def generate_ack(self, raw_message: str) -> Optional[bytes]:
        """
        Gera ACK para uma mensagem recebida.
        Retorna bytes do ACK ou None se o protocolo não usa ACK.
        """
        return None

    def _on_webhook_response(self, resp: Any, nome_arquivo: str, tag_identifier: str) -> None:
        """
        Chamado a cada resposta HTTP do webhook, antes de decidir o sucesso.
        Serve para a máquina registrar no log detalhes da resposta (ex.: o que
        foi gravado). Não muda o envio. Por padrão não faz nada.
        """
        return None

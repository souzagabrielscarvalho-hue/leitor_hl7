"""
Atualização do leitor pelas releases do GitHub (sem nada de interface).

1. verificar(): consulta a última release de REPOSITORIO e compara a tag
   (v7.3.0) com a VERSAO deste programa;
2. baixar(): baixa o leitor.exe da release ao lado do atual, como
   leitor.exe.novo, e confere o SHA-256 publicado pelo GitHub (campo "digest"
   do anexo) ou, na falta dele, o anexo leitor.exe.sha256;
3. instalar(): renomeia o .exe em execução para <nome>.anterior (o Windows
   permite renomear, não sobrescrever) e grava o novo com a versão no nome
   ("leitor v8.0.0.exe"). O início com o Windows passa a apontar para ele.

O anexo da release continua se chamando leitor.exe: é o nome que os painéis já
instalados procuram. A versão só entra no nome do arquivo gravado no disco.

Nada acontece sem o usuário pedir. Depois de instalar, o painel reabre sozinho na
versão nova (--apos-atualizar) e reinicia as máquinas que estavam em execução
(Painel.reiniciar_apos_atualizar). Cada passo vai para o log do painel.
"""

import hashlib
import logging
import os
import re
import sys
from typing import Any, Callable, Dict, Optional, Tuple

import requests

from shared.versao import VERSAO

# Repositório público de onde as unidades instalam (o mesmo da tela Máquinas do
# lab-apoio). Fixo no código: ninguém aponta a atualização para outro lugar por config.
REPOSITORIO = "souzagabrielscarvalho-hue/leitor_hl7"
URL_ULTIMA = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
NOME_ANEXO = "leitor.exe"
TIMEOUT = 15
SUFIXO_NOVO = ".novo"
SUFIXO_ANTERIOR = ".anterior"

# "leitor.exe", "leitor v7.8.0.exe" -> base "leitor". Mesmo padrão do build (Comandos/_lib_build.ps1).
_NOME_EXE = re.compile(r"^(?P<base>.+?)(?: v\d+\.\d+\.\d+)?\.exe$", re.I)

# Caminho do .exe instalado por instalar(), para reabrir o painel na versão nova.
EXE_INSTALADO: Optional[str] = None


def nome_exe(base: str, versao: str = VERSAO) -> str:
    """('leitor', '8.0.0') -> 'leitor v8.0.0.exe'."""
    return f"{base} v{versao.lstrip('vV')}.exe"


def caminho_versionado(exe_atual: str, versao: str) -> str:
    """Mesmo lugar e mesmo nome do .exe atual, com a versão nova no nome."""
    pasta, nome = os.path.split(exe_atual)
    m = _NOME_EXE.match(nome)
    base = m.group("base") if m else os.path.splitext(nome)[0]
    return os.path.join(pasta, nome_exe(base, versao))


def exe_para_reabrir() -> str:
    return EXE_INSTALADO or sys.executable


def versao_tupla(texto: str) -> Optional[Tuple[int, int, int]]:
    """'v7.10.0' -> (7, 10, 0); None se não for MAJOR.MINOR.PATCH."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (texto or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None  # type: ignore[return-value]


def mais_nova(candidata: str, atual: str = VERSAO) -> bool:
    a, b = versao_tupla(candidata), versao_tupla(atual)
    return bool(a and b and a > b)


def notas_da_versao(caminho_changelog: str, versao: str = VERSAO) -> str:
    """Trecho do CHANGELOG.md da versão ("## 7.2.0 - data" até o próximo "## ")."""
    try:
        with open(caminho_changelog, "r", encoding="utf-8") as f:
            texto = f.read()
    except OSError:
        return ""
    m = re.search(rf"^## {re.escape(versao)}\b.*?$(.*?)(?=^## |\Z)", texto, re.M | re.S)
    return m.group(1).strip() if m else ""


def pode_atualizar_sozinho() -> bool:
    """Só o .exe (PyInstaller) se troca; em desenvolvimento, só verifica."""
    return bool(getattr(sys, "frozen", False))


def verificar(sessao: Any = requests, versao_atual: str = VERSAO) -> Dict[str, Any]:
    """
    Devolve {"disponivel": bool, "versao", "notas", "url", "tamanho",
    "sha256", "url_sha256"} ou {"erro": mensagem}.
    """
    try:
        resp = sessao.get(URL_ULTIMA, timeout=TIMEOUT, headers={"Accept": "application/vnd.github+json"})
    except requests.RequestException as e:
        logging.error(f"✗ Verificação de atualização: sem acesso ao GitHub ({e}).")
        return {"erro": "Sem acesso ao GitHub. Verifique a internet deste computador."}
    if resp.status_code == 404:
        logging.info("Verificação de atualização: o repositório ainda não tem release publicada.")
        return {"disponivel": False, "versao": versao_atual, "sem_release": True}
    if resp.status_code != 200:
        logging.error(f"✗ Verificação de atualização: GitHub respondeu HTTP {resp.status_code}.")
        return {"erro": f"O GitHub respondeu HTTP {resp.status_code}. Tente mais tarde."}
    try:
        dados = resp.json()
    except ValueError:
        logging.error("✗ Verificação de atualização: resposta do GitHub não é JSON.")
        return {"erro": "Resposta inválida do GitHub."}

    tag = dados.get("tag_name", "")
    if not versao_tupla(tag):
        logging.error(f"✗ Verificação de atualização: tag fora do padrão ({tag!r}).")
        return {"erro": f"A última release tem uma tag fora do padrão: {tag!r}."}

    info: Dict[str, Any] = {
        "disponivel": mais_nova(tag, versao_atual),
        "versao": tag.lstrip("v"),
        "notas": (dados.get("body") or "").strip(),
        "url": "", "tamanho": 0, "sha256": "", "url_sha256": "",
    }
    for anexo in dados.get("assets") or []:
        nome = anexo.get("name", "")
        if nome == NOME_ANEXO:
            info["url"] = anexo.get("browser_download_url", "")
            info["tamanho"] = int(anexo.get("size") or 0)
            digest = anexo.get("digest") or ""
            if digest.startswith("sha256:"):
                info["sha256"] = digest.split(":", 1)[1].lower()
        elif nome == NOME_ANEXO + ".sha256":
            info["url_sha256"] = anexo.get("browser_download_url", "")

    if info["disponivel"]:
        logging.info(f"✓ Atualização disponível: {info['versao']} (instalada: {versao_atual}).")
        if not info["url"]:
            logging.error(f"✗ A release {info['versao']} não tem o anexo {NOME_ANEXO}.")
            info["erro_anexo"] = f"A release {info['versao']} não tem o arquivo {NOME_ANEXO}."
    else:
        logging.info(f"✓ Verificação de atualização: {versao_atual} é a mais recente (última release: {info['versao']}).")
    return info


def _sha256_esperado(info: Dict[str, Any], sessao: Any) -> str:
    if info.get("sha256"):
        return info["sha256"]
    if info.get("url_sha256"):
        resp = sessao.get(info["url_sha256"], timeout=TIMEOUT)
        resp.raise_for_status()
        # Formato do sha256sum: "<hash>  leitor.exe"
        m = re.search(r"\b([0-9a-fA-F]{64})\b", resp.text)
        if m:
            return m.group(1).lower()
    return ""


def baixar(
    info: Dict[str, Any],
    exe_atual: str,
    progresso: Optional[Callable[[int, int], None]] = None,
    sessao: Any = requests,
) -> Dict[str, Any]:
    """Baixa para <exe>.novo e confere o SHA-256. Devolve {"ok", "arquivo"} ou {"ok": False, "mensagem"}."""
    versao = info.get("versao", "?")
    destino = exe_atual + SUFIXO_NOVO
    if not info.get("url"):
        return {"ok": False, "mensagem": info.get("erro_anexo") or "A release não tem o arquivo para baixar."}
    try:
        esperado = _sha256_esperado(info, sessao)
    except requests.RequestException as e:
        logging.error(f"✗ Atualização {versao}: não foi possível ler o SHA-256 ({e}).")
        return {"ok": False, "mensagem": "Não foi possível ler o SHA-256 da release."}
    if not esperado:
        # Sem como conferir, não instala: um .exe corrompido pararia a unidade.
        logging.error(f"✗ Atualização {versao}: release sem SHA-256 publicado; download cancelado.")
        return {"ok": False, "mensagem": "A release não publica o SHA-256 do arquivo; a atualização foi cancelada."}

    logging.info(f"Atualização {versao}: baixando {info['url']} para {destino}.")
    calc = hashlib.sha256()
    baixado = 0
    try:
        with sessao.get(info["url"], stream=True, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("Content-Length") or info.get("tamanho") or 0)
            with open(destino, "wb") as f:
                for bloco in resp.iter_content(chunk_size=256 * 1024):
                    if not bloco:
                        continue
                    f.write(bloco)
                    calc.update(bloco)
                    baixado += len(bloco)
                    if progresso:
                        progresso(baixado, total)
    except (requests.RequestException, OSError) as e:
        _remover(destino)
        logging.error(f"✗ Atualização {versao}: download falhou ({e}).")
        # O detalhe (que traz a URL do repositório) fica só no log.
        return {"ok": False, "mensagem": "O download falhou. Verifique a internet e o espaço em disco e tente de novo."}

    if calc.hexdigest() != esperado:
        _remover(destino)
        logging.error(f"✗ Atualização {versao}: SHA-256 não confere ({calc.hexdigest()} ≠ {esperado}); arquivo descartado.")
        return {"ok": False, "mensagem": "O arquivo baixado não confere com o SHA-256 da release e foi descartado."}

    logging.info(f"✓ Atualização {versao}: {baixado} bytes baixados e SHA-256 conferido.")
    return {"ok": True, "arquivo": destino}


def instalar(exe_atual: str, novo: str, versao: str = "") -> Dict[str, Any]:
    """
    Troca o .exe: atual -> .anterior, novo -> "<nome> v<versao>.exe" (sem versão, o mesmo nome do atual).
    Desfaz se a segunda etapa falhar. Devolve {"ok", "anterior", "exe"}.
    """
    global EXE_INSTALADO
    destino = caminho_versionado(exe_atual, versao) if versao else exe_atual
    anterior = exe_atual + SUFIXO_ANTERIOR
    try:
        _remover(anterior)
        os.replace(exe_atual, anterior)
    except OSError as e:
        logging.error(f"✗ Atualização: não foi possível renomear {exe_atual} ({e}).")
        return {"ok": False, "mensagem": f"Não foi possível renomear o programa atual: {e}"}
    try:
        os.replace(novo, destino)
    except OSError as e:
        try:
            os.replace(anterior, exe_atual)
        except OSError:
            pass
        logging.error(f"✗ Atualização: não foi possível pôr o novo arquivo no lugar ({e}); versão anterior mantida.")
        return {"ok": False, "mensagem": f"Não foi possível instalar o novo arquivo: {e}"}
    EXE_INSTALADO = destino
    logging.info(f"✓ Atualização instalada em {destino} (anterior guardado em {anterior}).")
    return {"ok": True, "anterior": anterior, "exe": destino}


def transferir_inicio(exe_antigo: str, exe_novo: str, registro: Any = None) -> None:
    """Com o nome novo, o início com o Windows que apontava para o .exe antigo passa a apontar para o novo."""
    from shared.painel import inicializacao
    if os.path.normcase(exe_antigo) == os.path.normcase(exe_novo):
        return
    if inicializacao.estado(exe_antigo, registro).get("ativo"):
        inicializacao.definir(True, exe_novo, registro)


def _remover(caminho: str) -> None:
    try:
        os.remove(caminho)
    except FileNotFoundError:
        pass

"""
Acesso de administrador do painel: toda alteração de configuração (salvar,
adicionar e remover equipamento, trocar a porta sugerida) exige a senha mestra.

A senha mestra é a mesma em todas as unidades. Nem ela nem o hash ficam no
código (o repositório é público): o hash PBKDF2-SHA256 vem da variável de
ambiente LEITOR_HASH_SENHA.

- No build, o universal/leitor.spec lê a variável e embute o hash no .exe.
- No .exe, vale só o hash embutido: a variável do Windows é ignorada, senão
  qualquer operador definiria a própria senha e passaria pelo bloqueio.
- Em desenvolvimento (python3 universal/leitor.py), vale a variável.

Para trocar a senha, gere a linha da variável, ponha no ~/.bashrc (e no secret
LEITOR_HASH_SENHA do GitHub, usado na release) e recompile o leitor.exe:

    python3 -m shared.painel.acesso

Sem hash, a edição fica bloqueada. O hash vai dentro do .exe publicado e pode
ser atacado por força bruta: use uma senha longa (14+ caracteres).
"""

import hashlib
import hmac
import logging
import os
import re
import secrets
import sys
import threading
import time
from typing import Any, Callable, Dict, Optional

# Hash da senha mestra: variável de ambiente (build e desenvolvimento) e arquivo embutido no .exe.
VARIAVEL_HASH = "LEITOR_HASH_SENHA"
ARQUIVO_HASH = "senha_mestra.hash"

ALGORITMO = "pbkdf2_sha256"
ITERACOES = 600_000
TAMANHO_MINIMO = 10
# Sessão de administrador: termina após este tempo sem alterar nada.
TEMPO_SESSAO = 15 * 60
# Senha errada várias vezes seguidas: espera antes de tentar de novo.
MAX_TENTATIVAS = 5
BLOQUEIO = 60


def gerar_hash(senha: str, iteracoes: int = ITERACOES, sal: Optional[bytes] = None) -> str:
    sal = sal or secrets.token_bytes(16)
    resumo = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, iteracoes)
    return f"{ALGORITMO}${iteracoes}${sal.hex()}${resumo.hex()}"


def conferir(senha: str, guardado: str) -> bool:
    try:
        algoritmo, iteracoes, sal, resumo = guardado.split("$")
        if algoritmo != ALGORITMO:
            return False
        calculado = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(sal), int(iteracoes))
        return hmac.compare_digest(calculado.hex(), resumo)
    except (ValueError, AttributeError):
        return False


def hash_valido(valor: str) -> bool:
    """Formato pbkdf2_sha256$iterações$sal$resumo (uma senha em texto não passa)."""
    return re.fullmatch(rf"{ALGORITMO}\$\d+\$[0-9a-f]+\$[0-9a-f]{{64}}", valor or "") is not None


def hash_configurado() -> str:
    """Hash da senha mestra: o embutido, no .exe; a variável de ambiente, em desenvolvimento. "" sem hash válido."""
    if getattr(sys, "frozen", False):
        origem = ARQUIVO_HASH
        try:
            with open(os.path.join(getattr(sys, "_MEIPASS", ""), ARQUIVO_HASH), "r", encoding="utf-8") as f:
                valor = f.read().strip()
        except OSError:
            valor = ""
    else:
        origem = VARIAVEL_HASH
        valor = os.environ.get(VARIAVEL_HASH, "").strip()
    if valor and not hash_valido(valor):
        logging.error(f"✗ {origem} não tem um hash válido: edição bloqueada. Gere com python3 -m shared.painel.acesso.")
        return ""
    return valor


class Sessao:
    """Quem está no painel agora: operador (só leitura) ou administrador."""

    def __init__(
        self,
        hash_senha: Optional[str] = None,
        duracao: float = TEMPO_SESSAO,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self.hash_senha = hash_configurado() if hash_senha is None else hash_senha
        self.duracao = duracao
        self._relogio = relogio
        self._lock = threading.Lock()
        self._ultimo_uso: Optional[float] = None
        self._erros = 0
        self._bloqueado_ate = 0.0

    @property
    def definida(self) -> bool:
        return bool(self.hash_senha)

    def entrar(self, senha: str) -> Dict[str, Any]:
        with self._lock:
            agora = self._relogio()
            if not self.definida:
                logging.error("✗ Login de administrador recusado: este build não tem senha mestra definida.")
                return {"ok": False, "mensagem": "Este leitor.exe foi gerado sem senha mestra. "
                                                 "A edição fica bloqueada até um build com a senha."}
            if agora < self._bloqueado_ate:
                espera = int(self._bloqueado_ate - agora) + 1
                logging.warning(f"✗ Login de administrador bloqueado por mais {espera}s (tentativas erradas).")
                return {"ok": False, "mensagem": f"Muitas tentativas erradas. Tente de novo em {espera}s."}
            if not conferir(senha, self.hash_senha):
                self._erros += 1
                logging.warning(f"✗ Login de administrador: senha incorreta ({self._erros}/{MAX_TENTATIVAS}).")
                if self._erros >= MAX_TENTATIVAS:
                    self._erros = 0
                    self._bloqueado_ate = agora + BLOQUEIO
                    return {"ok": False, "mensagem": f"Senha incorreta. Novas tentativas só daqui a {BLOQUEIO}s."}
                return {"ok": False, "mensagem": "Senha incorreta."}
            self._erros = 0
            self._ultimo_uso = agora
            logging.info("✓ Administrador entrou no painel (configuração liberada para edição).")
            return {"ok": True}

    def sair(self, motivo: str = "saiu") -> None:
        with self._lock:
            if self._ultimo_uso is None:
                return
            self._ultimo_uso = None
        logging.info(f"Administrador {motivo}: configuração bloqueada para edição.")

    def ativa(self) -> bool:
        with self._lock:
            if self._ultimo_uso is None:
                return False
            if self._relogio() - self._ultimo_uso <= self.duracao:
                return True
            self._ultimo_uso = None
        logging.info(f"Sessão de administrador encerrada após {int(self.duracao // 60)} min sem uso.")
        return False

    def renovar(self) -> bool:
        """Chamado a cada alteração liberada: conta o tempo de sessão do zero."""
        if not self.ativa():
            return False
        with self._lock:
            self._ultimo_uso = self._relogio()
        return True


def main() -> int:
    """Pede a senha duas vezes e mostra a linha da variável de ambiente (só o hash)."""
    import getpass

    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    senha = getpass.getpass("Nova senha mestra: ")
    if len(senha) < TAMANHO_MINIMO:
        logging.error(f"✗ Use ao menos {TAMANHO_MINIMO} caracteres (recomendado: 14 ou mais).")
        return 1
    if getpass.getpass("Repita a senha: ") != senha:
        logging.error("✗ As senhas não conferem. Nada foi gerado.")
        return 1
    logging.info("✓ Ponha esta linha no ~/.bashrc, abra um terminal novo e recompile o leitor.exe:")
    sys.stdout.write(f"export {VARIAVEL_HASH}='{gerar_hash(senha)}'\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

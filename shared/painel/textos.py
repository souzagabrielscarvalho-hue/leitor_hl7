"""
Frases do painel em linguagem de quem opera a máquina: o que está acontecendo e
o que fazer. Sem Qt, para testar sem abrir janela.
"""

from typing import Any, Dict


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def _como_conferir(m: Dict[str, Any]) -> str:
    """O que olhar quando a máquina não conecta, conforme o tipo de conexão."""
    conexao = m.get("conexao") or ""
    if conexao.startswith("TCP"):
        return (f"Confira se ela está ligada, com o cabo de rede, e se envia para a porta "
                f"{conexao.replace('TCP', '').strip()} deste computador.")
    return f"Confira se ela está ligada e se o cabo está na porta {conexao.split(' · ')[0]}."


# Ação pedida no painel, enquanto roda: (frase, etiqueta de estado).
EM_CURSO = {
    "iniciar": ("Iniciando a {}…", "Iniciando"),
    "parar": ("Parando a {}…", "Parando"),
    "reiniciar": ("Reiniciando a {}…", "Reiniciando"),
}


def em_curso(m: Dict[str, Any], acao: str) -> Dict[str, str]:
    """Frase enquanto a ação roda: no reinício a máquina passa por "parada", e isso não é um problema a mostrar."""
    return {"estado": "aviso", "titulo": EM_CURSO[acao][0].format(m["titulo"]), "ajuda": "Aguarde alguns segundos.",
            "acao": "", "botao": ""}


def situacao(m: Dict[str, Any]) -> Dict[str, str]:
    """
    Frase principal da aba Status: {"estado", "titulo", "ajuda", "acao", "botao"}.
    "estado" é a cor (ok, aviso, erro); "acao" é "", "iniciar", "reiniciar", "configurar" ou "log".
    """
    def r(estado: str, titulo: str, ajuda: str = "", acao: str = "", botao: str = "") -> Dict[str, str]:
        return {"estado": estado, "titulo": titulo, "ajuda": ajuda, "acao": acao, "botao": botao}

    nome, estado = m["titulo"], m["estado"]
    h = m.get("health") or {}
    if estado == "parada":
        if not m.get("configurada"):
            return r("aviso", f"A {nome} ainda não foi configurada.",
                     "Preencha a conexão e salve para poder iniciar.", "configurar", "Configurar")
        if not m.get("pronta"):
            return r("erro", f"A {nome} está parada e a configuração precisa de ajuste.",
                     m.get("motivo") or "", "configurar", "Abrir configuração")
        return r("erro", f"A {nome} está parada e não recebe resultados.",
                 m.get("mensagem") or "Inicie para voltar a receber.", "iniciar", "Iniciar")
    if estado == "iniciando":
        return r("aviso", f"A {nome} está iniciando…", "Aguarde alguns segundos.")
    if estado == "sem_resposta":
        return r("erro", f"O leitor da {nome} não está respondendo.",
                 "Reinicie. Se continuar assim, veja o motivo na aba Log.", "reiniciar", "Reiniciar")
    if h.get("port_open") is False:
        return r("erro", f"O leitor está aberto, mas a {nome} não está conectada.", _como_conferir(m))
    ultimo = h.get("last_webhook_status") or -1
    if h.get("errors_consecutive") or (ultimo > 0 and not 200 <= ultimo < 300):
        return r("erro", "A máquina está conectada, mas o último envio ao Vida Exame falhou.",
                 "Confira a internet deste computador. O motivo está na aba Log.", "log", "Ver log")
    pendentes = m.get("pendentes") or 0
    if pendentes:
        return r("aviso", f"{_plural(pendentes, 'resultado aguardando', 'resultados aguardando')} envio.",
                 "A máquina está conectada e o envio é automático.")
    enviados = h.get("files_sent_today") or 0
    return r("ok", f"Tudo certo com a {nome}.",
             f"{_plural(enviados, 'resultado enviado', 'resultados enviados')} hoje." if enviados
             else "Conectada. Nenhum resultado enviado hoje ainda.")

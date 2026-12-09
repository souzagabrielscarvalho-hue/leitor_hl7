"""
Ping do painel: testa a conexão da máquina com a unidade (franchise_credential_id do config).

1. consultar(): procura uma etiqueta na consulta centralizada do lab-apoio (`GET /interfacing/tag`) e devolve o
   paciente e os exames pendentes por interfaceamento, cada um com os atributos (código, nome e unidade). Só lê:
   confirma a unidade e a rota sem gravar nada.
2. enviar(): simula o envio de um exame pela máquina. Monta um exame teste no mesmo formato que o leitor da máquina manda (etiqueta, exame e um item com valor) e envia
para a rota da própria máquina no lab-apoio (o `webhook_url` do config, com o `franchise_credential_id`). Não
existe rota de ping: o lab-apoio trata como um envio comum, grava o resultado na etiqueta (se ela tiver o exame) e
registra a tentativa da máquina na Atividade de integração, como todos os envios.
"""

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlsplit, urlunsplit

import requests

from shared.base_analisador import _recusa_em_resposta_ok

TIMEOUT = 30

# Tela do Vida Exame onde o envio aparece (tentativa da máquina, como os envios de verdade).
DESTINO_NO_SISTEMA = "/laboratory/integration-activity (Laboratório Interno > Atividade de integração)"

VALOR_PADRAO = "1"

ROTA_CONSULTA = "/interfacing/tag"


@dataclass(frozen=True)
class Formato:
    """Como cada máquina manda o exame: campos da tela (com padrões) e montagem do corpo do POST."""
    montar: Callable[[str, str, str, str, str, Dict[str, Any]], Dict[str, Any]]
    usa_exame: bool = True
    exame_padrao: str = ""
    item_padrao: str = ""
    rotulo_item: str = "Item"
    dica_item: str = ""
    # O que um atributo escolhido na consulta preenche: o código do Vida só serve onde a máquina manda esse código
    # (CA-150, URIT-8021A e PKL); nas demais, o campo é o nome do item na máquina, e o lab-apoio faz o de-para.
    exame_da_consulta: bool = False
    item_da_consulta: bool = False


def _hemograma(unidade: str, etiqueta: str, exame: str, item: str, valor: str, _v: Dict[str, Any]) -> Dict[str, Any]:
    # BH5100, URIT-5160 e MEK7300 (v2): um campo por item do hemograma, como o leitor da máquina monta.
    return {"franchise_credential_id": unidade, "FileName": etiqueta, "ExamCode": exame or "HEMO", item: valor}


def _coagmaster(unidade: str, etiqueta: str, exame: str, item: str, valor: str, _v: Dict[str, Any]) -> Dict[str, Any]:
    # O lab-apoio escolhe os procedimentos pelo ExamType (teste impresso pela máquina): KPTT sai do TTPA.
    exame = exame or "COAGU"
    tipo = "TTPA" if exame.upper() == "KPTT" else "TP"
    return {"franchise_credential_id": unidade, "FileName": etiqueta, "ExamCode": exame, "ExamType": tipo,
            "Status": "SUCCESS", item: valor}


def _vidas(unidade: str, etiqueta: str, exame: str, item: str, valor: str, _v: Dict[str, Any]) -> Dict[str, Any]:
    return {"franchise_credential_id": unidade, "FileName": etiqueta, "ExamCode": exame or "QUIM", item: valor}


def _por_codigo(unidade: str, etiqueta: str, _exame: str, item: str, valor: str, _v: Dict[str, Any]) -> Dict[str, Any]:
    # CA-150 e URIT-8021A: o item vai pelo código configurado no analisador (OBX.4); o lab-apoio acha o exame.
    return {"franchise_credential_id": unidade, "tag_id": etiqueta,
            "results": [{"code": item, "value": valor, "unit": ""}]}


def _pkl(unidade: str, etiqueta: str, exame: str, item: str, valor: str, v: Dict[str, Any]) -> Dict[str, Any]:
    corpo: Dict[str, Any] = {"franchise_credential_id": unidade, "tag_id": etiqueta,
                             "results": [{"exam_code": exame, "test": item, "value": valor}]}
    pkl_id = str(v.get("pkl_machine_id") or "").strip()
    if pkl_id:
        corpo["pkl_machine_id"] = pkl_id
    return corpo


_HEMO = Formato(_hemograma, exame_padrao="HEMO", item_padrao="WBC",
                dica_item="Campo do hemograma (ex.: WBC, HGB, PLT)")
_CODIGO = Formato(_por_codigo, usa_exame=False, rotulo_item="Código do item",
                  dica_item="Código do item no analisador (ex.: GLU)", item_da_consulta=True)

FORMATOS: Dict[str, Formato] = {
    "bh5100": _HEMO,
    "urit5160": _HEMO,
    "mek7300": _HEMO,
    "ca150": _CODIGO,
    "urit8021": _CODIGO,
    "coagmaster": Formato(_coagmaster, exame_padrao="COAGU", item_padrao="TimeValue", rotulo_item="Campo",
                          dica_item="TimeValue, Percentage ou INR"),
    "vidas1600": Formato(_vidas, exame_padrao="QUIM", item_padrao="Gli", rotulo_item="Teste",
                         dica_item="Nome do teste na máquina (ex.: Gli, Crea)"),
    "pkl": Formato(_pkl, rotulo_item="Teste", dica_item="Item do exame (ex.: GLI)", exame_da_consulta=True,
                   item_da_consulta=True),
}


def formato(maquina_id: str) -> Optional[Formato]:
    return FORMATOS.get(maquina_id)


def url_envio(valores: Dict[str, Any]) -> str:
    """webhook_url da máquina com o franchise_credential_id, como a base monta o WEBHOOK_URL."""
    bruto = str(valores.get("webhook_url") or "").strip()
    try:
        return bruto.format(franchise_credential_id=str(valores.get("franchise_credential_id") or "").strip())
    except (KeyError, IndexError, ValueError):
        return bruto


def url_consulta(valores: Dict[str, Any]) -> str:
    """
    Rota da consulta centralizada, com o franchise_credential_id. Vale o consult_url quando ele já é essa rota
    (CA-150 e URIT-8021A); nas demais máquinas (o consult_url da PKL é a rota própria dela), sai do webhook_url:
    mesmo endereço, com o caminho até /integration/ trocado por /interfacing/tag. "" se não der para montar.
    """
    unidade = str(valores.get("franchise_credential_id") or "").strip()
    for chave in ("consult_url", "webhook_url"):
        bruto = str(valores.get(chave) or "").strip()
        if not bruto.startswith(("http://", "https://")):
            continue
        partes = urlsplit(bruto)
        caminho = partes.path.rstrip("/")
        if chave == "consult_url" and caminho.endswith(ROTA_CONSULTA):
            base = caminho[: -len(ROTA_CONSULTA)]
        elif chave == "webhook_url" and "/integration/" in caminho + "/":
            base = caminho[: (caminho + "/").index("/integration/")]
        else:
            continue
        return urlunsplit((partes.scheme, partes.netloc, base + ROTA_CONSULTA,
                           f"franchise_credential_id={unidade}", ""))
    return ""


def consultar(valores: Dict[str, Any], etiqueta: str) -> Dict[str, Any]:
    """
    Procura a etiqueta na consulta centralizada e devolve {"ok", "mensagem", "dados", "url", "status"}.
    "dados" traz tag_id, patient e exams (com attributes), como o lab-apoio responde. Só lê: nada é gravado.
    404 (etiqueta sem procedimento) não é falha de conexão: a unidade e a rota responderam.
    """
    etiqueta = str(etiqueta or "").strip()
    url = url_consulta(valores)
    rotulo = f"Ping (consulta), etiqueta {etiqueta or '(vazia)'}"
    if not str(valores.get("franchise_credential_id") or "").strip():
        return {**_falha(rotulo, "Preencha o franchise_credential_id na configuração da máquina.", url,
                         log="franchise_credential_id vazio no config."), "status": None}
    if not url:
        return {**_falha(rotulo, "Não foi possível montar a rota de consulta a partir do config "
                                 "(consult_url ou webhook_url).", url, log="sem rota de consulta."), "status": None}
    if not etiqueta:
        return {**_falha(rotulo, "Informe a etiqueta.", url, log="sem etiqueta."), "status": None}

    logging.info(f"{rotulo}: consultando {url.split('?', 1)[0]}")
    try:
        resp = requests.get(url, params={"tag_id": etiqueta}, headers={"Accept": "application/json"},
                            timeout=TIMEOUT)
    except requests.RequestException as e:
        return {**_falha(rotulo, f"Sem conexão com o lab-apoio: {type(e).__name__}.", url,
                         log=f"sem conexão com o lab-apoio ({type(e).__name__}: {e})."), "status": None}

    mensagem = _mensagem_da_resposta(resp)
    if resp.status_code == 404:
        logging.info(f"{rotulo}: unidade e rota responderam, mas a etiqueta não tem procedimento. {mensagem}")
        return {"ok": False, "mensagem": mensagem or "Nenhum procedimento encontrado com a etiqueta informada.",
                "dados": None, "url": url, "corpo": None, "status": 404}
    if resp.status_code != 200:
        return {**_falha(rotulo, f"O lab-apoio respondeu {resp.status_code}: {mensagem or 'sem detalhe'}", url,
                         log=f"status {resp.status_code}: {mensagem}"), "status": resp.status_code}
    try:
        dados = resp.json().get("data")
    except (ValueError, AttributeError):
        dados = None
    if not isinstance(dados, dict):
        return {**_falha(rotulo, "O lab-apoio respondeu 200 sem os dados da etiqueta.", url,
                         log=f"200 sem data: {resp.text[:300]}"), "status": 200}
    exames = dados.get("exams") or []
    logging.info(f"✓ {rotulo}: {len(exames)} exame(s) por interfaceamento. {mensagem}".rstrip())
    return {"ok": True, "mensagem": mensagem or "Etiqueta encontrada.", "dados": dados, "url": url, "corpo": None,
            "status": 200}


def descrever_consulta(dados: Optional[Dict[str, Any]]) -> List[str]:
    """Linhas legíveis da consulta: paciente e, por exame, os atributos (código, nome e unidade)."""
    if not dados:
        return []
    linhas: List[str] = []
    paciente = dados.get("patient") or {}
    partes = [str(paciente.get("name") or "").strip()]
    if paciente.get("age") is not None:
        partes.append(f"{paciente['age']} anos")
    if paciente.get("gender"):
        partes.append(str(paciente["gender"]))
    partes = [p for p in partes if p]
    if partes:
        linhas.append("Paciente: " + ", ".join(partes))
    exames = dados.get("exams") or []
    if not exames:
        linhas.append("Nenhum exame pendente por interfaceamento nesta etiqueta.")
    for ex in exames:
        cab = f"{ex.get('exam_code') or '?'} - {ex.get('exam_name') or ''}".rstrip(" -")
        extras = [str(ex["status"])] if ex.get("status") else []
        if ex.get("materials"):
            extras.append(", ".join(str(m) for m in ex["materials"]))
        linhas.append(cab + (f" ({'; '.join(extras)})" if extras else ""))
        for at in ex.get("attributes") or []:
            unidade = f" [{at['unit']}]" if at.get("unit") else ""
            linhas.append(f"    {at.get('code') or '?'}: {at.get('name') or ''}{unidade}".rstrip())
    return linhas


def montar(maquina_id: str, valores: Dict[str, Any], etiqueta: str, exame: str = "", item: str = "",
           valor: str = "") -> Dict[str, Any]:
    """Corpo do exame teste no formato da máquina (KeyError se a máquina não tiver formato)."""
    f = FORMATOS[maquina_id]
    unidade = str(valores.get("franchise_credential_id") or "").strip()
    return f.montar(unidade, etiqueta, exame or f.exame_padrao, item or f.item_padrao,
                    valor or VALOR_PADRAO, valores)


def _mensagem_da_resposta(resp: requests.Response) -> str:
    try:
        corpo = resp.json()
    except ValueError:
        return resp.text[:300].strip()
    if isinstance(corpo, dict):
        erros = corpo.get("errors")
        if isinstance(erros, dict) and erros:
            return "; ".join(str(v[0] if isinstance(v, list) and v else v) for v in erros.values())
        return str(corpo.get("message") or "")
    return ""


def _falha(rotulo: str, mensagem: str, url: str, corpo: Optional[Dict[str, Any]] = None,
           log: str = "") -> Dict[str, Any]:
    logging.error(f"✗ {rotulo}: {log or mensagem}")
    return {"ok": False, "mensagem": mensagem, "dados": None, "url": url, "corpo": corpo}


def enviar(maquina_id: str, valores: Dict[str, Any], etiqueta: str, exame: str = "", item: str = "",
           valor: str = "") -> Dict[str, Any]:
    """
    Envia o exame teste pela rota da máquina e devolve {"ok", "mensagem", "dados", "url", "corpo"}.
    "ok" só quando o lab-apoio aceitou e gravou, como no envio de verdade (200 com "data" vazio é recusa).
    """
    etiqueta, exame, item, valor = (str(x or "").strip() for x in (etiqueta, exame, item, valor))
    f = formato(maquina_id)
    url = url_envio(valores)
    rotulo = f"Ping ({maquina_id}), etiqueta {etiqueta or '(vazia)'}"

    if f is None:
        return _falha(rotulo, f"A máquina {maquina_id} não tem formato de exame teste.", url)
    if not str(valores.get("franchise_credential_id") or "").strip():
        return _falha(rotulo, "Preencha o franchise_credential_id na configuração da máquina.", url,
                      log="franchise_credential_id vazio no config.")
    if not url.startswith(("http://", "https://")):
        return _falha(rotulo, "O webhook_url da configuração não é uma URL do lab-apoio.", url,
                      log=f"webhook_url inválido: {url!r}.")
    if not etiqueta:
        return _falha(rotulo, "Informe a etiqueta do exame teste.", url, log="sem etiqueta.")
    if f.usa_exame and not (exame or f.exame_padrao):
        return _falha(rotulo, "Informe o código do exame.", url, log="sem código do exame.")
    if not (item or f.item_padrao):
        return _falha(rotulo, f"Informe o {f.rotulo_item.lower()}.", url, log=f"sem {f.rotulo_item.lower()}.")

    corpo = montar(maquina_id, valores, etiqueta, exame, item, valor)
    enviado = {k: v for k, v in corpo.items() if k != "franchise_credential_id"}
    logging.info(f"{rotulo}: enviando exame teste para {url.split('?', 1)[0]}: {enviado}")
    try:
        resp = requests.post(url, json=corpo, headers={"Accept": "application/json"}, timeout=TIMEOUT)
    except requests.RequestException as e:
        return _falha(rotulo, f"Sem conexão com o lab-apoio: {type(e).__name__}.", url, corpo,
                      log=f"sem conexão com o lab-apoio ({type(e).__name__}: {e}).")

    mensagem = _mensagem_da_resposta(resp)
    if resp.status_code not in (200, 201):
        return _falha(rotulo, f"O lab-apoio respondeu {resp.status_code}: {mensagem or 'sem detalhe'}", url, corpo,
                      log=f"status {resp.status_code}: {mensagem}")
    recusa = _recusa_em_resposta_ok(resp)
    if recusa is not None:
        return _falha(rotulo, f"O lab-apoio recebeu, mas não gravou: {recusa}", url, corpo,
                      log=f"status {resp.status_code}, mas nenhum resultado foi gravado. Resposta: {recusa}")

    try:
        dados = resp.json().get("data")
    except (ValueError, AttributeError):
        dados = None
    logging.info(f"✓ {rotulo}: exame teste aceito pelo lab-apoio (status {resp.status_code}). {mensagem}".rstrip())
    return {"ok": True, "mensagem": mensagem or "Exame teste aceito pelo lab-apoio.", "dados": dados, "url": url,
            "corpo": corpo}


def descrever(r: Dict[str, Any]) -> List[str]:
    """Linhas de detalhe do resultado: o que foi enviado, para qual rota e onde conferir."""
    linhas: List[str] = []
    corpo = r.get("corpo") or {}
    enviado = {k: v for k, v in corpo.items() if k != "franchise_credential_id"}
    if enviado:
        linhas.append(f"Enviado: {enviado}")
    if r.get("url"):
        linhas.append(f"Rota: {str(r['url']).split('?', 1)[0]}")
    if corpo:
        linhas.append(f"Confira a tentativa em {DESTINO_NO_SISTEMA}.")
    return linhas

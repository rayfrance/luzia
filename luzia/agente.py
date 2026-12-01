"""O modelo da Luzia é o do agente da sessão (provedor `agente`, padrão desde 0.5.0).

A Luzia é um plugin de harness: o modelo da sessão já está pago e já vê os dados. Em vez de chamar uma API com uma
chave, o Python prepara o pedido num arquivo (`instrucoes` + `pedido` + as chaves que a resposta deve ter), o agente
gera o JSON (de preferência num subagente) e roda `lz.py cli responder <id> --arquivo <resposta>`. A CLI valida a
resposta e reexecuta o comando que pediu (`rodar`), agora com a resposta disponível.

Uma operação pode chamar o modelo mais de uma vez (a triagem e, depois, as metas curtas). Por isso cada execução tem
uma **cadeia**: as respostas já dadas ficam guardadas pela ordem da chamada, e a reexecução consome cada uma no mesmo
ponto; a primeira chamada sem resposta vira um novo pedido. Uma resposta só é reaproveitada se o esquema for o mesmo.

Pastas: `<dados>/agente/<cadeia>/<id>.json` (pedidos) e `<dados>/agente/<cadeia>/respostas.json`. Vencem em 24 h.
"""

from __future__ import annotations

import contextvars
import json
import re
import secrets
import shutil
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import arquivos

VALIDADE_S = 24 * 3600
FORMATO = ('Responda só com o JSON pedido no fim do pedido, sem markdown e sem texto antes ou depois. Use só as '
           'evidências do pedido, em português do Brasil.')


class AguardaAgente(BaseException):
    """O modelo do agente ainda não respondeu este pedido. Herda de BaseException de propósito: atravessa os
    `except Exception` que transformam falhas de API em mensagem e chega até a CLI, que mostra o pedido ao agente."""

    def __init__(self, pedido: dict):
        super().__init__(pedido['id'])
        self.pedido = pedido


_CADEIA: contextvars.ContextVar[dict | None] = contextvars.ContextVar('luzia_cadeia', default=None)
_RETOMAR: contextvars.ContextVar[list | None] = contextvars.ContextVar('luzia_retomar', default=None)
_ORIGEM: contextvars.ContextVar[str] = contextvars.ContextVar('luzia_origem', default='chat')


def pasta() -> Path:
    return arquivos.PRIVATE / 'agente'


def chaves_do_esquema(schema: str) -> list[str]:
    """As chaves de primeiro nível do JSON pedido (as linhas `  "chave":` com dois espaços nos esquemas do planner)."""
    return list(dict.fromkeys(re.findall(r'(?m)^  "([A-Za-z_0-9]+)":', schema or '')))


@contextmanager
def retomando(argv: list[str]):
    """Diz qual comando da CLI retoma a operação (quando não é o próprio comando que está rodando: o painel, ou um
    pedido já aberto que deve ser retomado por `pedido ajustar <id>` em vez de abrir outro)."""
    tok = _RETOMAR.set(list(argv))
    try:
        yield
    finally:
        _RETOMAR.reset(tok)


@contextmanager
def execucao(argv: list[str], origem: str = 'chat'):
    """Uma execução nova (um comando da CLI ou uma ação do painel): cadeia limpa e o comando que a retoma. Desfeita
    no fim, para a próxima execução no mesmo processo (testes, servidor) não herdar respostas nem o comando."""
    t1 = _CADEIA.set(None)
    t2 = _RETOMAR.set(list(argv))
    t3 = _ORIGEM.set(origem)
    try:
        yield
    finally:
        _CADEIA.reset(t1)
        _RETOMAR.reset(t2)
        _ORIGEM.reset(t3)


def _limpar_vencidos() -> None:
    base = pasta()
    if not base.exists():
        return
    agora = time.time()
    for cad in base.iterdir():
        try:
            if cad.is_dir() and agora - cad.stat().st_mtime > VALIDADE_S:
                shutil.rmtree(cad, ignore_errors=True)
        except OSError:
            continue


def _cadeia() -> dict:
    cad = _CADEIA.get()
    if cad is None:
        cad = {'id': secrets.token_hex(4), 'respostas': {}, 'seq': 0}
        _CADEIA.set(cad)
    return cad


def obter(system: str, prompt: str, rotulo: str, schema: str) -> dict:
    """A resposta do agente para esta chamada (`{'json': ..., 'modelo': ...}`) ou um pedido novo (AguardaAgente)."""
    cad = _cadeia()
    chave = f"#{cad['seq']}"
    cad['seq'] += 1
    chaves = chaves_do_esquema(schema)
    resp = cad['respostas'].get(chave)
    if resp and resp.get('chaves') == chaves:
        return resp
    _limpar_vencidos()
    pid = secrets.token_hex(3)
    dirc = pasta() / cad['id']
    dirc.mkdir(parents=True, exist_ok=True)
    pedido = {
        'id': pid, 'cadeia': cad['id'], 'chave': chave, 'rotulo': rotulo,
        'criado_em': datetime.now().isoformat(timespec='seconds'),
        'formato': FORMATO, 'instrucoes': system, 'pedido': prompt, 'chaves': chaves,
        'rodar': _RETOMAR.get() or [], 'origem': _ORIGEM.get(),
        'arquivo': str(dirc / f'{pid}.json'), 'resposta': str(dirc / f'{pid}.resposta.json'),
    }
    arquivos.gravar_json(Path(pedido['arquivo']), pedido)
    raise AguardaAgente(pedido)


def ler_pedido(pid: str) -> dict | None:
    base = pasta()
    if not pid or not re.fullmatch(r'[0-9a-f]{6}', pid) or not base.exists():
        return None
    for f in base.glob(f'*/{pid}.json'):
        try:
            return json.loads(f.read_text(encoding='utf-8'))
        except Exception:
            return None
    return None


def pendentes() -> list[dict]:
    """Pedidos ainda sem resposta e dentro da validade, do mais antigo ao mais novo."""
    base = pasta()
    if not base.exists():
        return []
    agora, out = time.time(), []
    for f in sorted(base.glob('*/*.json'), key=lambda x: x.stat().st_mtime):
        if f.name.endswith('.resposta.json') or f.name == 'respostas.json' or agora - f.stat().st_mtime > VALIDADE_S:
            continue
        try:
            p = json.loads(f.read_text(encoding='utf-8'))
        except Exception:
            continue
        if not p.get('respondido_em'):
            out.append(p)
    return out


def responder(pid: str, arquivo: str, modelo_nome: str = '') -> tuple[dict | None, list[str]]:
    """Valida a resposta do agente e a guarda na cadeia. Devolve (pedido, erros); sem erros, a CLI reexecuta `rodar`."""
    from .modelo import extrair_json

    pedido = ler_pedido(pid)
    if pedido is None:
        return None, [f'o pedido {pid} não existe ou venceu (validade de 24 h); rode o comando de novo']
    caminho = Path(arquivo or pedido['resposta'])
    if not caminho.is_file():
        return pedido, [f'não achei a resposta em {caminho}']
    try:
        dados = extrair_json(caminho.read_text(encoding='utf-8'))
    except Exception:
        return pedido, ['a resposta não é um JSON válido: responda só com o JSON, sem markdown nem texto em volta']
    if not isinstance(dados, dict):
        return pedido, ['a resposta precisa ser um objeto JSON ({...})']
    faltam = [c for c in pedido.get('chaves', []) if c not in dados]
    if faltam:
        return pedido, [f"faltam as chaves {', '.join(faltam)} no JSON; siga o formato do fim do pedido"]
    dirc = Path(pedido['arquivo']).parent
    respostas_f = dirc / 'respostas.json'
    respostas = arquivos.ler_json(respostas_f, {}) if respostas_f.exists() else {}
    respostas[pedido['chave']] = {'json': dados, 'modelo': (modelo_nome or 'sessao').strip()[:60],
                                  'chaves': pedido.get('chaves', [])}
    arquivos.gravar_json(respostas_f, respostas)
    pedido['respondido_em'] = datetime.now().isoformat(timespec='seconds')
    arquivos.gravar_json(Path(pedido['arquivo']), pedido)
    return pedido, []


@contextmanager
def na_cadeia(pedido: dict):
    """Reexecução: a cadeia do pedido volta ativa, com as respostas já dadas, e o mesmo comando para retomar."""
    respostas_f = Path(pedido['arquivo']).parent / 'respostas.json'
    respostas = arquivos.ler_json(respostas_f, {}) if respostas_f.exists() else {}
    t1 = _CADEIA.set({'id': pedido['cadeia'], 'respostas': respostas, 'seq': 0})
    t2 = _RETOMAR.set(list(pedido.get('rodar') or []))
    try:
        yield
    finally:
        _CADEIA.reset(t1)
        _RETOMAR.reset(t2)


def marcar_anunciado(pid: str) -> None:
    """O hook já avisou o agente deste pedido do painel: não avisa de novo a cada mensagem."""
    p = ler_pedido(pid)
    if p and not p.get('anunciado_em'):
        p['anunciado_em'] = datetime.now().isoformat(timespec='seconds')
        arquivos.gravar_json(Path(p['arquivo']), p)

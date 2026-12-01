"""Painel e hook no modo agente: o que precisa do modelo vira pedido ao agente, anunciado uma vez."""
from __future__ import annotations

import json

from luzia import agente, jogo, pipeline, server
import pytest

DDD = 'Domain-Driven Design (DDD)'


@pytest.fixture
def api(servidor):
    plan = pipeline.load_state()['plano']
    jogo.sincronizar(plan)
    servidor.entrar()
    return lambda method, path, body=None: servidor.pedir(method, path, body)[:2]


def _modo_agente(privado):
    (privado / 'modelo.json').write_text(
        json.dumps({'provedor': 'agente', 'modelo': 'sessao', 'base_url': ''}), encoding='utf-8')


def test_acender_no_modo_agente_vira_pedido_do_painel(api, privado):
    _modo_agente(privado)
    c, r = api('POST', '/api/acender', {'prisma': DDD})
    assert c == 200 and r['aguardando_agente'] is True and r['pedido']
    assert 'agente' in r['mensagem']
    pend = agente.pendentes()
    assert len(pend) == 1
    assert pend[0]['origem'] == 'painel' and pend[0]['rodar'] == ['trecho', DDD]
    assert server.estado()['pendentes_agente'] == 1


def test_hook_anuncia_o_pedido_uma_vez(api, privado, capsys):
    from luzia import observer
    _modo_agente(privado)
    api('POST', '/api/acender', {'prisma': DDD})
    pid = agente.pendentes()[0]['id']
    cfg = json.loads((privado / 'observer.json').read_text(encoding='utf-8'))
    evento = {'session_id': 's-ag', 'prompt': 'oi', 'cwd': cfg['autorizados'][0]}
    capsys.readouterr()
    observer.ao_enviar_prompt(evento, cfg)
    ctx = json.loads(capsys.readouterr().out)['hookSpecificOutput']['additionalContext']
    assert 'Luzia · pedido ao modelo' in ctx and pid in ctx and 'pendentes' in ctx
    observer.ao_enviar_prompt(evento, cfg)
    assert 'pedido ao modelo' not in capsys.readouterr().out

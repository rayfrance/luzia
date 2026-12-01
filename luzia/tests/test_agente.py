"""Modo agente (0.5.0): o modelo é o do agente da sessão. O Python prepara o pedido, o agente gera o JSON e a CLI
valida e reexecuta o comando que pediu. Sem chave e sem chamada de API."""

from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from luzia import agente, cli, modelo, pipeline, planner


def _agente_ligado(privado: Path) -> None:
    (privado / 'modelo.json').write_text(json.dumps({'provedor': 'agente', 'modelo': 'sessao', 'base_url': ''}),
                                         encoding='utf-8')


def rodar(monkeypatch, *argv: str) -> str:
    monkeypatch.setattr(sys, 'argv', ['luzia', *argv])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.main()
    return buf.getvalue()


def campo(saida: str, nome: str) -> str:
    return next(l.split('=', 1)[1] for l in saida.splitlines() if l.startswith(f'{nome}='))


def _responder(monkeypatch, saida: str, dados: dict) -> str:
    """O papel do agente: lê o pedido, grava o JSON e roda `responder`."""
    pid, resposta = campo(saida, 'LUZIA_AGENTE'), campo(saida, 'LUZIA_AGENTE_RESPOSTA')
    pedido = json.loads(Path(campo(saida, 'LUZIA_AGENTE_PEDIDO')).read_text(encoding='utf-8'))
    assert pedido['instrucoes'] == planner.SYSTEM and pedido['formato'] and pedido['pedido']
    Path(resposta).write_text(json.dumps(dados, ensure_ascii=False), encoding='utf-8')
    return rodar(monkeypatch, 'responder', pid, '--arquivo', resposta, '--modelo', 'claude-opus-5-5')


def _acoes(prefixo: str, n: int = 3) -> list[dict]:
    return [{'titulo': f'{prefixo} {i}', 'tipo': 'praticar', 'duracao_min': 20, 'porque': 'x', 'palavras': [f'{prefixo}{i}'],
             'prompt': 'p', 'guia': ['a']} for i in range(n)]


def test_instalacao_nova_usa_o_agente_e_nao_pede_chave(privado):
    (privado / 'modelo.json').unlink()
    s = modelo.status()
    assert s['provedor'] == 'agente' and s['chave_configurada'] and s['sdk_instalado'] and modelo.pronto()
    with pytest.raises(RuntimeError, match='modelo é o da sua sessão'):
        modelo.chamar('p', 's', rapido=True)


def test_pedido_vira_arquivo_e_resposta_invalida_e_recusada(privado):
    _agente_ligado(privado)
    with agente.execucao(['trecho', 'X']):
        with pytest.raises(agente.AguardaAgente) as e:
            pipeline.run_plan({'a': 1}, 0.0, label='cmd-trecho', schema=planner.TRECHO_SCHEMA, save_current_state=False)
    p = e.value.pedido
    assert p['chaves'] == ['acoes'] and p['rodar'] == ['trecho', 'X'] and Path(p['arquivo']).is_file()
    Path(p['resposta']).write_text('isto não é json', encoding='utf-8')
    assert 'não é um JSON válido' in agente.responder(p['id'], p['resposta'])[1][0]
    Path(p['resposta']).write_text('{"outra": 1}', encoding='utf-8')
    assert 'faltam as chaves acoes' in agente.responder(p['id'], p['resposta'])[1][0]
    assert agente.pendentes()[0]['id'] == p['id']


def test_mascaramento_vale_para_o_pedido(privado, monkeypatch):
    _agente_ligado(privado)
    monkeypatch.setattr(pipeline, 'para_o_modelo', lambda payload: ({'mascarado': True}, True, 1))
    with agente.execucao([]), pytest.raises(agente.AguardaAgente) as e:
        pipeline.run_plan({'nome': 'Fulana'}, 0.0, label='x', schema=planner.TRECHO_SCHEMA, save_current_state=False)
    assert 'Fulana' not in e.value.pedido['pedido'] and '"mascarado": true' in e.value.pedido['pedido']


def test_acender_pelo_agente_de_ponta_a_ponta(privado, monkeypatch):
    _agente_ligado(privado)
    plan = pipeline.load_state()['plano']
    prisma = plan['skills'][0]['nome']
    saida = rodar(monkeypatch, 'acender', prisma)
    assert 'LUZIA_AGENTE=' in saida and 'precisa do modelo da sua sessão' in saida
    final = _responder(monkeypatch, saida, {'acoes': _acoes('Centelha do agente')})
    assert 'Centelha do agente 0' in final and 'LUZIA_AGENTE=' not in final
    assert agente.pendentes() == []
    runs = [json.loads(l) for l in pipeline.RUNS.read_text(encoding='utf-8').splitlines()]
    assert runs[-1]['modelo'] == 'agente/claude-opus-5-5' and runs[-1]['tokens_entrada'] == 0


def test_cadeia_avanca_sem_repetir_a_chamada_ja_respondida(privado, monkeypatch):
    """Duas chamadas na mesma operação: a primeira resposta é reaproveitada e a segunda vira um pedido novo."""
    _agente_ligado(privado)
    chamadas = []

    def operacao():
        r1, _ = pipeline.run_plan({'a': 1}, 0.0, label='um', schema=planner.TRECHO_SCHEMA, save_current_state=False)
        chamadas.append('um')
        r2, _ = pipeline.run_plan({'b': 2}, 0.0, label='dois', schema=planner.LEITURAS_SCHEMA, save_current_state=False)
        return r1.plan, r2.plan

    with agente.execucao(['x']), pytest.raises(agente.AguardaAgente) as e1:
        operacao()
    p1 = e1.value.pedido
    Path(p1['resposta']).write_text('{"acoes": [1]}', encoding='utf-8')
    agente.responder(p1['id'], p1['resposta'])
    with agente.na_cadeia(agente.ler_pedido(p1['id'])), pytest.raises(agente.AguardaAgente) as e2:
        operacao()
    p2 = e2.value.pedido
    assert p2['cadeia'] == p1['cadeia'] and p2['chaves'] == ['leituras']
    Path(p2['resposta']).write_text('{"leituras": []}', encoding='utf-8')
    agente.responder(p2['id'], p2['resposta'])
    with agente.na_cadeia(agente.ler_pedido(p2['id'])):
        assert operacao() == ({'acoes': [1]}, {'leituras': []})
    # 1ª execução: pede a 1ª chamada; 2ª: usa a resposta e pede a 2ª; 3ª: usa as duas. A 1ª nunca é pedida de novo.
    assert chamadas == ['um', 'um']


def test_execucoes_no_mesmo_processo_nao_herdam_cadeia(privado, monkeypatch):
    _agente_ligado(privado)
    with agente.execucao(['a']), pytest.raises(agente.AguardaAgente) as e1:
        pipeline.run_plan({}, 0.0, label='a', schema=planner.TRECHO_SCHEMA, save_current_state=False)
    with agente.execucao(['b']), pytest.raises(agente.AguardaAgente) as e2:
        pipeline.run_plan({}, 0.0, label='b', schema=planner.TRECHO_SCHEMA, save_current_state=False)
    assert e1.value.pedido['cadeia'] != e2.value.pedido['cadeia'] and e2.value.pedido['rodar'] == ['b']

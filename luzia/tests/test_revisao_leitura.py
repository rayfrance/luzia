"""Revisão da leitura passiva (0.6, 09/12/2026): claude -p isolado, trecho sem o resumo da compactação, casamento por
palavra inteira, "não é minha" que vale, gravação concorrente do estado da sessão, pedido do --pelo-agente apagado e
timeout que mata a árvore. O modelo é simulado; nada aqui chama o claude de verdade."""

import io
import json
import subprocess
import sys
import threading
import time
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from luzia import cli, jogo, leitura

DDD = 'Domain-Driven Design (DDD)'


@pytest.fixture
def plan(privado):
    from luzia import pipeline
    p = pipeline.load_state()['plano']
    jogo.sincronizar(p)
    return p


def _meta(plan, prisma=DDD):
    return next(f for f in jogo.sincronizar(plan).values() if f['skill_plano'] == prisma and f['origem'] != 'chat')


def _conceito(**c):
    base = {'prisma': DDD, 'centelha': None, 'conceito': '', 'quem': 'pessoa', 'evidencia': 'você comparou alternativas',
            'nivel': 3, 'confianca': 0.9, 'pergunta': None}
    return {**base, **c}


def _transcript(tmp_path, registros):
    t = tmp_path / 'sessao.jsonl'
    t.write_text('\n'.join(json.dumps(r) for r in registros), encoding='utf-8')
    return str(t)


def _rodar_cli(monkeypatch, *argv) -> str:
    monkeypatch.setattr(sys, 'argv', ['luzia', *argv])
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.main()
    return buf.getvalue()


# ------------------------------------------------------------------ 1. claude -p sem hooks, plugins, MCP nem ferramentas
def test_claude_p_filho_roda_isolado(privado, monkeypatch):
    chamadas = {}
    monkeypatch.delenv('LUZIA_LEITOR_FAKE', raising=False)
    monkeypatch.setattr(leitura.shutil, 'which', lambda _: 'claude')
    monkeypatch.setenv('CLAUDE_CODE_SIMPLE', '1')

    def falso(args, entrada, timeout, env=None, cwd=None):
        chamadas.update(args=args, entrada=entrada, env=env, timeout=timeout)
        return subprocess.CompletedProcess(args, 0, '{"conceitos": []}', '')
    monkeypatch.setattr(leitura, '_rodar', falso)
    assert leitura.chamar_modelo('pedido', 'claude-opus-5-5', str(privado)) == '{"conceitos": []}'
    a = chamadas['args']
    assert a[1:] == ['-p', '--no-session-persistence', '--output-format', 'text', '--tools', '', '--strict-mcp-config',
                     '--settings', '{"disableAllHooks": true}', '--disable-slash-commands', '--model', 'claude-opus-5-5']
    assert json.loads(a[a.index('--settings') + 1]) == {'disableAllHooks': True}
    assert '--tools ""' in subprocess.list2cmdline(a)  # a lista vazia chega como "" na linha de comando do Windows
    assert chamadas['entrada'] == 'pedido' and chamadas['env']['LUZIA_LEITURA'] == '1'
    assert 'CLAUDE_CODE_SIMPLE' not in chamadas['env']


# ------------------------------------------------------------------ 2. o resumo da compactação não é fala da pessoa
def test_trecho_pula_resumo_da_compactacao_e_o_que_so_aparece_na_tela(tmp_path):
    t = _transcript(tmp_path, [
        {'type': 'user', 'isCompactSummary': True, 'message': {'content': 'RESUMO: a pessoa escolheu o agregado'}},
        {'type': 'user', 'isVisibleInTranscriptOnly': True, 'message': {'content': 'SO-NA-TELA'}},
        {'type': 'user', 'isMeta': True, 'message': {'content': 'META'}},
        {'type': 'user', 'message': {'content': 'prefiro um value object aqui'}},
    ])
    texto, fim = leitura.trecho(t)
    assert fim == 4 and 'PESSOA: prefiro um value object aqui' in texto
    assert 'RESUMO' not in texto and 'SO-NA-TELA' not in texto and 'META' not in texto


# ------------------------------------------------------------------ 3. prisma fora da trajetória e casamento por palavra
def test_casamento_por_palavra_inteira_sem_acento_e_sem_caixa():
    assert not leitura.casa_palavra('DI', 'Dividir o domínio em contextos')
    assert not leitura.casa_palavra('API', 'Versionar APIs públicas')  # decisão: plural é outra palavra
    assert leitura.casa_palavra('API', 'Desenhar uma API REST')
    assert leitura.casa_palavra('value object', 'Quando usar um Value  Object?')
    assert leitura.casa_palavra('Agregação', 'agregacao no pedido')
    assert leitura.casa_palavra('C#', 'Records em C# 12') and not leitura.casa_palavra('C', 'Records em C# 12')
    assert not leitura.casa_palavra('C', 'Boas práticas de C++')
    cands = [{'titulo': 'Dividir o domínio'}, {'titulo': 'Injeção de dependência (DI)'}]
    assert leitura.casar_centelha({'centelha': None, 'conceito': 'DI'}, cands)['titulo'] == 'Injeção de dependência (DI)'
    assert leitura.casar_centelha({'centelha': 'dividir O DOMINIO', 'conceito': ''}, cands)['titulo'] == 'Dividir o domínio'
    assert leitura.casar_centelha({'centelha': 'Dividir', 'conceito': 'Div'}, [{'titulo': 'Dividendos'}]) is None


def test_conceito_de_prisma_fora_da_trajetoria_e_descartado(privado, plan):
    antes = {fid: f['estado'] for fid, f in jogo.sincronizar(plan).items()}
    feitos = leitura.aplicar('rev3', [_conceito(prisma='Kubernetes', conceito='Pod'),
                                      _conceito(prisma='Domain Driven', conceito='Aggregate')])
    assert feitos == []
    assert {fid: f['estado'] for fid, f in jogo.sincronizar(plan).items()} == antes  # nem muda nem cria centelha
    assert leitura.estado('rev3').get('avisos') == []


def test_prisma_casa_sem_caixa_e_conceito_por_palavra(privado, plan):
    f = _meta(plan)
    palavra = next(w for w in f['titulo'].split() if len(w) > 3)
    feitos = leitura.aplicar('rev3b', [_conceito(prisma=DDD.upper(), conceito=palavra.lower())])
    assert [x['centelha'] for x in feitos] == [f['id']] and jogo._um(f['id'])['estado'] == 'propria'
    antes = {fid: x['estado'] for fid, x in jogo.sincronizar(plan).items()}
    r = leitura.aplicar('rev3c', [_conceito(conceito=palavra[:3], quem='agente')])  # pedaço de palavra não casa
    assert r and r[0]['novo'] and r[0]['centelha'] not in antes  # nasce uma centelha do chat
    assert {fid: x['estado'] for fid, x in jogo.sincronizar(plan).items() if fid in antes} == antes


# ------------------------------------------------------------------ 4. "não é minha" vale e só para luz automática
def test_depois_de_nao_e_minha_a_leitura_nao_promove_de_novo(privado, plan):
    f = _meta(plan)
    assert jogo.por_leitura(f['id'], 'propria', 'você explicou', 's')['para'] == 'propria'
    assert jogo.nao_e_minha(f['id'])['lm'] > 0
    assert jogo.por_leitura(f['id'], 'propria', 'de novo', 's') is None
    assert leitura.aplicar('rev4', [_conceito(centelha=f['titulo'])]) == []
    assert jogo._um(f['id'])['estado'] == 'refletida'
    assert jogo._um(f['id']).get('desfeita_em')


def test_nao_e_minha_nao_desfaz_a_luz_conquistada_numa_conversa(privado, plan, monkeypatch):
    f = _meta(plan)
    jogo.iniciar(f['id'])
    jogo.avaliar(f['id'], 4, 'explicou a decisão', plan)
    jogo.confirmar(f['id'], plan)
    r = jogo.nao_e_minha(f['id'])
    assert r['erro'] == 'esta foi confirmada por você numa conversa; não dá para desfazer aqui'
    assert jogo._um(f['id'])['estado'] == 'propria'
    saida = _rodar_cli(monkeypatch, 'nao-e-minha', f['id'])
    assert 'confirmada por você numa conversa' in saida and 'Desfeito' not in saida


def test_nao_e_minha_vale_para_a_propria_da_leitura_sobre_uma_refletida(privado, plan):
    """O que conta é o último lançamento de luz própria (fonte 'leitura'), não a refletida que veio antes."""
    f = _meta(plan)
    jogo.por_leitura(f['id'], 'refletida', 'o agente aplicou', 's')
    jogo.por_leitura(f['id'], 'propria', 'você dirigiu', 's')
    assert 'erro' not in jogo.nao_e_minha(f['id'])


# ------------------------------------------------------------------ 5. hooks e leitura gravando o mesmo JSON
def test_aviso_da_leitura_nao_se_perde_com_hooks_gravando_junto(privado):
    sid = 'rev5'
    leitura.atualizar(sid, transcript='x')
    erros = []

    def hook(i):
        try:
            for j in range(3):
                leitura.atualizar(sid, **{f'h{i}_{j}': j})
                leitura.anotar_sinal(sid, 'prompt')
        except Exception as e:  # noqa: BLE001
            erros.append(e)

    def leitor(i):
        try:
            leitura._acrescentar(sid, [{'tipo': 'refletida', 'titulo': f'T{i}', 'prisma': DDD, 'lm': 10, 'porque': 'x'}], [])
        except Exception as e:  # noqa: BLE001
            erros.append(e)

    fios = [threading.Thread(target=hook, args=(i,)) for i in range(3)] + \
           [threading.Thread(target=leitor, args=(i,)) for i in range(4)]
    for t in fios:
        t.start()
    for t in fios:
        t.join(60)
    assert not erros
    d = leitura.estado(sid)
    assert sorted(a['titulo'] for a in d['avisos']) == [f'T{i}' for i in range(4)]
    assert d['sinais'] == 9 and all(f'h{i}_{j}' in d for i in range(3) for j in range(3))
    assert d['transcript'] == 'x'
    assert not list((Path(privado) / 'sessoes').glob('*.trava'))


def test_trava_espera_quem_esta_gravando_e_relê_antes_de_gravar(privado):
    sid = 'rev5b'
    leitura.atualizar(sid, a=1)
    pronto = threading.Event()

    def leitura_em_segundo_plano():
        leitura._acrescentar(sid, [{'tipo': 'propria', 'titulo': 'T', 'prisma': DDD, 'lm': 5, 'porque': 'x'}], [])
        pronto.set()

    with leitura._trava(sid):
        t = threading.Thread(target=leitura_em_segundo_plano)
        t.start()
        time.sleep(0.2)
        assert not pronto.is_set()  # espera a trava
        leitura.gravar(sid, {**leitura.estado(sid), 'gravado_pelo_hook': True})
    t.join(10)
    d = leitura.estado(sid)
    assert d['gravado_pelo_hook'] and d['a'] == 1 and d['avisos'][0]['titulo'] == 'T'


# ------------------------------------------------------------------ 6. --pelo-agente apaga o pedido ao concluir
def test_pedido_do_agente_sai_ao_concluir_e_fica_se_a_resposta_falha(privado, plan, tmp_path, monkeypatch):
    sid = 'rev6'
    leitura.atualizar(sid, transcript=_transcript(tmp_path, [{'type': 'user', 'message': {'content': 'escolhi o agregado'}}]))
    leitura.anotar_sinal(sid, 'prompt')
    saida = _rodar_cli(monkeypatch, 'ler-sessao', sid, '--pelo-agente')
    pasta = Path(privado) / 'sessoes'
    pedido, resposta = pasta / f'{sid}-pedido.txt', pasta / f'{sid}-resposta.json'
    assert pedido.exists() and 'escolhi o agregado' in pedido.read_text(encoding='utf-8') and '--arquivo' in saida

    resposta.write_text('não sei', encoding='utf-8')  # 1ª tentativa falha: o pedido fica
    saida = _rodar_cli(monkeypatch, 'ler-sessao', sid, '--arquivo', str(resposta))
    assert 'não trouxe o JSON' in saida and pedido.exists()
    saida = _rodar_cli(monkeypatch, 'ler-sessao', sid, '--pelo-agente')  # sem trecho novo: aponta o pedido pendente
    assert pedido.as_posix() in saida and pedido.exists()

    resposta.write_text(json.dumps({'conceitos': []}), encoding='utf-8')
    saida = _rodar_cli(monkeypatch, 'ler-sessao', sid, '--arquivo', str(resposta))
    assert 'leitura feita' in saida
    assert not pedido.exists() and not resposta.exists()
    assert 'Nada novo' in _rodar_cli(monkeypatch, 'ler-sessao', sid, '--pelo-agente')


# ------------------------------------------------------------------ 7. timeout mata a árvore
def test_timeout_no_windows_usa_taskkill_na_arvore(monkeypatch):
    chamadas = []

    class Falso:
        pid = 4242
        returncode = None

        def __init__(self, *a, **kw):
            self.vezes = 0

        def communicate(self, entrada=None, timeout=None):
            self.vezes += 1
            if self.vezes == 1:
                raise subprocess.TimeoutExpired('claude', timeout)
            return '', ''

        def kill(self):
            chamadas.append('kill')

    monkeypatch.setattr(leitura.sys, 'platform', 'win32')
    monkeypatch.setattr(leitura.subprocess, 'Popen', Falso)
    monkeypatch.setattr(leitura.subprocess, 'run', lambda args, **kw: chamadas.append(args))
    monkeypatch.setattr(leitura.arquivos, 'sem_janela', lambda: {})
    with pytest.raises(subprocess.TimeoutExpired):
        leitura._rodar(['claude', '-p'], 'pedido', 1)
    assert chamadas[0] == ['taskkill', '/T', '/F', '/PID', '4242']


def test_timeout_de_verdade_nao_fica_preso_no_neto_orfao():
    """Um filho que abre um neto herdando a saída: matar só o filho deixaria o communicate esperando o neto."""
    neto = 'import time; time.sleep(60)'
    filho = (f'import subprocess, sys, time; subprocess.Popen([sys.executable, "-c", {neto!r}]); '
             'print("ok", flush=True); time.sleep(60)')
    t0 = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        leitura._rodar([sys.executable, '-c', filho], '', 3)
    assert time.monotonic() - t0 < 30

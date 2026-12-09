"""Fluxos dos hooks da 0.6 (docs/fluxos.md): contextos, isolamento, leitura passiva, cartão no fim da resposta e
avisos visíveis. O modelo da leitura é simulado (LUZIA_LEITOR_FAKE); a chamada real fica no ensaio."""

import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from luzia import contextos, ganchos, jogo, leitura, observer, pipeline

LZ = Path(__file__).resolve().parents[1] / 'lz.py'
DDD = 'Domain-Driven Design (DDD)'
HEX = re.compile(r'#[0-9a-f]{4,8}\b')


@pytest.fixture
def plan(privado):
    p = pipeline.load_state()['plano']
    jogo.sincronizar(p)
    return p


@pytest.fixture
def casa(tmp_path, monkeypatch):
    """Dois contextos (emprego e estudo) e uma pasta avulsa, num LUZIA_HOME temporário."""
    home = tmp_path / 'home'
    a, b, avulsa = tmp_path / 'empresa', tmp_path / 'faculdade', tmp_path / 'avulsa'
    for p in (a, b, avulsa):
        p.mkdir()
    monkeypatch.setenv('LUZIA_HOME', str(home))
    ca = contextos.criar('Empresa A', 'emprego', [str(a)])
    cb = contextos.criar('Estudo', 'academico', [str(b)])
    return {'home': home, 'a': a, 'b': b, 'avulsa': avulsa, 'ca': ca, 'cb': cb}


def _cfg(privado, **extra):
    cfg = json.loads((privado / 'observer.json').read_text(encoding='utf-8'))
    cfg.update(extra)
    return cfg


def _saida(capsys) -> dict:
    out = capsys.readouterr().out.strip()
    return json.loads(out) if out else {}


# ------------------------------------------------------------------ contextos e isolamento
def test_pasta_pertence_a_um_contexto_so_e_a_mais_especifica_vence(casa):
    assert contextos.do_cwd(str(casa['a'] / 'src'))['id'] == casa['ca']['id']
    assert contextos.do_cwd(str(casa['avulsa'])) is None
    assert contextos.do_cwd(str(casa['a']) + '-irma') is None  # pasta irmã com o mesmo prefixo
    contextos.incluir_pasta(casa['cb']['id'], str(casa['a']))  # mover a pasta tira do outro contexto
    assert contextos.do_cwd(str(casa['a']))['id'] == casa['cb']['id']
    assert contextos.por_id(casa['ca']['id'])['pastas'] == []


def test_isolamento_estrito_nega_outro_contexto_e_libera_o_proprio(casa):
    ev = lambda tool, **ti: {'hook_event_name': 'PreToolUse', 'cwd': str(casa['a']), 'tool_name': tool, 'tool_input': ti}  # noqa: E731
    negado = ganchos.isolamento(ev('Read', file_path=str(casa['b'] / 'nota.md')))
    assert negado['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert ganchos.isolamento(ev('Bash', command=f'cat "{casa["b"]}/x.txt"'))['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert ganchos.isolamento(ev('Read', file_path=str(casa['a'] / 'src' / 'a.py'))) is None
    assert ganchos.isolamento(ev('Read', file_path=str(casa['avulsa'] / 'a.py'))) is None


def test_isolamento_livre_deixa_abrir_pastas_mas_nunca_os_dados_da_luzia_de_outro(casa):
    ev = {'hook_event_name': 'PreToolUse', 'cwd': str(casa['b']), 'tool_name': 'Read'}  # Estudo: isolamento livre
    assert ganchos.isolamento({**ev, 'tool_input': {'file_path': str(casa['a'] / 'x.py')}}) is None
    dados_a = Path(contextos.pasta_dados(casa['ca'])) / 'luzia.db'
    assert ganchos.isolamento({**ev, 'tool_input': {'file_path': str(dados_a)}})['hookSpecificOutput']['permissionDecision'] == 'deny'


def test_troca_de_pasta_avisa_o_contexto_ou_que_parou_de_acompanhar(casa):
    ev = {'hook_event_name': 'CwdChanged', 'old_cwd': str(casa['a']), 'new_cwd': str(casa['b'])}
    assert 'Estudo' in ganchos.pasta_mudou(ev)['systemMessage']
    assert 'parou de acompanhar' in ganchos.pasta_mudou({**ev, 'new_cwd': str(casa['avulsa'])})['systemMessage']
    assert ganchos.pasta_mudou({**ev, 'new_cwd': str(casa['a'] / 'src')}) is None


def test_comando_luzia_fora_de_contexto_avisa_e_o_lembrete_do_commit_nao_bloqueia(casa):
    fora = ganchos.comando_fora({'command_name': 'luzia:hoje', 'cwd': str(casa['avulsa'])})
    assert 'não faz parte de nenhum contexto' in fora['systemMessage']
    assert ganchos.comando_fora({'command_name': 'luzia:hoje', 'cwd': str(casa['a'])}) is None
    commit = ganchos.antes_do_commit({'tool_name': 'Bash', 'cwd': str(casa['a']), 'tool_input': {'command': 'git commit -m x'}})
    assert 'permissionDecision' not in commit['hookSpecificOutput'] and 'praticar' in commit['systemMessage']


def test_hook_fora_de_contexto_nao_le_nem_grava_nada(casa, tmp_path):
    """Pelo lz.py de verdade (processo novo): sessão numa pasta avulsa não cria banco em lugar nenhum."""
    env = {k: v for k, v in __import__('os').environ.items() if k != 'LUZIA_PRIVATE'}
    env['LUZIA_HOME'] = str(casa['home'])
    for nome in ('SessionStart', 'UserPromptSubmit', 'Stop'):
        ev = {'hook_event_name': nome, 'session_id': 's', 'cwd': str(casa['avulsa']), 'prompt': 'modele um Aggregate'}
        r = subprocess.run([sys.executable, str(LZ), 'observer'], input=json.dumps(ev), capture_output=True, text=True,
                           encoding='utf-8', env=env, timeout=60)
        assert r.returncode == 0 and r.stdout.strip() == ''
    assert not list(casa['home'].rglob('luzia.db'))


def test_hook_do_processo_da_leitura_nao_faz_nada(privado):
    """Guarda contra laço: o `claude -p` da leitura roda com LUZIA_LEITURA=1 e os hooks dele saem na hora."""
    cfg = _cfg(privado)
    ev = {'hook_event_name': 'SessionStart', 'session_id': 's', 'cwd': cfg['autorizados'][0]}
    import os
    r = subprocess.run([sys.executable, str(LZ), 'observer'], input=json.dumps(ev), capture_output=True, text=True,
                       encoding='utf-8', env={**os.environ, 'LUZIA_LEITURA': '1'}, timeout=60)
    assert r.returncode == 0 and r.stdout == ''


def test_migracao_copia_os_dados_e_mantem_a_contagem(tmp_path, monkeypatch, privado, plan):
    """Os dados de antes viram o primeiro contexto: as mesmas centelhas, e os originais continuam onde estavam."""
    import shutil
    home = tmp_path / 'home-migra'
    shutil.copytree(privado, home)
    monkeypatch.setenv('LUZIA_HOME', str(home))
    antes = sqlite3.connect(home / 'luzia.db').execute('SELECT COUNT(*) FROM avanco').fetchone()[0]
    c = contextos.migrar_do_modo_antigo()
    assert c and c['tipo'] == 'emprego' and c['pastas']
    depois = sqlite3.connect(Path(contextos.pasta_dados(c)) / 'luzia.db').execute('SELECT COUNT(*) FROM avanco').fetchone()[0]
    assert antes == depois > 0
    assert (home / 'luzia.db').exists()  # o original fica como reserva
    assert contextos.migrar_do_modo_antigo() is None  # uma vez só


# ------------------------------------------------------------------ leitura passiva
def _resposta(tmp_path, monkeypatch, conceitos):
    f = tmp_path / 'resposta.json'
    f.write_text(json.dumps({'conceitos': conceitos}), encoding='utf-8')
    monkeypatch.setenv('LUZIA_LEITOR_FAKE', str(f))


def _transcript(tmp_path, linhas):
    t = tmp_path / 'sessao.jsonl'
    t.write_text('\n'.join(json.dumps({'type': quem, 'message': {'content': txt}}) for quem, txt in linhas), encoding='utf-8')
    return str(t)


def _meta(plan, prisma=DDD):
    return next(f for f in jogo.sincronizar(plan).values() if f['skill_plano'] == prisma and f['origem'] != 'chat')


def test_pessoa_que_decide_ganha_luz_propria_com_o_porque(privado, plan, tmp_path, monkeypatch):
    f = _meta(plan)
    sid = 'ler1'
    leitura.atualizar(sid, transcript=_transcript(tmp_path, [('user', 'Prefiro um agregado aqui porque o pedido e os itens mudam juntos; a alternativa seria duas entidades soltas.')]))
    leitura.anotar_sinal(sid, 'prompt')
    _resposta(tmp_path, monkeypatch, [{'prisma': DDD, 'centelha': f['titulo'], 'conceito': 'Aggregate', 'quem': 'pessoa',
                                       'evidencia': 'você escolheu o agregado e comparou com entidades soltas',
                                       'nivel': 3, 'confianca': 0.9, 'pergunta': None}])
    r = leitura.ler(sid, forcar=True)
    assert r['lido'] and r['mudancas'] == 1
    assert jogo._um(f['id'])['estado'] == 'propria'
    avisos = leitura.avisos_para_mostrar(sid)
    assert 'foi acesa por você' in avisos[0] and 'na sua luz própria' in avisos[0] and 'comparou' in avisos[0] and 'Não é minha' in avisos[0]
    assert not any(HEX.search(a) for a in avisos)


def test_so_citar_o_termo_nunca_da_luz_propria(privado, plan, tmp_path, monkeypatch):
    f = _meta(plan)
    sid = 'ler2'
    leitura.atualizar(sid, transcript=_transcript(tmp_path, [('user', 'faz um Aggregate aí')]))
    leitura.anotar_sinal(sid, 'prompt')
    _resposta(tmp_path, monkeypatch, [{'prisma': DDD, 'centelha': f['titulo'], 'conceito': 'Aggregate', 'quem': 'pessoa',
                                       'evidencia': 'pediu ao agente', 'nivel': 1, 'confianca': 0.9, 'pergunta': None}])
    leitura.ler(sid, forcar=True)
    assert jogo._um(f['id'])['estado'] != 'propria'


def test_agente_sozinho_acende_e_conjunto_gera_uma_pergunta(privado, plan, tmp_path, monkeypatch):
    f = _meta(plan)
    sid = 'ler3'
    leitura.atualizar(sid, transcript=_transcript(tmp_path, [('assistant', 'Criei o agregado Pedido.')]))
    leitura.anotar_sinal(sid, 'agente')
    _resposta(tmp_path, monkeypatch, [{'prisma': DDD, 'centelha': f['titulo'], 'conceito': 'Aggregate', 'quem': 'conjunto',
                                       'evidencia': 'o agente criou o agregado a partir do seu pedido', 'nivel': 1,
                                       'confianca': 0.6, 'pergunta': 'Por que o pedido e os itens ficam no mesmo agregado?'}])
    leitura.ler(sid, forcar=True)
    assert jogo._um(f['id'])['estado'] == 'refletida'
    avisos = leitura.avisos_para_mostrar(sid)
    assert any('acesa pelo agente' in a for a in avisos) and any('Por que o pedido' in a for a in avisos)
    assert leitura.avisos_para_mostrar(sid) == []  # a pergunta aparece uma vez


def test_nao_e_minha_desfaz_a_luz_propria(privado, plan, tmp_path, monkeypatch):
    f = _meta(plan)
    jogo.por_leitura(f['id'], 'propria', 'teste', 's')
    assert jogo.nao_e_minha(f['id'])['lm'] > 0
    assert jogo._um(f['id'])['estado'] == 'refletida'
    assert jogo.nao_e_minha(f['id']) is None


def test_sem_claude_a_leitura_fica_para_o_chat(privado, plan, tmp_path, monkeypatch, capsys):
    sid_bruto = 's-sem-claude'
    sid = observer.sessao_id({'session_id': sid_bruto})
    leitura.atualizar(sid, transcript=_transcript(tmp_path, [('user', 'escolhi o agregado')]))
    leitura.anotar_sinal(sid, 'prompt')
    monkeypatch.delenv('LUZIA_LEITOR_FAKE', raising=False)
    monkeypatch.setattr(leitura.shutil, 'which', lambda _: None)
    assert leitura.ler(sid, forcar=True)['lido'] is False
    cfg = _cfg(privado, leitura='passiva')
    observer.ao_enviar_prompt({'session_id': sid_bruto, 'prompt': 'oi', 'cwd': cfg['autorizados'][0]}, cfg)
    ctx = _saida(capsys)['hookSpecificOutput']['additionalContext']
    assert 'ler-sessao' in ctx and '--pelo-agente' in ctx


# ------------------------------------------------------------------ hooks com o banco
def test_documento_do_agente_nunca_acende_centelha(privado, plan, capsys):
    cfg = _cfg(privado)
    for arq in ('README.md', 'dados.json'):
        observer.ao_usar_ferramenta({'session_id': 's-doc', 'tool_name': 'Write', 'cwd': cfg['autorizados'][0],
                                     'tool_input': {'file_path': arq, 'content': 'class Pedido : Aggregate'}}, cfg)
    assert capsys.readouterr().out == ''


def test_cartao_no_fim_da_resposta_so_quando_o_modelo_nao_mostrou(privado, plan, capsys):
    cfg = _cfg(privado)
    ev = {'session_id': 's-stop', 'cwd': cfg['autorizados'][0]}
    observer.ao_usar_ferramenta({**ev, 'tool_name': 'Write', 'tool_input': {'file_path': 'Pedido.cs',
                                                                             'content': 'class Pedido : Aggregate { }'}}, cfg)
    capsys.readouterr()
    observer.ao_terminar_resposta({**ev, 'hook_event_name': 'Stop', 'last_assistant_message': 'Pronto.'}, cfg)
    msg = _saida(capsys)['systemMessage']
    assert 'Centelha da sessão' in msg and 'acesa pelo agente' in msg and '/luzia:converter' in msg
    assert not HEX.search(msg)
    observer.ao_terminar_resposta({**ev, 'hook_event_name': 'Stop'}, cfg)  # o cartão sai uma vez
    assert capsys.readouterr().out == ''


def test_fila_do_painel_aparece_para_a_pessoa_sem_codigo(privado, plan, capsys):
    from luzia import acoes
    f = _meta(plan)
    acoes.enfileirar(f['id'], f['titulo'])
    cfg = _cfg(privado)
    observer.ao_enviar_prompt({'session_id': 's-fila', 'prompt': 'oi', 'cwd': cfg['autorizados'][0]}, cfg)
    out = _saida(capsys)
    assert f['titulo'] in out['systemMessage'] and f['id'] not in out['systemMessage']
    observer.ao_enviar_prompt({'session_id': 's-fila', 'prompt': 'oi de novo', 'cwd': cfg['autorizados'][0]}, cfg)
    assert 'systemMessage' not in _saida(capsys)  # uma vez por sessão; outra sessão oferece de novo
    observer.ao_enviar_prompt({'session_id': 's-fila-2', 'prompt': 'oi', 'cwd': cfg['autorizados'][0]}, cfg)
    assert f['titulo'] in _saida(capsys)['systemMessage']


def test_sessao_aberta_pelo_painel_ganha_titulo_e_inicio_mostra_o_contexto(privado, plan, capsys):
    from luzia import arquivos
    arquivos.gravar_json(privado / 'abrir_sessao.json', {'titulo': 'Explicar o agregado', 'quando': leitura.agora()})
    cfg = _cfg(privado)
    observer.ao_iniciar_sessao({'session_id': 's-ini', 'source': 'startup', 'model': 'claude-test',
                                'cwd': cfg['autorizados'][0]}, cfg)
    out = _saida(capsys)
    assert out['hookSpecificOutput']['sessionTitle'] == 'Luzia · Explicar o agregado'
    assert out['systemMessage'].startswith('✦ Luzia')
    assert leitura.estado(observer.sessao_id({'session_id': 's-ini'}))['modelo'] == 'claude-test'


def test_erro_repetido_avisa_uma_vez(privado, plan, capsys):
    cfg = _cfg(privado)
    ev = {'session_id': 's-erro', 'cwd': cfg['autorizados'][0], 'tool_name': 'Bash',
          'error': 'Exit code 1\nAssertionError: esperado 3, veio 2'}
    observer.ao_falhar_ferramenta(ev, cfg)
    assert capsys.readouterr().out == ''
    observer.ao_falhar_ferramenta({**ev, 'error': 'Exit code 1\nAssertionError: esperado 4, veio 2'}, cfg)
    assert 'mesmo erro' in _saida(capsys)['systemMessage']
    observer.ao_falhar_ferramenta(ev, cfg)
    assert capsys.readouterr().out == ''


def test_na_espera_sugere_converter_no_maximo_a_cada_20_min(privado, plan, capsys):
    f = _meta(plan)
    jogo.por_leitura(f['id'], 'refletida', 'o agente aplicou', 's')
    cfg = _cfg(privado)
    ev = {'session_id': 's-espera', 'cwd': cfg['autorizados'][0], 'hook_event_name': 'SubagentStart'}
    observer.na_espera(ev, cfg)
    msg = _saida(capsys)['systemMessage']
    assert f['titulo'] in msg and 'converter' in msg and not HEX.search(msg)
    observer.na_espera({**ev, 'hook_event_name': 'TaskCreated'}, cfg)
    assert capsys.readouterr().out == ''


# ------------------------------------------------------------------ um só motor
def test_fora_dos_testes_so_o_modelo_da_sessao(privado, monkeypatch):
    from luzia import modelo
    monkeypatch.delenv('LUZIA_PROVEDOR_TESTE', raising=False)
    assert modelo.usa_agente() and modelo.config()['provedor'] == 'agente'  # o modelo.json com Gemini é ignorado
    with pytest.raises(ValueError, match='modelo da sua sessão'):
        modelo.salvar('gemini', 'qualquer', '', 'chave')


def test_leitura_em_segundo_plano_chama_claude_com_o_modelo_da_sessao(privado, monkeypatch):
    chamadas = {}
    monkeypatch.delenv('LUZIA_LEITOR_FAKE', raising=False)
    monkeypatch.setattr(leitura.shutil, 'which', lambda _: 'claude')
    monkeypatch.setenv('CLAUDE_CODE_SIMPLE', '1')

    def falso_rodar(args, entrada, timeout, env=None, cwd=None):
        chamadas.update(args=args, entrada=entrada, env=env, cwd=cwd)
        return subprocess.CompletedProcess(args, 0, stdout='{"conceitos": []}', stderr='')
    monkeypatch.setattr(leitura, '_rodar', falso_rodar)
    assert leitura.chamar_modelo('pedido', 'claude-opus-5-5', str(privado)) == '{"conceitos": []}'
    assert chamadas['args'][1:] == [*leitura.ARGS_ISOLADO, '--model', 'claude-opus-5-5']
    assert chamadas['entrada'] == 'pedido'
    assert chamadas['env']['LUZIA_LEITURA'] == '1' and 'CLAUDE_CODE_SIMPLE' not in chamadas['env']


def test_luzia_private_de_fora_nao_le_contextos_reais(tmp_path, monkeypatch):
    casa_real = tmp_path / 'casa-real'
    real_luzia = casa_real / '.luzia'
    real_luzia.mkdir(parents=True)
    (real_luzia / 'contextos.json').write_text(
        json.dumps({'contextos': [{'id': 'real', 'nome': 'Real', 'tipo': 'emprego', 'pastas': [str(tmp_path)]}]}),
        encoding='utf-8',
    )
    monkeypatch.setenv('USERPROFILE', str(casa_real))
    monkeypatch.setenv('HOME', str(casa_real))
    monkeypatch.delenv('LUZIA_HOME', raising=False)

    fora = tmp_path / 'banca'
    fora.mkdir()
    monkeypatch.setenv('LUZIA_PRIVATE', str(fora))
    assert Path(contextos.base()) == fora
    assert contextos.existe() is False
    assert contextos.lista() == []
    assert contextos.do_cwd(str(tmp_path)) is None

    ctx_dados = real_luzia / 'contextos' / 'real'
    monkeypatch.setenv('LUZIA_PRIVATE', str(ctx_dados))
    assert Path(contextos.base()) == real_luzia
    assert contextos.lista()[0]['id'] == 'real'


def test_registro_ilegivel_nao_migra_de_novo_nem_sobrescreve(tmp_path, monkeypatch):
    home = tmp_path / 'home-ilegivel'
    home.mkdir()
    (home / 'observer.json').write_text(json.dumps({'modo': 'ativo', 'autorizados': [str(tmp_path)]}), encoding='utf-8')
    (home / 'contextos.json').write_text('{quebrado', encoding='utf-8')
    monkeypatch.setenv('LUZIA_HOME', str(home))
    assert contextos.existe() is True
    assert contextos.ilegivel() is True
    assert contextos.lista() == []
    assert contextos.do_cwd(str(tmp_path)) is None
    assert contextos.migrar_do_modo_antigo() is None
    with pytest.raises(contextos.RegistroIlegivel):
        contextos.criar('Novo', 'emprego', [str(tmp_path)])
    assert (home / 'contextos.json').read_text(encoding='utf-8') == '{quebrado'


def test_isolamento_caminhos_relativos_prefixo_e_glob(casa):
    ev = lambda tool, **ti: {'hook_event_name': 'PreToolUse', 'cwd': str(casa['a']), 'tool_name': tool, 'tool_input': ti}  # noqa: E731
    rel = '../' + casa['b'].name + '/segredo.txt'
    assert ganchos.isolamento(ev('Read', file_path=rel))['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert ganchos.isolamento(ev('Bash', command=f'cat {rel}'))['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert ganchos.isolamento(ev('Glob', path=str(casa['b']), pattern='*.py'))['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert ganchos.isolamento(ev('Glob', pattern='../' + casa['b'].name + '/*.py'))['hookSpecificOutput']['permissionDecision'] == 'deny'
    irma = Path(str(casa['b']) + '-irma')
    irma.mkdir()
    assert ganchos.isolamento(ev('Read', file_path=str(irma / 'a.txt'))) is None
    assert ganchos.isolamento(ev('Bash', command=f'cat "{irma}/a.txt"')) is None


def test_titulo_no_lugar_do_codigo(privado, plan):
    from luzia import acoes
    f = _meta(plan)
    assert acoes.find(plan, f['titulo'].upper()) ['id'] == f['id']
    assert acoes.find(plan, ' '.join(f['titulo'].split()[:2]))['id'] == f['id']
    link = acoes.deep_link(f['id'], 'C:/repo', f['titulo'])
    assert link.startswith('claude://code/new?q=%2Fluzia%3Aconverter%20') and f['id'] not in link


def test_triagem_le_so_o_historico_das_pastas_do_contexto(monkeypatch):
    import tempfile
    from luzia import contextos, triage
    tmp_path = Path(tempfile.mkdtemp(prefix='lz'))  # caminho curto: o nome codificado da pasta é longo no Windows
    casa = tmp_path / 'casa'
    monkeypatch.setenv('LUZIA_HOME', str(tmp_path / 'luzia'))
    trabalho, estudo = tmp_path / 'Empresa', tmp_path / 'Estudo'
    for p in (trabalho, estudo):
        p.mkdir()
    c = contextos.criar('Empresa A', 'emprego', [str(trabalho)])
    contextos.criar('Curso', 'academico', [str(estudo)])
    for pasta in (trabalho, estudo, tmp_path / 'Empresa-outra'):
        proj = casa / '.claude' / 'projects' / contextos.pasta_codificada(str(pasta))
        (proj / 'memory').mkdir(parents=True)
        (proj / 'memory' / 'nota.md').write_text(f'lembrar de {pasta.name}', encoding='utf-8')
    monkeypatch.setenv('LUZIA_PRIVATE', contextos.pasta_dados(c))
    textos = [m['memoria'] for m in triage.memorias_claude_code(casa)]
    assert textos == ['lembrar de Empresa']  # nem o estudo nem a pasta irmã de nome parecido

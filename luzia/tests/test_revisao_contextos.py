"""Revisão dos contextos da 0.6 (docs/specs/2026-12-09-contextos.md §2): modo antigo nos ganchos rápidos, triagem só das
pastas autorizadas, registro ilegível sem perda de dados, migração com trava e isolamento pelo dono do caminho."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import warnings
from pathlib import Path

import pytest

from luzia import contextos, ganchos, triage


def _sem(monkeypatch, *nomes):
    """Tira as variáveis do ambiente e garante que voltam ao estado de antes no fim do teste."""
    for n in nomes:
        monkeypatch.setenv(n, 'x')
        monkeypatch.delenv(n)


def _negou(saida) -> bool:
    return bool(saida) and saida['hookSpecificOutput'].get('permissionDecision') == 'deny'


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    """repo/{work, Apol, Apollo, sub}: work (emprego, estrito), Apol (outro emprego), sub dentro de work (freela, estrito);
    Apollo fica fora de contexto. A casa da pessoa e o LUZIA_HOME ficam no tmp."""
    casa = tmp_path / 'casa'
    repo = tmp_path / 'repo'
    pastas = {n: repo / n for n in ('work', 'Apol', 'Apollo')}
    pastas['sub'] = pastas['work'] / 'sub'
    for p in pastas.values():
        p.mkdir(parents=True)
    casa.mkdir()
    monkeypatch.setenv('USERPROFILE', str(casa))
    monkeypatch.setenv('HOME', str(casa))
    monkeypatch.setenv('LUZIA_HOME', str(casa / '.luzia'))
    _sem(monkeypatch, 'LUZIA_PRIVATE', 'LUZIA_FORA', 'LUZIA_CONTEXTO')
    w = contextos.criar('Work', 'emprego', [str(pastas['work'])])
    apol = contextos.criar('Apol', 'emprego', [str(pastas['Apol'])])
    sub = contextos.criar('Sub', 'freela', [str(pastas['sub'])])
    return {'casa': casa, **pastas, 'cw': w, 'cneo': apol, 'csub': sub}


def _ev(cwd, tool, **ti):
    return {'hook_event_name': 'PreToolUse', 'cwd': str(cwd), 'tool_name': tool, 'tool_input': ti}


# 1 ------------------------------------------------------------------ modo antigo nos ganchos rápidos
def test_privado_de_fora_segue_o_modo_antigo_nos_ganchos_rapidos(mundo, monkeypatch, tmp_path):
    ler_neo = _ev(mundo['work'], 'Read', file_path=str(mundo['Apol'] / 'x.py'))
    assert _negou(ganchos.tratar(ler_neo)[1])  # sem LUZIA_PRIVATE de fora: o isolamento vale
    monkeypatch.setenv('LUZIA_PRIVATE', str(tmp_path / 'perfil-banca'))
    assert ganchos.tratar(ler_neo) == (True, None)
    fora = {'hook_event_name': 'UserPromptExpansion', 'command_name': 'luzia:hoje', 'cwd': str(tmp_path)}
    assert ganchos.tratar(fora) == (True, None)
    troca = {'hook_event_name': 'CwdChanged', 'old_cwd': str(mundo['work']), 'new_cwd': str(tmp_path)}
    assert ganchos.tratar(troca) == (True, None)
    commit = ganchos.tratar(_ev(tmp_path, 'Bash', command='git commit -m x'))[1]
    assert 'explicar' in commit['systemMessage']  # o lembrete continua, mesmo numa pasta sem contexto
    monkeypatch.setenv('LUZIA_PRIVATE', contextos.pasta_dados(mundo['cw']))  # o privado de um contexto: vale o registro
    assert _negou(ganchos.tratar(ler_neo)[1])


# 2 ------------------------------------------------------------------ triagem só das pastas autorizadas
def test_triagem_sem_contexto_le_so_os_autorizados_do_observer(monkeypatch):
    raiz = Path(tempfile.mkdtemp(prefix='lz'))  # caminho curto: o nome codificado da pasta é longo no Windows
    casa, privado = raiz / 'casa', raiz / 'priv'
    privado.mkdir()
    monkeypatch.setenv('LUZIA_HOME', str(raiz / 'sem-registro'))
    monkeypatch.setenv('LUZIA_PRIVATE', str(privado))
    _sem(monkeypatch, 'LUZIA_FORA')
    autorizada, outra = raiz / 'Api', raiz / 'Pessoal'
    for pasta, nome in ((autorizada, contextos.pasta_codificada(str(raiz / 'Api')).upper()),
                        (outra, contextos.pasta_codificada(str(outra)))):
        proj = casa / '.claude' / 'projects' / nome  # a autorizada com outra caixa: compara sem maiúsculas
        (proj / 'memory').mkdir(parents=True)
        (proj / 'memory' / 'nota.md').write_text(f'lembrar de {pasta.name}', encoding='utf-8')
    assert triage.memorias_claude_code(casa) == []  # sem observer.json: nenhum histórico
    (privado / 'observer.json').write_text(json.dumps({'autorizados': [str(autorizada).lower()]}), encoding='utf-8')
    assert [m['memoria'] for m in triage.memorias_claude_code(casa)] == ['lembrar de Api']
    monkeypatch.setenv('LUZIA_FORA', '1')
    assert triage.memorias_claude_code(casa) == []


# 3 ------------------------------------------------------------------ registro ilegível e migração
def test_registro_ilegivel_nao_migra_nem_grava(tmp_path, monkeypatch):
    from luzia import lz
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('LUZIA_HOME', str(home))
    _sem(monkeypatch, 'LUZIA_PRIVATE', 'LUZIA_FORA', 'LUZIA_CONTEXTO', 'LUZIA_REGISTRO_ILEGIVEL')
    assert contextos.ler() is None and not contextos.ilegivel()  # ausente: modo antigo
    sqlite3.connect(home / 'luzia.db').execute('CREATE TABLE t (x)').connection.commit()
    (home / 'contextos.json').write_text('{"contextos": [ quebrado', encoding='utf-8')
    with pytest.raises(contextos.RegistroIlegivel):
        contextos.ler()
    assert contextos.ilegivel() and contextos.existe() and contextos.lista() == []
    with pytest.raises(ValueError):
        contextos.criar('Novo', 'emprego')
    assert contextos.migrar_do_modo_antigo() is None
    lz._contexto_do_processo()
    assert os.environ['LUZIA_FORA'] == '1' and os.environ['LUZIA_PRIVATE'].endswith('_fora')
    assert (home / 'contextos.json').read_text(encoding='utf-8') == '{"contextos": [ quebrado'
    assert not (home / 'contextos').exists()


def test_migracao_tem_trava_e_nunca_sobrescreve(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('LUZIA_HOME', str(home))
    sqlite3.connect(home / 'luzia.db').execute('CREATE TABLE t (x)').connection.commit()
    (home / 'contextos').mkdir()
    trava = home / 'contextos' / 'trabalho.migrando'
    trava.write_text('123')
    assert contextos.migrar_do_modo_antigo() is None  # outro processo migrando
    assert not (home / 'contextos.json').exists() and trava.exists()
    trava.unlink()
    destino = home / 'contextos' / 'trabalho'
    destino.mkdir()
    (destino / 'luzia.db').write_bytes(b'banco que ja estava')
    assert contextos.migrar_do_modo_antigo() is None  # o destino já tem banco: não toca
    assert (destino / 'luzia.db').read_bytes() == b'banco que ja estava'
    (destino / 'luzia.db').unlink()
    (destino / 'observer.json').write_text('{"autorizados": []}', encoding='utf-8')
    (home / 'extra.txt').write_text('original', encoding='utf-8')
    (destino / 'extra.txt').write_text('do destino', encoding='utf-8')
    c = contextos.migrar_do_modo_antigo()
    assert c and (destino / 'luzia.db').exists() and not trava.exists()
    assert (destino / 'extra.txt').read_text(encoding='utf-8') == 'do destino'


# 4 ------------------------------------------------------------------ isolamento pelo dono do caminho
def test_pasta_com_prefixo_parecido_e_subcontexto_aninhado(mundo):
    w, apol, apollo, sub = mundo['work'], mundo['Apol'], mundo['Apollo'], mundo['sub']
    assert _negou(ganchos.isolamento(_ev(w, 'Read', file_path=str(apol / 'a.py'))))
    assert ganchos.isolamento(_ev(w, 'Read', file_path=str(apollo / 'a.py'))) is None  # Apol não casa Apollo
    assert ganchos.isolamento(_ev(w, 'Bash', command=f'cat "{apollo}/a.py" {apollo}\\b.py')) is None
    assert _negou(ganchos.isolamento(_ev(w, 'Bash', command=f'cat {apol}')))
    assert ganchos.isolamento(_ev(sub, 'Read', file_path=str(sub / 'x.py'))) is None  # o aninhado lê o que é seu
    assert ganchos.isolamento(_ev(sub, 'Bash', command=f'cat {sub}/x.py')) is None
    assert _negou(ganchos.isolamento(_ev(w, 'Read', file_path=str(sub / 'x.py'))))  # a mais específica vence
    assert _negou(ganchos.isolamento(_ev(w, 'Grep', path=str(apol))))
    assert _negou(ganchos.isolamento(_ev(w, 'Glob', pattern=str(apol) + '/**/*.py')))


def test_caminhos_relativos_e_casa_expandida(mundo):
    w = mundo['work']
    assert _negou(ganchos.isolamento(_ev(w, 'Read', file_path='../Apol/a.py')))
    assert ganchos.isolamento(_ev(w, 'Read', file_path='../Apollo/a.py')) is None
    assert _negou(ganchos.isolamento(_ev(w, 'Bash', command='cat ../Apol/a.py')))
    assert ganchos.isolamento(_ev(w, 'Bash', command='cat ../Apollo/a.py && ls ./src')) is None
    outro = Path(contextos.pasta_dados(mundo['cneo'])).name
    assert _negou(ganchos.isolamento(_ev(w, 'Read', file_path=f'~/.luzia/contextos/{outro}/luzia.db')))
    assert _negou(ganchos.isolamento(_ev(w, 'Bash', command=f'sqlite3 ~/.luzia/contextos/{outro}/luzia.db .dump')))
    assert _negou(ganchos.isolamento(_ev(w, 'PowerShell', command=f'Get-Content $env:USERPROFILE\\.luzia\\contextos\\{outro}\\x')))
    assert _negou(ganchos.isolamento(_ev(w, 'Bash', command='cat %USERPROFILE%\\.luzia\\luzia.db')))


def test_dados_do_proprio_contexto_abrem_e_os_dos_outros_nunca(mundo):
    w, apollo = mundo['work'], mundo['Apollo']
    proprios = Path(contextos.pasta_dados(mundo['cw']))
    assert ganchos.isolamento(_ev(w, 'Read', file_path=str(proprios / 'luzia.db'))) is None
    assert ganchos.isolamento(_ev(w, 'Bash', command=f'cat "{proprios}/dossie.md"')) is None
    assert ganchos.isolamento(_ev(w, 'Bash', command='cat ~/.luzia/contextos/work/dossie.md')) is None
    base = Path(contextos.base())
    contextos.definir(mundo['cw']['id'], isolamento='livre')  # com qualquer isolamento
    assert ganchos.isolamento(_ev(w, 'Read', file_path=str(mundo['Apol'] / 'a.py'))) is None
    assert _negou(ganchos.isolamento(_ev(w, 'Read', file_path=contextos.pasta_dados(mundo['cneo']) + '/luzia.db')))
    assert _negou(ganchos.isolamento(_ev(w, 'Read', file_path=str(base / 'luzia.db'))))  # a reserva antiga
    assert _negou(ganchos.isolamento(_ev(w, 'Bash', command=f'cp {base}/luzia.db-wal {apollo}')))


# 5 ------------------------------------------------------------------ sem SyntaxWarning
def test_contextos_compila_sem_syntax_warning():
    with warnings.catch_warnings():
        warnings.simplefilter('error', SyntaxWarning)
        compile(Path(contextos.__file__).read_text(encoding='utf-8'), contextos.__file__, 'exec')

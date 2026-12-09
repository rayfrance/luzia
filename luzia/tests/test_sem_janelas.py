"""O painel e os hooks nunca abrem janelas de terminal no Windows.

Causa do defeito (01/12/2026): o painel subia com DETACHED_PROCESS (sem console). No Windows, cada programa de console
que um processo sem console abre ganha uma janela nova; o painel consulta o servidor a cada 4 s e, sem entregas,
o estado rodava `git config` duas vezes. Resultado: duas janelas de terminal a cada 4 s, sem parar.
"""

import re
import subprocess
from pathlib import Path

from luzia import arquivos, cli, entregas

PACOTE = Path(__file__).resolve().parents[1]


def test_sem_janela_no_windows_e_nada_fora_dele(monkeypatch):
    monkeypatch.setattr(arquivos.sys, 'platform', 'win32')
    assert arquivos.sem_janela() == {'creationflags': subprocess.CREATE_NO_WINDOW}
    monkeypatch.setattr(arquivos.sys, 'platform', 'linux')
    assert arquivos.sem_janela() == {}


def test_painel_sobe_com_console_escondido_e_nao_sem_console(privado, monkeypatch):
    chamadas = []
    monkeypatch.setattr(cli.sys, 'platform', 'win32')
    monkeypatch.setattr(cli.subprocess, 'Popen', lambda *a, **k: chamadas.append(k))
    monkeypatch.setattr(cli, 'identidade_do_painel', lambda *a, **k: ('ok', {}))
    cli.start_panel()
    flags = chamadas[0]['creationflags']
    assert flags & subprocess.CREATE_NO_WINDOW
    assert not flags & subprocess.DETACHED_PROCESS  # sem console, os filhos (git) abririam janelas


def test_todo_subprocess_do_pacote_passa_sem_janela():
    """Guarda: nenhum `subprocess.run`/`Popen` novo pode esquecer o `sem_janela` (ou o CREATE_NO_WINDOW do painel)."""
    faltando = []
    for arquivo in sorted(PACOTE.glob('*.py')):
        texto = arquivo.read_text(encoding='utf-8')
        for m in re.finditer(r'subprocess\.(run|Popen)\(', texto):
            trecho = texto[m.start():m.start() + 400]
            fim = trecho.find('\n\n')
            trecho = trecho if fim < 0 else trecho[:fim]
            if 'sem_janela' not in trecho and 'creationflags' not in trecho:
                faltando.append(f'{arquivo.name}:{texto[:m.start()].count(chr(10)) + 1}')
    assert not faltando, f'subprocess sem sem_janela(): {faltando}'


def test_estado_do_painel_nao_roda_git_a_cada_consulta(privado, monkeypatch):
    """O painel pede o estado a cada 4 s: a configuração do git é lida uma vez por minuto, não a cada pedido."""
    from luzia import banco
    rodadas = []
    monkeypatch.setattr(entregas, '_CONFIG_GIT', {})
    monkeypatch.setattr(entregas, '_repo_configurado', lambda: PACOTE)
    monkeypatch.setattr(entregas, '_git', lambda repo, *args: rodadas.append(args) or 'Pessoa Teste\n')
    con = banco.conectar()
    try:
        for _ in range(5):
            entregas.diagnostico(con)
    finally:
        con.close()
    assert len(rodadas) == 2  # user.name e user.email, uma vez cada


def test_comandos_em_portugues_e_apelidos_antigos_aceitos():
    """Os comandos do plugin têm nomes em português; os nomes em inglês de antes continuam aceitos pela CLI."""
    nomes = {p.stem for p in (PACOTE / 'commands').glob('*.md')}
    assert nomes == {'hoje', 'painel', 'centelhas', 'acender', 'converter', 'entregas', 'dossie', 'contexto'}  # o catálogo da 0.6
    assert not nomes & {'career-map', 'triage', 'next-level', 'feedback-progress', 'feedback-skills-opportunities'}
    assert cli.APELIDOS == {'career-map': 'painel', 'triage': 'triagem', 'feedback-skills-opportunities': 'sessao',
                            'feedback-progress': 'entregas', 'next-level': 'trajetoria'}
    assert set(cli.APELIDOS) <= set(cli.COMANDOS)

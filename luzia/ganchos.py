"""Hooks rápidos da Luzia: decidem só com o registro de contextos (os, json), sem abrir o banco.

Rodam no `lz.py` antes de qualquer outro import, porque precisam valer também fora de contexto:
- PreToolUse: isolamento entre contextos (nega abrir pastas e dados de outro contexto) e o lembrete antes do commit;
- CwdChanged: a sessão mudou de pasta; avisa quando muda de contexto (ou sai de todos);
- UserPromptExpansion (`/luzia:*`): numa pasta sem contexto, avisa antes de o comando rodar.
Cada função devolve o objeto JSON a imprimir, ou None (nada a dizer).

Com LUZIA_PRIVATE vindo de fora (testes, perfil da banca) e sem contexto do processo, vale o modo antigo: nada é
negado por contexto e não há aviso de "pasta fora de contexto"; o lembrete do commit continua.
"""

from __future__ import annotations

import json
import os
import re

from . import contextos

FERRAMENTAS_COM_CAMINHO = {'Read': ('file_path',), 'Edit': ('file_path',), 'MultiEdit': ('file_path',),
                           'Write': ('file_path',), 'NotebookEdit': ('notebook_path',), 'Grep': ('path',),
                           'Glob': ('path', 'pattern')}

# Fim de um caminho num comando (texto já com barras normais): separador, aspas, espaço, metacaractere ou fim.
# Assim a pasta Apol não casa com Apollo.
_FIM = r'(?=[/"\'\s`;|&<>(),]|$)'
_FIM_TOKEN = re.compile(r'[\s"\'`;|&<>(),]')
_SEM_FIM = r'[^\s"\'`;|&<>(),]*'
# Caminhos relativos com ../ e nomes curtos 8.3 (ex.: PROJET~1): resolvidos a partir do cwd do evento.
_TOKEN_RESOLVER = re.compile(r'(?:^|(?<=[\s"\'`=(]))((?:\./)?(?:\.\./)+' + _SEM_FIM + '|' + _SEM_FIM + r'~\d' + _SEM_FIM + ')')


def _expandir(texto: str) -> str:
    """~, $HOME, ${HOME}, %USERPROFILE%, $env:USERPROFILE (e outras variáveis de ambiente) viram o caminho real."""
    casa = os.path.expanduser('~')
    texto = re.sub(r'(?i)\$\{?env:([A-Za-z_][A-Za-z0-9_]*)\}?',
                   lambda m: os.environ.get(m.group(1).upper(), os.environ.get(m.group(1), m.group(0))), texto)
    texto = re.sub(r'(?i)\$\{HOME\}|\$HOME(?![A-Za-z0-9_])|%USERPROFILE%|%HOMEDRIVE%%HOMEPATH%', lambda m: casa, texto)
    texto = re.sub(r'(^|[\s"\'`=(])~(?=[\\/\s"\'`;|&)]|$)', lambda m: m.group(1) + casa, texto)
    return os.path.expandvars(texto)


def _git_bash(caminho: str) -> str:
    """/c/Repo (Git Bash, MSYS) e /mnt/c/Repo (WSL) viram C:/Repo no Windows."""
    if os.name == 'nt':
        m = re.match(r'^(?:/mnt)?/([a-zA-Z])(/|$)(.*)', caminho.replace('\\', '/'))
        if m:
            return f'{m.group(1)}:/{m.group(3)}'
    return caminho


def _formas(caminho: str, cwd: str) -> list[str]:
    """O caminho absoluto nas formas que importam: relativo ao cwd do evento, com ~ e variáveis expandidas, e também
    a forma real (nomes curtos 8.3 e junções resolvidos por realpath). Compare sempre com `contextos.normal`."""
    c = _git_bash(_expandir(str(caminho).strip().strip('"\'')))
    if not c:
        return []
    absoluto = os.path.join(cwd, c) if cwd else os.path.abspath(c)
    formas = [os.path.normcase(os.path.normpath(absoluto))]
    try:
        real = os.path.normcase(os.path.realpath(absoluto))
    except (OSError, ValueError):
        real = ''
    if real and contextos.normal(real) != contextos.normal(formas[0]):
        formas.append(real)
    return formas


def _dados_protegidos() -> list[str]:
    """Os dados da Luzia que nenhuma sessão abre: os de todos os contextos (menos o próprio, ver `_negado`) e o banco
    antigo de `<base>` (a cópia de reserva da migração)."""
    b = contextos.base()
    return [os.path.join(b, 'contextos')] + [os.path.join(b, 'luzia.db' + s) for s in ('', '-wal', '-shm', '-journal')]


def _negado(formas: list[str], atual: dict, estrito: bool, dados: list[str]) -> bool:
    """O caminho (nas suas formas) é dado protegido da Luzia, ou é de outro contexto e o atual é estrito.

    O dono de um caminho é o contexto da pasta mais específica (`contextos.do_cwd`). A pasta de dados do próprio
    contexto nunca é negada."""
    if not formas:
        return False
    proprios = contextos.pasta_dados(atual)
    if any(contextos.dentro(f, proprios) for f in formas):
        return False
    for f in formas:
        if any(contextos.dentro(f, d) for d in dados):
            return True
        if estrito:
            dono = contextos.do_cwd(f)
            if dono is not None and dono.get('id') != atual.get('id'):
                return True
    return False


def _variantes(pasta: str) -> list[str]:
    """A pasta como pode aparecer num comando (já com barras normais, em minúsculas): C:/x e /c/x (Git Bash; também
    casa dentro de /mnt/c/x, do WSL)."""
    n = contextos.normal(pasta)
    return [v for v in dict.fromkeys((n, re.sub(r'^([a-z]):', lambda m: '/' + m.group(1), n))) if v]


def _caminhos_no_comando(comando: str, raizes: list[str], cwd: str) -> list[list[str]]:
    """Os caminhos do comando que caem numa das raízes (cada um nas suas formas), mais os relativos com ../ e os
    que têm nome curto 8.3, resolvidos a partir do cwd do evento."""
    texto = re.sub(r'[\\/]+', '/', _expandir(comando))
    t = texto.lower()
    achados: list[list[str]] = []
    for raiz in raizes:
        n = contextos.normal(raiz)
        for v in _variantes(raiz):
            for m in re.finditer(re.escape(v) + _FIM, t):
                fim = _FIM_TOKEN.search(t, m.end())
                achados.append([contextos.normal(n + t[m.end():fim.start() if fim else len(t)])])
    for m in _TOKEN_RESOLVER.finditer(texto):
        if m.group(1):
            achados.append(_formas(m.group(1), cwd))
    return achados


def _caminhos_de_arquivo(tool: str, ti: dict, cwd: str) -> list[list[str]]:
    caminhos = []
    base_glob = str(ti.get('path') or '') if tool == 'Glob' else ''
    for k in FERRAMENTAS_COM_CAMINHO.get(tool, ()):
        valor = str(ti.get(k) or '')
        if not valor:
            continue
        if tool == 'Glob' and k == 'pattern':  # o padrão vale a partir de `path` (ou do cwd); conta o prefixo fixo
            valor = re.split(r'[*?\[{]', valor, maxsplit=1)[0] or '.'
            caminhos.append(_formas(valor, (_formas(base_glob, cwd) or [cwd])[0] if base_glob else cwd))
        else:
            caminhos.append(_formas(valor, cwd))
    return caminhos


def isolamento(evento: dict) -> dict | None:
    """Numa sessão do contexto A com isolamento estrito, nega caminhos cujo dono é outro contexto (a pasta mais
    específica vence: subcontextos aninhados abrem os próprios arquivos). Os dados da Luzia de outro contexto e o
    banco antigo de `<base>` nunca se abrem, com qualquer isolamento; os dados do próprio contexto, sempre."""
    cwd = str(evento.get('cwd') or '')
    atual = contextos.do_cwd(cwd)
    if atual is None:
        return None
    ti = evento.get('tool_input') or {}
    if not isinstance(ti, dict):
        return None
    tool = evento.get('tool_name', '')
    estrito = atual.get('isolamento') == 'estrito'
    dados = _dados_protegidos()
    if tool in ('Bash', 'PowerShell'):
        comando = str(ti.get('command') or '')
        if not comando:
            return None
        raizes = list(dados)
        if estrito:
            raizes += [p for c in contextos.lista() if c.get('id') != atual['id'] for p in (c.get('pastas') or [])]
        caminhos = _caminhos_no_comando(comando, raizes, cwd)
    else:
        caminhos = _caminhos_de_arquivo(tool, ti, cwd)
    if not any(_negado(f, atual, estrito, dados) for f in caminhos):
        return None
    motivo = (f"Luzia · isolamento entre contextos: esta sessão é de \"{atual['nome']}\" e o caminho pedido é de "
              f"outro contexto (ou são dados da Luzia de outro contexto). Dados de um trabalho não entram no outro. "
              f"Se a pessoa quiser mesmo abrir pastas de outro contexto, ela pode mudar o isolamento com /luzia:contexto.")
    return {'systemMessage': f"✦ Luzia bloqueou o acesso a outro contexto (esta sessão é de {atual['nome']}).",
            'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                   'permissionDecisionReason': motivo}}


def antes_do_commit(evento: dict, modo_antigo: bool = False) -> dict | None:
    """Antes de um `git commit` numa pasta de contexto (ou em qualquer pasta, no modo antigo): um lembrete, sem bloquear."""
    ti = evento.get('tool_input') or {}
    cmd = ti.get('command', '') if isinstance(ti, dict) else ''
    if evento.get('tool_name') != 'Bash' or not isinstance(cmd, str) or 'git commit' not in cmd:
        return None
    if not modo_antigo and contextos.existe() and contextos.do_cwd(evento.get('cwd', '')) is None:
        return None
    return {'systemMessage': '✦ Luzia: antes de entregar, que tal praticar esta mudança com a Luzia? Depois do commit, '
                             '/luzia:entregas mostra o que é seu nela.',
            'hookSpecificOutput': {'hookEventName': 'PreToolUse',
                                   'additionalContext': 'A Luzia registra esta entrega. A pessoa pode praticar depois com a Luzia, em '
                                                        '/luzia:entregas, o que foi entregue.'}}


def pasta_mudou(evento: dict) -> dict | None:
    if not contextos.existe():
        return None
    antes = contextos.do_cwd(evento.get('old_cwd', ''))
    depois = contextos.do_cwd(evento.get('new_cwd', '') or evento.get('cwd', ''))
    if (antes or {}).get('id') == (depois or {}).get('id'):
        return None
    if depois is None:
        return {'systemMessage': '✦ Luzia: esta pasta não faz parte de nenhum contexto; a Luzia parou de acompanhar a sessão aqui.'}
    return {'systemMessage': f"✦ Luzia: agora no contexto {depois['nome']} ({contextos.TIPOS.get(depois.get('tipo'), '')}). "
                             'Os dados de cada contexto ficam separados.'}


def comando_fora(evento: dict) -> dict | None:
    """`/luzia:<algo>` numa pasta sem contexto: avisa antes (o próprio comando oferece incluir a pasta)."""
    nome = str(evento.get('command_name') or '')
    if not nome.startswith('luzia:') or nome == 'luzia:contexto':
        return None
    if not contextos.existe() or contextos.do_cwd(evento.get('cwd', '')) is not None:
        return None
    return {'systemMessage': '✦ Luzia: esta pasta não faz parte de nenhum contexto, então nada daqui entra na sua trajetória.',
            'hookSpecificOutput': {'hookEventName': 'UserPromptExpansion',
                                   'additionalContext': 'A pasta atual não pertence a nenhum contexto da Luzia. O comando '
                                                        'responde com as opções para incluir a pasta ou criar um contexto.'}}


def modo_antigo() -> bool:
    """LUZIA_PRIVATE veio de fora (testes, perfil da banca) e não é a pasta de dados de nenhum contexto: os ganchos
    rápidos seguem o modo de uma pasta só, sem negar nada por contexto nem avisar "fora de contexto"."""
    return bool(os.environ.get('LUZIA_PRIVATE')) and contextos.do_processo() is None


def tratar(evento: dict) -> tuple[bool, dict | None]:
    """(tratado, saída). `tratado`: o evento é só daqui e o resto da Luzia não precisa rodar."""
    nome = evento.get('hook_event_name')
    if nome not in ('PreToolUse', 'CwdChanged', 'UserPromptExpansion'):
        return False, None
    if modo_antigo():
        return True, (antes_do_commit(evento, modo_antigo=True) if nome == 'PreToolUse' else None)
    if nome == 'PreToolUse':
        return True, isolamento(evento) or antes_do_commit(evento)
    if nome == 'CwdChanged':
        return True, pasta_mudou(evento)
    return True, comando_fora(evento)


def imprimir(saida: dict | None) -> None:
    if saida:
        print(json.dumps(saida, ensure_ascii=True))


def env_sem_sessao() -> dict:
    """O ambiente para chamar `claude -p` em segundo plano: sem as variáveis da sessão que o abriu (no app desktop elas
    põem o CLI no modo mínimo, sem a conta da pessoa) e com a marca que desliga os hooks da Luzia no processo filho."""
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith('CLAUDE_CODE_') or k in ('CLAUDECODE', 'ANTHROPIC_BASE_URL', 'CLAUDE_PID', 'AI_AGENT'))}
    env['LUZIA_LEITURA'] = '1'
    return env

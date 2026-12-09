"""Observador de foco da Luzia: hooks do Claude Code (PostToolUse, UserPromptSubmit e SessionStart).

Roda localmente, sem chamar o modelo, só nos repositórios autorizados (`private/observer.json`).

- PostToolUse (edição de arquivo ou `git commit`): se o conceito de uma centelha aparece no que o agente escreveu, ela
  acende como **acesa pelo agente** (sem centelha que case, nasce uma do chat). Em foco (`ativo`), a Luzia oferece convertê-la.
- UserPromptSubmit: se o conceito aparece no **seu prompt** (você dirigiu), a centelha é acesa por você.
  Também oferece as centelhas que você mandou do painel (fila).
- Cada centelha muda de luz uma vez só: sem teto nem limite de captação (regras em docs/luzia-ux.md).
- Grava só o evento mascarado (horário, prisma, extensão, origem). Nunca o caminho, o código ou o texto do prompt.
- Tudo vai para o banco (`lumen`, `sessao_evento`, `lampejo`) por `banco.gravar_ou_pendurar`, com espera curta: se o banco
  estiver ocupado, o evento fica em `pendentes.jsonl` e a próxima escrita o absorve. O hook nunca levanta nem trava a sessão.
- SessionStart: se há algo a retomar (centelha convertendo, centelhas acesas pelo agente, fila), uma linha no fim da 1ª resposta.
- Modos do foco: `ativo` (em foco, com lampejos), `passivo` (em foco, em silêncio), `sob_demanda` (fora de foco).
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
if 'luzia' not in sys.modules:  # checkout de desenvolvimento; pelo lz.py o pacote já foi carregado
    sys.path.insert(0, str(HERE.parent))

from luzia import acoes, agente, arquivos, banco, jogo, porteiro, prismas, trajetoria  # noqa: E402

PRIVATE = arquivos.PRIVATE
CFG = PRIVATE / 'observer.json'
CLI = arquivos.CLI

AGENTES = ('claude-code', 'codex', 'cursor', 'antigravity', 'outro')
NOMES_FOCO = {
    'ativo': 'em foco',
    'passivo': 'em silêncio',
    'sob_demanda': 'fora de foco',
}

# Nomes compostos antigos (a migração e os prismas ainda não divididos usam) + as habilidades isoladas.
PALAVRAS_PADRAO = {
    'Domain-Driven Design (DDD)': ['Domain', 'Aggregate', 'ValueObject', 'Value Object', 'Entity', 'Repository', 'BoundedContext',
                                   'DomainEvent', 'agregado', 'objeto de valor', 'entidade', 'subdomínio', 'contexto delimitado', 'DDD'],
    'Arquitetura .NET / Clean Architecture': ['Interface', 'UseCase', 'Application', 'Infrastructure', 'DependencyInjection',
                                              'IServiceCollection', 'camada', 'injeção de dependência', 'desacopl', 'clean architecture'],
    'Testes e Qualidade / SQL': ['Test', 'xunit', 'Assert', 'Mock', 'Fact', 'teste', 'cobertura', 'SELECT', 'JOIN', 'índice'],
    'Back-end C# / .NET e Integrações': ['HttpClient', 'Controller', 'Integration', 'async Task', 'integração', 'endpoint', 'retry'],
    'Front-end (JS / Razor / React)': ['.cshtml', 'useState', 'fetch(', 'jQuery', 'componente', 'modal', 'razor'],
    'Programação Agêntica e Fluxo com IA': ['CLAUDE.md', 'AGENTS.md', '.claude', 'subagente', 'hook', 'skill', 'plan mode'],
    **prismas.PALAVRAS_PARTE,
}


def read_json(path: Path, default):
    return arquivos.ler_json(path, default)


def config() -> dict:
    return read_json(CFG, {'modo': 'ativo', 'autorizados': [], 'agente': 'claude-code'})


def definir_modo(modo: str) -> dict:
    cfg = config()
    cfg['modo'] = modo
    arquivos.gravar_json(CFG, cfg)
    return cfg




def plano() -> dict:
    return trajetoria.plano(banco.ESPERA_CURTA_MS)


def lacunas(plan: dict) -> dict[str, dict]:
    """Prismas ativos com as palavras do banco + do plano + padrão, o pct próprio e as centelhas com as palavras delas."""
    with trajetoria.abrir(banco.ESPERA_CURTA_MS) as con:
        t = jogo.luz(plan, con)
        do_banco = {p['nome']: p['palavras'] for p in trajetoria.prismas(con)}
        centelhas = jogo.para_casar(con)
    out = {}
    for p in t['prismas']:
        nome = p['nome']
        s = next((x for x in plan.get('skills', []) if x['nome'] == nome), {})
        palavras = (do_banco.get(nome) or []) + (s.get('palavras_chave') or []) + PALAVRAS_PADRAO.get(nome, [])
        out[nome] = {'palavras': list(dict.fromkeys(str(w) for w in palavras if w)), 'pct': p['pct'],
                     'centelhas': centelhas.get(nome, [])}
    return out or {k: {'palavras': p, 'pct': 0, 'centelhas': []} for k, p in PALAVRAS_PADRAO.items()
                   if not prismas.composto(k)}  # sem trajetória: só habilidades isoladas


_PARTES = re.compile(r'[A-ZÀ-Ý]+(?![a-zà-ÿ])|[A-ZÀ-Ý]?[a-zà-ÿ0-9]+')


def _padrao(palavra: str) -> str:
    """Termos compostos casam com ou sem separador: 'ValueObject' ~ 'value object' ~ 'value-object'."""
    if re.fullmatch(r'[\wÀ-ÿ ]+', palavra):
        partes = _PARTES.findall(palavra.replace('_', ' '))
        if len(partes) > 1:
            return r'[\s_-]?'.join(re.escape(x) for x in partes)
    return re.escape(palavra)


CONECTIVOS_PT = {'a', 'o', 'as', 'os', 'de', 'do', 'da', 'dos', 'das', 'e', 'em', 'no', 'na', 'nos', 'nas', 'para', 'com',
                 'por', 'pelo', 'pela', 'um', 'uma', 'ao', 'aos'}


def _especifico(texto: str, palavra: str) -> bool:
    """Uma centelha do chat só nasce de um termo com cara de conceito: composto ("Bounded Context", "ValueObject") ou
    escrito no texto como nome técnico (maiúscula, camelCase, dígito: "Aggregate", "OAuth2"). Palavras comuns em
    minúscula ("a revisão do requisito") não fazem nascer nada (rodada 4 do loop, 24/11)."""
    if len(_PARTES.findall(palavra)) > 1:
        conectivo = bool(CONECTIVOS_PT & {x.lower() for x in palavra.split()})  # "dia a dia", "passo a passo"
        if (palavra.isascii() and not conectivo) or '-' in palavra or '_' in palavra:  # a maiúscula conta no texto, não no banco
            return True
        # composto em português comum ("visão geral"): só vale escrito com maiúscula no texto, fora do começo da frase
    for m in re.finditer(r'(?<![A-Za-zÀ-ÿ0-9_])' + re.escape(palavra) + r'(?![A-Za-zÀ-ÿ0-9_])', texto, re.IGNORECASE):
        visto = m.group(0)
        if any(c.isdigit() for c in visto) or any(c.isupper() for c in visto[1:]):
            return True
        # "Guide rápido…": a maiúscula é da frase, não do termo; vale também o começo de linha e de item de lista
        inicio_de_frase = bool(re.search(r'(?:^|[.!?:\n])\s*(?:[-*•+]\s+)?$', texto[:m.start()]))
        if visto[0].isupper() and not inicio_de_frase:
            return True
    return False


def _casa(texto: str, palavra: str) -> bool:
    """Palavra inteira (não casa 'Test' em 'TestHelper'); um radical que não é palavra ('desacopl') casa como prefixo."""
    if not palavra or len(palavra) < 3:
        return False
    fim = '' if palavra in RADICAIS or not palavra[-1].isalnum() else r'(?![A-Za-zÀ-ÿ0-9_])'
    return bool(re.search(r'(?<![A-Za-zÀ-ÿ0-9_])' + _padrao(palavra) + fim, texto, re.IGNORECASE))


# Radicais das listas padrão: casam como prefixo de propósito.
RADICAIS = {'desacopl'}
# Termos genéricos demais para fazer nascer uma centelha do chat sozinhos (ainda ajudam a casar centelhas existentes).
GENERICOS = {w.lower() for w in ('Domain', 'Interface', 'Application', 'Test', 'Assert', 'Fact', 'teste', 'SELECT', 'JOIN',
                                  'Controller', 'endpoint', 'componente', 'modal', 'camada', 'hook', 'skill', 'fetch(',
                                  '.cshtml', '.claude', 'Integration', 'integração', 'Entity', 'Repository', 'Mock')}
# Sintaxe e rotina que todo código e toda sessão têm: nunca fazem nascer uma centelha do chat (teste com testadores, 24/11).
GENERICOS |= {'def', 'class', 'import', 'from', 'return', 'function', 'const', 'let', 'var', 'self', 'this', 'async',
              'await', 'print', 'pass', 'public', 'private', 'static', 'void', 'new', 'null', 'none', 'true', 'false',
              'commit', 'push', 'pull', 'git', 'feat', 'fix', 'docs', 'chore', 'código', 'code', 'arquivo', 'file'}
# Palavras de toda conversa com um agente (e prefixos de commit): nunca casam nem fazem nascer centelha, mesmo quando o
# modelo as pôs nas palavras de um prisma (ex.: "Agente" em Programação Agêntica dava +36 lm a qualquer prompt; 24/11).
COMUNS = {'agente', 'agentes', 'agent', 'agents', 'agêntico', 'agêntica', 'prompt', 'prompts', 'ia', 'ai', 'llm', 'claude',
          'codex', 'gemini', 'modelo', 'model', 'contexto', 'context', 'critério', 'critérios', 'princípio', 'princípios',
          'pacote', 'package', 'tarefa', 'task', 'pedido', 'resposta', 'pergunta', 'refactor', 'test', 'tests', 'style',
          'perf', 'build', 'ci', 'revert', 'wip',
          # termos genéricos de programação que o modelo às vezes põe nas palavras de um prisma (rodada 3, 24/11)
          'layer', 'layers', 'pattern', 'patterns', 'padrão', 'padrões', 'request', 'requests', 'response', 'responses',
          'função', 'funções', 'method', 'methods', 'método', 'métodos', 'módulo', 'modulo', 'module', 'objeto', 'object',
          'classe', 'variável', 'variable', 'valor', 'value', 'dados', 'data', 'api', 'apis', 'erro', 'error', 'bug',
          # nomes de builtins e identificadores de todo código: no código do agente não provam conceito (rodada 10, 25/11)
          'type', 'types', 'filter', 'filters', 'setup', 'query', 'queries', 'service', 'services', 'iterate', 'map',
          'list', 'dict', 'get', 'set', 'run', 'init', 'config', 'item', 'items', 'string', 'file', 'files',
          'typing', 'import', 'imports',
          # os mesmos em português, comuns em comentários e commits (rodada 13)
          'serviço', 'serviços', 'consulta', 'consultas', 'tipo', 'tipos', 'filtro', 'filtros', 'lista', 'listas',
          'arquivo', 'arquivos', 'configuração', 'itens', 'versão', 'versões', 'histórico'}
_SEM_ACENTO = str.maketrans('áàâãéêíóôõúüç', 'aaaaeeiooouuc')
COMUNS |= {w.translate(_SEM_ACENTO) for w in COMUNS}  # "funcao", "modulo": a mesma palavra escrita sem acento (rodada 11)
GENERICOS |= COMUNS


def detectar(texto: str, gaps: dict) -> list[str]:
    achadas = []
    for skill, info in gaps.items():
        for w in info['palavras']:
            if w and len(w) >= 3 and re.search(r'(?<![A-Za-z])' + re.escape(w), texto, re.IGNORECASE):
                achadas.append(skill)
                break
    return achadas


def authorized(cwd, cfg: dict) -> bool:
    """O cwd é um repositório autorizado ou uma subpasta dele (nunca uma pasta irmã com o mesmo prefixo)."""
    return porteiro.autorizado(cwd, cfg)




def sessao_id(event: dict) -> str:
    return hashlib.sha256(event.get('session_id', '').encode()).hexdigest()[:8]


# ------------------------------------------------------------------ foco sem hooks (comando `foco` da CLI)
LIMITE_DIFF = 200_000


def sessao_do_foco(cwd: str, sessao: str = '') -> str:
    """Id da sessão do `foco`: o informado, ou um id diário por pasta (um reconhecimento por prisma por dia e pasta)."""
    bruto = sessao or f"foco|{cwd.replace(chr(92), '/').lower()}|{date.today().isoformat()}"
    return sessao_id({'session_id': bruto})


def _git(cwd: str, *args: str):
    import subprocess  # import tardio: só o comando `foco` chama o git; o hook não paga por isso

    return subprocess.run(['git', '-C', cwd, *args], capture_output=True, timeout=20, encoding='utf-8', errors='replace',
                          **arquivos.sem_janela())


def adicionado_nos_arquivos(caminhos: list[str], cwd: str) -> str:
    """Só as linhas **acrescentadas** pelo `git diff` dos caminhos (contra o HEAD; arquivo novo conta inteiro) + os nomes.

    O código é lido em memória e nunca gravado. Levanta RuntimeError com a mensagem para a pessoa se não for um repositório git.
    """
    import subprocess

    try:
        dentro = _git(cwd, 'rev-parse', '--is-inside-work-tree')
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError(f'não consegui rodar o git ({type(e).__name__})') from e
    if dentro.returncode != 0:
        raise RuntimeError('esta pasta não é um repositório git: o foco lê as mudanças pelo git diff')
    partes = [_git(cwd, 'diff', 'HEAD', '--unified=0', '--no-color', '--', *caminhos).stdout
              or _git(cwd, 'diff', '--unified=0', '--no-color', '--', *caminhos).stdout]  # repositório sem commits: só o diff do índice
    novos = [c for c in _git(cwd, 'ls-files', '--others', '--exclude-standard', '--', *caminhos).stdout.splitlines() if c]
    for novo in novos:  # arquivo ainda fora do git: o diff contra o vazio é o arquivo todo
        partes.append(_git(cwd, 'diff', '--no-index', '--unified=0', '--no-color', '--', os.devnull, novo).stdout)
    linhas = [l[1:] for texto in partes for l in texto.splitlines() if l.startswith('+') and not l.startswith('+++')]
    nomes = [Path(c).name for c in caminhos]
    return ' '.join(nomes + linhas)[:LIMITE_DIFF]


def situacao_do_foco(cwd: str) -> tuple[str, str]:
    """('ok' | 'fora_de_foco' | 'nao_autorizado', modo): confira antes de ler qualquer código ou prompt."""
    cfg = config()
    modo = cfg.get('modo', 'ativo')
    if not authorized(cwd, cfg):
        return 'nao_autorizado', modo
    return ('fora_de_foco' if modo == 'sob_demanda' else 'ok'), modo


def foco(origem: str, texto: str, cwd: str, sessao: str = '', ext: str = '') -> dict:
    """O mesmo reconhecimento dos hooks para agentes sem hooks (Antigravity, Codex, Cursor).

    `origem`: 'prompt' (texto do pedido da pessoa) ou 'agente' (o que o agente escreveu). Nada do texto é gravado.
    Devolve `situacao`, `modo`, `achados` (de `reconhecer_em`) e `gaps`.
    """
    situacao, modo = situacao_do_foco(cwd)
    if situacao != 'ok':
        return {'situacao': situacao, 'modo': modo, 'achados': [], 'gaps': {}}
    gaps = lacunas(plano())
    achados = reconhecer_em(texto, origem, sessao_do_foco(cwd, sessao), modo, 'prompt' if origem == 'prompt' else ext or 'arquivo',
                            'foco', gaps)
    return {'situacao': 'ok', 'modo': modo, 'achados': achados, 'gaps': gaps}


def saida(evento: str, contexto: str) -> None:
    print(json.dumps({'hookSpecificOutput': {'hookEventName': evento, 'additionalContext': contexto}}, ensure_ascii=True))


def sem_quebrar(funcao):
    """O observador nunca atrapalha a sessão: erro do banco ou de qualquer parte vira linha no erros.log (só o tipo)."""
    @functools.wraps(funcao)
    def protegida(*args, **kwargs):
        try:
            return funcao(*args, **kwargs)
        except Exception as e:
            arquivos.registrar_erro(f'observer {funcao.__name__}', e)
    return protegida


RUBRICA_LAMPEJO = ('rubrica 0-4 (0 não explicou, 1 descreveu o código, 2 explicou o porquê, 3 comparou com alternativa, '
                   '4 ligou ao conceito e aos trade-offs)')


def _onde(chave: str, ext: str) -> str:
    """Onde a luz apareceu, sem caminho nem código: o dia, a hora e, no código do agente, só a extensão."""
    agora_ = datetime.now()
    base = f'chat de {agora_:%d/%m}, {agora_:%H:%M}'
    return base + (f' · {ext}' if chave == 'agente' and ext and ext not in ('prompt', 'arquivo', 'foco') else '')


def _id_chat(prisma: str, termo: str) -> str:
    """Id da centelha do chat: 8 hex (as da meta têm 4), para dois conceitos nunca caírem na mesma centelha."""
    return hashlib.sha1(f'chat|{prisma}|{termo.lower()}'.encode('utf-8')).hexdigest()[:8]


def _nova(prisma: str, termo: str, chave: str, prog: dict) -> dict:
    """Centelha que nasce do chat quando nenhuma da meta casa com o conceito (o título traz o termo, nunca o texto)."""
    porque = (f'Você pediu ao agente falando em "{termo}". Quem dirigiu o conceito foi você, então a luz já veio própria.'
              if chave == 'prompt' else
              f'O agente aplicou {termo} na sua sessão. Explicar por que ele fez assim converte essa luz.')
    titulo = f'{termo} no seu pedido ao agente' if chave == 'prompt' else f'Por que o agente usou {termo}'
    f = {'titulo': titulo, 'tipo': 'explicar', 'duracao_min': 5, 'skill_plano': prisma}
    lm, conta = jogo.valor(f, {}, prog)
    return {'titulo': titulo, 'tipo': 'explicar', 'duracao_min': 5, 'valor_lm': lm, 'conta': conta,
            'conteudo': {'skill': prisma, 'palavras': [termo], 'conceitos': [termo], 'titulo_curto': termo,
                         'porque': porque, 'por_que': porque}}


def reconhecer_em(texto: str, origem: str, sid: str, modo: str, ext: str, ferramenta: str, gaps: dict) -> list[dict]:
    """O reconhecimento do foco, uma só implementação (hooks e comando `foco`).

    `origem` é 'prompt' (a pessoa dirigiu o conceito: a centelha é acesa por você) ou 'agente' (o agente aplicou: a
    centelha apagada passa a acesa pelo agente). O texto casa com as palavras das centelhas de cada prisma; sem nenhuma que
    case, o primeiro termo do prisma que aparece cria uma centelha do chat (uma por prisma por evento). Nada do texto
    é gravado. Devolve o que aconteceu por centelha: `skill`, `centelha`, `titulo`, `estado`, `lm`, `luz`, `novo`,
    `mudou` e `provisorio` (True se o banco estava ocupado e o resultado não foi confirmado).
    """
    chave = 'prompt' if origem == 'prompt' else 'agente'
    onde = _onde(chave, ext)
    prog = {n: {'pct': i.get('pct', 0)} for n, i in gaps.items()}
    achados = []
    # o nome de um prisma (de qualquer prisma da trajetória) sozinho não é um conceito: "o que é DDD?" não acende nada
    nomes = {n for p in gaps for n in (p.lower(), prismas.nome_curto(p).lower())}
    nomes |= {w for p in gaps for w in re.findall(r'[a-zà-ÿ0-9#+]+', p.lower()) if len(w) >= 4}  # "qualidade" sozinha
    nomes |= COMUNS  # "agente", "prompt", "contexto"...: de toda conversa, não provam conceito nenhum
    nomes |= {re.sub(r'[\s_-]+', '', n) for n in nomes}  # "Value Object" também barra "ValueObject"
    # termos compostos que casaram em qualquer prisma: uma parte deles sozinha ("Architecture" em "Architecture
    # Decision Records") não faz nascer outra centelha
    todas = [w for info in gaps.values() for w in [*info.get('palavras', []),
                                                    *(x for c in info.get('centelhas', []) for x in c.get('palavras', []))]]
    compostos = {w.lower() for w in todas if len(_PARTES.findall(w)) > 1 and _casa(texto, w)}
    for prisma, info in gaps.items():
        # a parte de um composto que casou ("Arquitetura" em "Arquitetura Limpa") também não acende a centelha de outro prisma
        acertos = [c for c in info.get('centelhas', [])
                   if any(_casa(texto, w) for w in c['palavras'] if w.lower() not in nomes
                          and not any(w.lower() in k and w.lower() != k for k in compostos))]
        if acertos and all(c['estado'] == 'descartada' for c in acertos):
            continue  # a pessoa descartou este conceito: a Luzia respeita
        vivos = [c for c in acertos if c['estado'] != 'descartada']
        if chave == 'agente':  # acende a apagada que mais vale; sem apagada, só registra a evidência da primeira
            vivos.sort(key=lambda c: (c['estado'] != 'apagada', -int(c.get('lm') or 0)))
        else:  # o prompt só faz nascer ou acender centelhas do chat; as da meta passam pela conversa e pela rubrica
            vivos = [c for c in vivos if c.get('origem') == 'chat'] if vivos else []
            if acertos and not vivos:
                continue
        alvo = (vivos[0]['id'], vivos[0].get('titulo'), None, vivos[0].get('lm')) if vivos else None
        if alvo is None:
            # na ordem das palavras do prisma, pulando um termo contido em outro que também casou
            # ("Dependency Injection", não só "Dependency"; mas "Aggregate" continua antes de "subdomínio")
            casados = [w for w in info.get('palavras', []) if w.lower() not in GENERICOS and w.lower() not in nomes
                       and re.sub(r'[\s_-]+', '', w.lower()) not in nomes
                       and _casa(texto, w) and (chave != 'prompt' or _especifico(texto, w))  # luz própria pede termo de conceito
                       and not any(w.lower() in c and w.lower() != c for c in compostos)]
            termo = next((w for w in casados if not any(w.lower() in o.lower() and w.lower() != o.lower()
                                                        for o in casados)), None)
            if termo is None:
                continue
            nova = _nova(prisma, termo, chave, prog)
            alvo = (_id_chat(prisma, termo), termo, nova, nova['valor_lm'])
        cid, titulo, nova, lm = alvo
        estado: dict = {}
        r = jogo.reconhecer(sid, chave, prisma, cid, nova, onde, ext, ferramenta, modo,
                            interveio=modo == 'ativo', estado=estado)
        if r:
            if estado.get('provisorio'):
                r = {**r, 'lm': int(lm or 0)}
            achados.append({'skill': prisma, 'titulo': titulo, **r, 'provisorio': bool(estado.get('provisorio'))})
    return achados


CODIGO = {'.py', '.js', '.ts', '.tsx', '.jsx', '.cs', '.java', '.go', '.rb', '.php', '.sql', '.cshtml', '.razor', '.vue',
          '.kt', '.swift', '.rs', '.c', '.cpp', '.h', '.sh', '.ps1', '.html', '.css', '.scss', '.dart', '.scala', 'commit'}


def emitir(evento: str, contexto: str = '', visivel: str = '', **extra) -> None:
    """Uma saída de hook: `visivel` vai para a pessoa (systemMessage); `contexto`, só para o modelo."""
    out: dict = {}
    if visivel:
        out['systemMessage'] = visivel
    especifico = {k: v for k, v in extra.items() if v not in (None, '')}
    if contexto:
        especifico['additionalContext'] = contexto
    if especifico:
        out['hookSpecificOutput'] = {'hookEventName': evento, **especifico}
    if out:
        print(json.dumps(out, ensure_ascii=True))


def _curto(skill: str) -> str:
    return prismas.nome_curto(skill)


def cartao_refletida(skill: str, titulo: str, centelha: str = '', lm: int = 0, provisorio: bool = False) -> str:
    """Contexto ao modelo quando o agente aplica um conceito: o cartão vai no fim da resposta (o Stop mostra se faltar)."""
    curto = prismas.nome_curto(skill)
    if provisorio:  # banco ocupado: o resultado ainda não foi confirmado, então não convida a converter
        return (f'[Luzia · em foco · acesa pelo agente] O código que o agente acabou de escrever aplica "{titulo}" ({skill}). '
                'A centelha foi acesa pelo agente, a confirmar (o banco estava ocupado). Termine a tarefa normalmente e, no '
                f'FIM, em UMA linha, sem perguntas: "✦ Centelha da sessão · {curto} · {titulo} · acesa pelo agente (a confirmar)"')
    return (
        f'[Luzia · em foco · acesa pelo agente] O código que o agente acabou de escrever aplica "{titulo}" ({skill}). Quem aplicou '
        f'foi o agente: a centelha foi acesa pelo agente e soma {lm} lm à luz refletida do prisma, até a pessoa converter. '
        'Termine a tarefa normalmente. Só no FIM da resposta, mostre em no máximo 3 linhas:\n'
        f'✦ Luzia · centelha da sessão: "{titulo}" ({curto}) · acesa pelo agente · vale {lm} lm · /luzia:converter {titulo}\n'
        '<1 linha: onde o conceito aparece concretamente nesta mudança>\n'
        '▸ Converter com a Luzia: ela guia você até dominar o conceito, e a centelha acende como acesa por você.\n'
        'Depois, use AskUserQuestion com "Converter agora" e "Depois". Converter agora: rode '
        f'`{CLI} fazer "{titulo}" --onde aqui` e siga o roteiro. Depois: nada a fazer (a centelha continua acesa pelo agente).'
    )


def _leitura_passiva(cfg: dict) -> bool:
    return cfg.get('leitura', 'passiva') == 'passiva'


@sem_quebrar
def ao_enviar_prompt(event: dict, cfg: dict) -> None:
    """UserPromptSubmit: sinal para a leitura (ou luz própria pela palavra, no modo antigo), a fila e os avisos."""
    from luzia import leitura
    sid, modo = sessao_id(event), cfg.get('modo', 'ativo')
    partes, visiveis = [], []
    if modo != 'sob_demanda':
        gaps = lacunas(plano())
        if _leitura_passiva(cfg):
            texto = event.get('prompt', '')
            st = leitura.estado(sid)
            if detectar(texto, gaps) or any(p.get('mostrada') for p in st.get('perguntas') or []):
                leitura.anotar_sinal(sid, 'prompt', event.get('transcript_path', ''))
        else:
            for r in reconhecer_em(event.get('prompt', ''), 'prompt', sid, modo, 'prompt', 'prompt', gaps):
                if modo == 'ativo' and r['mudou'] and not r['provisorio']:
                    visiveis.append(f'✦ A centelha {r["titulo"]} foi acesa por você · +{r["lm"]} lm na sua luz própria')
                    partes.append(f'[Luzia · em foco · acesa por você] A pessoa DIRIGIU "{r["titulo"]}" ({r["skill"]}) neste pedido: a '
                                  f'centelha foi acesa por ela (+{r["lm"]} lm na luz própria). Ela já vê o aviso; responda normalmente.')
        visiveis += leitura.avisos_para_mostrar(sid)
    try:  # espera curta: o hook não pode travar a sessão; sem a fila, o resto do aviso sai igual
        pend = [f for f in acoes.fila(banco.ESPERA_CURTA_MS) if sid not in f.get('oferecida_em', [])]
    except Exception as e:
        arquivos.registrar_erro('observer fila', e)
        pend = []
    if pend:
        item = pend[0]
        titulo = item.get('titulo', '')
        try:
            acoes.marcar_oferecida(item['id'], sid, banco.ESPERA_CURTA_MS)
        except Exception as e:
            arquivos.registrar_erro('observer fila', e)
        visiveis.append(f'✦ Luzia: a centelha "{titulo}" que você separou no painel está esperando. '
                        f'Para praticar com a Luzia agora: /luzia:converter {titulo}')
        partes.append(f'[Luzia · fila] A pessoa separou no painel a centelha "{titulo}" para praticar. Ela já vê o aviso. '
                      f'Se ela pedir para praticar agora, rode `{CLI} fazer "{titulo}" --onde aqui` e siga o roteiro.')
    try:  # pedidos do painel que precisam do modelo do agente: anuncia cada um uma vez
        for ped in agente.pendentes():
            if ped.get('origem') == 'painel' and not ped.get('anunciado_em'):
                partes.append(
                    f'[Luzia · pedido ao modelo] A pessoa pediu pelo painel algo que precisa do modelo da sessão '
                    f'(pedido {ped["id"]}, {ped.get("rotulo", "")}). Depois de responder ao que ela disse, rode `{CLI} pendentes` e siga o bloco '
                    'LUZIA_AGENTE.')
                agente.marcar_anunciado(ped['id'])
    except Exception as e:
        arquivos.registrar_erro('observer pedido ao modelo', e)
    st = leitura.estado(sid)
    if st.get('leitura_pendente') and not st.get('leitura_pedida_ao_chat'):
        leitura.atualizar(sid, leitura_pedida_ao_chat=leitura.agora())
        partes.append(f'[Luzia · leitura da sessão] A leitura em segundo plano não rodou ({st.get("leitura_erro", "")}). '
                      f'Depois de responder, rode `{CLI} ler-sessao {sid} --pelo-agente` e siga o bloco LUZIA_AGENTE.')
    if partes or visiveis:
        emitir('UserPromptSubmit', '\n'.join(partes), '\n'.join(visiveis))


@sem_quebrar
def ao_usar_ferramenta(event: dict, cfg: dict) -> None:
    """PostToolUse: luz refletida quando o agente aplica um conceito da sua trajetória, só em código."""
    from luzia import leitura
    modo = cfg.get('modo', 'ativo')
    if modo == 'sob_demanda':
        return
    tool, ti = event.get('tool_name', ''), event.get('tool_input') or {}
    if tool == 'Bash':
        cmd = ti.get('command', '')
        if 'git commit' not in cmd:
            return
        texto, ext = cmd, 'commit'
    else:
        caminho = ti.get('file_path', '')
        edits = ' '.join(e.get('new_string', '') for e in ti.get('edits', []) if isinstance(e, dict))
        texto = ' '.join([ti.get('content', ''), ti.get('new_string', ''), edits])
        ext = Path(caminho).suffix.lower() or 'arquivo'
    if ext not in CODIGO:  # .md, .json, .txt: o agente escrever o termo num documento não é aplicar o conceito
        return
    sid = sessao_id(event)
    gaps = lacunas(plano())
    achados = [r for r in reconhecer_em(texto, 'agente', sid, modo, ext, tool, gaps) if r['mudou']]
    if not achados:
        return
    leitura.anotar_sinal(sid, 'agente', event.get('transcript_path', ''))
    r = max(achados, key=lambda x: x['lm'])
    if modo == 'ativo':
        st = leitura.estado(sid)
        cartoes = [c for c in st.get('cartoes') or [] if c.get('centelha') != r['centelha']]
        cartoes.append({'centelha': r['centelha'], 'titulo': r['titulo'], 'prisma': r['skill'], 'lm': r['lm']})
        leitura.atualizar(sid, cartoes=cartoes[-3:])
        emitir('PostToolUse', cartao_refletida(r['skill'], r['titulo'], r['centelha'], r['lm'], provisorio=r['provisorio']))


@sem_quebrar
def ao_terminar_resposta(event: dict, cfg: dict) -> None:
    """Stop: o cartão visível da centelha da sessão e a pergunta da leitura; dispara a leitura em segundo plano."""
    from luzia import leitura
    sid = sessao_id(event)
    if event.get('transcript_path'):
        leitura.atualizar(sid, transcript=event['transcript_path'])
    linhas = []
    if cfg.get('modo', 'ativo') == 'ativo':
        st = leitura.estado(sid)
        ja_mostrou = 'Centelha da sessão' in str(event.get('last_assistant_message') or '')
        for c in ([] if ja_mostrou else (st.get('cartoes') or [])[-1:]):
            linhas.append(f'✦ Centelha da sessão · {_curto(c["prisma"])} · {c["titulo"]} · acesa pelo agente · {c["lm"]} lm para '
                          f'converter com a Luzia: /luzia:converter {c["titulo"]}')
        leitura.atualizar(sid, cartoes=[])
        linhas += leitura.avisos_para_mostrar(sid)
    try:
        leitura.disparar(sid)
    except Exception as e:
        arquivos.registrar_erro('observer leitura', e)
    if linhas:
        emitir('Stop', visivel='\n'.join(linhas[:3]))


@sem_quebrar
def antes_de_compactar(event: dict, cfg: dict) -> None:
    """PreCompact: a conversão em andamento sobrevive ao resumo; a leitura final roda antes."""
    from luzia import leitura
    sid = sessao_id(event)
    try:
        leitura.disparar(sid, forcar=True)
    except Exception as e:
        arquivos.registrar_erro('observer leitura', e)
    andamento = jogo.convertendo(banco.ESPERA_CURTA_MS)
    if andamento:
        print(f'Preserve no resumo: a pessoa está praticando com a Luzia a centelha "{andamento[0].get("titulo", "")}". '
              f'Para continuar depois do resumo, rode `{CLI} fazer "{andamento[0].get("titulo", "")}" --onde aqui`.')


@sem_quebrar
def ao_encerrar(event: dict, cfg: dict) -> None:
    from luzia import leitura
    sid = sessao_id(event)
    leitura.atualizar(sid, fim=leitura.agora(), motivo_fim=str(event.get('reason') or ''))
    leitura.disparar(sid, forcar=True)


@sem_quebrar
def ao_falhar_ferramenta(event: dict, cfg: dict) -> None:
    """PostToolUseFailure (Bash): o mesmo erro duas vezes vira um convite a entender a causa (uma vez por erro)."""
    from luzia import leitura
    if event.get('tool_name') not in ('Bash', 'PowerShell') or event.get('is_interrupt'):
        return
    erro = str(event.get('error') or '')
    linhas = [l.strip() for l in erro.splitlines() if l.strip() and not l.startswith('Exit code')]
    if not linhas:
        return
    chave = hashlib.sha1(re.sub(r'\d+', '#', linhas[-1])[:200].encode('utf-8')).hexdigest()[:10]
    sid = sessao_id(event)
    st = leitura.estado(sid)
    erros = st.get('erros') or {}
    erros[chave] = int(erros.get(chave) or 0) + 1
    leitura.atualizar(sid, erros=erros)
    if erros[chave] == 2 and cfg.get('modo', 'ativo') == 'ativo':
        leitura.anotar_sinal(sid, 'erro', event.get('transcript_path', ''))
        emitir('PostToolUseFailure',
               '[Luzia] O mesmo erro apareceu duas vezes nesta sessão. Antes de tentar de novo, explique em uma frase a causa '
               'provável, para a pessoa entender o que está acontecendo.',
               '✦ Luzia: o mesmo erro apareceu duas vezes. Entender a causa antes de corrigir é o que fica com você.')


@sem_quebrar
def na_espera(event: dict, cfg: dict) -> None:
    """SubagentStart / TaskCreated: enquanto o agente trabalha, sugere tornar própria uma centelha (a cada 20 min)."""
    from luzia import leitura
    if cfg.get('modo', 'ativo') != 'ativo':
        return
    sid = sessao_id(event)
    st = leitura.estado(sid)
    ultimo = st.get('espera_aviso_em')
    if ultimo:
        try:
            if datetime.now() - datetime.fromisoformat(ultimo) < __import__('datetime').timedelta(minutes=leitura.ESPERA_ENTRE_AVISOS_MIN):
                return
        except ValueError:
            pass
    with trajetoria.abrir(banco.ESPERA_CURTA_MS) as con:
        refletidas = jogo.avancos(con, estado='refletida', historico=False)
    if not refletidas:
        return
    f = max(refletidas, key=lambda x: int(x.get('valor_lm') or 0))
    leitura.atualizar(sid, espera_aviso_em=leitura.agora())
    emitir(event.get('hook_event_name', 'SubagentStart'),
           visivel=f'✦ Luzia: enquanto o agente trabalha, que tal praticar com a Luzia "{f.get("titulo", "")}" '
                   f'({_curto(f.get("skill_plano") or f.get("skill") or "")}, vale {f.get("valor_lm")} lm)? '
                   f'Abra pelo painel ou rode /luzia:converter {f.get("titulo", "")} numa sessão nova.')


def _diagnostico_rapido() -> list[str]:
    """Só o que impede a Luzia de funcionar, com o conserto. Vazio quando está tudo bem."""
    import shutil
    faltas = []
    if not shutil.which('claude'):
        faltas.append('o comando `claude` não está no PATH do terminal: a leitura da sessão fica para o chat')
    try:
        with trajetoria.abrir(banco.ESPERA_CURTA_MS) as con:
            con.execute('SELECT 1 FROM avanco LIMIT 1')
    except Exception:
        faltas.append('o banco da Luzia não abriu agora: rode /luzia:hoje para ver o detalhe')
    return faltas


@sem_quebrar
def ao_iniciar_sessao(event: dict, cfg: dict) -> None:
    """SessionStart: contexto (visível), título da sessão aberta pelo painel, boas-vindas, check e o que retomar."""
    from luzia import contextos, leitura
    sid = sessao_id(event)
    fonte = event.get('source', 'startup')
    dados = {'cwd': event.get('cwd', ''), 'transcript': event.get('transcript_path', '')}
    if event.get('model'):
        dados['modelo'] = event['model']
    if fonte in ('startup', 'clear'):
        dados['inicio'] = leitura.agora()
    leitura.atualizar(sid, **dados)
    ctx = contextos.do_cwd(event.get('cwd', '')) if contextos.existe() else None
    visivel, partes, titulo = [], [], None
    nome_ctx = f"{ctx['nome']} ({contextos.TIPOS.get(ctx.get('tipo'), '')})" if ctx else ''
    abrir = read_json(PRIVATE / 'abrir_sessao.json', {})
    if fonte == 'startup' and abrir.get('titulo') and abrir.get('quando'):
        try:
            recente = (datetime.now() - datetime.fromisoformat(abrir['quando'])).total_seconds() < 600
        except ValueError:
            recente = False
        if recente and not event.get('session_title'):
            titulo = f"Luzia · {abrir['titulo']}"[:80]
            arquivos.gravar_json(PRIVATE / 'abrir_sessao.json', {})
    if fonte == 'compact':
        andamento = jogo.convertendo(banco.ESPERA_CURTA_MS)
        if andamento:
            partes.append(f'[Luzia] A pessoa estava praticando a centelha "{andamento[0].get("titulo", "")}". Para continuar, '
                          f'rode `{CLI} fazer "{andamento[0].get("titulo", "")}" --onde aqui`.')
        emitir('SessionStart', '\n'.join(partes))
        return
    faltas = _diagnostico_rapido()
    if faltas:
        visivel.append('✦ Luzia · atenção: ' + '; '.join(faltas) + '.')
    plan = plano()
    if not plan:  # primeira sessão do contexto: boas-vindas e triagem ali mesmo
        visivel.insert(0, f'✦ Luzia{" · " + nome_ctx if nome_ctx else ""}: ainda não conheço a sua meta neste contexto. '
                          'Diga "Luzia, vamos começar" para a triagem (uns 10 min).')
        partes.append(f'[Luzia · primeira sessão] A trajetória deste contexto ainda não existe. Se a pessoa disser que quer '
                      f'começar, conduza a triagem: rode `{CLI} triagem` e siga o roteiro que ele imprime.')
        emitir('SessionStart', '\n'.join(partes), '\n'.join(visivel), sessionTitle=titulo)
        return
    if cfg.get('modo', 'ativo') in ('sob_demanda', 'passivo'):
        if titulo or visivel:
            emitir('SessionStart', visivel='\n'.join(visivel), sessionTitle=titulo)
        return
    andamento = jogo.convertendo(banco.ESPERA_CURTA_MS)
    t = jogo.luz(plan, espera_ms=banco.ESPERA_CURTA_MS)
    refletidas = t['n_converter'] - len(andamento)
    try:
        fila = acoes.fila(banco.ESPERA_CURTA_MS)
    except Exception as e:
        arquivos.registrar_erro('observer fila', e)
        fila = []
    resumo = []
    if andamento:
        resumo.append(f'praticando "{andamento[0].get("titulo", "")}"')
    if fila:
        resumo.append(f'"{fila[0].get("titulo", "")}" esperando no painel')
    if refletidas > 0:
        resumo.append(f"{refletidas} {'centelha acesa' if refletidas == 1 else 'centelhas acesas'} pelo agente")
    linha = f'✦ Luzia{" · " + nome_ctx if nome_ctx else ""}'
    linha += (': ' + '; '.join(resumo) + ' · /luzia:hoje') if resumo else ': acompanhando esta sessão.'
    visivel.insert(0, linha)
    contexto = ''
    if resumo:
        contexto = f"[Luzia · em foco · início] {'; '.join(resumo)}. A pessoa já vê este aviso. Não interrompa o que ela pedir."
    else:
        apagadas = sum(p['n_apagada'] for p in t['prismas'])
        if apagadas and not t['propria']:  # logo depois da triagem: só centelhas por acender e nenhuma da pessoa ainda
            frase = f"{apagadas} {'centelha' if apagadas == 1 else 'centelhas'} na sua meta para acender"
            visivel[0] = f'✦ Luzia{" · " + nome_ctx if nome_ctx else ""}: {frase} · /luzia:hoje para começar.'
            contexto = ('[Luzia · em foco · início] A trajetória está pronta e ainda não há centelhas da pessoa. No FIM da sua '
                        f'primeira resposta, em UMA linha, exatamente assim: "✦ Luzia (em foco): {frase} · /luzia:hoje para começar."')
    emitir('SessionStart', contexto, '\n'.join(visivel), sessionTitle=titulo)


def main(bruto: bytes | None = None) -> None:
    """`bruto`: o evento já lido do stdin (o `lz.py` lê antes, para o porteiro barrar sem importar o resto)."""
    try:  # o Claude Code envia UTF-8; o pipe do Windows usaria a página de código local e estragaria os acentos
        if bruto is None:
            bruto = sys.stdin.buffer.read()
        event = json.loads(bruto.decode('utf-8', errors='replace'))
    except Exception:
        return
    if not isinstance(event, dict):  # o Claude Code manda um objeto; qualquer outra coisa é ignorada em silêncio
        return
    cfg = read_json(CFG, {'modo': 'ativo', 'autorizados': []})
    if not authorized(event.get('cwd', ''), cfg):
        return
    nome = event.get('hook_event_name')
    tratar = {'UserPromptSubmit': ao_enviar_prompt, 'SessionStart': ao_iniciar_sessao, 'Stop': ao_terminar_resposta,
              'PreCompact': antes_de_compactar, 'SessionEnd': ao_encerrar, 'PostToolUseFailure': ao_falhar_ferramenta,
              'SubagentStart': na_espera, 'TaskCreated': na_espera}.get(nome, ao_usar_ferramenta)
    try:
        tratar(event, cfg)
    except Exception as e:  # o observador nunca deve atrapalhar a sessão, mas o erro fica registrado
        arquivos.registrar_erro(f"observer {nome or ''}", e)


if __name__ == '__main__':
    main()

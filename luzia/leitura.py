"""Leitura passiva da sessão: o modelo da própria sessão decide o que é luz própria e o que é luz refletida.

Como funciona (docs/specs/2026-12-09-contextos.md, "Luz própria e refletida"):
1. Os hooks anotam sinais baratos no estado da sessão (`<dados>/sessoes/<id>.json`), sem guardar texto.
2. No fim de uma resposta (Stop), antes de compactar e no fim da sessão, se houve sinal e passaram `INTERVALO_MIN`
   minutos da última leitura, a Luzia lê o trecho novo do transcript em segundo plano, com `claude -p` e o mesmo modelo
   da sessão (a conta da pessoa; sem chave de API). O processo filho leva `LUZIA_LEITURA=1`: os hooks dele não fazem nada.
3. O modelo devolve, por conceito, quem dirigiu, o nível demonstrado (0 a 4) e a confiança. Regras fixas decidem:
   pessoa + confiança ≥ 0,8 + nível ≥ 3 → luz própria, sozinha; agente → luz refletida; conjunto ou dúvida → refletida
   e uma pergunta curta, que aparece no fim da próxima resposta (a pessoa responde ou ignora).
4. Todo aviso traz o porquê, e "não é minha" desfaz.
Sem `claude` disponível (fora do PATH ou sem login), a leitura fica para o modelo da sessão, na próxima mensagem.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from . import arquivos

INTERVALO_MIN = 10
CONFIANCA_PROPRIA = 0.8
NIVEL_PROPRIO = 3
LIMITE_TRECHO = 24_000
ESPERA_ENTRE_AVISOS_MIN = 20
TIMEOUT_MODELO_S = 240
ESPERA_TRAVA_S = 5.0  # hooks esperam pouco: sem a trava, gravam assim mesmo (relendo e mesclando)
TRAVA_VELHA_S = 15.0  # trava de um processo que morreu no meio


def _pasta() -> Path:
    return Path(arquivos.PRIVATE) / 'sessoes'


def sid_de(session_id: str) -> str:
    return hashlib.sha256((session_id or '').encode()).hexdigest()[:8]


def estado(sid: str) -> dict:
    return arquivos.ler_json(_pasta() / f'{sid}.json', {}) or {}


def gravar(sid: str, dados: dict) -> None:
    """Grava inteiro, de forma atômica (tmp + os.replace). Quem lê e muda deve usar `mesclar` (trava + releitura)."""
    _pasta().mkdir(parents=True, exist_ok=True)
    arquivos.gravar_json(_pasta() / f'{sid}.json', dados)


@contextmanager
def _trava(sid: str, espera: float = ESPERA_TRAVA_S):
    """Trava simples por arquivo (O_EXCL), com espera curta. O hook e a leitura em segundo plano gravam o mesmo JSON:
    com a trava, um não apaga o que o outro acabou de gravar. Sem conseguir a trava no prazo, segue sem ela."""
    _pasta().mkdir(parents=True, exist_ok=True)
    caminho = _pasta() / f'{sid}.json.trava'
    fim, minha = time.monotonic() + espera, False
    while True:
        try:
            os.close(os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            minha = True
            break
        except FileExistsError:
            try:
                if time.time() - caminho.stat().st_mtime > TRAVA_VELHA_S:
                    caminho.unlink()
                    continue
            except OSError:
                pass
        except OSError:  # Windows: a trava está sendo criada ou apagada neste instante (PermissionError / WinError 32)
            pass
        if time.monotonic() >= fim:
            break
        time.sleep(0.02)
    try:
        yield
    finally:
        if minha:
            try:
                caminho.unlink()
            except OSError:
                pass


def mesclar(sid: str, muda, espera: float = ESPERA_TRAVA_S) -> dict:
    """Relê o estado da sessão com a trava na mão, aplica `muda(d)` e grava atômico: nada gravado por outro se perde."""
    with _trava(sid, espera):
        d = estado(sid)
        muda(d)
        gravar(sid, d)
    return d


def atualizar(sid: str, **campos) -> dict:
    return mesclar(sid, lambda d: d.update(campos))


def agora() -> str:
    return datetime.now().isoformat(timespec='seconds')


def intervalo_min() -> float:
    try:
        return float(os.environ.get('LUZIA_LEITURA_INTERVALO_MIN', INTERVALO_MIN))
    except ValueError:
        return INTERVALO_MIN


def anotar_sinal(sid: str, tipo: str, transcript: str = '') -> None:
    """Um conceito apareceu (no pedido da pessoa ou no código do agente): a próxima leitura tem o que ler."""
    def muda(d):
        d['sinais'] = int(d.get('sinais') or 0) + 1
        d.setdefault('tipos', {})[tipo] = int(d.get('tipos', {}).get(tipo) or 0) + 1
        if transcript:
            d['transcript'] = transcript
    mesclar(sid, muda)


def hora_de_ler(sid: str, forcar: bool = False) -> bool:
    d = estado(sid)
    if not int(d.get('sinais') or 0) or not d.get('transcript'):
        return False
    if forcar or not d.get('ultima_leitura'):
        return True
    try:
        return datetime.now() - datetime.fromisoformat(d['ultima_leitura']) >= timedelta(minutes=intervalo_min())
    except ValueError:
        return True


# ------------------------------------------------------------------ trecho da sessão (lido em memória, nunca gravado)
def _texto(conteudo) -> list[tuple[str, str]]:
    """[(tipo, texto)] de um content do transcript: 'texto', 'ferramenta' (nome + extensão) ou nada (resultados)."""
    if isinstance(conteudo, str):
        return [('texto', conteudo)]
    out = []
    for c in conteudo if isinstance(conteudo, list) else []:
        if not isinstance(c, dict):
            continue
        if c.get('type') == 'text':
            out.append(('texto', str(c.get('text') or '')))
        elif c.get('type') == 'tool_use':
            ti = c.get('input') or {}
            alvo = ti.get('file_path') or ti.get('path') or ''
            ext = Path(str(alvo)).suffix.lower() if alvo else ''
            desc = str(ti.get('description') or '')[:80] if c.get('name') in ('Bash', 'PowerShell') else ''
            out.append(('ferramenta', f"{c.get('name')}{' em arquivo ' + ext if ext else ''}{': ' + desc if desc else ''}"))
    return out


def trecho(transcript: str, desde_linha: int = 0) -> tuple[str, int]:
    """O que aconteceu na sessão desde a última leitura: os pedidos da pessoa e o que o agente fez (resumido)."""
    linhas_out, n = [], 0
    try:
        with open(transcript, encoding='utf-8', errors='replace') as f:
            for n, linha in enumerate(f, 1):
                if n <= desde_linha:
                    continue
                try:
                    reg = json.loads(linha)
                except ValueError:
                    continue
                if not isinstance(reg, dict) or reg.get('type') not in ('user', 'assistant'):
                    continue
                # meta, resumo da compactação e o que só aparece na tela não são fala da pessoa nem do agente
                if reg.get('isMeta') or reg.get('isCompactSummary') or reg.get('isVisibleInTranscriptOnly'):
                    continue
                msg = reg.get('message') or {}
                quem = 'PESSOA' if reg['type'] == 'user' else 'AGENTE'
                for tipo, txt in _texto(msg.get('content')):
                    txt = re.sub(r'<system-reminder>.*?</system-reminder>', '', txt, flags=re.S).strip()
                    if not txt or txt.startswith('<command-') or txt.startswith('<local-command'):
                        continue
                    limite = 1500 if quem == 'PESSOA' else 400
                    linhas_out.append(f'{quem}{" (ferramenta)" if tipo == "ferramenta" else ""}: {txt[:limite]}')
    except OSError:
        return '', desde_linha
    texto = '\n'.join(linhas_out)
    return texto[-LIMITE_TRECHO:], n


# ------------------------------------------------------------------ o pedido ao modelo
ESQUEMA = """Responda SÓ com um JSON, sem markdown:
{"conceitos": [{"prisma": "<nome exato de um prisma da lista>", "centelha": "<título exato de uma centelha da lista, ou null>",
"conceito": "<termo técnico curto, ex.: Value Object>", "quem": "pessoa" | "agente" | "conjunto",
"evidencia": "<uma frase, parafraseada, sem código e sem nomes>", "nivel": 0-4, "confianca": 0.0-1.0,
"pergunta": "<um convite curto para entender mais a fundo, ex.: quer entender por que...?, ou null>"}]}
Regras: "pessoa" só quando ela decidiu, corrigiu o agente ou explicou um trade-off com as próprias palavras; citar o
termo ou pedir ao agente não basta. "agente" quando ele aplicou sem a direção dela. Nível: 0 não explicou, 1 descreveu,
2 explicou o porquê, 3 comparou com alternativa, 4 ligou ao conceito e aos trade-offs. Inclua no máximo 4 conceitos,
só dos prismas da lista e só se o trecho mostra o conceito de verdade. Sem conceito: {"conceitos": []}."""


def montar_pedido(prismas_centelhas: dict[str, list[str]], texto: str) -> str:
    lista = '\n'.join(f'- {p}: ' + '; '.join(t for t in titulos[:12] if t) for p, titulos in prismas_centelhas.items())
    return ('Você é a Luzia, mentora de carreira. Leia o trecho de uma sessão entre uma pessoa desenvolvedora e um agente '
            'de código e diga, por conceito técnico, quem dirigiu e o que a pessoa demonstrou entender.\n\n'
            f'Prismas (habilidades da meta) e centelhas:\n{lista}\n\nTrecho da sessão:\n"""\n{texto}\n"""\n\n{ESQUEMA}')


class SemClaude(RuntimeError):
    """O `claude` do terminal não está disponível (fora do PATH ou sem login): a leitura fica para o chat."""


# O `claude -p` filho só lê e responde: sem ferramentas (`--tools ""`; '' vira "" na linha de comando do Windows), sem
# MCP, sem hooks e sem skills de plugins. LUZIA_LEITURA=1 (env_sem_sessao) é a segunda guarda contra laço.
ARGS_ISOLADO = ['-p', '--no-session-persistence', '--output-format', 'text', '--tools', '', '--strict-mcp-config',
                '--settings', '{"disableAllHooks": true}', '--disable-slash-commands']


def args_modelo(exe: str, modelo: str) -> list[str]:
    return [exe, *ARGS_ISOLADO, *(['--model', modelo] if modelo else [])]


def _matar_arvore(p: subprocess.Popen) -> None:
    """Mata o processo e os filhos (no Windows o `claude` pode ser um .cmd que abre o node: matar só o pai deixa o node
    órfão segurando a saída)."""
    try:
        if sys.platform == 'win32':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True, timeout=15,
                           **arquivos.sem_janela())
        else:
            import signal
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        p.kill()
    except OSError:
        pass


def _rodar(args: list[str], entrada: str, timeout: float, env: dict | None = None,
           cwd: str | None = None) -> subprocess.CompletedProcess:
    """subprocess.run com timeout que mata a árvore inteira (e não fica preso esperando um neto órfão)."""
    extra = {'start_new_session': True} if sys.platform != 'win32' else {}
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding='utf-8', errors='replace', env=env, cwd=cwd, **arquivos.sem_janela(), **extra)
    try:
        out, err = p.communicate(entrada, timeout=timeout)
    except subprocess.TimeoutExpired:
        _matar_arvore(p)
        try:
            p.communicate(timeout=10)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        raise subprocess.TimeoutExpired(args, timeout) from None
    return subprocess.CompletedProcess(args, p.returncode, out, err)


def chamar_modelo(pedido: str, modelo: str, cwd: str) -> str:
    falso = os.environ.get('LUZIA_LEITOR_FAKE')
    if falso:  # testes: a resposta do modelo vem de um arquivo
        return Path(falso).read_text(encoding='utf-8')
    exe = shutil.which('claude')
    if not exe:
        raise SemClaude('o comando claude não está no PATH')
    from .ganchos import env_sem_sessao
    r = _rodar(args_modelo(exe, modelo), pedido, TIMEOUT_MODELO_S, env=env_sem_sessao(),
               cwd=cwd if cwd and os.path.isdir(cwd) else None)
    saida = (r.stdout or '') + (r.stderr or '')
    if 'Not logged in' in saida or 'Please run /login' in saida:
        raise SemClaude('o claude do terminal não está logado (rode claude e faça /login uma vez)')
    if r.returncode != 0:
        raise SemClaude(f'o claude terminou com código {r.returncode}')
    return r.stdout


def _json_resposta(texto: str):
    m = re.search(r'\{.*\}', texto or '', re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def resposta_valida(texto: str) -> bool:
    """A resposta traz o JSON pedido ({"conceitos": [...]}), mesmo que vazio."""
    dados = _json_resposta(texto)
    return isinstance(dados, dict) and isinstance(dados.get('conceitos'), list)


def extrair(texto: str) -> list[dict]:
    dados = _json_resposta(texto)
    itens = dados.get('conceitos') if isinstance(dados, dict) else None
    out = []
    for c in itens if isinstance(itens, list) else []:
        if not isinstance(c, dict) or not c.get('prisma'):
            continue
        try:
            nivel, conf = int(c.get('nivel') or 0), float(c.get('confianca') or 0)
        except (TypeError, ValueError):
            continue
        out.append({'prisma': str(c['prisma']), 'centelha': c.get('centelha') or None,
                    'conceito': str(c.get('conceito') or '').strip()[:60], 'quem': str(c.get('quem') or 'conjunto'),
                    'evidencia': str(c.get('evidencia') or '').strip()[:240], 'nivel': max(0, min(4, nivel)),
                    'confianca': max(0.0, min(1.0, conf)), 'pergunta': (str(c['pergunta']).strip()[:200] if c.get('pergunta') else None)})
    return out[:4]


def decidir(c: dict) -> str:
    """'propria' | 'refletida' | 'perguntar': as regras fixas e conservadoras da leitura."""
    if c['quem'] == 'pessoa' and c['confianca'] >= CONFIANCA_PROPRIA and c['nivel'] >= NIVEL_PROPRIO:
        return 'propria'
    if c['quem'] == 'agente':
        return 'refletida'
    return 'perguntar'


# ------------------------------------------------------------------ aplicar
def normalizar(texto) -> str:
    """Sem acento, sem caixa e com espaços simples: a base para casar nomes devolvidos pelo modelo."""
    t = unicodedata.normalize('NFKD', str(texto or ''))
    t = ''.join(ch for ch in t if not unicodedata.combining(ch))
    return ' '.join(t.casefold().split())


def casa_palavra(termo, titulo) -> bool:
    """O termo aparece no título como palavra(s) inteira(s): "DI" não casa "Dividir" e "API" não casa "APIs"."""
    t = normalizar(termo)
    # como , mas "#" e "+" contam como parte da palavra: "C" não casa "C#" nem "C++"
    return bool(t) and re.search(r'(?<![\w#+])' + re.escape(t) + r'(?![\w#+])', normalizar(titulo)) is not None


def casar_centelha(c: dict, candidatas: list[dict]) -> dict | None:
    """Título exato (normalizado) da centelha devolvida; senão, o conceito como palavra inteira no título. Nunca substring."""
    if c.get('centelha'):
        alvo = normalizar(c['centelha'])
        achada = next((x for x in candidatas if normalizar(x.get('titulo')) == alvo), None)
        if achada:
            return achada
    for termo in (c.get('conceito'), c.get('centelha')):
        if termo:
            achada = next((x for x in candidatas if casa_palavra(termo, x.get('titulo'))), None)
            if achada:
                return achada
    return None


def _acrescentar(sid: str, avisos: list[dict], perguntas: list[dict]) -> dict:
    """Junta avisos e perguntas ao estado da sessão, relido com a trava na mão (o hook pode ter gravado agora)."""
    def muda(d):
        d['avisos'] = (d.get('avisos') or []) + avisos
        d['perguntas'] = (d.get('perguntas') or []) + perguntas
    return mesclar(sid, muda, espera=10.0)  # a leitura roda em segundo plano: pode esperar mais que o hook


def aplicar(sid: str, conceitos: list[dict]) -> list[dict]:
    """Muda a luz das centelhas e guarda os avisos (com o porquê) e as perguntas para o próximo fim de resposta.

    Conceito de prisma fora da trajetória é descartado (o modelo não cria prisma novo)."""
    from . import jogo, observer, trajetoria

    with trajetoria.abrir() as con:
        centelhas = jogo.para_casar(con)
        validos = trajetoria_prismas(con) or list(centelhas)
    por_nome = {normalizar(p): p for p in validos}
    feitos, perguntas = [], []
    for c in conceitos:
        prisma = por_nome.get(normalizar(c['prisma']))
        if prisma is None:
            continue
        alvo = casar_centelha(c, centelhas.get(prisma, []))
        decisao = decidir(c)
        nova = None
        if alvo is None:
            termo = c['conceito'] or str(c['centelha'] or '')
            if not termo:
                continue
            chave = 'prompt' if decisao == 'propria' else 'agente'
            n = observer._nova(prisma, termo, chave, {})
            nova = {**n, 'skill_plano': prisma}
            fid = observer._id_chat(prisma, termo)
        else:
            fid = alvo['id']
        porque = c['evidencia'] or ('você dirigiu este conceito' if decisao == 'propria' else 'o agente aplicou este conceito')
        r = jogo.por_leitura(fid, 'propria' if decisao == 'propria' else 'refletida', porque, sid, nova)
        titulo = (r or {}).get('titulo') or (alvo or {}).get('titulo') or (nova or {}).get('titulo') or c['conceito']
        if r:
            feitos.append({**r, 'porque': porque, 'titulo': titulo})
        if decisao == 'perguntar' and c.get('pergunta'):
            perguntas.append({'centelha': fid, 'titulo': titulo, 'prisma': prisma, 'pergunta': c['pergunta']})
    _acrescentar(sid, [{'tipo': f['para'], 'titulo': f['titulo'], 'prisma': f['prisma'], 'lm': f['lm'],
                        'porque': f['porque']} for f in feitos],
                 perguntas[:1])  # uma pergunta por leitura, no máximo
    return feitos


def preparar(sid: str) -> str:
    """O pedido ao modelo com o trecho novo da sessão ('' se não há nada novo). Avança a marca de leitura."""
    from . import jogo, trajetoria

    d = estado(sid)
    texto, fim = trecho(d.get('transcript', ''), int(d.get('linha') or 0))
    atualizar(sid, ultima_leitura=agora(), linha=fim, linha_antes=int(d.get('linha') or 0), sinais=0)
    if not texto.strip():
        return ''
    with trajetoria.abrir() as con:
        ativos = set(trajetoria_prismas(con))
        mapa = {p: [x.get('titulo') for x in lst if x.get('estado') != 'descartada'] for p, lst in jogo.para_casar(con).items()}
    mapa = {p: t for p, t in mapa.items() if p in ativos} or mapa
    for p in ativos:
        mapa.setdefault(p, [])
    return montar_pedido(mapa, texto)


def concluir(sid: str, resposta: str) -> list[dict]:
    feitos = aplicar(sid, extrair(resposta))
    atualizar(sid, leitura_pendente=False, leitura_erro='', leitura_pedida_ao_chat='')
    return feitos


def ler(sid: str, forcar: bool = False) -> dict:
    """Uma leitura completa (roda no processo em segundo plano). Devolve um resumo para o registro."""
    if not forcar and not hora_de_ler(sid):
        return {'lido': False, 'motivo': 'sem sinal novo ou cedo demais'}
    d = estado(sid)
    pedido = preparar(sid)
    if not pedido:
        return {'lido': False, 'motivo': 'trecho vazio'}
    t0 = datetime.now()
    try:
        resposta = chamar_modelo(pedido, d.get('modelo', ''), d.get('cwd', ''))
    except (SemClaude, subprocess.SubprocessError, OSError) as e:  # fica para o modelo da sessão, no chat
        atualizar(sid, leitura_pendente=True, leitura_erro=str(e)[:200], linha=int(d.get('linha') or 0))
        return {'lido': False, 'motivo': str(e)}
    feitos = concluir(sid, resposta)
    _registrar_custo(sid, d.get('modelo', ''), len(pedido), len(resposta or ''), (datetime.now() - t0).total_seconds(), len(feitos))
    return {'lido': True, 'mudancas': len(feitos)}


def trajetoria_prismas(con) -> list[str]:
    from . import trajetoria
    return [p['nome'] for p in trajetoria.prismas(con)]


def _registrar_custo(sid, modelo, chars_in, chars_out, segundos, mudancas) -> None:
    try:
        with open(Path(arquivos.PRIVATE) / 'leituras.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'quando': agora(), 'sessao': sid, 'modelo': modelo, 'chars_pedido': chars_in,
                                'chars_resposta': chars_out, 'segundos': round(segundos, 1), 'mudancas': mudancas}) + '\n')
    except OSError:
        pass


def disparar(sid: str, forcar: bool = False) -> bool:
    """Dispara a leitura num processo à parte, sem esperar (o hook volta na hora)."""
    if not hora_de_ler(sid, forcar):
        return False
    if os.environ.get('LUZIA_LEITURA_SINCRONA'):  # testes: lê no mesmo processo
        ler(sid, forcar=True)
        return True
    lz = Path(__file__).resolve().parent / 'lz.py'
    env = {**os.environ, 'LUZIA_PRIVATE': str(arquivos.PRIVATE)}
    flags = {}
    if sys.platform == 'win32':
        flags['creationflags'] = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        flags['start_new_session'] = True
    subprocess.Popen([sys.executable, str(lz), 'cli', 'ler-sessao', sid], env=env, stdin=subprocess.DEVNULL,  # creationflags
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **flags)
    return True


# ------------------------------------------------------------------ o que mostrar à pessoa
def avisos_para_mostrar(sid: str) -> list[str]:
    """Os avisos visíveis guardados pela leitura (luz própria com o porquê, pergunta). Esvazia depois de ler."""
    linhas: list[str] = []
    mesclar(sid, lambda d: _consumir_avisos(d, linhas))
    return linhas[:3]


def _consumir_avisos(d: dict, linhas: list[str]) -> None:
    for a in d.get('avisos') or []:
        curto = a['prisma'].split('(')[0].strip()
        if a['tipo'] == 'propria':
            linhas.append(f"✦ A centelha {a['titulo']} foi acesa por você · +{a['lm']} lm na sua luz própria · "
                          f"{a['porque']}. Se não for: /luzia:centelhas {a['titulo']} → Não é minha")
        else:
            linhas.append(f"✦ Luzia · {curto}: a centelha \"{a['titulo']}\" foi acesa pelo agente (vale {a['lm']} lm)"
                          f" · {a['porque']}")
    for p in (d.get('perguntas') or [])[:1]:
        if not p.get('mostrada'):
            linhas.append(f"✦ Luzia · {p['prisma'].split('(')[0].strip()}: {p['pergunta']} (responda na sua próxima "
                          'mensagem, se quiser; a Luzia guia você a fundo e a luz pode virar sua)')
            p['mostrada'] = agora()
    d['avisos'] = []

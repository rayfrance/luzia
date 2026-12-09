"""Grava, sem ninguém na frente da tela, um vídeo .webm de 2 a 3 minutos da Luzia 0.6 funcionando.

    python tools/gravar_demo.py [--prints PASTA] [--rapido]

Dados sempre sintéticos: um perfil temporário (LUZIA_HOME e LUZIA_PRIVATE) semeado como nos testes e2e.
Nunca toca em ~/.luzia nem em dado real. Sem áudio. Saída: docs/demo/luzia-0.6-demo.webm.

Uma história só: "Ana" (persona sintética) usa a Luzia do começo ao fim, alternando entre o chat (página que reproduz
as saídas reais da CLI e dos hooks, executados ao vivo no mesmo perfil) e o painel de verdade (servidor local + Chromium).
O que a Ana converte no chat aparece no painel depois. --rapido corta as esperas (só para testar o roteiro).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import unquote

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / 'docs' / 'demo' / 'luzia-0.6-demo.webm'
LZ = (RAIZ / 'luzia' / 'lz.py').as_posix()
W, H = 1280, 720
SKIPS: list[str] = []

# ------------------------------------------------------------------ perfil sintético
sys.path.insert(0, str(RAIZ))
from luzia.tests import conftest as _cf  # noqa: E402  (só para o estado sintético; ele cria uma pasta sentinela que removemos)

ESTADO = _cf.estado_sintetico()
shutil.rmtree(_cf._SENTINELA, ignore_errors=True)

TMP = Path(tempfile.mkdtemp(prefix='luzia-demo-'))
PRIV, REPO = TMP / 'private', TMP / 'repo'
GITVAZIO = TMP / 'gitconfig-vazio'
for p in (PRIV, REPO):
    p.mkdir(parents=True)
GITVAZIO.write_text('', encoding='utf-8')
os.environ.update({'LUZIA_PRIVATE': str(PRIV), 'LUZIA_HOME': str(TMP / 'home'), 'LUZIA_PROVEDOR_TESTE': '1',
                   'GIT_CONFIG_GLOBAL': str(GITVAZIO), 'GIT_CONFIG_NOSYSTEM': '1'})
os.environ.pop('LUZIA_CONTEXTO', None)

for nome, dados in [('entrada.json', {'repo': str(REPO), 'author': 'Pessoa Teste', 'horizonte': '12 meses'}),
                    ('observer.json', {'modo': 'ativo', 'autorizados': [str(REPO)], 'leitura': 'palavras'}),
                    ('career_state.json', ESTADO),
                    ('modelo.json', {'provedor': 'gemini', 'modelo': 'gemini-3.5-flash-lite', 'base_url': ''})]:
    (PRIV / nome).write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding='utf-8')

from luzia import acesso, entregas, jogo, pipeline  # noqa: E402

PLANO = pipeline.load_state()['plano']
CAT = jogo.sincronizar(PLANO)
POR_TITULO = {f['titulo']: fid for fid, f in CAT.items()}
ID_A = POR_TITULO['Modelar um agregado de exemplo']     # acesa pelo agente: "Por que N lm" + abrir no Claude Code
for fid in CAT:
    jogo.por_leitura(fid, 'refletida', 'o agente aplicou o conceito ao escrever o código', 'demo')
# um único perfil sintético para tudo: o que a CLI muda no chat é o que o painel mostra depois

# ------------------------------------------------------------------ chat: saídas reais, capturadas ao vivo
ENV_CLI = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
ENV_CLI.pop('LUZIA_CONTEXTO', None)
K = 1.0  # fator de espera (--rapido reduz)


def _privado():
    """Nome, e-mail e domínio do git real de quem roda, lidos na hora: nada disso fica escrito aqui."""
    termos = []
    for chave in ('user.name', 'user.email'):
        v = subprocess.run(['git', 'config', '--global', chave], capture_output=True, text=True,
                           env={k: x for k, x in os.environ.items() if not k.startswith('GIT_CONFIG')}).stdout.strip()
        termos += [t for t in re.split(r'[\s@.]+', v) if len(t) >= 4 and t.lower() not in ('gmail', 'hotmail', 'outlook', 'yahoo')]
    return re.compile('|'.join(map(re.escape, termos)), re.I) if termos else None


PRIVADO = _privado()


def limpar(txt: str) -> str:
    """Só o que identifica a máquina: a pasta temporária do perfil e e-mails. O resto fica como saiu."""
    txt = txt.replace(str(TMP), '<perfil-sintetico>').replace(TMP.as_posix(), '<perfil-sintetico>')
    txt = re.sub(r'[\w.+-]+@[\w-]+(\.[\w-]+)+', '<email>', txt)
    linhas = txt.replace('\r\n', '\n').split('\n')
    return '\n'.join(l for l in linhas if not l.startswith('LUZIA_')).strip('\n')  # protocolo interno: no chat vira botões


def cortar(txt: str, n: int) -> str:
    linhas = txt.split('\n')
    return txt if len(linhas) <= n else '\n'.join(linhas[:n] + ['[...]'])


def cli(*args, limite=14) -> str:
    r = subprocess.run([sys.executable, LZ, 'cli', *args], capture_output=True, env=ENV_CLI, cwd=str(REPO),
                       stdin=subprocess.DEVNULL, timeout=60)
    out = cortar(limpar(r.stdout.decode('utf-8', 'replace') + r.stderr.decode('utf-8', 'replace')), limite)
    assert not (PRIVADO and PRIVADO.search(out)), args
    return out


def gancho(evento: dict, limite=14) -> str:
    base = {'session_id': 'sessao-demo', 'cwd': str(REPO), 'transcript_path': str(TMP / 'transcricao.jsonl')}
    r = subprocess.run([sys.executable, LZ, 'observer'], input=json.dumps({**base, **evento}).encode(),
                       capture_output=True, env=ENV_CLI, cwd=str(REPO), timeout=60)
    saida = r.stdout.decode('utf-8', 'replace').strip()
    try:  # a saída do hook é JSON: mostra o texto que o agente recebe
        j = json.loads(saida)
        ctx = (j.get('hookSpecificOutput') or {}).get('additionalContext') or j.get('systemMessage') or j.get('reason')
        saida = ctx if isinstance(ctx, str) and ctx.strip() else json.dumps(j, ensure_ascii=False, indent=2)
    except ValueError:
        pass
    out = cortar(limpar(saida), limite)
    assert not (PRIVADO and PRIVADO.search(out)), evento
    return out


def prompt_luzia(texto: str) -> str:
    return texto


CHAT_HTML = r"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Claude Code · Luzia</title>
<style>
html,body{margin:0;height:100%;background:#13101b;color:#e8e3f3;font:15px/1.5 system-ui,'Segoe UI',sans-serif;overflow:hidden}
#topo{height:46px;display:flex;align-items:center;gap:10px;padding:0 24px;background:#1b1628;border-bottom:1px solid #2b2540;font-weight:600}
#topo i{width:11px;height:11px;border-radius:50%;background:#b9a2f2;display:inline-block}#topo i+i{background:#f08a3c}
#sel{margin-left:auto;font-weight:500;font-size:13px;color:#f08a3c;border:1px solid #f08a3c55;border-radius:99px;padding:3px 12px}
#chat{position:absolute;top:46px;bottom:62px;left:0;right:0;padding:14px 12% 8px;overflow:hidden;display:flex;flex-direction:column;gap:10px}
.m{max-width:100%;animation:in .25s}@keyframes in{from{opacity:0;transform:translateY(6px)}to{opacity:1}}
.eu{align-self:flex-end;background:#4b3a86;color:#fff;border-radius:16px 16px 4px 16px;padding:8px 16px;max-width:70%;font-weight:600}
.eu small{display:block;font-weight:500;opacity:.7;font-size:11px}
.lz,.hk{background:#201a30;border:1px solid #2f2748;border-radius:12px;padding:8px 14px;align-self:flex-start;width:84%}
.hk{border-color:#f08a3c66;background:#241b24}
.t{font-size:12px;color:#b9a2f2;font-weight:700;margin-bottom:4px}.hk .t{color:#f08a3c}
.t span{color:#8d86a3;font-weight:400;margin-left:8px;font-family:Consolas,monospace}
pre{margin:0;font:13px/1.4 Consolas,'Cascadia Mono',monospace;white-space:pre-wrap;word-break:break-word;color:#d8d2e6}
.ag{align-self:flex-start;color:#9b94b3;font:13px Consolas,monospace;padding-left:6px}
.sis{align-self:center;color:#8d86a3;font-size:13px;border:1px dashed #3a3253;border-radius:99px;padding:3px 14px}
#cap{position:fixed;left:0;right:0;bottom:0;height:62px;display:flex;align-items:center;justify-content:center;text-align:center;padding:0 24px;box-sizing:border-box;background:rgba(20,16,32,.97);color:#fff;font:600 19px system-ui;z-index:9}
#fim{position:fixed;inset:0;background:#13101b;z-index:20;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;font-weight:700;font-size:42px}
#fim small{font-size:22px;font-weight:500;color:#b9a2f2}
</style></head><body>
<div id="topo"><i></i><i></i><span>Claude Code &middot; reprodu&ccedil;&atilde;o das sa&iacute;das reais da Luzia</span><span id="sel">reprodu&ccedil;&atilde;o das sa&iacute;das reais da CLI e dos hooks</span></div>
<div id="chat"></div><div id="cap"></div>
<script>
const H = __H__, N = __N__, K = __K__;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms * K));
const chat = document.getElementById('chat'), cap = document.getElementById('cap');
function el(cls, html) { const d = document.createElement('div'); d.className = 'm ' + cls; if (html) d.innerHTML = html; chat.appendChild(d); chat.scrollTop = chat.scrollHeight; return d; }
const esc = (s) => s.replace(/[&<>]/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
async function mostrar(m, animar) {
  if (m.cap !== undefined) cap.textContent = m.cap;
  if (m.k === 'sis') { el('sis', esc(m.txt)); if (animar) await sleep(m.pausa || 1800); return; }
  if (m.k === 'ag') { el('ag', esc(m.txt)); if (animar) await sleep(m.pausa || 1500); return; }
  if (m.k === 'fim') { const d = document.createElement('div'); d.id = 'fim'; d.innerHTML = m.txt; document.body.appendChild(d); if (animar) await sleep(m.pausa || 6000); return; }
  if (m.k === 'eu') {
    const d = el('eu', '<small>Ana</small><span></span>'); const s = d.querySelector('span');
    if (animar) { await sleep(500); for (const ch of m.txt) { s.textContent += ch; await sleep(m.vel || 45); } await sleep(900); } else s.textContent = m.txt;
    return;
  }
  const d = el(m.k === 'hk' ? 'hk' : 'lz', '<div class="t">' + esc(m.titulo || '') + '<span>' + esc(m.cmd || '') + '</span></div><pre></pre>');
  const pre = d.querySelector('pre');
  if (!animar) { pre.textContent = m.txt; return; }
  await sleep(500);
  for (let i = 0; i < m.txt.length; i += 7) { pre.textContent += m.txt.slice(i, i + 7); chat.scrollTop = chat.scrollHeight; await sleep(10); }
  chat.scrollTop = chat.scrollHeight;
  await sleep(Math.min(7500, 2200 + m.txt.split('\n').length * 330));
}
(async () => {
  for (const m of H) await mostrar(m, false);
  for (const m of N) await mostrar(m, true);
  window.__done = true;
})();
</script></body></html>"""


def pagina_chat(historia: list[dict], novas: list[dict]) -> Path:
    j = lambda o: json.dumps(o, ensure_ascii=False).replace('</', '<\\/')  # noqa: E731
    html = CHAT_HTML.replace('__H__', j(historia)).replace('__N__', j(novas)).replace('__K__', str(K))
    p = TMP / 'chat.html'
    p.write_text(html, encoding='utf-8')
    return p


# ------------------------------------------------------------------ painel
CAP_JS = """(t) => { let d = document.getElementById('luzia-demo-cap');
  if (!d) { d = document.createElement('div'); d.id = 'luzia-demo-cap';
    d.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;background:rgba(20,16,32,.94);color:#fff;font:600 20px system-ui,sans-serif;padding:14px 24px;text-align:center;pointer-events:none';
    document.body.appendChild(d); }
  d.textContent = t; }"""


def iniciar_servidor():
    from luzia import server
    server.PORTARIA = acesso.Portaria()
    httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    port = httpd.server_address[1]
    hosts = {f'localhost:{port}', f'127.0.0.1:{port}'}
    server.HOSTS_OK = hosts
    server.ORIGENS_OK = {f'http://{h}' for h in hosts}
    entregas.atualizar = lambda con, dias=90: {'novas': 0, 'atualizadas': 0}  # sem ler git de ninguém
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def gravar(prints: Path | None, rapido: bool) -> tuple[Path, float, list[str]]:
    from playwright.sync_api import sync_playwright
    httpd, port = iniciar_servidor()
    videos = TMP / 'videos'
    cenas_gravadas: list[str] = []
    historia: list[dict] = []
    if prints:
        prints.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(slow_mo=0 if rapido else 200)
        ctx = b.new_context(viewport={'width': W, 'height': H}, record_video_dir=str(videos),
                            record_video_size={'width': W, 'height': H}, locale='pt-BR')
        page = ctx.new_page()
        page.set_default_timeout(8000)
        t0 = time.time()

        def espera(seg):
            page.wait_for_timeout(int(seg * 1000 * K))

        def legenda(txt):
            page.evaluate(CAP_JS, txt)

        def foto(nome):
            if prints:
                page.screenshot(path=str(prints / nome))

        def etapa(nome, legenda_txt, fn, pausa=3.0):
            """Roda um passo do painel; se falhar, pula com legenda em vez de derrubar a gravação."""
            try:
                legenda(legenda_txt)
                fn()
                espera(pausa)
                cenas_gravadas.append(nome)
            except Exception as e:  # noqa: BLE001
                SKIPS.append(f'{nome}: {type(e).__name__}')
                try:
                    legenda(f'{nome} · etapa ignorada nesta gravação')
                    espera(1.5)
                except Exception:
                    pass

        def falar(nome, msgs, foto_nome=None):
            """Mostra mensagens no chat (a história acumulada reaparece pronta; só as novas animam)."""
            msgs = [m for m in msgs if m]
            page.goto(pagina_chat(historia, msgs).as_uri())
            if foto_nome:
                page.wait_for_timeout(int(6000 * K))
                foto(foto_nome)
            page.wait_for_function('window.__done === true', timeout=240000)
            historia.extend(msgs)
            cenas_gravadas.append('Chat · ' + nome)

        def lz(titulo, cmd, txt):
            return {'k': 'lz', 'titulo': titulo, 'cmd': cmd, 'txt': txt}

        # ---- 1. o chat: a sessão começa e a Ana pede o /luzia:hoje
        sessao = gancho({'hook_event_name': 'SessionStart', 'source': 'startup'})
        hoje = cli('hoje', limite=14)
        falar('início da sessão', [
            {'k': 'sis', 'txt': 'Ana (desenvolvedora júnior, perfil sintético) abre o Claude Code na pasta do projeto',
             'cap': 'Ana começa o dia no Claude Code · tudo aqui roda num perfil sintético', 'pausa': 2500},
            {'k': 'hk', 'titulo': 'Hook · SessionStart', 'cmd': 'lz observer', 'txt': sessao or '(sem saída: o hook registra em silêncio)',
             'cap': 'Ao abrir a sessão, o hook da Luzia fala com o agente (saída real)'},
            {'k': 'eu', 'txt': '/luzia:hoje', 'cap': 'Ana pergunta: onde estou e qual o próximo passo?'},
            lz('Luzia · hoje', 'lz cli hoje', hoje),
        ], '1-chat-hoje.png')

        # ---- 2. o agente trabalha; o hook Stop fecha a sessão
        pedido = 'Explique por que o agregado protege a invariante'
        ups = gancho({'hook_event_name': 'UserPromptSubmit', 'prompt': pedido})
        stop = gancho({'hook_event_name': 'Stop', 'stop_hook_active': False})
        silencio = '(sem saída: o hook registra em silêncio)'
        falar('o agente trabalha', [
            {'k': 'eu', 'txt': 'Crie o agregado Pedido, sem itens duplicados, e explique por que ele protege a invariante.',
             'cap': 'Ana pede uma tarefa de verdade ao agente (o pedido é roteirizado)'},
            {'k': 'hk', 'titulo': 'Hook · UserPromptSubmit', 'cmd': 'lz observer', 'txt': ups, 'cap': 'A Luzia observa o pedido e o que o agente aplica (saída real do hook)'} if ups else None,
            {'k': 'ag', 'txt': 'agente: editando src/dominio/pedido.py', 'cap': 'Linhas do agente: ilustrativas, o foco é o que a Luzia faz'},
            {'k': 'ag', 'txt': 'agente: rodando os testes · 12 passaram'},
            {'k': 'hk', 'titulo': 'Hook · Stop', 'cmd': 'lz observer', 'txt': stop, 'cap': 'Ao fim do turno, o hook Stop mostra a centelha da sessão (saída real)'}
            if stop and stop != silencio else {'k': 'sis', 'txt': 'fim do turno do agente', 'cap': 'Ao fim do turno, a Luzia registra em silêncio', 'pausa': 2000},
        ])

        # ---- 3. o painel: abre com a sessão da Ana
        page.goto(f'http://127.0.0.1:{port}/#entrar={acesso.emitir_link()}')
        page.wait_for_selector('#hoje .linha-traj, #tutorial:not([hidden])', timeout=15000)
        espera(0.8)
        legenda('Ana abre o painel (/luzia:painel): ele já entra com a sessão dela')
        espera(2.5)

        def tutorial():
            for i in range(3):
                legenda(f"Tutorial · {page.inner_text('#tt-titulo')}")
                espera(2.4)
                if page.is_visible('[data-tt="fim"]'):
                    break
                page.click('[data-tt="proximo"]')
            for _ in range(14):  # o resto do tutorial: pula rápido
                if not page.is_visible('#tutorial'):
                    break
                if page.is_visible('[data-tt="fim"]'):
                    page.click('[data-tt="fim"]')
                    break
                page.click('[data-tt="proximo"]')
            page.wait_for_selector('#tutorial', state='hidden')
        if page.is_visible('#tutorial'):
            etapa('Tutorial', 'Tutorial · cada termo é explicado antes de ser usado', tutorial, 1.0)

        etapa('Hoje', 'Hoje · onde ela está e o próximo passo',
              lambda: page.locator('[data-tela="hoje"]:visible').first.click(), 3.5)

        def centelhas():
            page.locator('[data-tela="centelhas"]:visible').first.click()
            page.wait_for_selector('#centelhas [data-centelha]')
        etapa('Centelhas', 'Centelhas · apagadas, acesas pelo agente e acesas por você', centelhas, 3.5)

        def abrir_a():
            page.evaluate(f"abrirCentelha('{ID_A}')")
            page.wait_for_selector('#gaveta:not([hidden]) h2')
        etapa('Centelha acesa pelo agente', 'Ana abre uma centelha acesa pelo agente: ele aplicou, falta ela converter', abrir_a, 3.0)

        def por_que():
            page.locator('#gaveta summary', has_text='Por que').first.scroll_into_view_if_needed()
            foto('2-centelha-por-que.png')
        etapa('Por que N lm', '"Por que N lm": a conta do valor da centelha, fixo desde que nasceu', por_que, 3.5)

        def abrir_cc():
            page.evaluate("window.abrirLink = (u) => { window.__link = u; }")  # não abre o app: só monta o link
            page.locator('#gaveta [data-abrir]').first.scroll_into_view_if_needed()
            page.click('#gaveta [data-abrir]')
            page.wait_for_function('window.__link')
            link = page.evaluate('window.__link')
            legenda('Abrir no Claude Code · prompt montado (o app não é aberto): ' + unquote(link.split('&folder=')[0])[:170])
        etapa('Abrir no Claude Code', 'Abrir no Claude Code · monta o link claude://', abrir_cc, 5.5)

        # ---- 4. de volta ao chat: converter, responder, registrar, confirmar
        titulo = CAT[ID_A]['titulo']
        resposta = ('Porque o agregado é a fronteira que garante a regra: se cada tela validasse sozinha, '
                    'as cópias da regra divergiriam e o pedido poderia ficar com itens duplicados.')
        resumo = 'Expliquei por que o agregado protege a invariante.'
        conv = cli('converter', titulo, limite=12)
        reg = cli('registrar', ID_A, '--nota', '3', '--resumo', resumo, limite=10)
        conf = cli('confirmar', ID_A, limite=8)
        falar('converter', [
            {'k': 'eu', 'txt': f'/luzia:converter {titulo}', 'cap': 'De volta ao chat: Ana decide converter a centelha em algo dela'},
            lz('Luzia · converter', f'lz cli converter "{titulo}"', conv),
            {'k': 'sis', 'txt': 'Luzia: o que você já sabe sobre agregados? Olhe src/dominio/pedido.py: onde a regra dos itens é garantida?',
             'cap': 'A Luzia guia como mentora: parte do que a Ana já sabe e aponta o código dela', 'pausa': 3200},
            {'k': 'eu', 'txt': 'Acho que na tela de pedido…', 'vel': 28, 'cap': 'Resposta incompleta: a Luzia não dá nota baixa, ela segue guiando'},
            {'k': 'sis', 'txt': 'Luzia: dica: se duas telas criassem itens, quem garantiria a regra? Tente mover a checagem para o agregado.',
             'cap': 'Uma dica e um passo pequeno de prática no repositório', 'pausa': 3200},
            {'k': 'eu', 'txt': resposta, 'vel': 28, 'cap': 'A Ana explica com as próprias palavras (resposta roteirizada)'},
            {'k': 'sis', 'txt': 'a Luzia confere: entendimento demonstrado (3 de 4)',
             'cap': 'Quem confere é o modelo da sessão; aqui, a nota foi fixada pelo roteiro', 'pausa': 2800},
            lz('Luzia · registrar', 'lz cli registrar <centelha> --nota 3', reg),
            lz('Luzia · acende sozinha', 'lz cli confirmar <centelha>', conf),
        ], '3-chat-confirmar.png')

        # ---- 5. painel: o que o chat mudou
        def recarregar():
            page.goto(f'http://127.0.0.1:{port}/')
            page.wait_for_selector('#hoje .linha-traj, [data-tela]', timeout=15000)
        legenda('')
        recarregar()
        etapa('Trajetória', 'Painel recarregado: a luz própria da Ana subiu com o que ela converteu no chat',
              lambda: page.locator('[data-tela="trajetoria"]:visible').first.click(), 4.5)
        foto('4-trajetoria.png')

        def acesa_por_voce():
            page.locator('[data-tela="centelhas"]:visible').first.click()
            page.wait_for_selector('#centelhas [data-centelha]')
            page.evaluate(f"abrirCentelha('{ID_A}')")
            page.wait_for_selector('#gaveta .ja-sua')
        etapa('Acesa por você', 'A mesma centelha agora está "acesa por você": +lm na luz própria', acesa_por_voce, 3.5)

        def nao_minha():
            page.locator('#gaveta [data-nao-e-minha]').scroll_into_view_if_needed()
            page.hover('#gaveta [data-nao-e-minha]')
            foto('5-acesa-por-voce.png')
        etapa('Não é minha', 'E o "Não é minha" continua lá: ela pode desfazer a qualquer momento', nao_minha, 3.5)

        # ---- 6. chat: entregas, dossiê, contexto, e o cartão final
        entr = cli('entregas', limite=8)
        dos = cli('dossie', limite=14)
        ctxo = cli('contexto', limite=8)
        falar('entregas, dossiê e contexto', [
            {'k': 'eu', 'txt': '/luzia:entregas', 'cap': 'No fim do dia, Ana confere o que entregou de verdade'},
            lz('Luzia · entregas', 'lz cli entregas', entr),
            {'k': 'eu', 'txt': '/luzia:dossie', 'cap': 'E monta o dossiê de evidências para levar ao líder'},
            lz('Luzia · dossiê', 'lz cli dossie', dos),
            {'k': 'eu', 'txt': '/luzia:contexto', 'cap': 'Por fim, de qual contexto é esta pasta?'},
            lz('Luzia · contexto', 'lz cli contexto', ctxo),
            {'k': 'fim', 'txt': 'Luzia v0.6.0<small>github.com/rayfrance/luzia</small>', 'cap': 'Luzia v0.6.0 · github.com/rayfrance/luzia', 'pausa': 6000},
        ])
        espera(1.0)
        duracao = time.time() - t0
        video = page.video
        ctx.close()
        destino_tmp = Path(video.path())
        b.close()
    httpd.shutdown()
    destino = DESTINO if not rapido else TMP.parent / 'luzia-demo-teste.webm'
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(destino_tmp, destino)
    return destino, duracao, cenas_gravadas


def duracao_ffmpeg(video: Path) -> float | None:
    """Duração lida do próprio arquivo, com o ffmpeg que o Playwright baixou (se existir)."""
    base = Path(os.environ.get('LOCALAPPDATA', '')) / 'ms-playwright'
    for ff in sorted(base.glob('ffmpeg-*/ffmpeg*'), reverse=True):
        if ff.suffix not in ('', '.exe'):
            continue
        r = subprocess.run([str(ff), '-i', str(video)], capture_output=True, text=True, errors='replace')
        m = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', r.stderr)
        if m:
            h, mi, s = m.groups()
            return int(h) * 3600 + int(mi) * 60 + float(s)
        r = subprocess.run([str(ff), '-i', str(video), '-f', 'null', '-'], capture_output=True, text=True, errors='replace')
        t = re.findall(r'time=(\d+):(\d+):(\d+\.\d+)', r.stderr)
        if t:
            h, mi, s = t[-1]
            return int(h) * 3600 + int(mi) * 60 + float(s)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--prints', default='', help='pasta para capturas de tela de conferência (opcional)')
    ap.add_argument('--rapido', action='store_true', help='só teste: corta as esperas e grava em arquivo temporário')
    args = ap.parse_args()
    try:
        global K
        K = 0.12 if args.rapido else 1.0
        video, dur, cenas = gravar(Path(args.prints) if args.prints else None, args.rapido)
        real = duracao_ffmpeg(video)
        print(f'Vídeo: {video}')
        print(f'Tamanho: {video.stat().st_size / 1e6:.2f} MB')
        print(f'Duração medida (relógio): {dur:.0f} s' + (f' · pelo arquivo: {real:.0f} s' if real else ''))
        print('Cenas:', *cenas, sep='\n  - ')
        print('Ignoradas:', SKIPS or 'nenhuma')
    finally:
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == '__main__':
    main()

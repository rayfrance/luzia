"""Fluxos do painel no navegador (Chromium headless, pytest-playwright): docs/fluxos.md, seção "Painel".

Roda com `python -m pytest luzia/tests/e2e -m e2e`. Com `LUZIA_CAPTURAS=1`, salva as imagens do README em docs/imagens/.
Cada teste confere: nenhum erro de console, nenhuma resposta 4xx/5xx inesperada e nenhum código de centelha na tela.
"""

import os
import re
from pathlib import Path

import pytest

pytest.importorskip('playwright')
from playwright.sync_api import expect, sync_playwright  # noqa: E402

from luzia import acesso, entregas, jogo, pipeline  # noqa: E402

pytestmark = pytest.mark.e2e
HEX = re.compile(r'(?<![\w/&])#[0-9a-f]{4,8}\b')
IMAGENS = Path(__file__).resolve().parents[3] / 'docs' / 'imagens'


@pytest.fixture(scope='module')
def navegador():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def painel(servidor, navegador, monkeypatch):
    """O painel aberto como a pessoa abre pelo chat (link de uso único), com os erros da página coletados."""
    plan = pipeline.load_state()['plano']
    jogo.sincronizar(plan)
    monkeypatch.setattr(entregas, 'atualizar', lambda con, dias=90: {'novas': 0, 'atualizadas': 0})
    ctx = navegador.new_context(viewport={'width': 1440, 'height': 900}, locale='pt-BR')
    page = ctx.new_page()
    erros = []
    page.on('console', lambda m: erros.append(f'console: {m.text}') if m.type == 'error' else None)
    page.on('pageerror', lambda e: erros.append(f'página: {e}'))
    page.on('response', lambda r: erros.append(f'{r.status} {r.url}') if r.status >= 400 and '/api/' in r.url else None)
    page.goto(f'http://127.0.0.1:{servidor.port}/#entrar={acesso.emitir_link()}')
    page.wait_for_selector('#hoje .linha-traj, #tutorial:not([hidden])', timeout=15000)
    page.plan = plan
    yield page
    texto = page.inner_text('body')
    ctx.close()
    assert not erros, erros
    assert not HEX.search(texto), HEX.search(texto).group(0)


def _capturar(page, nome):
    if os.environ.get('LUZIA_CAPTURAS'):
        IMAGENS.mkdir(parents=True, exist_ok=True)
        page.wait_for_timeout(700)  # a gaveta termina de deslizar
        page.screenshot(path=str(IMAGENS / f'{nome}.png'))


def _pular_tutorial(page):
    if page.is_visible('#tutorial'):
        page.click('[data-tt="pular"]')
    expect(page.locator('#tutorial')).to_be_hidden()


def test_tutorial_define_cada_termo_antes_de_usar(painel):
    expect(painel.locator('#tutorial')).to_be_visible()
    vistos, primeiro = [], {}
    for i in range(12):
        titulo = painel.inner_text('#tt-titulo')
        corpo = painel.inner_text('#tutorial .tt-corpo').lower()
        vistos.append(titulo)
        for termo in ('centelha', 'acesa', 'lúmens', 'luz própria', 'prisma', 'converter', 'contexto'):
            if termo in corpo and termo not in primeiro:
                primeiro[termo] = i
        if i == 0:
            _capturar(painel, '1-tutorial-centelhas')
        if painel.is_visible('[data-tt="fim"]'):
            painel.click('[data-tt="fim"]')
            break
        painel.click('[data-tt="proximo"]')
    assert vistos[0].startswith('Centelhas') and len(vistos) >= 6
    assert primeiro['centelha'] == 0 and primeiro['centelha'] <= primeiro['acesa'] <= primeiro['lúmens'] <= primeiro['luz própria'] <= primeiro['prisma'] <= primeiro['converter']
    expect(painel.locator('#tutorial')).to_be_hidden()


def test_hoje_mostra_centelhas_sem_misturar_luz_e_centelha(painel):
    _pular_tutorial(painel)
    texto = painel.inner_text('#hoje')
    assert 'Luz refletida para converter' not in texto
    _capturar(painel, '2-hoje')


def test_abrir_no_claude_code_monta_o_link_com_o_titulo(painel):
    _pular_tutorial(painel)
    painel.evaluate("window.abrirLink = (u) => { window.__link = u; }")
    painel.locator('[data-tela="centelhas"]:visible').first.click()
    painel.click('#centelhas [data-filtro-estado="apagada"]')
    painel.locator('#centelhas [data-centelha]').first.click()
    expect(painel.locator('#gaveta')).to_be_visible()
    titulo = painel.inner_text('#gaveta h2')
    _capturar(painel, '3-centelha')
    painel.click('#gaveta [data-abrir]')
    painel.wait_for_function('window.__link')
    link = painel.evaluate('window.__link')
    assert link.startswith('claude://code/new?q=%2Fluzia%3Aconverter%20') and '&folder=' in link
    from urllib.parse import unquote
    assert titulo in unquote(link)
    abrir = pipeline.read_json(Path(os.environ['LUZIA_PRIVATE']) / 'abrir_sessao.json', {})
    assert abrir.get('titulo') == titulo  # o SessionStart da sessão nova dá esse título a ela


def test_separar_para_a_proxima_conversa_e_nao_e_minha(painel):
    _pular_tutorial(painel)
    f = next(x for x in jogo.sincronizar(painel.plan).values() if x['origem'] != 'chat')
    jogo.por_leitura(f['id'], 'propria', 'você explicou o trade-off', 's')
    painel.evaluate(f"carregar().then(() => abrirCentelha('{f['id']}'))")
    expect(painel.locator('#gaveta')).to_contain_text('Acesa por você')
    _capturar(painel, '4-centelha-sua')
    painel.click('#gaveta [data-nao-e-minha]')
    expect(painel.locator('.toast, #toast').last).to_contain_text('Desfeito')
    assert jogo._um(f['id'])['estado'] == 'refletida'


def test_ajustes_sem_chave_de_api_e_com_onde_abrir(painel):
    _pular_tutorial(painel)
    painel.locator('[data-tela="ajustes"]:visible').first.click()
    texto = painel.inner_text('#ajustes')
    assert 'API key' not in texto and 'O da sua sessão do Claude Code' in texto
    painel.click('[data-abrir-em="terminal"]')
    expect(painel.locator('[data-abrir-em="terminal"]')).to_have_attribute('aria-pressed', 'true')
    assert pipeline.read_json(pipeline.OBSERVER_CFG, {}).get('abrir_em') == 'terminal'
    _capturar(painel, '5-ajustes')

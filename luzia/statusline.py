"""Linha de status da Luzia no rodapé do Claude Code.

Lê o JSON da sessão no stdin e devolve uma linha curta:
  ✦ Luzia · em foco · 62% do caminho · 3 acesas pelo agente
Só aparece nos repositórios autorizados; fora deles, não imprime nada.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# O Claude Code executa `python statusline.py` (sem pacote): o import absoluto funciona como script e como módulo.
if 'luzia' not in sys.modules:  # checkout de desenvolvimento; pelo lz.py o pacote já foi carregado
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from luzia import arquivos, banco, jogo, observer, trajetoria  # noqa: E402


def linha(dados: dict) -> str:
    cfg = observer.config()
    cwd = str((dados.get('workspace') or {}).get('current_dir') or dados.get('cwd') or '')
    if not cwd or not observer.authorized(cwd, cfg):  # fora dos repositórios autorizados (ou sem cwd) nada aparece
        return ''
    if cfg['modo'] == 'sob_demanda':
        return '✦ Luzia · fora de foco (/luzia:hoje)'
    try:
        plan = trajetoria.plano(banco.ESPERA_CURTA_MS)
    except Exception:  # banco ocupado ou plano ilegível: a linha de status nunca quebra
        return '✦ Luzia · em foco (/luzia:hoje)'
    if not plan:
        return '✦ Luzia · diga "Luzia, vamos começar"'
    try:
        t = jogo.luz(plan, espera_ms=banco.ESPERA_CURTA_MS)
    except Exception:
        return '✦ Luzia · em foco (/luzia:hoje)'
    foco_curto = 'em foco' if cfg['modo'] in ('ativo', 'passivo') else 'fora de foco'
    partes = [f"✦ Luzia · {foco_curto} · {t['pct']}% do caminho"]
    if t['n_converter'] > 0:
        partes.append(f"{t['n_converter']} acesas pelo agente")
    return ' · '.join(partes)


def main(bruto: bytes | None = None) -> None:
    if hasattr(sys.stdout, 'reconfigure'):  # no Windows o pipe usa a página de código local, que não tem ✦
        sys.stdout.reconfigure(encoding='utf-8')
    try:
        cru = (sys.stdin.buffer.read() if bruto is None else bruto).decode('utf-8', errors='replace')
        dados = json.loads(cru) if cru.strip() else {}
    except (json.JSONDecodeError, AttributeError):
        dados = {}
    if not isinstance(dados, dict):  # JSON válido que não é objeto ([1,2], null, 42): trata como vazio, sem poluir o log
        dados = {}
    try:
        out = linha(dados)
    except Exception as e:
        arquivos.registrar_erro('statusline', e)
        out = ''
    if out:
        print(out)


if __name__ == '__main__':
    main()

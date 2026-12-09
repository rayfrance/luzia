"""Lançador da Luzia: roda um módulo do pacote de qualquer pasta, instalada pelo marketplace ou não.

    python lz.py <cli|observer|statusline|server|instalar> [args...]

O plugin instalado fica numa pasta de cache que não se chama `luzia`; aqui o pacote é carregado sob o nome `luzia`.
"""
import importlib
import os
import sys

MODULOS = ('cli', 'observer', 'statusline', 'server', 'instalar')


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in MODULOS:
        print('Uso: python lz.py <' + '|'.join(MODULOS) + '> [args...]', file=sys.stderr)
        sys.exit(2)
    mod, rest = sys.argv[1], sys.argv[2:]
    for f in (sys.stdout, sys.stdin, sys.stderr):
        try:
            f.reconfigure(encoding='utf-8')
        except Exception:
            pass
    if mod in ('observer', 'statusline'):  # hooks: quente e frequente; o porteiro barra antes de importar o resto
        bruto = sys.stdin.buffer.read()
        if os.environ.get('LUZIA_LEITURA'):  # a própria Luzia lendo a sessão em segundo plano: nada de hook ali
            return
        _carregar_pacote()
        from luzia import porteiro
        if mod == 'observer' and _gancho_rapido(bruto):
            return
        if not _contexto_do_hook(bruto, mod):
            return
        if mod == 'observer':
            if porteiro.barrar_hook(bruto):
                return
        else:
            pronta = porteiro.barrar_statusline(bruto)
            if pronta is not None:
                if pronta:
                    print(pronta)
                return
        importlib.import_module('luzia.' + mod).main(bruto)
        return
    _carregar_pacote()
    _contexto_do_processo()
    import runpy
    sys.argv = ['luzia.' + mod, *rest]
    runpy.run_module('luzia.' + mod, run_name='__main__', alter_sys=True)


def _gancho_rapido(bruto: bytes) -> bool:
    """PreToolUse, CwdChanged e UserPromptExpansion: decididos só pelo registro de contextos, sem abrir o banco."""
    import json
    try:
        evento = json.loads(bruto.decode('utf-8', errors='replace'))
    except Exception:
        return False
    if not isinstance(evento, dict) or evento.get('hook_event_name') not in ('PreToolUse', 'CwdChanged', 'UserPromptExpansion'):
        return False
    from luzia import ganchos
    try:
        _, saida = ganchos.tratar(evento)
        ganchos.imprimir(saida)
    except Exception:  # um hook rápido nunca trava a sessão
        pass
    return True


def _contexto_do_hook(bruto: bytes, mod: str) -> bool:
    """Aponta LUZIA_PRIVATE para o contexto da pasta do evento. False: a pasta não é de contexto nenhum (não acompanha).

    Sem `contextos.json` (instalação antiga ou nova), segue o modo de uma pasta só, como antes."""
    if os.environ.get('LUZIA_PRIVATE'):
        return True
    from luzia import contextos
    if not contextos.existe():
        return True
    if contextos.ilegivel():  # registro ilegível: como fora de contexto (não lê nem grava nada)
        return False
    import json
    try:
        evento = json.loads(bruto.decode('utf-8', errors='replace'))
        cwd = evento.get('cwd', '') if mod == 'observer' else str(
            ((evento.get('workspace') or {}).get('current_dir') or evento.get('cwd') or ''))
    except Exception:
        return False
    pasta = contextos.privado_para(cwd)
    if not pasta:
        return False
    os.environ['LUZIA_PRIVATE'] = pasta
    return True


def _contexto_do_processo() -> None:
    """CLI e painel: o contexto vem de LUZIA_CONTEXTO (id, o painel ao trocar) ou da pasta atual.

    Na primeira vez com contextos, os dados de antes viram o primeiro contexto (cópia; os originais ficam como reserva).
    Fora de qualquer contexto, LUZIA_FORA=1: só `contexto`, `painel` e `diagnostico` agem."""
    if os.environ.get('LUZIA_PRIVATE'):
        return
    from luzia import contextos
    if contextos.ilegivel():  # registro existe e não se lê: não migra, não grava, não toca dados de ninguém
        os.environ['LUZIA_FORA'] = '1'
        os.environ['LUZIA_REGISTRO_ILEGIVEL'] = '1'
        os.environ['LUZIA_PRIVATE'] = os.path.join(contextos.base(), 'contextos', '_fora')
        return
    if not contextos.existe():
        try:
            contextos.migrar_do_modo_antigo()
        except Exception:  # a migração nunca impede a Luzia de abrir: segue no modo antigo
            return
        if not contextos.existe():
            return
    cid = os.environ.get('LUZIA_CONTEXTO', '')
    c = contextos.por_id(cid) if cid else contextos.do_cwd(os.environ.get('LUZIA_CWD') or os.getcwd())
    if c is None:
        os.environ['LUZIA_FORA'] = '1'
        os.environ['LUZIA_PRIVATE'] = os.path.join(contextos.base(), 'contextos', '_fora')
        return
    os.environ['LUZIA_CONTEXTO'] = c['id']
    os.environ['LUZIA_PRIVATE'] = contextos.pasta_dados(c)


def _carregar_pacote() -> None:
    if 'luzia' not in sys.modules:
        raiz = os.path.dirname(os.path.abspath(__file__))
        try:  # os mesmos construtores de importlib.util, sem pagar o import dele (cerca de 10 ms por hook)
            from importlib import _bootstrap as _b, _bootstrap_external as _e
            nova = _e.spec_from_file_location, _b.module_from_spec
        except ImportError:
            import importlib.util
            nova = importlib.util.spec_from_file_location, importlib.util.module_from_spec
        spec = nova[0]('luzia', os.path.join(raiz, '__init__.py'), submodule_search_locations=[raiz])
        pacote = nova[1](spec)
        sys.modules['luzia'] = pacote
        spec.loader.exec_module(pacote)


if __name__ == '__main__':
    main()

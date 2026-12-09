"""Contextos da Luzia: cada grupo de pastas (um emprego, um cliente de freela, o estudo) tem os próprios dados.

- O registro fica em `<base>/contextos.json` (local, fora do git): id, nome, tipo, pastas e isolamento de cada contexto.
- Os dados de cada contexto ficam em `<base>/contextos/<id>/`: banco, configuração, entrada, dossiês. Nada se cruza.
- Uma pasta pertence a um contexto só. A sessão do Claude Code aberta fora de qualquer pasta de contexto não é
  acompanhada: a Luzia não lê nem grava nada dela.
- Este módulo usa só `os`, `json` e `re` (o porteiro dos hooks chama antes de importar o resto).

`<base>` é `LUZIA_HOME` ou `~/.luzia`. Sem `contextos.json`, vale o modo antigo (uma pasta de dados só, `<base>`).
"""

from __future__ import annotations

import json
import os
import re
import unicodedata

TIPOS = {
    'emprego': 'Emprego',
    'freela': 'Freela (um cliente)',
    'academico': 'Estudo',
    'pessoal': 'Projeto pessoal',
}
PROFISSIONAIS = ('emprego', 'freela')  # contam como experiência profissional na carreira da pessoa
ISOLAMENTO_PADRAO = {'emprego': 'estrito', 'freela': 'estrito', 'academico': 'livre', 'pessoal': 'livre'}


def base() -> str:
    if os.environ.get('LUZIA_HOME'):
        return os.environ['LUZIA_HOME']
    priv = os.environ.get('LUZIA_PRIVATE')
    if priv:
        p = os.path.normpath(priv)
        if os.path.basename(os.path.dirname(p)).lower() == 'contextos':
            return os.path.dirname(os.path.dirname(p))
        return p
    return os.path.join(os.path.expanduser('~'), '.luzia')


def arquivo_registro() -> str:
    return os.path.join(base(), 'contextos.json')


def normal(caminho: str) -> str:
    return os.path.normpath(str(caminho).replace('\\', '/')).replace('\\', '/').rstrip('/').lower()


def dentro(cwd: str, pasta: str) -> bool:
    """O cwd é a pasta ou uma subpasta dela (nunca uma pasta irmã com o mesmo prefixo)."""
    if not cwd or not pasta:
        return False
    c, p = normal(cwd), normal(pasta)
    return bool(p) and (c == p or c.startswith(p + '/'))


class RegistroIlegivel(ValueError):
    """O `contextos.json` existe mas não se lê (JSON quebrado, formato estranho, sem permissão).

    Nunca é tratado como "não há registro": isso faria a migração rodar de novo ou um `criar` regravar o registro
    por cima, perdendo os contextos. Quem lê para decidir trata como fora de contexto; quem grava para."""

    def __init__(self, detalhe: str = ''):
        super().__init__('o registro de contextos (contextos.json) está ilegível; corrija ou restaure o arquivo '
                         'antes de mudar os contextos' + (f' ({detalhe})' if detalhe else ''))


def ler() -> dict | None:
    """O registro; None só se o arquivo não existe (modo antigo). Existe e não se lê: levanta RegistroIlegivel."""
    f_reg = arquivo_registro()
    if not os.path.exists(f_reg):
        return None
    try:
        with open(f_reg, 'rb') as f:
            dados = json.loads(f.read().decode('utf-8'))
    except (OSError, ValueError) as e:
        raise RegistroIlegivel(type(e).__name__) from e
    if not isinstance(dados, dict) or not isinstance(dados.get('contextos'), list):
        raise RegistroIlegivel('formato inesperado')
    return dados


def ilegivel() -> bool:
    """O registro existe mas não se lê (a Luzia segue como fora de contexto, sem migrar nem gravar)."""
    try:
        ler()
    except RegistroIlegivel:
        return True
    return False


def existe() -> bool:
    """Há registro de contextos (mesmo ilegível: nesse caso nenhuma pasta é de contexto, e nada migra)."""
    return os.path.exists(arquivo_registro())


def lista() -> list[dict]:
    """Os contextos do registro; vazia sem registro ou com registro ilegível (tudo fica fora de contexto)."""
    try:
        reg = ler()
    except RegistroIlegivel:
        return []
    return [c for c in (reg or {}).get('contextos', []) if isinstance(c, dict) and c.get('id')]


def do_cwd(cwd: str) -> dict | None:
    """O contexto da pasta (o da pasta mais específica, se houver aninhamento), ou None."""
    melhor, tam = None, -1
    for c in lista():
        for p in c.get('pastas') or []:
            if dentro(cwd, p) and len(normal(p)) > tam:
                melhor, tam = c, len(normal(p))
    return melhor


def por_id(cid: str) -> dict | None:
    return next((c for c in lista() if c.get('id') == cid), None)


def pasta_dados(c: dict) -> str:
    return os.path.join(base(), 'contextos', c['id'])


def do_processo() -> dict | None:
    """O contexto cujos dados este processo usa (o `LUZIA_PRIVATE` que o lz.py definiu), ou None."""
    atual = os.environ.get('LUZIA_PRIVATE', '')
    if not atual:
        return None
    return next((c for c in lista() if normal(pasta_dados(c)) == normal(atual)), None)


def pasta_codificada(pasta: str) -> str:
    """O nome que o Claude Code dá à pasta em ~/.claude/projects (todo caractere fora de [A-Za-z0-9] vira '-')."""
    return re.sub(r'[^A-Za-z0-9]', '-', os.path.abspath(pasta).rstrip('\\/'))


def projetos_do_contexto(c: dict) -> set[str] | None:
    """As pastas de ~/.claude/projects que são deste contexto: a pasta exata e os worktrees dela.

    Subpastas comuns ficam de fora porque a codificação é ambígua (Repo-x e Repo/x dão o mesmo nome)."""
    return {pasta_codificada(p) for p in c.get('pastas', [])}


def privado_para(cwd: str) -> str | None:
    """A pasta de dados do contexto do cwd; None se não há registro (modo antigo) ou se o cwd está fora de contexto."""
    if not existe():
        return None
    c = do_cwd(cwd)
    return pasta_dados(c) if c else None


def fora_de_contexto(cwd: str) -> bool:
    """Há contextos e esta pasta não é de nenhum: a Luzia não acompanha."""
    return existe() and do_cwd(cwd) is None


# ------------------------------------------------------------------ escrita (CLI e painel; nunca o hook)
def _slug(nome: str) -> str:
    s = unicodedata.normalize('NFKD', nome).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return s[:40] or 'contexto'


def _gravar(reg: dict) -> None:
    os.makedirs(base(), exist_ok=True)
    tmp = arquivo_registro() + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, arquivo_registro())


def _sincronizar_observer(c: dict) -> None:
    """O `observer.json` do contexto autoriza exatamente as pastas do contexto (o porteiro segue igual)."""
    pasta = pasta_dados(c)
    os.makedirs(pasta, exist_ok=True)
    cfg_f = os.path.join(pasta, 'observer.json')
    try:
        with open(cfg_f, 'rb') as f:
            cfg = json.loads(f.read().decode('utf-8'))
        if not isinstance(cfg, dict):
            cfg = {}
    except (OSError, ValueError):
        cfg = {}
    cfg.setdefault('modo', 'ativo')
    cfg.setdefault('agente', 'claude-code')
    cfg['autorizados'] = list(c.get('pastas') or [])
    tmp = cfg_f + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, cfg_f)


def criar(nome: str, tipo: str, pastas: list[str] | None = None) -> dict:
    nome = (nome or '').strip()
    if not nome or len(nome) > 60:
        raise ValueError('dê um nome curto ao contexto (até 60 caracteres)')
    if tipo not in TIPOS:
        raise ValueError(f"tipo inválido: use {', '.join(TIPOS)}")
    reg = ler() or {'contextos': []}
    ids = {c['id'] for c in reg['contextos']}
    cid, n = _slug(nome), 2
    while cid in ids:
        cid, n = f'{_slug(nome)}-{n}', n + 1
    c = {'id': cid, 'nome': nome, 'tipo': tipo, 'pastas': [], 'isolamento': ISOLAMENTO_PADRAO[tipo]}
    reg['contextos'].append(c)
    _gravar(reg)
    for p in pastas or []:
        c = incluir_pasta(cid, p)
    _sincronizar_observer(c)
    return c


def incluir_pasta(cid: str, pasta: str) -> dict:
    """Põe a pasta no contexto. Uma pasta já de outro contexto sai de lá (cada pasta é de um só)."""
    pasta = os.path.abspath(os.path.expanduser(str(pasta or '').strip()))
    if not os.path.isdir(pasta):
        raise ValueError('essa pasta não existe neste computador')
    reg = ler() or {'contextos': []}
    alvo = next((c for c in reg['contextos'] if c.get('id') == cid), None)
    if alvo is None:
        raise ValueError('contexto não encontrado')
    for c in reg['contextos']:
        c['pastas'] = [p for p in c.get('pastas') or [] if normal(p) != normal(pasta)]
    alvo['pastas'].append(pasta)
    _gravar(reg)
    for c in reg['contextos']:
        _sincronizar_observer(c)
    return alvo


def tirar_pasta(pasta: str) -> dict | None:
    reg = ler() or {'contextos': []}
    dono = None
    for c in reg['contextos']:
        antes = len(c.get('pastas') or [])
        c['pastas'] = [p for p in c.get('pastas') or [] if normal(p) != normal(pasta)]
        if len(c['pastas']) != antes:
            dono = c
    _gravar(reg)
    if dono:
        _sincronizar_observer(dono)
    return dono


def definir(cid: str, **campos) -> dict:
    reg = ler() or {'contextos': []}
    c = next((x for x in reg['contextos'] if x.get('id') == cid), None)
    if c is None:
        raise ValueError('contexto não encontrado')
    if 'nome' in campos and campos['nome']:
        c['nome'] = str(campos['nome']).strip()[:60]
    if 'tipo' in campos and campos['tipo'] in TIPOS:
        c['tipo'] = campos['tipo']
    if campos.get('isolamento') in ('estrito', 'livre'):
        c['isolamento'] = campos['isolamento']
    _gravar(reg)
    return c


def migrar_do_modo_antigo(nome: str = 'Trabalho', tipo: str = 'emprego') -> dict | None:
    """Uma vez: os dados de `<base>` viram o primeiro contexto, com as pastas autorizadas de antes.

    Copia (não move) os arquivos para `<base>/contextos/<id>/`: os originais ficam onde estão, como reserva, e a versão
    antiga da Luzia continua lendo-os. Devolve o contexto criado, ou None se já havia registro (mesmo ilegível), se não
    havia dados, se o destino já tem banco ou se outro processo está migrando agora.

    Nunca sobrescreve: só roda se `contextos/<id>/luzia.db` não existe, com a trava `contextos/<id>.migrando` criada de
    forma exclusiva (O_CREAT|O_EXCL), e não copia por cima de arquivo que já esteja no destino."""
    if existe():
        return None
    raiz = base()
    if not os.path.isfile(os.path.join(raiz, 'luzia.db')) and not os.path.isfile(os.path.join(raiz, 'observer.json')):
        return None
    cid = _slug(nome)
    destino = os.path.join(raiz, 'contextos', cid)
    if os.path.exists(os.path.join(destino, 'luzia.db')):
        return None
    os.makedirs(os.path.join(raiz, 'contextos'), exist_ok=True)
    trava = os.path.join(raiz, 'contextos', cid + '.migrando')
    try:
        fd = os.open(trava, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return None  # outro processo está migrando (ou uma migração parou no meio: o diagnóstico mostra a trava)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        if existe() or os.path.exists(os.path.join(destino, 'luzia.db')):  # quem migrou antes de pegarmos a trava
            return None
        return _copiar_modo_antigo(raiz, destino, cid, nome, tipo)
    finally:
        try:
            os.remove(trava)
        except OSError:
            pass


def _copiar_modo_antigo(raiz: str, destino: str, cid: str, nome: str, tipo: str) -> dict | None:
    import shutil

    def copiar_sem_sobrescrever(origem: str, alvo: str) -> None:
        if not os.path.exists(alvo):
            shutil.copy2(origem, alvo)

    try:
        with open(os.path.join(raiz, 'observer.json'), 'rb') as f:
            antigos = json.loads(f.read().decode('utf-8')).get('autorizados') or []
    except (OSError, ValueError, AttributeError):
        antigos = []
    os.makedirs(destino, exist_ok=True)
    for item in os.listdir(raiz):
        origem = os.path.join(raiz, item)
        if item in ('contextos', 'contextos.json') or item.endswith(('-wal', '-shm', '-journal', '.tmp')):
            continue
        alvo = os.path.join(destino, item)
        if item == 'luzia.db':  # cópia consistente com o WAL: a API de backup do SQLite, nunca o arquivo cru
            import sqlite3
            de, para = sqlite3.connect(origem), sqlite3.connect(alvo)
            try:
                de.backup(para)
            finally:
                de.close()
                para.close()
        elif os.path.isdir(origem):
            shutil.copytree(origem, alvo, dirs_exist_ok=True, copy_function=copiar_sem_sobrescrever)
        else:
            copiar_sem_sobrescrever(origem, alvo)
    c = {'id': cid, 'nome': nome, 'tipo': tipo, 'pastas': [p for p in antigos if os.path.isdir(p)],
         'isolamento': ISOLAMENTO_PADRAO[tipo], 'migrado_em': __import__('datetime').datetime.now().isoformat(timespec='seconds')}
    if existe():  # alguém criou um registro enquanto copiávamos: não gravamos por cima
        return None
    _gravar({'contextos': [c]})
    _sincronizar_observer(c)
    return c


def outras_pastas(cid: str) -> list[str]:
    """As pastas de todos os outros contextos e as pastas de dados deles (para o isolamento estrito)."""
    out = []
    for c in lista():
        if c.get('id') == cid:
            continue
        out += list(c.get('pastas') or [])
        out.append(pasta_dados(c))
    return out

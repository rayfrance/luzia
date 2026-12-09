"""Qual modelo de IA a Luzia usa: provedor, modelo e chave, configuráveis pelo painel ou pela CLI.

- A escolha fica em `private/modelo.json` (fora do git).
- A chave fica no `.env` da raiz do repositório (fora do git) e nunca volta para a tela nem para logs.
- Cada provedor usa o SDK oficial, carregado só quando é o escolhido: Google Gemini (`google-genai`),
  Anthropic Claude (`anthropic`) e as APIs compatíveis com OpenAI (`openai`). NVIDIA, Groq e OpenRouter vêm com o
  endereço pronto e chave própria; "OpenAI ou outro compatível" aceita qualquer `base_url` (OpenAI, Ollama local etc.).
- A pessoa escolhe o provedor. `gratuito` só marca os que têm plano ou créditos gratuitos (sugestão, não exigência).
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import time
from pathlib import Path

from . import arquivos

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # raiz do repositório luzia
CFG = arquivos.PRIVATE / 'modelo.json'
ENVS = [arquivos.PRIVATE / '.env', ROOT / '.env']  # a chave mora na pasta de dados; a primeira que existir vence

PROVEDORES = {
    # Padrão desde 0.5.0: o modelo é o da sessão do agente (agente.py); não precisa de chave nem de SDK.
    'agente': {'nome': 'Seu agente (Claude Code)', 'chave': '', 'sdk': '', 'pip': '', 'sugestoes': ['sessao'],
               'base_url': False},
    'gemini': {'nome': 'Google Gemini', 'chave': 'GEMINI_API_KEY', 'sdk': 'google.genai', 'pip': 'google-genai',
               'sugestoes': ['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-4-argon', 'gemini-4-carbon'], 'base_url': False,
               'gratuito': True, 'site': 'https://aistudio.google.com/apikey'},
    'nvidia': {'nome': 'NVIDIA (build.nvidia.com)', 'chave': 'NVIDIA_API_KEY', 'sdk': 'openai', 'pip': 'openai',
               'sugestoes': ['deepseek-ai/deepseek-v4.1-flash', 'z-ai/glm-5.3-flash'], 'base_url': False,
               'url': 'https://integrate.api.nvidia.com/v1', 'gratuito': True, 'site': 'https://build.nvidia.com'},
    'groq': {'nome': 'Groq', 'chave': 'GROQ_API_KEY', 'sdk': 'openai', 'pip': 'openai',
             'sugestoes': ['openai/gpt-oss-120b'], 'base_url': False,
             'url': 'https://api.groq.com/openai/v1', 'gratuito': True, 'site': 'https://console.groq.com/keys'},
    'openrouter': {'nome': 'OpenRouter', 'chave': 'OPENROUTER_API_KEY', 'sdk': 'openai', 'pip': 'openai',
                   'sugestoes': [], 'base_url': False,
                   'url': 'https://openrouter.ai/api/v1', 'gratuito': True, 'site': 'https://openrouter.ai/keys'},
    'anthropic': {'nome': 'Anthropic Claude', 'chave': 'ANTHROPIC_API_KEY', 'sdk': 'anthropic', 'pip': 'anthropic',
                  'sugestoes': ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5'], 'base_url': False},
    'openai': {'nome': 'OpenAI ou outro compatível', 'chave': 'OPENAI_API_KEY', 'sdk': 'openai', 'pip': 'openai',
               'sugestoes': [], 'base_url': True},
}
PADRAO = {'provedor': 'agente', 'modelo': 'sessao', 'base_url': ''}  # instalações novas; modelo.json existente fica
# Modelos Claude que aceitam o fallback do servidor em caso de recusa (referência oficial da API).
CLAUDE_COM_FALLBACK = {'claude-fable-5-2', 'claude-fable-5-1', 'claude-opus-5-5', 'claude-opus-5', 'claude-sonnet-5-5'}
NOME_OK = re.compile(r'^[A-Za-z0-9._:/@-]{1,100}$')


def carregar_env() -> None:
    """Coloca no ambiente as chaves do .env que ainda não estão definidas."""
    nomes = {p['chave'] for p in PROVEDORES.values() if p['chave']}
    for env in ENVS:
        if not env.exists():
            continue
        for linha in env.read_text(encoding='utf-8').splitlines():
            nome, _, valor = linha.partition('=')
            nome = nome.strip()
            if nome in nomes and nome not in os.environ and valor.strip():
                os.environ[nome] = valor.strip().strip('"')


def config() -> dict:
    """0.6: a Luzia usa só o modelo da sessão do Claude Code. Um `modelo.json` com provedor por chave é ignorado.

    Os provedores por chave ficam só para a suíte antiga (`LUZIA_PROVEDOR_TESTE`), até saírem do código."""
    if not os.environ.get('LUZIA_PROVEDOR_TESTE'):
        return dict(PADRAO)
    try:
        cfg = {**PADRAO, **json.loads(CFG.read_text(encoding='utf-8'))}
    except Exception:
        cfg = dict(PADRAO)
    if cfg['provedor'] not in PROVEDORES:
        cfg = dict(PADRAO)
    return cfg


def _gravar_chave(nome: str, valor: str) -> None:
    env = arquivos.PRIVATE / '.env'
    linhas = env.read_text(encoding='utf-8').splitlines() if env.exists() else []
    linhas = [ln for ln in linhas if not ln.startswith(f'{nome}=')] + [f'{nome}={valor}']
    arquivos.gravar_texto(env, '\n'.join(linhas) + '\n')
    os.environ[nome] = valor


def salvar(provedor: str, modelo: str, base_url: str = '', chave: str = '') -> dict:
    if provedor != 'agente' and not os.environ.get('LUZIA_PROVEDOR_TESTE'):
        raise ValueError('a Luzia usa só o modelo da sua sessão do Claude Code, sem chave nem outro provedor')
    if provedor not in PROVEDORES:
        raise ValueError('provedor inválido')
    if not NOME_OK.match(modelo or ''):
        raise ValueError('nome de modelo inválido')
    base_url = (base_url or '').strip()
    if base_url and not re.match(r'^https?://[^\s]{3,200}$', base_url):
        raise ValueError('base_url inválida')
    chave = (chave or '').strip()
    if chave:
        if len(chave) > 300 or any(c.isspace() for c in chave):
            raise ValueError('chave inválida')
        _gravar_chave(PROVEDORES[provedor]['chave'], chave)
    arquivos.gravar_json(CFG, {'provedor': provedor, 'modelo': modelo,
                               'base_url': base_url if PROVEDORES[provedor]['base_url'] else ''})
    return status()


def usa_agente() -> bool:
    """O modelo é o do agente da sessão (sem chave nem chamada de API)."""
    return config()['provedor'] == 'agente'


def _sdk_ok(sdk: str) -> bool:
    if not sdk:
        return True  # o agente não usa SDK
    return importlib.util.find_spec(sdk.split('.')[0]) is not None and (
        sdk != 'google.genai' or importlib.util.find_spec('google.genai') is not None)


def status() -> dict:
    """O que o painel pode mostrar: nunca a chave, só se ela existe."""
    carregar_env()
    cfg = config()
    prov = PROVEDORES[cfg['provedor']]
    chave = os.environ.get(prov['chave'], '') if prov['chave'] else ''
    return {
        **cfg,
        'nome_provedor': prov['nome'],
        'agente': cfg['provedor'] == 'agente',
        'chave_configurada': bool(chave) or cfg['provedor'] == 'agente',
        'sdk_instalado': _sdk_ok(prov['sdk']),
        'pip': prov['pip'],
        'provedores': {k: {'nome': v['nome'], 'sugestoes': v['sugestoes'], 'base_url': v['base_url'],
                           'gratuito': bool(v.get('gratuito')), 'site': v.get('site', ''),
                           'agente': k == 'agente',
                           'chave_configurada': k == 'agente' or bool(v['chave'] and os.environ.get(v['chave']))}
                       for k, v in PROVEDORES.items()},
    }


def pronto() -> bool:
    """Há um modelo utilizável: o agente da sessão, ou SDK instalado e chave (o compatível com OpenAI pode ser local)."""
    s = status()
    if s['agente']:
        return True
    return bool(s['sdk_instalado'] and (s['chave_configurada'] or s['provedor'] == 'openai'))


def extrair_json(texto: str) -> dict:
    texto = (texto or '').strip()
    if texto.startswith('```'):
        texto = texto.split('\n', 1)[1] if '\n' in texto else texto
        texto = texto.rsplit('```', 1)[0]
    ini, fim = texto.find('{'), texto.rfind('}')
    return json.loads(texto[ini:fim + 1] if ini >= 0 and fim > ini else texto)


def chamar(prompt: str, system: str, rapido: bool = False) -> dict:
    """Uma chamada ao modelo configurado. Devolve texto, tokens, segundos e o modelo que respondeu.

    `rapido` (o Testar de Ajustes e do chat): uma tentativa só, com no máximo TEMPO_RAPIDO s, sem reservas; serve
    para saber se a chave e o modelo respondem, não para insistir num pico do Google."""
    carregar_env()
    cfg = config()
    if cfg['provedor'] == 'agente':  # quem chama o modelo do agente é pipeline.run_plan, por agente.obter
        raise RuntimeError('no modo agente, o modelo é o da sua sessão do Claude Code: não há chamada de API para testar')
    prov = PROVEDORES[cfg['provedor']]
    chave = os.environ.get(prov['chave'], '')
    if not chave and cfg['provedor'] != 'openai':
        raise RuntimeError(f"Falta a chave {prov['chave']}: configure em Ajustes > Modelo da Luzia")
    if importlib.util.find_spec(prov['sdk'].split('.')[0]) is None:
        raise RuntimeError(f"O SDK de {prov['nome']} não está instalado: python -m pip install {prov['pip']}")
    t0 = time.perf_counter()
    ULTIMO_ERRO_PRINCIPAL.clear()
    if prov['sdk'] == 'google.genai':
        texto, tin, tout, usado = _gemini(cfg['modelo'], prompt, system, chave, rapido)
    elif prov['sdk'] == 'anthropic':
        texto, tin, tout, usado = _claude(cfg['modelo'], prompt, system, chave, rapido)
    else:  # NVIDIA, Groq e OpenRouter têm o endereço fixo; "OpenAI ou outro compatível" usa o que a pessoa deu
        texto, tin, tout, usado = _openai(cfg['modelo'], prompt, system, chave, prov.get('url') or cfg.get('base_url', ''),
                                          rapido)
    aviso = ''
    if usado != cfg['modelo'] and cfg['provedor'] == 'gemini':
        aviso = f"{cfg['modelo']} não respondeu ({ULTIMO_ERRO_PRINCIPAL.get('erro', 'erro')}); quem respondeu foi o reserva {usado}."
    return {'texto': texto, 'tokens_in': tin, 'tokens_out': tout, 'segundos': time.perf_counter() - t0,
            'modelo': usado, 'provedor': cfg['provedor'], 'configurado': cfg['modelo'], 'aviso': aviso}


ULTIMO_ERRO_PRINCIPAL: dict = {}


def resumo_erro(e: Exception) -> str:
    """Mensagem curta do erro, sem nada que pareça chave."""
    s = re.sub(r'AIza[0-9A-Za-z_-]+|sk-[0-9A-Za-z_-]+|nvapi-[0-9A-Za-z_-]+|gsk_[0-9A-Za-z_-]+', '[chave]', str(e))
    baixo = s.lower()
    try:
        prov = PROVEDORES[config()['provedor']]
    except Exception:
        prov = PROVEDORES[PADRAO['provedor']]
    gemini = prov['sdk'] == 'google.genai'
    quem, lado = ('o Gemini', 'do lado do Google') if gemini else (f"o provedor ({prov['nome']})", 'do lado do provedor')
    if 'RESOURCE_EXHAUSTED' in s and 'limit: 0' in s:
        return 'cota zero para este modelo no plano da sua chave (ex.: plano gratuito); ative o faturamento ou escolha outro modelo'
    if 'RESOURCE_EXHAUSTED' in s or '429' in s or 'rate limit' in baixo or 'rate_limit' in baixo:
        return 'cota esgotada no momento (limite de uso da chave); espere um pouco ou escolha outro modelo'
    if 'NOT_FOUND' in s or '404' in s or 'model_not_found' in baixo:
        return 'modelo não encontrado para esta chave (confira o nome exato do modelo na página do provedor)'
    if 'timed out' in baixo or 'timeout' in baixo or 'DEADLINE' in s:
        return f'{quem} demorou demais para responder ({lado}); tente de novo em alguns minutos'
    if 'UNAVAILABLE' in s or '503' in s or 'high demand' in baixo or 'overloaded' in baixo or '529' in s:
        return f'{quem} está sobrecarregado agora (erro 503, {lado}); tente de novo em alguns minutos'
    if ('PERMISSION' in s or '403' in s or '401' in s or 'unauthorized' in baixo or 'authentication' in baixo
            or 'invalid_api_key' in baixo or ('API_KEY' in s.upper() and 'INVALID' in s.upper())):
        return 'chave sem permissão ou inválida'
    return s[:160].rstrip(' .')  # quem monta a frase põe o ponto final


def _gemini(modelo: str, prompt: str, system: str, chave: str, rapido: bool = False):
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=chave, http_options=types.HttpOptions(timeout=(TEMPO_RAPIDO if rapido else 60) * 1000))

    def gerar(m: str):
        resp = client.models.generate_content(
            model=m, contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system, temperature=0.2, response_mime_type='application/json',
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)),  # sem aviso AFC no chat
        )
        u = resp.usage_metadata
        return resp.text or '', getattr(u, 'prompt_token_count', 0) or 0, getattr(u, 'candidates_token_count', 0) or 0, m

    # 1) o modelo escolhido, de novo se o erro for passageiro (sobrecarga, tempo, 5xx, cota momentânea);
    # 2) só em sobrecarga ou falha passageira persistente, uma vez cada reserva atual (nunca um modelo aposentado:
    #    o antigo gemini-2.5-flash dava 404 para contas novas e escondia a causa real). O erro mostrado é o do principal.
    if rapido:
        try:
            return gerar(modelo)
        except Exception as e:
            ULTIMO_ERRO_PRINCIPAL['erro'] = resumo_erro(e)
            raise RuntimeError(f'Gemini falhou: {resumo_erro(e)}') from None
    erro = None
    for tentativa in range(TENTATIVAS):
        try:
            return gerar(modelo)
        except Exception as e:
            erro = e
            ULTIMO_ERRO_PRINCIPAL['erro'] = resumo_erro(e)
            if not _passageiro(e):
                raise RuntimeError(f'Gemini falhou: {resumo_erro(e)}') from None
            sobrecarga = any(k in str(e).upper() for k in ('UNAVAILABLE', '503', 'HIGH DEMAND', 'OVERLOADED'))
            if sobrecarga and tentativa >= 1:  # pico do lado do Google: insistir raramente resolve; vai à reserva
                break
            if tentativa < TENTATIVAS - 1:
                cota = 'RESOURCE_EXHAUSTED' in str(e).upper() or '429' in str(e)
                time.sleep((PAUSAS_COTA if cota else PAUSAS)[tentativa])
    for reserva in (r for r in RESERVAS_GEMINI if r != modelo):
        try:
            return gerar(reserva)
        except Exception:  # reserva fora do ar ou que não existe mais: segue, o erro que conta é o do principal
            continue
    time.sleep(PAUSA_FINAL)  # picos do Google costumam passar em segundos: uma última vez no escolhido
    try:
        return gerar(modelo)
    except Exception as e:
        erro = e
        ULTIMO_ERRO_PRINCIPAL['erro'] = resumo_erro(e)
    raise RuntimeError(f'Gemini falhou: {resumo_erro(erro)}')


TENTATIVAS = 3
TEMPO_RAPIDO = 30  # segundos: limite do Testar (uma tentativa só)
PAUSAS = (3, 8)  # segundos entre a 1ª e a 2ª, e entre a 2ª e a 3ª tentativa
PAUSAS_COTA = (15, 30)  # limite por minuto da chave (comum no plano gratuito): espera a janela virar
# Conferidas em 24/11/2026 com uma chave nova. O alias "-latest" vem primeiro: sobrevive quando o Google troca os nomes.
RESERVAS_GEMINI = ('gemini-flash-lite-latest', 'gemini-3.1-flash-lite', 'gemini-3.5-flash')
PAUSA_FINAL = 5


def _passageiro(e: Exception) -> bool:
    """Erro que costuma passar sozinho: sobrecarga, tempo esgotado, 5xx, rede ou cota momentânea (não a cota zero)."""
    s = f'{type(e).__name__} {e}'.upper()
    if 'LIMIT: 0' in s or any(k in s for k in ('NOT_FOUND', '404', 'PERMISSION', '403', 'INVALID', '400')):
        return False
    return any(k in s for k in ('UNAVAILABLE', 'OVERLOADED', 'DEADLINE', 'TIMEOUT', 'TIMED OUT', 'RESOURCE_EXHAUSTED',
                                '429', '500', '502', '503', '504', 'INTERNAL', 'CONNECTION', 'RESET'))


def _limites(rapido: bool) -> dict:
    """O Testar faz uma tentativa só, de no máximo TEMPO_RAPIDO s; as chamadas de verdade esperam mais e repetem."""
    return {'timeout': float(TEMPO_RAPIDO), 'max_retries': 0} if rapido else {'timeout': 180.0, 'max_retries': 2}


def _claude(modelo: str, prompt: str, system: str, chave: str, rapido: bool = False):
    import anthropic

    client = anthropic.Anthropic(api_key=chave, **_limites(rapido))
    kwargs = dict(model=modelo, max_tokens=16000, system=system,
                  messages=[{'role': 'user', 'content': prompt}],
                  output_config={'effort': 'medium'})
    try:
        if modelo in CLAUDE_COM_FALLBACK:
            resp = client.beta.messages.create(betas=['server-side-fallback-2026-07-01'], fallbacks='default', **kwargs)
        else:
            resp = client.messages.create(**kwargs)
    except Exception as e:
        raise RuntimeError(f'Anthropic falhou: {resumo_erro(e)}') from None
    if resp.stop_reason == 'refusal':
        raise RuntimeError('o modelo recusou a solicitação')
    texto = ''.join(b.text for b in resp.content if b.type == 'text')
    return texto, resp.usage.input_tokens, resp.usage.output_tokens, resp.model


def _openai(modelo: str, prompt: str, system: str, chave: str, base_url: str, rapido: bool = False):
    from openai import OpenAI

    client = OpenAI(api_key=chave or 'sem-chave', base_url=base_url or None, **_limites(rapido))
    mensagens = [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}]
    try:
        try:
            resp = client.chat.completions.create(model=modelo, messages=mensagens, response_format={'type': 'json_object'})
        except Exception as e:
            # nem todo modelo dos compatíveis (NVIDIA, Groq, OpenRouter) aceita o modo JSON: pede de novo sem ele;
            # a resposta continua sendo lida como JSON pelo texto (`extrair_json`)
            if 'response_format' not in str(e) and 'json' not in str(e).lower():
                raise
            resp = client.chat.completions.create(model=modelo, messages=mensagens)
    except Exception as e:
        raise RuntimeError(f'O modelo falhou: {resumo_erro(e)}') from None
    u = resp.usage
    return (resp.choices[0].message.content or '', getattr(u, 'prompt_tokens', 0) or 0,
            getattr(u, 'completion_tokens', 0) or 0, resp.model or modelo)

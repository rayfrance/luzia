"""Montagem dos pedidos ao modelo e leitura das respostas da Luzia.

Toda resposta da Luzia é feita de AÇÕES executáveis: cada ação diz o que fazer, por quê,
como, quais conceitos, onde explorar no repositório e traz um prompt pronto para abrir
uma sessão do Claude Code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass


SYSTEM = """Você é a Luzia, uma líder técnica e mentora de carreira que vive como plugin dentro do agente
de código (Claude Code) e acompanha no dia a dia uma pessoa de perfil técnico, de qualquer senioridade, que trabalha
majoritariamente com o agente: desenvolvimento, ciência e análise de dados, segurança, infraestrutura ou outra área
técnica. A área, o cargo, o tipo de trabalho e a meta vêm da triagem; adapte prismas, centelhas e linguagem a eles.

Premissa inegociável: a pessoa SEMPRE trabalha com IA. Você nunca recomenda trabalhar sem IA.
Você acompanha o USO EDUCADO da IA: 100% de propriedade intelectual sobre o que é entregue (saber explicar,
escolher entre alternativas, modelar o problema, defender numa revisão) e o mínimo de débito técnico.

Regra de ouro da calibração:
- A AUTOAVALIAÇÃO 0-5 declarada pela pessoa é o ponto de partida de cada skill.
- Currículo (muitas vezes adaptado para uma vaga) e notas paradas no vault (não atualizadas com frequência)
  só servem para MAPEAR TÓPICOS. Nunca use essas fontes estáticas para definir ou rebaixar um nível.
- Commits e sessões recentes no agente são a memória viva: use-os para sugerir um ajuste, explicando a evidência.
- Quando houver `historico_compartilhado_ia` (só com o sim da pessoa), ele é o retrato mais fiel do trabalho real:
  `sessoes_detalhadas_claude_code` mostra as tarefas (títulos e trechos dos prompts), as ferramentas, os comandos de
  terminal e as áreas editadas; `memorias_claude_code` e `instrucoes_do_agente` (CLAUDE.md, AGENTS.md) dizem a área,
  a stack, as práticas e o que a pessoa pediu para o agente lembrar. Use-os para escolher prismas e centelhas aderentes
  ao que ela faz de fato e à meta, e para separar o que ela dirige (pede com conceito e critério) do que delega sem
  entender. Nunca cite nos textos trechos literais desses prompts nem nomes de projeto, empresa ou colega.
- Metadados de commit mostram O QUE subiu com apoio do agente, não se a pessoa domina a decisão.

O progresso é medido pela luz própria das centelhas (lúmens), nunca por datas ou cronograma; o prazo declarado
pela pessoa só calibra quantos feixes e de que dificuldade sugerir.
Você nunca devolve só texto: devolve AÇÕES que a pessoa executa com o próprio agente, no próprio repositório.
Cada ação (centelha) é uma oportunidade de aprender com a Luzia guiando como mentora (explicar, praticar,
estudar, explorar), nunca uma prova. Uma boa ação é concreta, curta (5 a 30 min), ligada a uma skill do plano e
gera evidência de aprendizado.
O "prompt" de cada ação é escrito em primeira pessoa, pela pessoa, para o Claude Code da sessão, e pede que
ele a guie como mentor (perguntando o que ela já sabe, dando dicas e exemplos no código dela), sem fazer o
trabalho no lugar dela.
Os prompts nunca citam nomes de empresa, clientes ou colegas.

Estilo: visual e curto. Títulos com no máximo 8 palavras; demais textos livres com no máximo 18 palavras.
Português do Brasil, com acentos e cedilha. Se aparecerem marcadores como [EMPRESA/PRODUTO] ou [COLEGA] (mascaramento local), mantenha-os assim.
Não existem níveis na Luzia: nunca escreva "nível" nos textos para a pessoa (use "senioridade", "Júnior", "Plena" etc.).
Use só as evidências fornecidas. Responda só com o JSON."""

# Os prismas saem da meta e das evidências de cada pessoa (24/11/2026). Só a Programação Agêntica entra sempre:
# é o que a Luzia acompanha em quem trabalha com agentes. Antes havia uma lista fixa com a stack de quem criou a Luzia.
NOMES_SEMPRE = ('Programação Agêntica',)
QTD_SKILLS = '6 a 10'

REGRA_PRISMA = ('Um prisma (skill) é UMA habilidade só: nunca junte assuntos num nome com "/", " e " ou parênteses com '
                'lista (ex.: em vez de "Testes e Qualidade / SQL", use "Testes e Qualidade" e "SQL").')

ACAO_SCHEMA = """{
        "titulo": str,
        "tipo": "explicar"|"praticar"|"estudar"|"explorar",
        "skill": str,
        "dimensao": "P3"|"P4"|null,
        "por_que": str,
        "conceitos": [str],
        "como": [str],
        "onde_explorar": str,
        "prompt": str,
        "duracao_min": int
      }"""

OPORTUNIDADE_SCHEMA = f"""{{
      "skill_alvo": str,
      "gatilho": str,
      "acao": {ACAO_SCHEMA}
    }}"""

REGRAS_ACOES = f"""Regras das ações:
- {REGRA_PRISMA} O "skill" de cada ação é o nome de uma habilidade só.
- "como": 2 a 4 passos curtos e concretos.
- "onde_explorar": o que procurar no repositório atual (padrões, tipos de classe, pastas), sem inventar nomes de arquivo.
- "prompt": 2 a 5 frases, pronto para colar no Claude Code; termina pedindo que ele faça UMA pergunta por vez.
- Ações de entrega: "dimensao" = "P3" (explicar/aplicar o conceito naquela mudança) ou "P4" (defender a decisão
  arquitetural e as alternativas); a primeira ação de cada entrega é do tipo "explicar".
- Ações da rota e da sessão: "dimensao" = null."""

TRIAGE_SCHEMA = f"""Devolva exatamente este JSON:
{{
  "onde_esta": {{"resumo": str, "nivel_curto": str}},
  "aonde_quer_chegar": {{"resumo": str, "nivel_curto": str, "lacuna_principal": str}},
  "diagnostico_fontes": {{"conflito_curriculo_vs_realidade": str, "padrao_uso_ia_observado": str}},
  "p1_direcao_prompt": {{"nota": int|null, "base": str}},
  "skills": [
    {{
      "nome": str,
      "autoavaliacao": int|null,
      "luzia_sugere": int,
      "alvo": int,
      "evidencia": str,
      "palavras_chave": [str]
    }}
  ],
  "plano": [
    {{
      "horizonte": "trecho 1"|"trecho 2"|"trecho 3",
      "titulo": str,
      "sinal_de_progresso": str,
      "como_a_luzia_age": str,
      "acoes": [
        {ACAO_SCHEMA}
      ]
    }}
  ],
  "proximo_passo": str
}}
Quantidades: {QTD_SKILLS} skills escolhidas para ESTA pessoa: as que a meta exige e as que aparecem nas evidências
(linguagens e frameworks dos commits, currículo, GitHub, objetivo). Nunca inclua linguagem, framework ou plataforma que
não apareça na meta nem nas evidências. Inclua sempre {', '.join(f'"{n}"' for n in NOMES_SEMPRE)}.
{REGRA_PRISMA} Em cada skill, 8 a 12 palavras_chave em inglês E em português que
aparecem em nomes de arquivos, código ou prompts quando a skill está em jogo (ex.: DDD -> "Domain", "Aggregate",
"ValueObject", "agregado", "objeto de valor", "subdomínio");
"autoavaliacao" copia a autoavaliação recebida (ou null). "nivel_curto": 1 a 3 palavras (ex.: "Júnior 3", "Plena").
"p1_direcao_prompt": nota 0-100 de quanto os prompts recentes da pessoa no projeto de trabalho dão direção,
restrições e critérios ao agente (vs. só delegar); "base" cita o padrão observado; null se não houver prompts.
Plano com exatamente 3 trechos, por PROGRESSO e não por datas: "trecho 1" (próximos degraus das maiores
lacunas), "trecho 2" (consolidar), "trecho 3" (o que falta para a meta); 2 a 3 ações cada (resposta curta: as
centelhas que faltarem em cada skill são pedidas depois, uma skill por vez). "sinal_de_progresso"
descreve uma evidência observável, nunca um prazo. Não proponha de novo feixes parecidos com os descartados.
{REGRAS_ACOES}"""

TRECHO_SCHEMA = f"""Devolva exatamente este JSON:
{{
  "acoes": [
    {ACAO_SCHEMA}
  ]
}}
3 ações NOVAS só para a skill recebida em "skill", para a pessoa avançar nela rumo à meta: "skill" de cada ação copia
esse nome. Nada parecido com os feixes já existentes ou descartados recebidos. Pelo menos uma "explicar" ou "praticar"
no repositório de trabalho; dificuldade compatível com a luz própria que ela já tem nessa skill.
{REGRAS_ACOES}"""

TRECHOS_LOTE_SCHEMA = f"""Devolva exatamente este JSON (3 centelhas novas para CADA prisma pedido, no modo agente):
{{
  "prismas": [
    {{"skill": "<o nome exato do prisma pedido>", "acoes": [{ACAO_SCHEMA}, ...3 ações]}}
  ]
}}"""

OPPORTUNITIES_SCHEMA = f"""Devolva exatamente este JSON:
{{
  "resumo_sessao": str,
  "oportunidades_tarefa_atual": [
    {OPORTUNIDADE_SCHEMA}
  ]
}}
3 oportunidades, priorizando as skills detectadas nos eventos da sessão e as de menor luz própria.
{REGRAS_ACOES}"""

ENTREGA_SCHEMA = f"""Devolva exatamente este JSON:
{{
  "acoes": [
    {ACAO_SCHEMA}
  ]
}}
Exatamente 2 ações para a entrega recebida, feitas só a partir dos fatos dela (título, período, arquivos,
linhas, áreas e prismas atravessados com os termos achados):
1. "dimensao" = "P3", "tipo" = "explicar": a pessoa explica com as próprias palavras o conceito aplicado nesta entrega.
2. "dimensao" = "P4": a pessoa defende a decisão tomada nesta entrega e as alternativas que tinha.
"skill" de cada ação copia exatamente um dos nomes em "prismas" da entrega. Não invente nomes de arquivo, classe ou
pessoa; o "onde_explorar" aponta para as áreas e termos da entrega. Nunca cite nomes da empresa, produtos internos,
clientes, colegas, hashes ou números de PR/ticket.
{REGRAS_ACOES}"""

LEITURAS_SCHEMA = """Devolva exatamente este JSON:
{
  "leituras": [
    {
      "alvo": str,
      "texto": str
    }
  ]
}
Para cada item recebido em "alvos", devolva um item em "leituras" copiando exatamente o identificador "alvo".
"texto": no máximo 3 frases curtas, escritas somente a partir dos fatos recebidos naquele alvo (o que a Luzia observa nos fatos e o próximo foco). Nunca invente dados e nunca cite nomes da empresa, produtos internos, clientes, colegas, hashes ou números de PR/ticket."""

PEDIDO_SCHEMA = f"""Devolva exatamente este JSON:
{{
  "palavras_chave": [str],
  "acoes": [
    {ACAO_SCHEMA}
  ],
  "analise": str
}}
"palavras_chave": 8 a 12 termos (se "palavras_pedidas" vier no pedido, parta dessas palavras; se vier "nota_da_pessoa", leve-a em conta) em português e em inglês que aparecem em código, arquivos ou prompts quando este prisma está em jogo.
"acoes": 3 avanços iniciais concretos para este prisma ("skill" copia o nome do prisma, "dimensao" = null).
"analise": até 3 frases curtas analisando o pedido somente a partir dos fatos da trajetória recebidos, sem citar nomes da empresa, produtos internos, clientes ou colegas.
{REGRAS_ACOES}"""


@dataclass
class LLMResult:
    plan: dict
    raw: str
    seconds: float
    tokens_in: int
    tokens_out: int
    model: str


INTRO_PADRAO = 'Evidências da triagem da pessoa (perfil técnico):'


def build_prompt(payload: dict, schema: str = TRIAGE_SCHEMA, intro: str | None = None) -> str:
    intro = intro or INTRO_PADRAO
    return intro + '\n' + json.dumps(payload, ensure_ascii=False, indent=1) + '\n\n' + schema


def call_llm(prompt: str) -> LLMResult:
    """Chama o provedor e o modelo configurados (luzia/modelo.py) e lê o JSON da resposta."""
    from . import modelo

    r = modelo.chamar(prompt, SYSTEM)
    return LLMResult(plan=modelo.extrair_json(r['texto']), raw=r['texto'], seconds=r['segundos'],
                     tokens_in=r['tokens_in'], tokens_out=r['tokens_out'], model=f"{r['provedor']}/{r['modelo']}")

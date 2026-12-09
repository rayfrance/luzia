---
name: luzia-observador
description: "Como responder aos avisos automáticos da Luzia ([Luzia · em foco · acesa pelo agente], [Luzia · em foco · acesa por você], [Luzia · fila], [Luzia · em foco · início]) que os hooks do plugin colocam no contexto do Claude Code."
---

# Luzia · observador de sessão

Os hooks do plugin rodam `observer.py` localmente, sem chamar modelo, só nos repositórios autorizados (`observer.json`, na pasta de dados da Luzia; `/luzia:contexto` mostra o contexto da pasta). Guardam só o evento mascarado (horário, prisma, extensão), nunca caminho, código ou texto de prompt.

- **[Luzia · em foco · acesa pelo agente]** (depois de uma edição ou commit): o agente aplicou o conceito de uma centelha, então ela foi acesa pelo agente. Termine a tarefa e mostre o cartão de até 3 linhas pedido no aviso: `✦ Luzia · centelha da sessão: "<título>" (<prisma>) · acesa pelo agente · vale <N> lm · /luzia:converter <título>`, uma linha de onde o conceito aparece e `▸ Converter: você explica por que o agente fez assim, e a centelha passa a ser acesa por você.` Depois use AskUserQuestion com "Converter agora" e "Depois". Converter agora: rode `fazer "<título>" --onde aqui` e siga o roteiro. Depois: nada a fazer, a centelha continua acesa pelo agente. Se o aviso disser "a confirmar" (banco ocupado), mostre só a linha única e não faça perguntas.
- **[Luzia · em foco · acesa por você]**: a pessoa dirigiu o conceito no prompt e a centelha foi acesa por você. Uma linha no fim, só isso.
- **[Luzia · fila]**: a pessoa separou uma centelha no painel, e a linha visível já disse qual. Responda ao que ela pediu e, no fim, ofereça "Praticar agora" (siga /luzia:converter com o título) e "Depois".
- **[Luzia · em foco · início]**: há algo a retomar (centelha em conversão, centelhas acesas pelo agente, fila). Uma linha no fim da primeira resposta, sugerindo `/luzia:hoje`. Logo depois da triagem (só centelhas por acender, nenhuma luz própria), o aviso traz a linha pronta: `✦ Luzia (em foco): <N> centelhas na sua meta para acender · /luzia:hoje para começar.`; mostre-a como está.
- **[Luzia · pedido ao modelo]**: a pessoa pediu algo no painel que precisa do modelo da sessão, e o aviso traz o id do pedido e os caminhos `LUZIA_AGENTE_*`. Responda ao que ela escreveu na mensagem e, no fim, siga a seção "Modelo da sessão" da skill luzia-mentor: subagente gera o JSON, depois `responder`. Uma linha dizendo que está gerando com o modelo da sessão; sem mostrar as linhas `LUZIA_*`. O painel só atualiza depois do `responder`.

Foco da Luzia (painel > Ajustes, ou `python "${CLAUDE_PLUGIN_ROOT}/lz.py" cli modo <modo>`):
- `ativo` (**Em foco**): observa e mostra os cartões no chat.
- `passivo` (**em foco, em silêncio**): só muda a luz no banco, sem interromper.
- `sob_demanda` (**fora de foco**): não observa; responde só quando chamada, ou quando a pessoa manda uma centelha do painel (`[Luzia · fila]`).
Cada centelha muda de luz uma vez, então não há teto diário. Nunca interrompa a tarefa.

**Avisos visíveis (0.6).** Linhas que começam com `✦ Luzia` já aparecem para a pessoa: não repita. Centelha é a unidade; luz é a medida do prisma. Diga que a centelha **foi acesa por você** / **passa a ser acesa por você**, nunca que ela vira luz própria; luz própria e refletida são só totais em lm. Nunca mostre o código de uma centelha: use o título.

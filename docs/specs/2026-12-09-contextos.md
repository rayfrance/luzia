# Spec · Luzia 0.6.0: contextos, motor da sessão, leitura passiva e hooks (09/12/2026)

## 1. Conceitos sem ambiguidade: centelha é a unidade, luz é a medida

**O problema:** a luz aparecia como estado da centelha e também como nome de lista ("Luz refletida para converter · 25 centelhas · 1057 lm"). Assim, "a centelha convertida vira luz própria" misturava objeto e medida.

**A regra:** a centelha tem estados, dizendo quem a acendeu. A luz é só um total em lm. Nunca se misturam numa frase.

| camada | palavra | definição curta |
|:--|:--|:--|
| unidade | **centelha** | um conceito técnico da sua meta, com uma prática de 5 a 30 min |
| medida | **lúmen (lm)** | o valor fixo de cada centelha, mostrado como "vale N lm" |
| estado | **apagada** | ainda não acesa; não apareceu na sua sessão |
| estado | **acesa pelo agente** | o agente aplicou o conceito na sua sessão; ainda não é a sua explicação |
| estado | **em conversão** | você está explicando; a Luzia conduz com uma pergunta por vez |
| estado | **acesa por você** | você explicou ou dirigiu o conceito e a Luzia confirmou |
| ação | **converter** (verbo) | a centelha acesa pelo agente passa a ser acesa por você. Acontece sozinho, quando a leitura da sessão vê que você dirigiu, ou praticando com `/luzia:converter` |
| medida | **luz própria** e **luz refletida** | totais, em lm, de um prisma: a luz própria soma as centelhas acesas por você; a refletida soma as acesas pelo agente. Aparecem só como total, na barra do prisma e nos avisos de ganho. Converter move lm da refletida para a própria |
| grupo | **prisma** | uma habilidade da meta; o % é a luz própria sobre o alvo |
| lugar | **contexto** | um grupo de pastas (um emprego, um cliente de freela, o estudo) com dados separados |

**Tabela interno → tela** (o código interno não aparece na tela):

| interno | na tela |
|:--|:--|
| `apagada` | Apagada |
| `refletida` | Acesa pelo agente |
| `convertendo` | Em conversão |
| `propria` | Acesa por você |
| `descartada` | Descartada |

**Na tela:**
- Listas e cartões falam de centelhas e de quem acendeu. Seção do painel: "Acesas pelo agente · 25 centelhas", com o subtítulo "Explique o porquê e elas passam a ser acesas por você". Cartão: ".NET · vale 70 lm · acesa pelo agente · Converter →".
- A palavra "luz" só aparece como total: "Luz própria 340 lm · refletida 1057 lm · alvo 600 lm" (barra do prisma).
- Aviso no chat: "✦ A centelha Value Object foi acesa por você · +54 lm na sua luz própria".
- Cartão do Stop: `✦ Luzia · centelha da sessão: "X" (prisma) · acesa pelo agente · vale N lm · /luzia:converter X`.
- Botões: o sim da conversão é "Sim, é minha"; o desfazer é "Não é minha"; o principal da centelha é "Abrir no Claude Code", "Converter no Claude Code" ou "Continuar no Claude Code".
- Não usar: "a centelha vira luz própria", "luz refletida para converter · N centelhas", avanço, feixe, código `#a3f2` na tela.

**Ordem do tutorial:** centelha → quem acendeu → lúmen → luz como total → prisma → converter → contexto, caminho, entregas e modos.

## 2. Contextos

- Um contexto tem `id`, `nome`, `tipo` (`emprego`, `freela`, `academico`, `pessoal`), as `pastas` e o `isolamento` (`estrito` por padrão em emprego e freela).
- O registro fica em `~/.luzia/contextos.json` (local, fora do git). Os dados de cada contexto ficam em `~/.luzia/contextos/<id>/`.
- Uma pasta pertence a um contexto só; a mais específica vence.
- Fora de qualquer contexto, a Luzia não lê nem grava nada. Os comandos só oferecem incluir a pasta ou criar um contexto.
- **Resolução:** `lz.py` define `LUZIA_PRIVATE` com a pasta do contexto antes de importar o resto. O hook usa o `cwd` do evento; o CLI usa a pasta atual ou `LUZIA_CONTEXTO`. Com `LUZIA_PRIVATE` já definido (testes, perfil da banca), vale como antes.
- **Migração:** na primeira execução com a 0.6, os dados de `~/.luzia` são **copiados** para o contexto "Trabalho", com as pastas autorizadas de antes. O banco é copiado pela API de backup do SQLite, e os originais ficam como reserva.
- **Isolamento estrito (`PreToolUse`):** numa sessão do contexto A, o agente não abre caminhos das pastas de B. Os dados da Luzia de outro contexto nunca se abrem, com qualquer isolamento.
- **Tipos e experiência:** emprego e freela contam como experiência profissional, cada empregador ou cliente num contexto. O acadêmico conta como formação.

### Camadas (só a 1 está construída)
1. **Contexto (hoje):** tudo do trabalho fica no contexto, completo, e só a pessoa vê.
2. **Carreira da pessoa (definida):** soma só as evidências derivadas dos contextos profissionais (prisma, nota, lm, data, tipo de vínculo). Nunca título, repositório, empresa ou texto.
3. **Versão do gestor (futuro):** só do contexto daquele empregador e só o que mede o PDI acordado. Nunca prompts, código, lúmens do jogo ou outros contextos. A pessoa vê a prévia e envia, como o dossiê.

## 3. Um só motor: o modelo da sessão

Toda decisão inteligente usa o modelo da sessão do Claude Code, sem chave de API e sem outro provedor.
- **No chat:** o agente da sessão responde aos pedidos da Luzia (`agente.py`).
- **Em segundo plano:** `claude -p --model <modelo da sessão> --no-session-persistence`, com o ambiente da sessão limpo e `LUZIA_LEITURA=1`, que desliga os hooks do processo filho. O modelo vem do `SessionStart`.
- **Sem `claude` logado no terminal:** a leitura fica pendente e é pedida ao modelo da sessão na próxima mensagem. Nunca cai para outro provedor.

## 4. Leitura passiva (luz própria e refletida)

- **Sinais baratos nos hooks, sem texto:** um conceito no pedido da pessoa, ou o agente escrevendo **código** (nunca `.md`, `.json` ou só leitura).
- **Quando ler:** no `Stop` (com sinal e ≥ 10 min desde a última leitura), no `PreCompact` e no `SessionEnd`. O trecho novo do transcript é lido em memória e nunca gravado.
- **Decisão:**
  - pessoa, confiança ≥ 0,8 e nível ≥ 3 → luz própria;
  - agente → refletida;
  - conjunto ou dúvida → refletida, com uma pergunta no fim da próxima resposta.
- **Visível:** o aviso traz o porquê. "Não é minha" desfaz, e a taxa de desfeitos mede a precisão.
- **Citar um termo sozinho nunca dá luz própria.**

## 5. Hooks

| evento | o que faz | modelo? |
|:--|:--|:--|
| `SessionStart` | contexto da pasta (visível), título da sessão aberta pelo painel, boas-vindas e triagem na primeira vez, check do ambiente, modelo da sessão | não |
| `UserPromptSubmit` | sinal de conceito, centelha esperando (visível), avisos da leitura | não |
| `PostToolUse` | sinal e luz refletida só em código | não |
| `Stop` | cartão visível da centelha da sessão, pergunta da leitura; dispara a leitura em segundo plano | sim, em segundo plano |
| `PreCompact` / `SessionEnd` | leitura final; a conversão em andamento sobrevive à compactação | sim, em segundo plano |
| `CwdChanged` | avisa a troca de contexto, ou que a pasta não é acompanhada | não |
| `UserPromptExpansion` | `/luzia:*` numa pasta sem contexto: avisa antes | não |
| `PreToolUse` | isolamento entre contextos; lembrete antes do `git commit` (não bloqueia) | não |
| `PostToolUseFailure` | o mesmo erro 2 vezes: um convite a entender a causa | não |
| `SubagentStart` / `TaskCreated` | enquanto espera o agente, sugere tornar própria uma centelha (no máximo a cada 20 min) | não |

`Notification` descarta o `systemMessage`, então ela não entra.

## 6. Comandos (8) e skills (2)

`hoje`, `painel`, `centelhas`, `acender`, `converter`, `entregas`, `dossie` e `contexto`, mais as skills `luzia-mentor` e `luzia-observador`.
- A triagem acontece sozinha na primeira sessão de um contexto e pode ser refeita em `/luzia:contexto`.
- O diagnóstico é automático no `SessionStart`.
- Os nomes antigos continuam aceitos no CLI.

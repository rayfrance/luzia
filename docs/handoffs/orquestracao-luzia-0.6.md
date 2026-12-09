# Orquestração · Luzia 0.6.0 · 09/12/2026

**Método.** Adaptado de `nany-movement-studio/.claude/skills/orquestrar/SKILL.md`:
- a orquestradora planeja, delega, revisa e roda o pytest;
- os subagentes são `general-purpose`, com o modelo escolhido pelo nível da tarefa;
- no máximo 3 em paralelo, só com escopos de arquivos disjuntos.

**Arquivos quentes,** sempre em série: `luzia/cli.py`, `luzia/observer.py`, `luzia/painel/luzia.js`.

## Estado antes da orquestração (feito pela sessão principal)

Contextos, hooks, leitura passiva, motor único, 8 comandos, títulos no lugar de códigos, logo, privacidade, `docs/fluxos.md`, e2e (5 verdes) e `claude plugin validate` verde.

Suíte em 14h27: 564 verdes e 12 falhas, todas por mudança intencional (comandos removidos, textos sem `#id`, rotas novas fora de `ROTAS_POST`).

## Modelo de conceitos (recado aprovado pela usuária)

- **Centelha:** a unidade.
- **Estado da centelha:** *apagada*, *acesa pelo agente* ou *acesa por você*.
- **Lúmen:** o valor da centelha, mostrado como "vale N lm".
- **Luz própria e luz refletida:** só totais em lm, na barra do prisma ou da trajetória e nos avisos de ganho.
- **Converter:** a centelha passa de acesa pelo agente para acesa por você.
- **Ordem do tutorial:**
  1. centelha;
  2. quem acendeu;
  3. lúmen;
  4. luz como total;
  5. prisma;
  6. converter;
  7. contexto, caminho, entregas e modos.
- **Escopo:** só texto. Banco, estados internos e regras não mudam.

**Exemplos aprovados:**
- **Seção do painel.** Antes: "Luz refletida para converter · 25 centelhas · 1057 lm". Depois: "Acesas pelo agente · 25 centelhas", com o subtítulo "Explique o porquê e elas passam a ser acesas por você".
- **Cartão:** ".NET · vale 70 lm · acesa pelo agente · Converter →".
- **Barra do prisma:** "Luz própria 340 lm · refletida 1057 lm · alvo 600 lm".
- **Aviso no chat:** "✦ A centelha Value Object foi acesa por você · +54 lm na sua luz própria".
- **Cartão do Stop:** `✦ Luzia · centelha da sessão: "X" (prisma) · acesa pelo agente · vale N lm · /luzia:converter X`.
- **Nunca:**
  - "a centelha vira luz própria";
  - "luz refletida para converter · N centelhas";
  - código `#a3f2` na tela.
- **Botões:**
  - o sim da conversão é "Sim, é minha";
  - o desfazer é "Não é minha";
  - o principal da centelha é "Abrir no Claude Code", "Converter no Claude Code" ou "Continuar no Claude Code".

**Mapa dos estados internos:**

| interno | na tela |
|:--|:--|
| `apagada` | Apagada |
| `refletida` | Acesa pelo agente |
| `convertendo` | Em conversão |
| `propria` | Acesa por você |
| `descartada` | Descartada |

## Tarefas

| tarefa | nível | modelo | depende de | resultado |
|:--|:--|:--|:--|:--|
| A · vocabulário no painel (`luzia.js`, tutorial) + testes do painel e e2e | média | sonnet | — | pronta; conferido pela orquestradora: e2e + tutorial + rodada 44 verdes, tutorial em 10 passos na ordem aprovada, capturas regeradas |
| B · vocabulário no chat (`cli.py`, `jogo.py`, `observer.py`, `leitura.py`, `acoes.py`, `statusline.py`, commands/skills) + as 12 falhas da suíte + rotas novas em `server.py` | média | sonnet | — | pronta; relatou 589 verdes; "para converter" ficou como verbo em listas da CLI; a orquestradora confere na suíte final |
| C · docs: spec §1, `luzia-ux.md`, README, `fluxos.md` (conceitos), `harness/REGRAS.md`, `docs/teste/*` | baixa | haiku | — | pronta; conferido o diff (INSTALAR perdeu só as partes de chave de API e comandos que saíram); 1 frase em `fluxos.md` ajustada pela orquestradora |
| D · revisão de contextos, isolamento, leitura passiva e migração (`contextos.py`, `ganchos.py`, `leitura.py`, `lz.py`, `porteiro.py`, `triage.py`, hooks do `observer.py`) | revisão | opus | — (só leitura; disparada junto de B) | 13 achados. Para a banca: o registro real de contextos é lido mesmo com LUZIA_PRIVATE; o `claude -p` filho carrega hooks e ferramentas; a triagem lê todo o histórico sem contexto. Depois: migração repetida se o registro estiver ilegível; isolamento por prefixo e caminhos relativos; contexto pelo cwd do evento; prisma não validado e casamento por substring na leitura; desfazer re-promovido. Correções em G1 e G2 |
| E · material da banca (`va2/banca.md`, `banca-cola.md`, `tools/banca.ps1` no worktree `ai4good-sem2-entrega`) | baixa | haiku | — | pronta; diff conferido; a orquestradora corrigiu a ordem do passo 3 (avaliar → Sim, é minha → acesa por você) |
| G1 · correções de contextos e isolamento (achados 1, 4, 5, 6, 7, 13 da revisão) | alta | opus | B | pronta; `contextos.base()` isolado quando `LUZIA_PRIVATE` vem de fora; registros ilegíveis não migram/sobrescrevem; isolamento para `../`, prefixo e `Glob`; comentário sem nome real em `ganchos.py`; fixture atualizada em `test_historico_claude.py` |
| G2 · correções da leitura passiva (achados 2, 9, 10, 11, 12) | alta | opus | B | pronta; `_rodar` passa `sem_janela()` dentro de `Popen`, `_trava` tolera `OSError` transitório no Windows (`ESPERA_TRAVA_S = 5.0`), `test_fluxos_hooks.py` atualizado para `_rodar` e `ARGS_ISOLADO` |
| F · verificação: suíte completa, e2e, capturas, validate | — | orquestradora | A–E, G1–G2 | pronta; `605 passed, 5 deselected` (não-e2e), `5 passed` (e2e com `LUZIA_CAPTURAS=1`) e `claude plugin validate` verde no plugin e no marketplace |

## Publicação (18h17)

- Aprovada pela usuária: commit `3f8a697`; PRs rayfrance/luzia #8 (→ develop) e #9 (→ main, merge `8adf3f1`); plugin instalado atualizado de 0.5.1 para 0.6.0.
- Backup dos dados reais em `~/.luzia-backups/20261209-181721-antes-0.6`, com contagem igual (59 centelhas, 35 lúmens). A migração para contextos acontece no primeiro uso fora da banca (cópia, o original fica).

## Pendências e próxima ação

- `claude` do terminal sem login: a leitura em segundo plano fica para o chat até a usuária rodar `claude` e `/login` uma vez.
- Depois da banca: contexto fixado por sessão; seletor de contexto no painel; tirar do código os provedores por chave; revisão única das luzes próprias antigas.

- Commit, PR e atualização do plugin só com o ok da usuária, depois de ela ver o diff.
- Ensaio às 18h.

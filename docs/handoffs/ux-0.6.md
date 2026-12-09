# Handoff · Luzia 0.6.0 (feature/ux-0.6) · 09/12/2026

**Objetivo.** Redesenho para a banca de 09/12 (20h10):
- a centelha do painel abre uma sessão nova do Claude Code;
- nenhum código na tela;
- 8 comandos;
- contextos isolados;
- hooks visíveis;
- leitura passiva da sessão com o modelo da própria sessão;
- um só motor;
- tutorial reordenado;
- logo e pacote de publicação.

**Onde.** `C:\Repositorio\luzia`, branch `feature/ux-0.6`, criada a partir de `fix/janelas-e-nomes` (`7f8e0fd`). **Nada commitado ainda.**

## Decisões
- **Centelha é a unidade; luz é a medida.**
  - Os estados da centelha são *por acender*, *acesa pelo agente*, *em conversão* e *sua*.
  - Luz própria e luz refletida são somas em lm por prisma.
  - Converter faz a centelha passar a ser sua.
  - O botão de confirmação é "Sim, é minha". Spec: `docs/specs/2026-12-09-contextos.md`.
- **Contextos.**
  - O registro fica em `~/.luzia/contextos.json` (local) e os dados em `~/.luzia/contextos/<id>/`.
  - O `lz.py` define `LUZIA_PRIVATE` por processo.
  - Um `LUZIA_PRIVATE` dado de fora (testes, perfil da banca) vence.
- **Um só motor.**
  - Fora dos testes, `modelo.config()` devolve sempre o provedor `agente`.
  - Os provedores por chave seguem no código só para a suíte antiga (`LUZIA_PROVEDOR_TESTE`).
- **Leitura passiva.**
  - Roda por `claude -p` em segundo plano. Sem `claude` ou sem login, vai para o chat (`ler-sessao --pelo-agente`).
  - O `claude` do terminal desta máquina diz "Not logged in". A dona precisa rodar `claude` e `/login` uma vez.
- **Manifesto.** O `claude plugin validate` recusa `icon`, `documentationUrl` e `privacyPolicyUrl` no `plugin.json`. Esses campos foram para `docs/publicar.md`.

## Verificações
- Suíte direcionada (`test_revisao_leitura.py`, `test_fluxos_hooks.py`, `test_historico_claude.py`, `test_mascarar_modelo.py`, `test_sem_janelas.py`): 63 testes verdes.
- `luzia/tests` (`-m "not e2e"`): 605 testes verdes (5 deselected).
- `luzia/tests/e2e` (`-m e2e` com `LUZIA_CAPTURAS=1`): 5 testes verdes no Chromium headless, capturas regeradas em `docs/imagens/`.
- `claude plugin validate` do plugin (`./luzia`) e do marketplace (`.`) passam sem erro nem aviso.

## Pendências
- Seletor de contexto no topo do painel (hoje mostra o contexto da pasta onde abriu).
- Revisão única das luzes próprias antigas, marcadas por palavra.
- Remover do código os provedores por chave e as rotas `/api/modelo*`, com os testes que os usam (em 0.6.0, fora dos testes com `LUZIA_PROVEDOR_TESTE`, o painel e a CLI já usam exclusivamente o modelo da sessão).
- `test_fluxos_cli.py` dedicado: hoje os comandos são cobertos pelas suítes existentes, como mostra o `docs/fluxos.md`.
- Hooks e chamada real no harness (`claude -p --plugin-dir`): depende do `/login` no `claude` do terminal e do ensaio no perfil da banca (`~/.luzia-banca`).

## Próxima ação
1. Mostrar o diff à dona.
2. Com o ok: commit, PR para `develop` e `main`, e `claude plugin marketplace update luzia` / `claude plugin update luzia@luzia`.
3. Ensaio no perfil da banca.

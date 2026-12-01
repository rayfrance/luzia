# Luzia · modelo do agente da sessão (plano)

Regras: [docs/specs/2026-12-01-modelo-do-agente.md](../specs/2026-12-01-modelo-do-agente.md). Branch `feature/modelo-do-agente`.

## Decisões
- Padrão: provedor `agente` (modelo da sessão), sem chave nem SDK; chave opcional.
- Sem `claude -p`: o processo do plugin não recebe o login da sessão.
- `modelo.json` existente fica; `modelo usar agente sessao` troca.

## Tarefas
- [ ] Núcleo: `agente.py` (pedido, resposta, cadeia, `responder`, `pendentes`), provedor `agente` em `modelo.py`, reexecução do comando original e bloco `LUZIA_AGENTE` na saída da CLI.
- [ ] Painel e servidor: pedidos do painel na fila, aviso `[Luzia · pedido ao modelo]`, provedor "Seu agente (Claude Code)" já escolhido em Ajustes › Modelo, chave opcional.
- [ ] Textos: skills `luzia-mentor` e `luzia-observador`, `commands/*.md`, `INSTALAR.md`, `ROTEIRO.md`, `README.md`, `luzia-ux.md`, spec e plano.
- [ ] Versão: 0.5.0 nos `plugin.json` e no marketplace.
- [ ] Testes: núcleo e config (`test_agente*.py`), CLI, servidor, docs; `python -m pytest luzia/tests -q`.
- [ ] Ponta a ponta: triagem num repositório de teste só com o modelo da sessão; pedido do painel respondido pelo agente; privacidade e mascaramento conferidos.

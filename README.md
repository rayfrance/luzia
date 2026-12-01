# Luzia

Líder técnica de carreira dentro do agente de código, para profissionais técnicos de qualquer senioridade (desenvolvimento, dados, segurança, infraestrutura...) que trabalham a maior parte do dia com um agente de IA. Por enquanto roda no **Claude Code**; o suporte a outros agentes (Codex, Antigravity, Cursor) está nos planos.

A tese: o código que o agente produz e você não domina é **luz refletida**. Quando você explica, decide e defende, a luz passa a ser **própria**. A Luzia captura **centelhas** (conceitos que aparecem no seu trabalho), mostra quanto de cada prisma (skill) da sua meta já é luz própria e guia a conversão do que ainda é refletido. A conversão foi pensada para a espera: enquanto o agente executa uma tarefa longa, você converte uma centelha dessa tarefa ou do painel, em vez de só aguardar.

## Rodar
```
python -m pytest luzia/tests -q      # suíte
python -m luzia.cli hoje              # ponto de partida no terminal
python -m luzia.server                # painel em http://127.0.0.1:8501
```

## Instalar no Claude Code
Testadores: siga [docs/teste/INSTALAR.md](docs/teste/INSTALAR.md). Para desenvolver, a partir de um clone local:
```
claude plugin marketplace add <esta pasta>
claude plugin install luzia@luzia --scope user
```
Sem o sistema de plugins: `python -m luzia.instalar` (com `--hooks` e `--statusline` opcionais). Outros agentes (experimental, ainda não testado; o suporte completo está nos planos): `python -m luzia.instalar --regras`.

Modelo: por padrão a Luzia usa o modelo do agente da sessão (provedor `agente`), sem chave nem SDK; a chave de API é opcional (Ajustes › Modelo). Detalhes em [docs/specs/2026-12-01-modelo-do-agente.md](docs/specs/2026-12-01-modelo-do-agente.md).

Regras do jogo: [docs/luzia-ux.md](docs/luzia-ux.md). Mapa do código: [luzia/CONTEXT.md](luzia/CONTEXT.md).

## Para testadores
Vai testar a Luzia? Comece por aqui:

- [Instalar](docs/teste/INSTALAR.md): requisitos, instalação, atualização, privacidade e problemas comuns.
- [Roteiro](docs/teste/ROTEIRO.md): para quem é o teste, três missões curtas e o que registrar enquanto usa.
- [Avaliação](https://docs.google.com/forms/d/e/1FAIpQLSfyMd9apFVT9AGktAQHIlGqPV8N8zAD-bFU0FkcCGKL5wKqPw/viewform): o formulário para responder no fim do teste (as perguntas em texto ficam em [AVALIACAO.md](docs/teste/AVALIACAO.md)).

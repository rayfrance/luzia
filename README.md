# Luzia

Líder técnica de carreira dentro do agente de código, para profissionais técnicos de qualquer senioridade (desenvolvimento, dados, segurança, infraestrutura...) que trabalham a maior parte do dia com um agente de IA. Por enquanto roda no **Claude Code**; o suporte a outros agentes (Codex, Antigravity, Cursor) está nos planos.

**Como ela pensa.** A unidade é a **centelha**: um conceito do seu trabalho para praticar em 5 a 30 min, com um valor fixo em **lúmens (lm)**, mostrado como "vale N lm". Cada centelha está *apagada*, *acesa pelo agente* (o agente aplicou o conceito por você), *em conversão* ou *acesa por você*. **Luz** é só a medida de cada **prisma** (uma habilidade da sua meta): a **luz própria** soma as centelhas acesas por você, e a **luz refletida** soma as acesas pelo agente. **Converter** é fazer uma centelha acesa pelo agente passar a ser acesa por você: a Luzia, como mentora, guia você até dominar o conceito e a centelha acende sozinha.

**Como funciona no dia a dia.** A Luzia lê a sessão com o modelo da própria sessão, em segundo plano. Quando você decidiu ou explicou um conceito, a centelha fica acesa por você, com o porquê e um "Não é minha" para desfazer. Quando o agente aplicou sozinho, a centelha fica acesa pelo agente e, às vezes, vem um convite curto para entender mais a fundo no fim da resposta. Para praticar a fundo, o painel abre uma sessão nova do Claude Code já com `/luzia:converter <título>`.

**Contextos.** Cada emprego, cliente de freela ou estudo é um contexto, com as próprias pastas e os próprios dados. Uma pasta fora de contexto não é acompanhada. Detalhes em [docs/privacidade.md](docs/privacidade.md).

## Como funciona em 4 imagens

| | |
|:--|:--|
| ![O tutorial começa pela centelha](docs/imagens/1-tutorial-centelhas.png) | ![Hoje: a trajetória e a próxima centelha](docs/imagens/2-hoje.png) |
| ![Uma centelha, o porquê dos lúmens e Abrir no Claude Code](docs/imagens/3-centelha.png) | ![Uma centelha sua, com Não é minha](docs/imagens/4-centelha-sua.png) |

## Comandos

`/luzia:hoje` · `/luzia:painel` · `/luzia:centelhas` · `/luzia:acender <prisma>` · `/luzia:converter <título>` · `/luzia:entregas` · `/luzia:dossie` · `/luzia:contexto`. O resto acontece sozinho, pelos hooks. O mapa de cada fluxo e do teste que o cobre está em [docs/fluxos.md](docs/fluxos.md).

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

Instalar pelo marketplace no Claude Code: `/plugin marketplace add rayfrance/luzia` e `/plugin install luzia@luzia`.

Modelo: a Luzia usa só o modelo da sua sessão do Claude Code, na sua conta, sem chave de API nem outro provedor. A leitura em segundo plano usa `claude -p`; se o `claude` do terminal ainda não entrou na conta, rode `claude` e `/login` uma vez. Até lá, a leitura fica para o chat.

Regras do jogo: [docs/luzia-ux.md](docs/luzia-ux.md). Mapa do código: [luzia/CONTEXT.md](luzia/CONTEXT.md).

## Para testadores
Vai testar a Luzia? Comece por aqui:

- [Instalar](docs/teste/INSTALAR.md): requisitos, instalação, atualização, privacidade e problemas comuns.
- [Roteiro](docs/teste/ROTEIRO.md): para quem é o teste, três missões curtas e o que registrar enquanto usa.
- [Avaliação](https://docs.google.com/forms/d/e/1FAIpQLSfyMd9apFVT9AGktAQHIlGqPV8N8zAD-bFU0FkcCGKL5wKqPw/viewform): o formulário para responder no fim do teste (as perguntas em texto ficam em [AVALIACAO.md](docs/teste/AVALIACAO.md)).

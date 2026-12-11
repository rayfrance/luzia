# Luzia ✦

**Quem brilha no seu código: você ou o agente?**

A Luzia é uma líder técnica de carreira que vive dentro do agente de código. Enquanto você trabalha com o agente, ela reconhece os conceitos que ele aplicou por você, guia você até dominar cada um e mostra a sua evolução, habilidade por habilidade.

![Claude Code](https://img.shields.io/badge/plugin-Claude%20Code-d77757) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab) ![versão 0.6](https://img.shields.io/badge/vers%C3%A3o-0.6-b9a2f2) ![status: em teste](https://img.shields.io/badge/status-em%20teste-f08a3c)

[![Assista ao teaser da Luzia (1:44)](docs/imagens/0-teaser.jpg)](docs/demo/luzia-teaser.mp4)

*Teaser de 1:44. Na demo, uma persona fictícia usa a Luzia; as saídas são reais e a interface do Claude Code é reproduzida.*

## Por que a Luzia existe

Com a programação agêntica, delegamos quase tudo aos agentes. Inclusive, sem perceber, o desenvolvimento das nossas próprias habilidades técnicas. O código sai, os testes passam e o PR é aprovado, mas fica a pergunta: quanto disso é de fato seu?

Antes havia um líder técnico do lado acompanhando o nosso crescimento. Hoje o agente entrega a tarefa, mas ninguém acompanha o que estamos aprendendo, o que já dominamos e o que falta para o próximo nível. A Luzia ocupa esse lugar.

## Conhecimento é luz

A Lua brilha, mas a luz vem do Sol. A estrela brilha por conta própria.

- 🌙 O conhecimento que o agente aplica por você é **luz refletida**: brilha, mas ainda não é seu.
- ⭐ Quando você entende, explica e decide, ele vira **luz própria**.

| Termo | O que é |
|:--|:--|
| ✦ **Centelha** | Um conceito do seu trabalho para praticar em 5 a 30 min. |
| **Lúmens (lm)** | Quanto uma centelha vale. O valor é fixo desde que ela nasce. |
| 🟣 **Acesa pelo agente** | O agente aplicou o conceito por você. Soma à luz refletida. |
| 🟠 **Acesa por você** | Você domina o conceito. Soma à luz própria. |
| 🔺 **Prisma** | Uma habilidade da sua meta, como DDD ou testes. Junta a luz das centelhas. |
| **Converter** | A Luzia guia você, como mentora, até a centelha acender como sua. |

Acender é ascender: a sua trajetória até a meta é medida pela luz própria de cada prisma.

## Como funciona no dia a dia

1. **Você trabalha normalmente.** Descreve a tarefa ao agente, e ele implementa.
2. **A Luzia reconhece a centelha.** Quando o código do agente aplica um conceito da sua trajetória, ela acende uma centelha pelo agente e oferece "Converter agora" no fim da resposta.
3. **Você converte.** A Luzia pergunta o que você já sabe, dá dicas com o seu próprio código e confere o seu entendimento. Quando você domina, a centelha acende como sua, com um "Não é minha" para desfazer.
4. **A evolução fica visível.** O painel mostra a trajetória por prisma, as centelhas e as entregas. O dossiê reúne as evidências para você levar ao seu gestor ou tech lead.

| | |
|:--|:--|
| ![O tutorial começa pela centelha](docs/imagens/1-tutorial-centelhas.png) | ![Hoje: a trajetória e a próxima centelha](docs/imagens/2-hoje.png) |
| ![Uma centelha, o porquê dos lúmens e Abrir no Claude Code](docs/imagens/3-centelha.png) | ![Uma centelha sua, com Não é minha](docs/imagens/4-centelha-sua.png) |

## Comece em 5 minutos

Você precisa do **Claude Code**, do **Python 3.11 ou mais novo** (disponível como `python` no PATH) e do **git**. Não precisa de chave de API.

```
claude plugin marketplace add rayfrance/luzia
claude plugin install luzia@luzia --scope user
```

Na primeira sessão, a Luzia começa sozinha uma triagem: uma entrevista curta sobre onde você está e aonde quer chegar, para montar a sua trajetória. Depois, `/luzia:hoje` é o ponto de partida de cada dia.

O passo a passo completo, com Windows, macOS, Linux e problemas comuns, está em [docs/teste/INSTALAR.md](docs/teste/INSTALAR.md).

## Comandos

| Comando | O que faz |
|:--|:--|
| `/luzia:hoje` | Ponto de partida: onde você está e o próximo passo. |
| `/luzia:painel` | Abre o painel visual: trajetória, centelhas, entregas e ajustes. |
| `/luzia:centelhas` | Lista as suas centelhas, com filtros por estado, prisma e tipo. |
| `/luzia:acender <prisma>` | Acende 3 centelhas novas para um prisma. |
| `/luzia:converter <título>` | Pratica uma centelha agora, com a Luzia guiando. |
| `/luzia:entregas` | Mostra as entregas reais detectadas no git e os prismas que elas atravessam. |
| `/luzia:dossie` | Monta o dossiê de evidências para levar ao seu gestor ou tech lead. |
| `/luzia:contexto` | Define de qual contexto é a pasta: emprego, freela ou estudo. |

O resto acontece sozinho, pelos hooks.

## Privacidade

- **Os seus dados ficam na sua máquina.** A Luzia não tem servidor, conta própria nem telemetria. O que ela analisa vai só para o modelo da sua própria sessão do Claude Code.
- **Sem chave de API.** A Luzia usa só o modelo da sua sessão do Claude Code, na sua conta.
- **Contextos separados.** Cada emprego, cliente de freela ou estudo tem as próprias pastas e os próprios dados, sem cruzar com os outros. Uma pasta fora de contexto não é acompanhada.
- **Você decide o que compartilhar.** O dossiê é gerado localmente, e só sai da sua máquina se você levar.

Detalhes em [docs/privacidade.md](docs/privacidade.md).

## Quer testar?

A Luzia está na fase de testes com pessoas. Se você programa com agentes, a sua ajuda vale muito:

1. [Instale](docs/teste/INSTALAR.md) (uns 10 minutos).
2. Siga o [roteiro](docs/teste/ROTEIRO.md): três missões curtas.
3. Responda a [avaliação](https://docs.google.com/forms/d/e/1FAIpQLSfyMd9apFVT9AGktAQHIlGqPV8N8zAD-bFU0FkcCGKL5wKqPw/viewform) no fim.

## Próximos passos

- **Testes com pessoas reais**, para validar se a conversão de fato ajuda a dominar os conceitos.
- **Outros agentes**: Codex, Cursor e Antigravity. Já existe um instalador experimental (`python -m luzia.instalar --regras`), ainda não testado.
- **A Luzia dentro de um PDI corporativo** (ideia em construção): hoje a Luzia gera o dossiê para a conversa com a liderança. A ideia é que ela acompanhe a carreira dentro de um Plano de Desenvolvimento Individual alimentado pelo trabalho do dia a dia, e não só por um documento revisado uma vez por ano.

## De onde a Luzia veio

A Luzia nasceu na disciplina de Tópicos Avançados em IA (AI4Good) da UFRPE, cujo desafio era escolher um problema real e propor uma solução com IA. O problema escolhido foi a perda do raciocínio crítico de quem programa com agentes. O projeto passou por ideação, comparação com concorrentes e literatura, uma demo ponta a ponta, o desenho de um teste e o pitch final.

## Para desenvolver

```
python -m pytest luzia/tests -q      # suíte de testes, sobre dados sintéticos
python -m luzia.cli hoje              # ponto de partida no terminal
python -m luzia.server                # painel em http://127.0.0.1:8501
```

Para instalar a partir de um clone local:

```
claude plugin marketplace add <esta pasta>
claude plugin install luzia@luzia --scope user
```

Sem o sistema de plugins: `python -m luzia.instalar` (com `--hooks` e `--statusline` opcionais).

- Regras do jogo e decisões de UX: [docs/luzia-ux.md](docs/luzia-ux.md)
- Mapa de cada fluxo e do teste que o cobre: [docs/fluxos.md](docs/fluxos.md)
- Mapa do código: [luzia/CONTEXT.md](luzia/CONTEXT.md)
- Regras para agentes de IA que trabalham neste repositório: [AGENTS.md](AGENTS.md)

---

*Não deixe o agente ofuscar você. Deixe a Luzia iluminar o caminho da sua evolução profissional.*

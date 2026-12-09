# Luzia · privacidade

A Luzia roda na sua máquina. Não tem servidor, conta própria nem telemetria.

## O que fica onde

| dado | onde fica | quem vê |
|:--|:--|:--|
| contextos (nome, tipo, pastas) | `~/.luzia/contextos.json` | só você |
| centelhas, lúmens, notas, entregas, dossiês | `~/.luzia/contextos/<contexto>/`, um banco por contexto | só você |
| estado de cada sessão (sinais, perguntas, avisos) | `~/.luzia/contextos/<contexto>/sessoes/` | só você |
| texto dos seus prompts, código, caminhos | **não é gravado**; a leitura da sessão lê o transcript em memória | — |

## O que vai para um modelo

Só o **modelo da sua sessão do Claude Code**, na sua conta: na conversa, ou em segundo plano por `claude -p` com o mesmo modelo. A Luzia não usa chave de API nem outro provedor. Um trecho da sessão vai ao modelo quando a Luzia lê a sessão (no máximo a cada 10 min, e só quando apareceu um conceito da sua meta). Isso também vale para as suas respostas na triagem, o currículo e os commits sem código.

## Separação entre contextos

- Cada emprego, cliente de freela ou estudo é um contexto. Os dados de um nunca aparecem no outro.
- Uma pasta fora de qualquer contexto não é acompanhada: a Luzia não lê nem grava nada dela.
- Com o **isolamento estrito** (padrão em emprego e freela), o agente de uma sessão de um contexto não abre as pastas de outro. Os dados da Luzia de outro contexto nunca se abrem.
- Você apaga um contexto apagando a pasta dele em `~/.luzia/contextos/`.

## Compartilhar

Nada sai da sua máquina sem você. O dossiê é um arquivo local; você decide se e com quem compartilha.

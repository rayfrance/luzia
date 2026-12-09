# Publicar a Luzia no diretório de plugins da Anthropic

A submissão é feita **pela dona do repositório**, na conta dela, em claude.com/docs/plugins/submit. A Anthropic revisa antes de publicar. Até a aprovação, a instalação é:

```
/plugin marketplace add rayfrance/luzia
/plugin install luzia@luzia
```

## Antes de submeter

1. `claude plugin validate ./luzia` sem erro nem aviso.
2. `python -m pytest luzia/tests -q` e `python -m pytest luzia/tests/e2e -m e2e` verdes.
3. As imagens de `docs/imagens/` regeradas com dados sintéticos: `LUZIA_CAPTURAS=1 python -m pytest luzia/tests/e2e -m e2e`. Elas não podem mostrar nome de empresa, cliente, ticket ou pessoa.
4. `luzia/.claude-plugin/plugin.json` com a versão nova, `displayName` e `homepage`. O `claude plugin validate` desta versão recusa `icon`, `documentationUrl` e `privacyPolicyUrl` no manifesto. Por isso eles vão no formulário da submissão: o logo é `luzia/assets/logo.png` (512 × 512) e os links estão abaixo.
5. A política de privacidade em `docs/privacidade.md` está publicada na `main`.

## Texto da submissão

- **Nome:** Luzia
- **Resumo (1 linha):** Mentora de carreira dentro do Claude Code: separa o que é seu do que o agente fez, por contexto de trabalho, com o modelo da própria sessão.
- **Descrição:**
  - A Luzia transforma o seu trabalho com o agente em **centelhas**: conceitos para praticar em 5 a 30 min, ligados à sua meta de carreira.
  - Ela lê a sessão com o modelo da própria sessão. Quando você decidiu ou explicou, a centelha passa a ser sua, com o porquê. Quando o agente fez sozinho, ela fica para você converter, explicando com as suas palavras.
  - Cada emprego, cliente ou estudo é um contexto separado. Os dados ficam só na sua máquina, sem chave de API nem servidor.
  - O dossiê reúne as evidências para levar ao líder ou ao PDI, e quem decide o que compartilhar é você.
- **Categoria:** produtividade / aprendizagem.
- **Repositório:** https://github.com/rayfrance/luzia
- **Privacidade:** https://github.com/rayfrance/luzia/blob/main/docs/privacidade.md
- **O que o plugin instala:**
  - 8 comandos `/luzia:*`;
  - 2 skills;
  - hooks em SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, Stop, SubagentStart, TaskCreated, PreCompact, SessionEnd, CwdChanged e UserPromptExpansion;
  - uma linha de status opcional.

  Os hooks rodam Python local, só em pastas de um contexto da Luzia.
- **Requisitos:** Python 3.10 ou mais novo no PATH; `claude` no PATH para a leitura em segundo plano.

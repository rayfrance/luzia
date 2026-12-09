# Vídeo de demonstração da Luzia 0.6

`luzia-0.6-demo.webm`: uma história contínua de cerca de 3 minutos, 1280x720, **sem áudio**. **Dados sintéticos**: um perfil temporário
(`LUZIA_HOME` e `LUZIA_PRIVATE`) semeado como nos testes e2e; nenhum dado real é lido ou gravado.

## Como regravar

```
python tools/gravar_demo.py                 # regrava docs/demo/luzia-0.6-demo.webm (leva uns 3 min)
python tools/gravar_demo.py --prints PASTA  # além disso, salva capturas de tela para conferência
python tools/gravar_demo.py --rapido        # só teste do roteiro (esperas cortadas; grava em arquivo temporário, não no docs/)
```

Requer Playwright com Chromium (`pip install pytest-playwright` e `playwright install chromium`). O script é
autônomo: sobe o servidor do painel numa porta livre, grava e apaga o perfil temporário no fim.

## A história

Uma persona sintética, Ana (desenvolvedora júnior a caminho de plena), usa a Luzia do começo ao fim num **único perfil**:
o que ela faz no chat aparece no painel. O vídeo alterna entre o chat (página rotulada "Claude Code · reprodução das
saídas reais da Luzia") e o painel de verdade, com legenda fixa embaixo.

1. Chat: a sessão começa (hook `SessionStart`, saída real) e Ana pede `/luzia:hoje` (saída real).
2. Chat: Ana pede uma tarefa ao agente (linhas "agente: editando..." ilustrativas); os hooks `UserPromptSubmit` e `Stop` aparecem só se tiverem saída.
3. Painel (`/luzia:painel`): tutorial rápido, Hoje, Centelhas, centelha "acesa pelo agente", "Por que N lm", "Abrir no Claude Code" (o prompt do link `claude://` aparece na legenda, o app não abre).
4. Chat: `/luzia:converter`, resposta da Ana (texto roteirizado), `registrar` com nota 3 e "sim", `confirmar` (acesa por você).
5. Painel recarregado: Trajetória com a luz própria maior, a mesma centelha agora "acesa por você" e o botão "Não é minha" (só mostrado, não clicado).
6. Chat: `/luzia:entregas`, `/luzia:dossie`, `/luzia:contexto`; cartão final "Luzia v0.6.0 · github.com/rayfrance/luzia".

## Limites desta gravação

- As saídas da CLI e dos hooks são reais, executadas ao vivo no perfil sintético; o chat só as reproduz (não é o Claude Code de verdade).
- A nota 3 do `registrar` e a resposta da Ana são fixadas pelo roteiro: no uso real a nota vem do modelo da sessão (a legenda diz isso).
- As linhas "agente: ..." e o pedido da Ana são ilustrativos.
- `acender` não aparece: depende de modelo. O hook `PreToolUse` não aparece: o perfil sintético não tem contextos.
- Nas saídas, só a pasta temporária do perfil (`<perfil-sintetico>`) e e-mails são substituídos; o resto é como saiu.
- A leitura de entregas do git é desligada no painel e a pasta do chat não é um repositório git, então Entregas aparece vazia.

# Luzia · modelo do agente da sessão (spec)

Decidido com a Rayane em 01/12/2026. Vale desde a 0.5.0.

## O essencial
- Por padrão a Luzia usa o modelo do agente da sessão (provedor `agente`): sem chave de API e sem SDK. A chave continua opcional (Ajustes › Modelo), para o painel agir sozinho.

## Problema
Pedir uma chave de API antes da primeira triagem era a maior barreira de entrada do teste. A pessoa já tem um modelo na mão: o do Claude Code em que a Luzia roda.

## Decisão e por que não `claude -p`
- O comando da CLI não chama o modelo: grava um **pedido** e termina com o bloco `LUZIA_AGENTE`. O agente gera a resposta (em um subagente) e devolve pelo `responder`.
- Não usamos `claude -p`: um processo aberto pelo plugin não recebe o login da sessão (no app desktop o login é da sessão; `--bare` exige chave de API).

## Fluxo
1. O comando precisa do modelo. A saída termina com `◐ A Luzia precisa do modelo da sua sessão para seguir (pedido <id> · <rótulo>)` e as linhas `LUZIA_AGENTE`, `LUZIA_AGENTE_PEDIDO`, `LUZIA_AGENTE_RESPOSTA` e `LUZIA_AGENTE_RESPONDER`.
2. O agente abre um subagente que lê o pedido, responde só com o JSON e grava em `LUZIA_AGENTE_RESPOSTA`. Sem ferramenta de subagente, faz na própria conversa.
3. O agente roda o comando de `LUZIA_AGENTE_RESPONDER`, trocando `<seu modelo>` pelo nome do modelo dele.
4. O `responder` **reexecuta o comando original** e imprime a saída normal dele. Uma operação com vários passos de modelo (a triagem, por exemplo) forma uma **cadeia de pedidos**: a saída pode ser um novo bloco `LUZIA_AGENTE`, tratado do mesmo jeito, até o comando terminar.
5. Se a resposta não servir, a saída é "A resposta não foi aceita: ..." e o bloco de novo, para corrigir.
- `pendentes` lista os pedidos esperando.

## Formato
- Pedido (`.json`): `formato` (como responder), `instrucoes` (o papel do modelo), `pedido` (o conteúdo) e `chaves` (as chaves que o JSON de resposta deve ter).
- Resposta: só o JSON, validado contra `formato` e `chaves`. O `responder` guarda o nome do modelo informado, e as análises mostram esse modelo, a base e a data.

## Painel e fila
- Pedidos feitos pelo painel ficam na fila. Eles chegam ao agente pelo aviso `[Luzia · pedido ao modelo]` no início da próxima mensagem da pessoa, e o agente segue o mesmo fluxo.
- O painel só atualiza depois do `responder`.

## Privacidade
- Os dados vão ao modelo da sessão, com os mesmos termos do Claude Code.
- O aviso "o plano gratuito pode treinar com seus dados" só vale para quem escolher uma chave gratuita de outro provedor.
- O mascaramento (`privacidade mascarar-modelo`) vale também para os pedidos ao agente.

## Limites
- Usa os limites da assinatura do Claude Code.
- O painel depende da próxima mensagem da pessoa no chat: sem ela, o pedido fica esperando.
- Em agentes sem subagente, a resposta sai da própria conversa.

## Compatibilidade
- O `modelo.json` existente fica como está: quem já escolheu um provedor com chave continua nele.
- `modelo usar agente sessao` troca para o modelo da sessão.

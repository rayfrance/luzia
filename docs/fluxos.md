# Luzia 0.6 · fluxos e os testes que os cobrem

Mapa de tudo o que a pessoa vê ou dispara. Cada linha diz o teste que prova o fluxo. Suítes:
- `python -m pytest luzia/tests -m "not e2e"` (CLI e hooks);
- `python -m pytest luzia/tests/e2e -m e2e` (painel no Chromium headless; `LUZIA_CAPTURAS=1` salva as imagens do README em `docs/imagens/`).

## Conceitos (o que a tela pode dizer)

- **Centelha** é a unidade: um conceito para praticar em 5 a 30 min, com valor fixo em lm, mostrado como "vale N lm". Ela está *apagada*, *acesa pelo agente*, *em conversão* ou *acesa por você*.
- **Quem acendeu:** o agente (*acesa pelo agente*) ou você (*acesa por você*).
- **Luz** é só medida, em lm, de um prisma:
  - **luz própria** soma as centelhas acesas por você;
  - **luz refletida** soma as acesas pelo agente.
- **Converter** é o verbo: a Luzia guia você até dominar o conceito e a centelha passa a ser acesa por você, sem dupla validação.
- Luz é total, não estado: nunca se diz que a centelha "se torna" luz. A tela nunca mostra código de centelha.

## Comandos (8)

| comando | entrada | resultado | teste |
|:--|:--|:--|:--|
| `/luzia:hoje` | — | trajetória, a próxima centelha e botões | `test_regras_atuais`, `test_chat_paridade` |
| `/luzia:painel` | — | link de uso único; o painel entra logado | `test_server_acesso`, e2e |
| `/luzia:centelhas` | `--estado/--prisma/--tipo` | lista por estado | `test_cli` |
| `/luzia:acender <prisma>` | nome ou pedaço do prisma | 3 centelhas por acender | `test_chat_paridade` |
| `/luzia:converter <título>` | título ou pedaço; vários casam → botões | conversa guiada de 0 a 4, `registrar` e `confirmar` (rodado pelo agente) | `test_fluxos_hooks::test_titulo_no_lugar_do_codigo`, `test_cli` |
| `/luzia:entregas` | — | entregas do git, P1–P4 | `test_entregas*` |
| `/luzia:dossie` | — | dossiê local do contexto | `test_luz_hooks_dossie` |
| `/luzia:contexto` | `novo`, `incluir`, `tirar`, `isolamento`, `lista` | contexto da pasta; triagem pelo roteiro em `skills/luzia-mentor/triagem.md` | `test_fluxos_hooks` (contextos) |

O catálogo é exatamente esse: `test_sem_janelas::test_comandos_em_portugues_e_apelidos_antigos_aceitos`. Os nomes antigos continuam aceitos pela CLI (`APELIDOS`).

## Hooks

| evento | o que a pessoa vê | teste (`test_fluxos_hooks`) |
|:--|:--|:--|
| SessionStart | `✦ Luzia · <contexto>`; título "Luzia · <centelha>" quando aberta pelo painel; boas-vindas e triagem sem plano; diagnóstico só se algo falta | `test_sessao_aberta_pelo_painel_ganha_titulo_e_inicio_mostra_o_contexto` |
| UserPromptSubmit | aviso da centelha separada no painel (sem código, de novo a cada sessão); avisos da leitura | `test_fila_do_painel_aparece_para_a_pessoa_sem_codigo` |
| PostToolUse | anota sinal só em arquivo de código; `.md` e `.json` nunca acendem | `test_documento_do_agente_nunca_acende_centelha` |
| Stop | cartão "✦ Centelha da sessão · … · /luzia:converter <título>", uma vez; dispara a leitura | `test_cartao_no_fim_da_resposta_so_quando_o_modelo_nao_mostrou` |
| PreCompact / SessionStart compact | a conversão em andamento sobrevive | sem teste automático: conferir no ensaio |
| CwdChanged | troca de contexto ou para de acompanhar | `test_troca_de_pasta_avisa_o_contexto_ou_que_parou_de_acompanhar` |
| UserPromptExpansion `luzia:*` | fora de contexto, oferece incluir a pasta | `test_comando_luzia_fora_de_contexto_avisa_e_o_lembrete_do_commit_nao_bloqueia` |
| PreToolUse | isolamento estrito nega pastas de outro contexto; lembrete antes do commit (não bloqueia) | `test_isolamento_estrito_*`, `test_isolamento_livre_*`, `test_comando_luzia_fora_de_contexto_avisa_e_o_lembrete_do_commit_nao_bloqueia` |
| PostToolUseFailure | o mesmo erro 2 vezes → aviso | `test_erro_repetido_avisa_uma_vez` |
| SubagentStart / TaskCreated | "enquanto espera, converta com a Luzia …", no máximo a cada 20 min | `test_na_espera_sugere_converter_no_maximo_a_cada_20_min` |
| SessionEnd | fecha o resumo da sessão | sem teste automático |

Fora de contexto, nenhum hook lê nem grava (`test_hook_fora_de_contexto_nao_le_nem_grava_nada`). O processo da leitura (`LUZIA_LEITURA=1`) não dispara hooks (`test_hook_do_processo_da_leitura_nao_faz_nada`).

## Leitura passiva

| caso | resultado | teste |
|:--|:--|:--|
| a pessoa decidiu ou explicou, confiança ≥ 0,8 e nível ≥ 3 | a centelha passa a ser acesa por você, com o porquê e "Não é minha" | `test_pessoa_que_decide_ganha_luz_propria_com_o_porque` |
| a pessoa só citou o termo | nada de luz própria | `test_so_citar_o_termo_nunca_da_luz_propria` |
| agente aplicou sozinho, em código | acesa pelo agente | `test_agente_sozinho_acende_e_conjunto_gera_uma_pergunta` |
| conjunto ou dúvida | uma pergunta no fim da resposta seguinte | idem |
| "Não é minha" | volta a ser acesa pelo agente | `test_nao_e_minha_desfaz_a_luz_propria` |
| `claude` fora do PATH ou sem login | o pedido vai para o chat (`ler-sessao --pelo-agente`) | `test_sem_claude_a_leitura_fica_para_o_chat` |
| em segundo plano | `claude -p --no-session-persistence --model <modelo da sessão>`, sem as variáveis da sessão | `test_leitura_em_segundo_plano_chama_claude_com_o_modelo_da_sessao` |

## Um só motor

Fora dos testes, a Luzia usa só o modelo da sessão; um `modelo.json` com chave é ignorado (`test_fora_dos_testes_so_o_modelo_da_sessao`).

## Contextos

| fluxo | teste |
|:--|:--|
| uma pasta pertence a um contexto só; a mais específica vence | `test_pasta_pertence_a_um_contexto_so_e_a_mais_especifica_vence` |
| a migração do modo antigo copia com backup e a contagem bate | `test_migracao_copia_os_dados_e_mantem_a_contagem` |
| a triagem lê só o histórico e as memórias das pastas do contexto (nem pasta irmã de nome parecido) | `test_triagem_le_so_o_historico_das_pastas_do_contexto` |

## Painel (e2e)

| fluxo | teste (`tests/e2e/test_painel_e2e.py`) |
|:--|:--|
| tutorial: cada termo definido antes do uso (centelha → lúmens → luz → prisma) | `test_tutorial_define_cada_termo_antes_de_usar` |
| Hoje sem "luz refletida para converter" | `test_hoje_mostra_centelhas_sem_misturar_luz_e_centelha` |
| "Abrir no Claude Code" monta `claude://code/new?q=/luzia:converter <título>&folder=` e grava o título da sessão | `test_abrir_no_claude_code_monta_o_link_com_o_titulo` |
| "Não é minha" desfaz | `test_separar_para_a_proxima_conversa_e_nao_e_minha` |
| Ajustes sem chave de API; onde abrir (app ou terminal) | `test_ajustes_sem_chave_de_api_e_com_onde_abrir` |

Em todo teste do painel: nenhum erro de console, nenhuma resposta 4xx/5xx de `/api/` e nenhum código de centelha na tela.

## Achados para decidir depois

- O painel mostra um contexto por vez (o da pasta onde foi aberto). Um seletor de contexto no topo ficou para a próxima versão.
- A revisão única das luzes próprias marcadas antes por palavra ainda não foi feita. Elas continuam como estão, e "Não é minha" desfaz qualquer uma.

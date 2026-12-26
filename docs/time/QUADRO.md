# Quadro do time JARVIS

Cada função atualiza a sua seção ao terminar uma entrega (o que fez, onde está, o que falta).
O CEO lê este quadro para reportar ao Heitor. O Gestor confere se está em dia.
Formato de cada linha: `- [ ] AAAA-MM-DD · o que · onde (branch / link do Figma) · status`
Ao juntar algo na main, anote no status a data do OK do Heitor (ex.: "na main, OK em 26/12").

## Ordens do Heitor (o CEO registra aqui)
- [ ] 2026-12-26 · Montar o time e este quadro · branch `time-jarvis` · em andamento

## Criativo (design, direção de arte, social media, motion)
- [ ] 2026-12-26 · Feed de lançamento (9 posts) · rascunho 1 reprovado, aguardando o retorno do Heitor
- [ ] KV (key visual) · não começado
- [ ] Carrossel de lançamento · não começado
- [ ] Motion para Reels (9:16) · não começado
- [ ] Case para o Behance · não começado

## Programador
- [ ] 2026-12-26 · Ilha: letras legíveis com o Tamanho em 80% · branch `letras-ilha-80` · na main, OK em 26/12; falta validar no PC
- [ ] 2026-12-26 · Atualizador troca todos os arquivos ou nenhum · branch `atualizador-tudo-ou-nada` · na main, OK em 26/12; falta o instalador novo e validar no PC
- [ ] 2026-12-26 · Página Atalhos sai da ilha · branch `sem-pagina-atalhos` · na main (`e35966d`), falta validar no PC
- [ ] Itens "falta validar no PC" do CLAUDE.md · aguardando os testes do Heitor
- [ ] 2026-12-26 · Gmail: plano B quando a busca de e-mails falha · branch `gmail-plano-b` · na main, OK em 26/12; falta validar no PC
- [ ] 2026-12-26 · Gmail: enviar a resposta pelo login do Google · branch `gmail-enviar` · na main, OK em 26/12; falta um envio real no PC
- [ ] 2026-12-26 · Conexões: cartões separados do Gmail e da Agenda · branch `cartao-gmail` · na main, OK em 26/12; falta validar no PC

## QA
- [ ] Testar no Windows: atualização normal e atualização com um `jarvis_*.py` bloqueado (nada muda na pasta; ao liberar, atualiza) · branch `atualizador-tudo-ou-nada` · roteiro pronto (teste 28), sem resultado do Heitor; segura o instalador 1.0.31
- [ ] 2026-12-26 · Roteiro de teste das mudanças de 26/12 (ilha menor, Limpar no WhatsApp, Sistema numa tela, páginas numa tela, faixa fixa, modo claro, volta das páginas, sem Atalhos) · https://claude.ai/artifact/WhM9bVtitKRbC7Z2PBfe2B · testado no PC em 26/12: 23 de 28 aprovados (20 e 27 com ressalva); faltam 23 (WhatsApp), 24 (sem internet), 25 (sem microfone) e 28; 11 não se aplica (sem touchpad)
- [x] 2026-12-26 · Conferir no PC que "tenho e-mail novo?" e "lê o último e-mail" continuam respondendo · branch `gmail-plano-b` · passou no PC em 26/12 (testes 26 e 27; ressalva no envio de respostas, abaixo)
- [ ] 2026-12-26 · Falha relatada pelo Heitor (teste 27): nas conexões não há uma opção específica do Gmail, só a conta Google, e por isso ele não consegue enviar respostas de e-mail · consertos na main (`gmail-enviar`, `cartao-gmail`) · falta validar no PC (testes 29 a 32)
- [ ] 2026-12-26 · Achado do QA em simulação, NÃO relatado pelo Heitor: "responde esse e-mail dizendo que recebi" e "responde o último e-mail dizendo que recebi" viram WhatsApp no `atalho_direto` · sem conserto na main (avisos "Ajustes > Gmail" já corrigidos) · falta confirmar no PC
- [ ] 2026-12-26 · Ressalva (teste 20): com a ilha em 80% os textos ficam muito pequenos · conserto na main (`letras-ilha-80`) · falta validar no PC (teste 33)

## Lume
Antes de subir: `git pull` e conferir o `git diff --stat`. Arquivo com milhares de linhas a menos = cópia velha: pare e avise.
- (sem tarefa registrada)

## Gestor de projeto
- [x] 2026-12-26 · Primeira revisão do quadro e dos commits · branch `quadro-em-dia` · entregue
- [ ] Revisar este quadro e o processo depois da primeira semana · não começado

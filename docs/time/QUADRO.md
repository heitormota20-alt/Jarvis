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
- 31/12: enviar boleto pelo WhatsApp pronto no ramo `boleto-whatsapp`; espera o OK do Heitor e o teste com WhatsApp real.
- [ ] 2026-12-30 · Ilha vira tirinha com janela maximizada · `ilha-tirinha` · na main, pedido pelo Heitor; falta validar no PC
- [ ] 2026-12-28 · Instalador 1.0.34 com tudo de hoje, atualizador que insiste e modelo de voz certo em PC fraco · branch `instalador-1.0.34` · passou no Windows do GitHub; publicado com o OK do Heitor (28/12); falta ele instalar
- [ ] 2026-12-28 · Deezer: "toca X no Deezer" pelo programa do PC · branch `deezer` · na main, pedido pelo Heitor; falta validar com conta de verdade
- [ ] 2026-12-28 · Ctrl+Alt+O: falar com o Jarvis sem dizer o nome · branch `atalho-falar` · na main, pedido pelo Heitor; falta validar no PC
- [ ] 2026-12-28 · Clima: chance de chuva só das próximas horas, com o horário · branch `clima-chuva` · na main, falta validar no PC
- [ ] 2026-12-28 · Cidade: lista enquanto digita, aceita qualquer jeito de escrever · branch `cidade-lista` · na main, pedido pelo Heitor; falta validar no PC
- [ ] 2026-12-28 · Escolher o microfone (Central > Voz) e áudio sem módulo extra · branch `microfone-e-cidade` · na main, pedido pelo Heitor; falta validar no PC
- [ ] 2026-12-28 · Clima com a cidade de quem usa (Central > Comportamento) · branch `cidade-do-usuario` · na main (`a3720df`), pedido pelo Heitor; falta validar no PC
- [x] 2026-12-28 · Voz baixa do nosso endereço · branch `voz-endereco-nosso` · na main (`5239df5`); confirmado pelo Heitor no PC do cliente
- [ ] 2026-12-28 · Foco, timers e rotinas sem esperar a voz; erros claros · branch `erros-claros` · na main (`ac37e90`); pedidos confirmados no PC do cliente, falta o foco
- [ ] 2026-12-28 · Instalador 1.0.33: erro num pedido não fecha mais o Jarvis · branch `ilha-nao-fecha` · na main em 28/12, urgência no PC do cliente; falta validar no PC
- [ ] 2026-12-28 · Instalador 1.0.32: certificado pelo Windows e IA sem chave no primeiro uso · branch `instalador-1.0.32` · na main em 28/12, pedido pelo Heitor; passou no Windows do GitHub; falta validar no PC
- [ ] 2026-12-26 · Instalador 1.0.31 com versões fixas das bibliotecas · branch `instalador-1.0.31` · publicado em 26/12 (`9a6020d`), autorizado pelo Heitor (só consertos, se passar nos testes); passou no Windows do GitHub e nos testes do QA; falta validar no PC
- [ ] 2026-12-26 · Ilha: letras legíveis com o Tamanho em 80% · branch `letras-ilha-80` · na main, OK em 26/12; falta validar no PC
- [ ] 2026-12-26 · Atualizador troca todos os arquivos ou nenhum · branch `atualizador-tudo-ou-nada` · na main, OK em 26/12; no instalador 1.0.31; falta validar no PC
- [ ] 2026-12-26 · Página Atalhos sai da ilha · branch `sem-pagina-atalhos` · na main (`e35966d`), falta validar no PC
- [ ] Itens "falta validar no PC" do CLAUDE.md · aguardando os testes do Heitor
- [ ] 2026-12-26 · Gmail: plano B quando a busca de e-mails falha · branch `gmail-plano-b` · na main, OK em 26/12; falta validar no PC
- [ ] 2026-12-26 · Gmail: enviar a resposta pelo login do Google · branch `gmail-enviar` · na main, OK em 26/12; falta um envio real no PC
- [ ] 2026-12-26 · Conexões: cartões separados do Gmail e da Agenda · branch `cartao-gmail` · na main, OK em 26/12; falta validar no PC
- [ ] 2026-12-26 · Início: ícone do Google Agenda no "A seguir" · branch `icone-agenda` · na main, OK em 26/12; falta validar no PC

## QA
- [ ] Testar no Windows: atualização normal e atualização com um `jarvis_*.py` bloqueado (nada muda na pasta; ao liberar, atualiza) · branch `atualizador-tudo-ou-nada` · não começado
- [ ] Roteiro de teste das mudanças de 26/12 (ilha menor, Limpar no WhatsApp, Sistema numa tela, páginas numa tela, faixa fixa, modo claro, volta das páginas, sem Atalhos) · não começado
- [ ] Conferir no PC que "tenho e-mail novo?" e "lê o último e-mail" continuam respondendo · branch `gmail-plano-b` · não começado

## Lume
Antes de subir: `git pull` e conferir o `git diff --stat`. Arquivo com milhares de linhas a menos = cópia velha: pare e avise.
- (sem tarefa registrada)

## Gestor de projeto
- [x] 2026-12-26 · Primeira revisão do quadro e dos commits · branch `quadro-em-dia` · entregue
- [ ] Revisar este quadro e o processo depois da primeira semana · não começado

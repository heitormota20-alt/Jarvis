# Entregas de 21/12/2026 (Lume + Claude)

Registro do que foi implementado, testado pelo Heitor em casa e do que falta.
Regras combinadas: conferir a main antes de mexer (Claude também commita),
rascunho de interface aprovado antes de implementar, dizer o plano antes de
pedir permissão de código, agrupar correções em menos commits por entrega.

## Implementado e na main

### Busca web em dois modos (`jarvis_busca.py`)
- Rápido: Tavily `include_answer` com fontes; chave em `jarvis_config.json`
  (`tavily_api_key`) ou env `TAVILY_API_KEY`; sem chave cai para DuckDuckGo/Wikipedia.
- Avançado: abre Google/Bing/Grok/Perplexity/YouTube, com pop-up Chrome `--app`.
- Roteamento: "pesquisa X" sem site = resposta falada, sem navegador; site
  nomeado ou "pop-up" = abre. Perguntas factuais nunca abrem navegador.
- Card de busca layout B aprovado: imagem no topo (thumbnail Wikipedia/Tavily),
  título, texto, rodapé com fonte e "Abrir fonte", robô da marca sem imagem.
- Testado pelo Heitor: os dois modos funcionando.

### Reunião caminho 2 (`jarvis_reuniao.py`)
- Grava microfone + som do sistema (loopback WASAPI via `soundcard`, thread
  própria; silêncio completado com zeros pelo relógio).
- Transcrição local faster-whisper, canais "Eu"/"Outros".
- Ata com critérios explícitos de decisão/tarefa/pendência, ignorando os
  anúncios do próprio Jarvis. PDF via QTextDocument em Downloads, MD em `reunioes/`.
- Ao concluir, pergunta o nome do cliente no pop-up de conversa; cabeçalho da
  ata com título, cliente, data e duração; arquivo `ata-<cliente>-<data>.pdf`.
- Trello NÃO é automático: cards só quando o Heitor manda a ata no chat pedindo.
- Bot em reunião (Recall.ai) implementado mas DESLIGADO por decisão do Heitor
  ("só a gravação pelo PC por enquanto, sem bot pago"). Não insistir.
- Ctrl+Alt+R inicia/encerra; microfone de comando desligado durante a gravação.
- Aba Reunião na ilha no layout do rascunho aprovado: estado centralizado,
  tempo grande, onda lime, pause/play circular (pause real no gravador),
  botão "Gravação concluída", última ata com Abrir.

### Voz (presets na Central)
- Parceiro (perfil v7 aprovado), Formal, Robô, Calmo. Só Edge/Kokoro embutidos.
- Sem app extra para o usuário: Voice Studio e Ollama descartados por isso.
- Testado e aprovado pelo Heitor ("nova voz validada").

### OCR de tela + Shelf (`jarvis_ocr.py`, `jarvis_shelf.py`)
- Ctrl+Alt+S: selecionar trecho, botões Copiar / Transcrever / Traduzir.
- Clipboard via API do Windows com argtypes 64-bit (Qt em thread falhava).
- Shelf: soltar arquivo na ilha, chips PDF/PNG/JPG/ZIP/Ler texto.
- Drop com try/except: nunca derruba o Jarvis.

### Pop-up de conversa (Ctrl+Alt+J)
- Design v2 aprovado: caixa escura arredondada embaixo no centro, robô do KV
  no círculo central, ícones vetoriais (sem emoji/fonte), enviar lime com
  seta vetorial, × centrado em círculo, anexar com + e arrastar-e-soltar.
- Chat só no pop-up livre; aba Conversa removida da ilha.

### Ilha
- Barra de abas rolável com a rodinha (18 páginas, ícones fixos 34px),
  ocultar/mostrar continua (botão direito ou Central).
- Ícone da aba Reunião.
- Procurar atualização com retorno falado e no botão da Central.

### Microfone escolhível
- `jarvis_config.json`: `"microfone": "H510"` (trecho do nome do dispositivo).
- Seletor visual na Central ainda não feito.

### Conexões por login (sem chave para o usuário)
- Trello: chave do app Jarvis embutida, usuário só clica Permitir
  (`conectar_trello_login` em `jarvis_voz.py`). Vale para todos os usuários.
- Monday: OAuth 2.1 + PKCE (`jarvis_monday.py`), Client ID do app Jarvis,
  página ponte `monday-callback.html`, card na Central com ícone.
  FALTA o Heitor: escopos + redirect URI no app Monday e ativar GitHub Pages.
- Ícones SVG oficiais das plataformas nos cards de Conexões (Simple Icons +
  Monday colorido), embutidos e renderizados via QtSvg.
- Pendência visual: descrição do WhatsApp estoura o card (largura do texto).

### Bateria de periféricos 2.4GHz (Redragon)
- Bluetooth qualquer marca já funciona. Dongle 2.4GHz é protocolo proprietário.
- Headset do Heitor: Redragon H510-PRO (visto no log). Teclado: modelo pendente.
- Sonda HID entregue (`jarvis-sonda-redragon.py` com o Heitor) para mapear
  VID/PID e relatórios; saída ainda não recebida.
- Arquitetura combinada: tabela de protocolos por VID/PID, modelo desconhecido
  simplesmente não mostra chip.

## Testado pelo Heitor em 21/12 (noite)
- [x] Voz Parceiro aprovada
- [x] Busca rápida e avançada funcionando
- [x] Card de busca layout B
- [x] Som do sistema capturado na reunião (canais Eu/Outros na ata das 19:44)
- [x] Ctrl+Alt+S seleciona e transcreve
- [x] Pop-up v2 no layout aprovado
- [x] Aba Reunião aparece com ícone; barra de abas com 18 páginas
- [x] Ícones SVG em Conexões, Monday incluída

## Falta testar (Heitor)
- [ ] Ata PDF nova: abre no Acrobat, acentos limpos, sem sobreposição
- [ ] Ata separa decisão/tarefa/pendência de verdade
- [ ] Fluxo do cliente: concluir → pergunta no chat → PDF com cabeçalho completo
- [ ] Pause/play da aba Reunião (pausar, retomar, concluir)
- [ ] Última ata com Abrir na aba
- [ ] OCR Transcrever → Ctrl+V cola o texto
- [ ] Arrastar ata para o pop-up e pedir cards do Trello
- [ ] Chat ausente das abas da ilha
- [ ] Shelf: chips de conversão no arquivo solto
- [ ] Barra de abas rolando com a rodinha (mostrar Trello/Memória)
- [ ] Chave Tavily gratuita no `jarvis_config.json`
- [ ] Monday: escopos + redirect no app, GitHub Pages ativo, conectar
- [ ] Sonda Redragon: modelo do teclado + saída do script

## Falta fazer (código)
- [ ] Corrigir largura da descrição nos cards de Conexões (WhatsApp estoura)
- [ ] Botão "Conectar Trello" na Central chamando `conectar_trello_login`
- [ ] Seletor visual de microfone na Central/ilha
- [ ] Monday: criar itens a partir das tarefas da ata (fluxo igual ao Trello)
- [ ] Bateria Redragon 2.4GHz após a sonda
- [ ] Briefing matinal falado e memória de longo prazo (propostas, não aprovadas)

## Decisões que não devem ser reabertas sem o Heitor
- Sem bot pago de reunião; sem app extra para configurar voz; sem Ollama obrigatório.
- Cards do Trello só com ata enviada no chat.
- Identidade visual: lime + preto, robô flat do KV, ícones vetoriais, enviar lime.
- WinUtil estacionado até dez/2027; Voice Studio encerrado.

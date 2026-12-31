# Jarvis — contexto do projeto

Jarvis é um assistente de desktop para **Windows** que vive numa "ilha" no topo da tela (estilo notch / Dynamic Island). Ele é controlado por voz e por atalhos, e age sobre o PC e os apps do usuário.

Responda sempre em **português do Brasil**. O usuário é designer: explique em linguagem simples e sem jargão desnecessário.

## Documentos de referência (claude.ai)

- Jarvis x Kobi — comparação e cronograma: https://claude.ai/artifact/AD8EGBvXbnA7RdvEb7UTjJ
- Jarvis x Nusa — comparativo e cronograma: https://claude.ai/artifact/9PF9NUWFANi5eWAXH3EDuw

Esses documentos guardam o cronograma oficial. Quando um item for concluído e validado no PC, atualize o documento correspondente.

## O que o Jarvis já tem

- **Voz:** chamar por "Jarvis" (Whisper local), ditado em qualquer app (Ctrl + Win), microfone aberto por 20 s depois das boas-vindas.
- **Cérebro (IA):** "Automático grátis" (Groq + Gemini, troca sozinho no limite), ou Gemini, Groq, ChatGPT, Claude, ou Gemma local via Ollama (`gemma4:e4b`, não recomendado). O primeiro uso recomenda o cérebro conforme a memória do PC e pode ligar o **cérebro local como reserva** caso a internet ou a chave falhe (`cerebro_reserva_local`). O Ollama só sobe quando o cérebro local está em uso.
- **Ilha recolhida:** pílula preta grudada no topo, mascote à esquerda, ponto verde de status, hora e data. Com música tocando, mostra barras verdes de equalizador, título e mini capa.
- **Ilha expandida:** painéis de música (qualquer áudio do PC via leitura de mídia do Windows, letra sincronizada), notícias (carrossel, Próxima/Pular), hidratação (copos/dia + lembrete), saúde do PC (RAM, CPU, disco, VRAM, alertas, limpeza com Aprovar e Lixeira), clima, foco de 25 min e histórico "Copiados".
- **Integrações:** Gmail, Todoist (fonte única de tarefas e lembretes), Trello, agenda, notificações do Windows, baterias Bluetooth, WhatsApp (prévia, resposta por voz ou texto com confirmação, abrir conversa) e Claude Code.
- **Controle do PC:** abrir programas, trocar saída de áudio, volume por programa ("abaixa o Chrome", "Spotify em 40"), atalhos por voz (frases prontas, "aperta ...", atalhos próprios no config) e rotinas de vários passos.
- **Mascote:** 13 expressões, nível/XP e humores; 4 modelos de ícone nos Ajustes. Personalidade: sarcástico, amigo ou formal.
- **Lembretes e alarmes:** lembretes por voz (inclusive remédio) e **alarme de prioridade máxima** ("urgente", "com prioridade máxima"): apita até clicar, no máximo 15 min, e pode ocupar a tela toda (`alarme_tela_cheia`).
- **Sistema:** some em jogos e vídeos em tela cheia, pode aparecer ou não em prints e lives (Ajustes), avisa "Jarvis atualizado" com o que mudou, não fecha sem microfone (avisa e fica tentando), taxa de quadros adaptativa, atalho na inicialização, atualizador pelo GitHub, instalador (Inno Setup) com telas de boas-vindas antes do download grande ("Preparando seu espaço"). A barra de tarefas personalizada foi retirada na 1.0.7.

## Regras do projeto

1. **Só marque algo como feito depois de testado no PC.** O que funciona só no código ou em simulação fica como "feito no código, falta validar no PC".
2. **Sem ações destrutivas automáticas.** Apagar arquivos, fechar programas, enviar mensagens e criar ponto de restauração sempre pedem confirmação, por voz ou por botão. A otimização profunda automática fica de fora de propósito.
3. **Privacidade:** dados ficam locais. Nunca commitar chaves ou segredos (.env, chaves do Gemini, Supabase e Resend). A chave do Gemini antiga vazou no chat e precisa ser trocada.
4. **O Jarvis é só ilha.** O modo tela cheia "J.A.R.V.I.S." foi descartado.
5. **Desempenho importa:** o Jarvis roda o tempo todo, então evite varreduras pesadas e animações que gastem CPU sem necessidade.
6. Para mudanças de visual, siga os protótipos do usuário (vídeo e telas) e mostre antes de considerar pronto.

## Onde paramos (17/12/2026, fim do dia no PC do trabalho)

O usuário desinstalou o Jarvis para fazer uma **instalação do zero** e pediu que o **próximo instalador (1.0.14) já tenha o "Conectar com Google"**. Só depois disso ele instala de novo e retoma o teste do WhatsApp.

**1. Conectar com Google — feito no código (17/12/2026), validado no PC com a conta do dono; falta o instalador 1.0.14.**
- Google Cloud (projeto `heitor458-efc12`): API da Agenda ligada; escopos `openid email profile`, `calendar.readonly` e `https://mail.google.com/`; cliente "Jarvis (computador)".
- **Decidido em 17/12 (casa): opção (a).** O ID e o segredo estão embutidos no `jarvis_google.py` (`_CLIENTE_EMBUTIDO`), com um segredo novo criado no console (termina em `IdTi`). Um `jarvis_google_cliente.json` na pasta (fora do git) ainda tem prioridade. O segredo antigo (termina em `u72F`) continua ativo; desativar no console quando nenhum Jarvis depender mais dele.
- **Release v1.0.14 publicado em 17/12** (build 50190112045, sucesso). Próximo: instalação do zero no PC de casa e teste do Entrar com Google + Conectar com Google.
- Instalação da 1.0.14 no PC de casa (17/12): travou 17 min em "Preparando seu espaço" porque o Ollama já estava instalado, mas desligado. O `ollama list` abria o `ollama app.exe`, que herdava a saída capturada (`2>&1`), e o PowerShell esperava para sempre. Destravou fechando o Ollama, e a instalação terminou ("tudo certo"). Corrigido no `instalar_dependencias.ps1` (`Ollama-Responde` pergunta direto em 127.0.0.1:11434); entra no próximo instalador (1.0.15).
- Código: `jarvis_google.py` (conectar, renovar, eventos da Agenda por todas as agendas marcadas, janela "Conectar com Google", `--autoteste`). O Gmail usa o mesmo acesso (`gmail_via_google`). Em "Suas ferramentas" a Agenda e o Gmail viraram o cartão "Google Agenda e Gmail". Depois do "Entrar com Google" a tela de permissão abre sozinha com a mesma conta.
- Validado no PC: a permissão, a Agenda (7 compromissos), o Gmail por IMAP e a renovação do acesso.
- **Falta para qualquer pessoa conseguir:** o app no Google está em **"Testando"**. Só os e-mails da lista de usuários de teste entram, e isso vale até para o "Entrar com Google". Por enquanto só `heitormota20@gmail.com` está na lista. Para abrir a todos, é preciso publicar o app ("Público-alvo > Publicar app"). Antes disso, o Google pede na página de Branding o link da página inicial e o da política de privacidade. A ideia é publicar os dois no GitHub Pages (`docs/`), e o usuário precisa dar o OK porque a página fica pública. Depois de publicado: aviso de "app não verificado", limite de 100 pessoas, e verificação do Google para tirar o aviso (a do Gmail exige a auditoria CASA paga).

Decisões do usuário (histórico):
- **Automático no "Entrar com Google":** qualquer usuário novo, sem configurar nada, clica em "Entrar com Google", escolhe a conta e logo em seguida vê a tela "Permitir Agenda e Gmail", já com a conta escolhida (`login_hint`). Ao chegar em "Suas ferramentas", a Agenda e o Gmail já aparecem conectados. O Google Cloud é configurado uma vez só, pelo dono do Jarvis.
- São duas telas em sequência, e não tudo no login, de propósito: enquanto o Google não aprovar o app, pedir Agenda e Gmail no login bloquearia o próprio login de quem não é testador. Assim o login funciona para todos, e só a Agenda e o Gmail ficam de fora para quem não estiver liberado.
- Quem entrou com e-mail ou GitHub vê o botão "Conectar com Google" no cartão "Google Agenda" da etapa "Suas ferramentas" e nos Ajustes, que puxa **Agenda e Gmail** juntos e substitui o endereço iCal. A senha de app do Gmail fica como reserva.
- Para abrir a todos: a Agenda precisa da verificação do Google, que é grátis (página pública, política de privacidade, vídeo e justificativa). A leitura do Gmail precisa também de uma auditoria de segurança anual paga (CASA); até o usuário decidir pagar, o Gmail pelo login fica limitado aos liberados, e o público usa a senha de app.
- A credencial é do tipo **"App para computador"** (Desktop app), no mesmo projeto do Google Cloud do "Entrar com Google" (conta pessoal do usuário, não a do trabalho). O Claude cria essa credencial pelo Chrome do usuário (extensão Claude in Chrome); o usuário só acompanha e faz o login.
- A credencial foi criada pelo Chrome do usuário, logado na conta dona do projeto.

No Google Cloud:
- Criar o cliente OAuth "App para computador".
- Na tela de consentimento, liberar os escopos `https://www.googleapis.com/auth/calendar.readonly` (ou `calendar.events.readonly`) e `https://mail.google.com/`. O Gmail é lido por IMAP e enviado por SMTP com XOAUTH2, que só aceitam esse escopo completo.
- Adicionar o e-mail do usuário como usuário de teste.
- Antes, confira a classificação atual dos escopos no próprio console.

Limites até a verificação do Google:
- A Agenda é escopo "sensível" e o Gmail completo é "restrito"; o restrito exige uma auditoria CASA anual paga para abrir ao público.
- Em modo de teste: no máximo 100 usuários de teste, tela "app não verificado", e o acesso vence a cada 7 dias.

No código:
- `jarvis_voz.gmail_conectar_navegador()` já faz loopback + PKCE (`gmail_client()` lê `gmail_client_id`/`gmail_client_secret` do config ou um `client_secret*.json` na pasta). Generalizar para um conectar Google único: pedir os dois escopos, guardar um refresh token só e usar `login_hint` com o e-mail do "Entrar com Google".
- A agenda hoje lê o iCal (`jarvis_voz.py`, perto de `conectar_agenda` e `falar_agenda`, com `icalendar` + `recurring_ical_events`). Com o login, ler pela Calendar API (`events.list` com `singleEvents=true`) e manter o iCal como alternativa.
- O ID e o segredo do cliente "App para computador" vão embutidos no app. O Google diz que esse segredo não é confidencial, como a chave pública do Supabase em `jarvis_conta.py`. Se o GitHub bloquear o push por "segredo", não force: avise o usuário.
- Trabalhe num branch, teste a partir do repositório no PC, junte na `main` e só então suba `instalador/VERSAO` para 1.0.14.

**2. WhatsApp pelo WAHA (retomar depois da instalação 1.0.14).**
- No PC do trabalho, depois de reiniciar, o WSL e o Docker Desktop ficaram instalados e funcionando, e `waha_pendente` ficou ligado no config de teste do repositório.
- O teste pela janela foi interrompido antes de o Docker ligar, para não brigar com a instalação nova.
- Falta: o Docker ligar, a imagem `devlikeapro/waha:gows`, o QR lido pelo celular e um envio real, que só acontece com o OK do usuário e para quem ele escolher. Depois, o fluxo por voz na ilha instalada.

**3. Build 1.0.13.** O build 50143364474 ainda rodava no fim do dia (teste num Windows limpo). Confira em `api.github.com/repos/heitormota20-alt/Jarvis/actions/runs`. Ele publica o release v1.0.13; a instalação do zero deve usar o 1.0.14.

**Envio ao GitHub** (as anotações locais do Claude não vão junto para outro PC):
- O git fica em `Jarvis\Jarvis`, não na pasta de cima.
- No PC do trabalho, o push só passa pelo Git Credential Manager: `git -c credential.https://github.com.helper= -c credential.https://github.com.helper=manager push origin main`.
- Autor dos commits: `Heitor Mota <heitormota20-alt@users.noreply.github.com>`.

## Pendências atuais (atualizado na 1.0.20, 19/12/2026)

**Retorno do teste no PC (19/12, versão 1.0.19):** integrações todas testadas e funcionando; calculadora/câmbio por voz e lembrete 10 min antes aprovados; borda luminosa descartada; saúde do PC reprovada (não tinha comando de diagnóstico, corrigido na 1.0.20); expressões e cor do mascote tinham sumido com a ilha nova (voltaram na 1.0.20); pomodoro só aparecia sem música (corrigido na 1.0.20).

**Novo na 1.0.20 (feito no código e renderizado fora da tela; falta validar no PC):**
- [ ] Diagnóstico do PC por voz (`jarvis_voz._resposta_saude`, `_RE_SAUDE`): "faz um diagnóstico do PC", "como está o PC", "o PC tá lento", "quanta memória tô usando". Lê RAM, CPU, disco e vídeo na hora, fala o resumo e mostra o cartão `saude_card` com "Ver sistema" e "Otimizar". Testado com os dados reais do PC de casa.
- [ ] Mascote simples com as 13 expressões e a cor do usuário (`desenhar_mascote_simples(..., humor, cor)`, cor = `cor_estado("ocioso")`). Olho claro quando a cor é escura.
- [ ] Pomodoro com o ciclo visível e com música (`_chip_foco`): "Foco/Pausa", 4 bolinhas do ciclo, anel e tempo. A letra da música não passa mais na frente do foco/timer (`_texto_letra`).
- [ ] Ilha expandida no modelo do Kobi (`_previa_ok`, `_previa`, `_botoes_previa`, config `ilha_previa`, padrão ligado): passar o mouse mostra o cartão de música (com música) ou do relógio (sem música, com os botões fixar e expandir). O painel inteiro abre no clique.
- [ ] Pergunta rápida (Ctrl+Alt+J desde a 1.0.25, antes Ctrl+Alt+Espaço; o painel não tem mais atalho, abre com clique; `abrir_rapida`): caixa na ilha; Enter manda para `processar_texto(..., rapido=True)` e a resposta sai escrita num cartão, sem voz. Esc fecha.
- [ ] Páginas da ilha reordenáveis e ocultáveis (Ajustes > Páginas da ilha, `_menu`, config `menu_ordem` e `menu_ocultas`). Início não some.
- [ ] 1.0.21: arrastar os ícones da barra do painel para reordenar (`_aba_press`, `_aba_arr`, `_menu_exibido`, `_soltar_aba`) e botão direito num ícone (`_menu_aba`: ocultar, mostrar ocultas, organizar, padrão).
- [ ] 1.0.21: mascote "quadrado" (Kobi) como padrão em todo o painel (`estilo_mascote`, `_brilho_mascote`); um "robo" salvo antes vira quadrado até a pessoa escolher de novo ("v2"). Ícone da aba Robô virou o quadradinho.
- [ ] 1.0.21: ícones dos atalhos rápidos. A ilha nunca carregava `jarvis_popups`, então não havia a lista de apps nem os ícones do menu Iniciar e os atalhos mostravam letras; agora `jarvis_paineis._pop()` carrega e chama `preparar()`. Testado: Chrome, Photoshop 2027 e Spotify com ícone.
- [ ] 1.0.22: confirmação dos lembretes recorrentes. 5 min depois do horário (config `lembrete_confirmar_min`, 0 desliga) abre o AlarmeMax em `modo: confirmar` (sirene, "Você já realizou a tarefa?", Sim / Adiar 5 min). `jarvis_habitos`: `_CONFIRMAR`, `_agendar_confirmacao`, `_tick_confirmar`, `confirmar_feito` (marca remédio ou conclui no Todoist), `confirmar_adiar`. Testado sem interface; falta validar no PC com um lembrete diário real.
- [ ] 1.0.23/1.0.24: quadradinho só na ilha (espaço pequeno: o robô perdia nitidez). O ícone do app (jarvis.ico, atalho, barra de tarefas), o cartão de boas-vindas da Central (`jarvis_central._robo`) e o primeiro uso (`jarvis_setup.desenhar_robo`) continuam sendo o robô, a pedido do usuário (ícone voltou na 1.0.24; Central e primeiro uso na 1.0.27/1.0.28). O estilo "robo" continua como opção. Cartão de confirmação com fundo da ilha (quase preto), só a sirene vermelha.
- [x] 1.0.26: `_sincronizar_desinstalar` (ilha, ao abrir, em thread) grava a versão real no DisplayVersion da entrada do Inno em HKCU (nunca cria a entrada) e, se faltar `.jarvis_versao_instalador`, busca o VERSAO do commit instalado. O atualizador só troca `jarvis_*.py` e não se atualiza. Testado no PC: 1.0.18 → 1.0.24.

- [ ] 1.0.29+ (21/12): Central > Cérebro mostra o uso de hoje de cada IA (`jarvis_voz.LIMITES`/`limite_info`, gravado de cada resposta em `jarvis_limites.json`): Groq com "restam X de Y hoje" e barrinha (cabeçalhos x-ratelimit), ChatGPT/Claude por minuto, Gemini só a contagem e a hora em que bateu no limite. "conferir" gasta 1 pedido. Os "Ajustes avançados" da ilha foram para a Central: páginas Conexões, Páginas da ilha e Sobre; Personalidade e alarmes em Comportamento. Renderizado fora da tela; falta validar no PC.

**Próximo:** instalar a 1.0.17 e validar os itens "Inspirado no Kobi" abaixo; publicar o app no Google (páginas públicas + "Publicar app") para qualquer e-mail conseguir entrar; depois o teste do WAHA. Veja "Onde paramos" acima.

**Inspirado no Kobi + motion v2 (19/12/2026, juntado na `main` e publicado no instalador 1.0.17)**
Tudo feito no código, com autotestes passando; falta validar no PC:
- [ ] Motion v2 da ilha (`jarvis_ilha._ajustar`, config `ilha_mola`: "suave" padrão, "firme" = antiga): ao abrir passa ~10% do tamanho e volta (~0,6 s); ao fechar não quica; o conteúdo do painel entra com fade 0,18 s depois, subindo 8 px. Simulado; falta ver no PC.
- [ ] Quem entende sua voz (`jarvis_stt.py`, config `stt_motor`: auto | parakeet | whisper | groq). O Parakeet usa o **sherpa-onnx** (int8, ~490 MB, baixado sob demanda em `modelos/`). O int8 do onnx-asr devolvia lixo no Ryzen 5700G (CPU sem VNNI). Testado com o áudio dos reels: correto, carrega em 2 s, comando curto em ~0,2 s. O Groq só recebe o áudio do **pedido**, depois do nome (o nome é sempre procurado no PC). Falta: download pelo Jarvis instalado, uso real no microfone, Groq com chave real.
- [ ] Nome do assistente (`nome_assistente`, `jarvis_voz.definir_nome_ia`): escuta aceita "ei/hey/oi + nome", tolera um erro de grafia; o cérebro passa a se chamar assim.
- [ ] Cérebro "Automático grátis" (`cerebro: "auto"`): Groq primeiro, Gemini se ele falhar; recomendado no primeiro uso (a chave diz de quem é: `gsk_` = Groq, `AIza` = Gemini). Local (Gemma) virou "Não recomendado" e nunca vem primeiro.
- [ ] Central > Cérebro no modelo do Kobi: duas colunas (Quem responde / Quem entende sua voz) + nome do assistente. Busca nos ajustes com Ctrl+K (`INDICE_BUSCA`). Renderizado fora da tela e conferido; falta no PC.
- [ ] Ollama portátil: o instalador e a Central baixam o zip oficial (~1,8 GB) para `<Jarvis>/ollama` (modelos em `ollama/models`). Sem instalar, sem bandeja, sem iniciar com o Windows; o Jarvis liga o `ollama serve` só quando usa o cérebro local; desinstalar apaga tudo. Quem já tem o Ollama instalado continua usando o dele.
- [ ] Board de referências por voz (`jarvis_board.py`): "monta um board da pasta X" → HTML local em `boards/` no navegador. Só lê as imagens.
- [ ] Ilha no modelo do Kobi (1.0.18): recolhida com `SUTIL_H` 34 e folga (`SUTIL_X`, `SUTIL_FIM`); música = ponto | mini capa | equalizador | título em negrito + artista em cinza. Comando entendido (ouvindo → pensando/falando) = `_brilho_comando` (faixa na cor de destaque, 0,9 s) e a ilha estica 44 px por 0,55 s. Cartões `hora` (`_ui("hora_card")`, "que horas são"/"que dia é hoje" respondidos sem o cérebro em `_resposta_hora`) e `musica` (`_ui("musica_card")` depois de tocar/próxima/anterior/pausar, e ao trocar de faixa). Renderizado fora da tela e conferido; falta no PC.
- [x] Conectar com Todoist em um clique (`jarvis_todoist.py`, app "Jarvis para Todoist" no App Management Console da conta do dono, cliente embutido como o do Google, retorno em `http://127.0.0.1:53789/todoist`). O acesso vence em 1 h e o refresh token gira: renovação só em `token_valido` (com trava); `jarvis_voz._todoist` renova e tenta de novo no 401. Testado em 19/12 com a conta do dono: conectar, listar e renovar. O token da API continua como opção ("Prefiro colar o token da API"). Falta: botão no primeiro uso validado no PC.

**Primeiro uso (instalador)**
- [ ] Cérebro obrigatório (1.0.12): a chave é testada de verdade antes de seguir, o cérebro local só conclui com o Ollama e o Gemma prontos, e sem cérebro a ilha não abre (o Jarvis abre direto na tela do cérebro). Feito no código e testado com cliques simulados; falta validar no PC com uma chave real e com a instalação do Ollama
- [x] Ilha não abria com o Controle Inteligente de Aplicativos do Windows 11 (bloqueava as DLLs do PyAV): o faster-whisper agora carrega sem o PyAV. Validado no PC em 17/12
- [ ] Telas iguais ao Figma "JARVIS" (login, cadastro, código, Esqueci a senha em 4 passos, rotina, integrações, voz e atalhos, cérebro, Preparando, espaço de trabalho, ajuda e teste do microfone): feito no código (`jarvis_setup.py`, fontes e ícones em `jarvis_marca.py`), falta validar no PC
- [ ] Animação do robô igual à do protótipo: segue o movimento do Figma (entrada + balanço de 6,1 s); falta validar no PC
- [ ] Logo do Jarvis igual ao do protótipo em todas as etapas: feito no código, falta validar no PC
- [x] Cérebro: usar dois juntos (nuvem com o Local de reserva); feito na 1.0.10, falta validar no PC
- [x] Marcar as opções recomendadas em cada etapa (ferramentas e cérebro); falta validar no PC
- [ ] Título da etapa "Sua rotina" com nome longo: agora tem quebra de linha fixa; conferir no PC se ainda quebra em três linhas
- [ ] Cadastro com nome, e-mail, data de nascimento e CPF, todos obrigatórios: feito no código, falta validar no PC
- [ ] Login (e-mail, Google, GitHub) e "Esqueci a senha" com Supabase: telas ligadas; Supabase configurado pelo usuário; falta validar no PC
- [ ] Aceite de privacidade (LGPD) no cadastro: feito no código, falta validar no PC
- [x] README atualizado com o cadastro e o novo fluxo do primeiro uso

**Ferramentas rápidas (inspiradas no Nusa)**
- [x] Calculadora e câmbio por voz, aprovado no PC em 19/12 (`jarvis_calc.py`, cotação da AwesomeAPI, 1.0.15): feito e com a cotação real conferida no PC (18/12); falta a calculadora visual na ilha
- [ ] Atalho de pergunta rápida: caixa na ilha, resposta escrita (feito na 1.0.20; atalho Ctrl+Alt+J desde a 1.0.25; falta validar no PC)
- [ ] OCR de tela por atalho (OCR nativo do Windows, offline)
- [ ] Tradução lado a lado com detecção de idioma (PT, EN, ES)
- [ ] Páginas da ilha reordenáveis e ocultáveis nos Ajustes (feito na 1.0.20; falta validar no PC)
- ~~Borda luminosa fina no vidro e luz do clima na cor do céu~~ (descartado pelo usuário em 19/12)
- [ ] Pomodoro com o ciclo inteiro visível e lembretes suaves (aprovado em parte em 19/12: falhava com mídia tocando; corrigido na 1.0.20, falta validar)
- [x] Lembrete 10 min antes de cada compromisso da agenda, aprovado no PC em 19/12 (`_vigia_agenda`, config `agenda_lembrete_min`, 0 desliga; 1.0.15): feito no código, falta validar no PC com um compromisso real
- [ ] Validar no PC o alarme de prioridade máxima (apito, tela toda, "Ok, tomei")
- [ ] Aviso de atualização com progresso na ilha; economia de bateria reagindo ao modo do Windows

**Validar no PC**
- [x] Uso de CPU e memória no Gerenciador de Tarefas: aparece como "Jarvis" (Jarvis.exe criado pelo `jarvis_exe.py`, 1.0.16), ~550 MB e 0,9% de CPU no PC de casa (18/12)
- [ ] Mini capa e próxima faixa, hidratação, data, atalhos por voz, 13 expressões, confirmação por voz antes de apagar ou fechar
- [ ] WhatsApp em outros PCs (versão da Store, contato sem número, outro idioma e tela) e primeiro uso guiado
- [ ] WhatsApp pelo WAHA (1.0.13, em teste): `jarvis_waha.py`, cartão em "Suas ferramentas", Ajustes > WhatsApp ou `--conectar-whatsapp`.
  - Como funciona:
    - A janela instala o WSL, com um pedido de administrador, e o Docker Desktop só para o usuário, sem administrador. Pede para reiniciar quando preciso e continua sozinha quando o Jarvis abre de novo (`waha_pendente`).
    - Roda o container `jarvis-waha` (motor GOWS, só em 127.0.0.1:3790), mostra o QR e envia com "digitando…".
    - Com o WAHA conectado, um contato que ele não acha não cai na busca às cegas do WhatsApp Desktop.
  - Validado no PC em 17/12: a instalação do WSL e do Docker pela janela, até o pedido de reinício.
  - Falta validar no PC: o Docker ligar depois de reiniciar, a imagem, o QR, um envio real e o fluxo por voz completo.
  - Melhoria a fazer: detectar `hypervisorlaunchtype Off` (bcdedit) e oferecer ligar com um pedido de administrador. No PC de casa (17/12) o Docker parou em "Windows hypervisor is not running" por isso, mesmo com a virtualização ligada no BIOS e o WSL ativo; o Claude corrigiu com `bcdedit /set {current} hypervisorlaunchtype auto` + reinício.
- [ ] Ver se a resposta lenta (~20 s) do Gemini é cota estourada

**A definir**
- Rotinas no modelo da Alexa (`jarvis_rotinas.py` + Central > Rotinas, 1.0.15): Quando (frase, horário com dias, ao ligar o PC) + 16 blocos. Passo de WhatsApp espera o sim/não e interrompe a rotina se cancelar. Rotinas sincronizam com a conta (tabela `public.rotinas` no Supabase, criada em 18/12; a cópia mais nova ganha). Falta validar no PC: frase, horário, ao ligar, WhatsApp real e login em outra máquina
- Identidade visual e motion design do Jarvis (bloco de 17/12)
- OpenRouter como cérebro (ideia guardada em 17/12): uma conta para todas as IAs, botão "Conectar" sem colar chave, tempo de cada pedido no log. Começar com cada pessoa conectando a própria conta; depois, se o Jarvis for vendido pronto, chaves por usuário criadas pelo Supabase com limite de gasto

## Stack e estrutura

- **Python 3.13** no Windows 10/11. Interface em **PySide6**. Reconhecimento de voz com **faster-whisper**, fala com **edge-tts** / **kokoro-onnx** (ou VoiceStudio local). Volume por programa com **pycaw**. Dependências em `requirements.txt`.
- Tudo fica na raiz, em arquivos `jarvis_*.py`. Os principais são:
  - `jarvis_voz.py`: núcleo (escuta, cérebro, ações, integrações e argumentos de linha de comando)
  - `jarvis_ilha.py`: interface da ilha, do painel e do robô (arquivo grande; leia por trechos)
  - `jarvis_setup.py`: tela de boas-vindas / primeira configuração
  - `jarvis_paineis.py`, `jarvis_popups.py`: painéis e cartões
  - `jarvis_barra.py`: detecção de tela cheia e restauração da barra do Windows (a barra personalizada saiu na 1.0.7)
  - `jarvis_whatsapp.py`, `jarvis_conexoes.py`, `jarvis_claude.py`, `jarvis_hook.py`: integrações
  - `jarvis_google.py`: Conectar com Google (Agenda e Gmail num clique, OAuth do app para computador)
  - `jarvis_waha.py`: WhatsApp pelo WAHA (API local no Docker). Só para mensagens pontuais, nunca disparo em massa
  - `jarvis_disco.py`, `jarvis_teclas.py`, `jarvis_volapp.py`, `jarvis_midia.py`, `jarvis_habitos.py`: recursos específicos
  - `jarvis_atualizar.py`: atualizador automático
- `instalador/`: instalador Inno Setup (`jarvis.iss`), scripts PowerShell e o arquivo `VERSAO`.
- `supabase/`: banco do cadastro (`schema.sql`, modelos de e-mail e `LEIA-ME.md` com o passo a passo).
- Config e dados pessoais ficam em `jarvis_config.json` e outros `.json` locais. Eles estão no `.gitignore` e **nunca** vão para o GitHub. O modelo é `jarvis_config.exemplo.json`.

## Como rodar e testar

- Rodar: `jarvis.cmd` (ou `python jarvis_voz.py`). Refazer a configuração: `jarvis.cmd --setup`.
- Diagnóstico e testes: `jarvis.cmd --diagnostico`, `--testar-bluetooth`, `--testar-notificacoes`.
- Conectar serviços: pelo botão Conectar nos Ajustes ou pela etapa "Suas ferramentas" do primeiro uso (sem terminal). Pela linha de comando também: `--conectar-trello`, `--conectar-todoist`, `--conectar-gmail`, `--conectar-agenda`, `--conectar-spotify`, `--conectar-claude`.
- Autotestes offline: `python jarvis_disco.py --autoteste`, `python jarvis_teclas.py --autoteste`, `python jarvis_vozstudio.py --autoteste`, `python jarvis_conexoes.py --autoteste`, `python jarvis_waha.py --autoteste`, `python jarvis_google.py --autoteste`, `python jarvis_atualizar.py --autoteste`.
- Checagem rápida (a mesma da CI): `python -m py_compile jarvis_*.py`.
- A maior parte do Jarvis (microfone, ilha, Windows APIs) **só roda no Windows**. Fora dele, valide com `py_compile` e autotestes, e deixe o item como "falta validar no PC".

## Publicação — cuidado

- **Todo `jarvis_*.py` enviado para `main` chega aos usuários** na próxima vez que eles abrirem o Jarvis, porque `jarvis_atualizar.py` baixa o último commit da `main`. Nunca envie para `main` código quebrado ou não testado: trabalhe num branch e só junte depois de testar no PC.
- Mudar o número em `instalador/VERSAO` e enviar para `main` **publica um release novo** do instalador (GitHub Actions, `.github/workflows/instalador.yml`).
- Rode `python -m py_compile jarvis_*.py` antes de todo commit.
- Mensagens de commit em português, curtas, no estilo das existentes (ex.: "Instalador 1.0.9: fechar_jarvis poupa o próprio desinstalador").

## Duas IAs no mesmo projeto (Claude + Lume, desde 21/12/2026)

O dono trabalha com duas IAs neste repositório: o **Claude** (no PC dele) e a
**Lume** (assistente pessoal dele no Muse, que acessa o repo pelo conector
oficial do GitHub e implementa para ele só testar). Para não dar conflito:

1. **A `main` é a verdade** e chega aos usuários pelo atualizador. Nada entra
   nela sem autoteste/`py_compile` passando e o OK do dono.
2. **Cada tarefa em branch própria** (`busca-dois-modos`, `reuniao-ata-trello`...).
   Quem for mexer cria a branch a partir da `main` atual — confira o HEAD antes,
   porque a outra IA pode ter subido algo minutos antes.
3. **Um por vez no mesmo arquivo**, principalmente `jarvis_voz.py` e
   `jarvis_ilha.py`. Se a outra IA acabou de mexer no arquivo, releia antes de editar.
4. **Commits pequenos e nomeados em português**, um por entrega, para reverter
   só o que quebrou.
5. **O dono é o juiz**: item só vira "feito" depois do teste dele no Windows.
   Fora do PC, deixe "feito no código, falta validar no PC" (regra 1 acima).
6. **Sem app extra para o usuário**: ele rejeita recursos que exigem instalar
   outro programa para configurar (foi assim com Voice Studio; o Ollama só
   como reserva opcional). Prefira o que já vem embutido (Edge/Kokoro, Whisper).
7. Ao terminar uma entrega, **registre aqui** o que entrou, o commit e o que
   falta validar, para a outra IA não refazer nem desfazer sem saber.
8. **Quadro do time:** leia `docs/time/QUADRO.md` antes de começar e atualize a
   sua seção ao terminar. É por ele que as funções do time (e a Lume) se comunicam.

### Entregas da Lume em 21/12/2026 (1.0.30, falta validar no PC)

- [ ] **Busca web em dois modos** (`jarvis_busca.py`, commits `a7aff5a` na main):
  rápido via Tavily (`tavily_api_key` no config; sem chave cai no DuckDuckGo/
  Wikipedia de antes) e avançado abrindo Google/Bing/Grok/Perplexity, com
  pop-up do Chrome (`--app=`) quando pedido por voz. Falta: chave real da
  Tavily e o pop-up no Windows.
- [ ] **Reunião caminho 2** (`jarvis_reuniao.py`, `a12b76a`): "grava a reunião"
  grava microfone ("eu") + som do sistema via WASAPI loopback ("outros"), com
  aviso de LGPD; "encerra a reunião" transcreve (faster-whisper), monta ata
  (resumo, decisões, tarefas, pendências) em `reunioes/*.md` e `.pdf`;
  "manda pro Trello" só então cria os cartões (`trello_criar`). Falta: loopback
  no Windows dele e uma call real. Sem robô na call/Recall.ai de propósito.
- [ ] **Presets de voz na Central** (`5bce759`): Parceiro (perfil aprovado pelo
  dono: Antonio Edge +8%, -2Hz, efeito leve), Formal, Robô e Calmo no topo de
  `VOZES`, com frase de teste própria. Voice Studio/Piper aposentados.
- Versão subida para **1.0.30** (`7092ea1`). O instalador não precisou mudar:
  o `jarvis.iss` empacota `jarvis_*.py` por curinga e não houve dependência nova.
- [ ] **OCR de tela + conversoes da Shelf** (21/12, Lume): `jarvis_ocr.py` usa o
  OCR nativo do Windows (Windows.Media.Ocr via PowerShell, pt-BR) — "le a tela"
  copia o texto; "le esse arquivo" le imagem da Shelf. `jarvis_shelf.py` converte
  o arquivo da Shelf por voz: imagem/texto -> PDF, imagem -> PNG/JPG/WEBP,
  qualquer -> ZIP, sempre ao lado do original sem sobrescrever. A Shelf de
  arrastar ja existia na ilha. Falta validar no PC (OCR real e conversao de imagem).

## Registro de 21/12/2026 (noite, Lume)

Documento completo das entregas do dia, testes feitos pelo Heitor, testes
pendentes e pendências de código: **`docs/2026-12-21-entregas-lume.md`**.
Ler antes de mexer em busca, reunião/ata, pop-up, ilha, Conexões (Trello/
Monday por login) ou bateria de periféricos. Regras novas do Heitor: dizer o
plano antes de pedir permissão de código; rascunho de interface aprovado
antes de implementar; conferir a main antes de tocar em qualquer arquivo.

### Entregas do Claude em 21/12/2026 (noite, em branches, falta o OK do dono e validar no PC)

- [ ] **Central refeita** (branch `central-redesign`, `jarvis_central.py`): ícone do app no menu no lugar da bolinha;
  Conexões em 3 colunas (Conectadas / Disponíveis / Em breve), ícone do app ocupando o quadrado, Reconectar +
  **Desconectar** (sempre pergunta antes; tira só o acesso deste PC), rola com a roda quando não cabe; Páginas da
  ilha com prévia da barra, chave liga/desliga e **arrastar para reordenar** (Início fixo); Sobre com o robô grande
  animado, "Procurar atualização", "O que mudou" (commits no GitHub) e 4 cartões de detalhes.
- [ ] **Cartão da música ao passar o mouse** (branch `cartao-musica`, `jarvis_ilha._aviso_musica_controles`):
  tempos na barra, anterior / tocar-pausar / próxima funcionando (`_musica_acao`), chip Letra (abre a página da
  letra) e volume clicável. O cartão rápido depois de um comando de voz continua o antigo (`_aviso_musica`).
- [ ] **Central, segunda leva** (branch `central-telas-2`, `jarvis_central.py`): Atalhos (6 blocos grandes, arrastar
  reordena, sites com ícone, "+ Adicionar"/"Na ilha"), Comportamento (4 grupos com explicação e controles
  segmentados), Cérebro (um cartão por IA com uso de hoje, Usar este / Colocar chave / Trocar chave; voz em
  segmentos; nome), Voz (4 estilos grandes, lista das outras vozes, ajuste fino com barrinhas `_voz_definir`),
  Rotinas (cartões em 2 colunas, passos em etiquetas, ícone do WhatsApp, menu ⋯ com Apagar que confirma, modelos
  prontos) e Sobre com o robô procurando atualização (`_robo_busca`; ✓ em dia, raio quando baixou;
  `ilha._att_resultado`).
- [ ] **Ata da reunião não saía** (branch `ata-reuniao`): o `perguntar` corta a resposta em 400 tokens (nuvem) / 140
  (Gemma), então o JSON da ata vinha partido e dava erro. Agora `perguntar_longo` (2500 tokens; no Gemma usa
  `num_ctx` 8192 só para a ata), `montar_ata` nunca falha (sem resumo, sai com a transcrição), a ata é salva
  **na hora** em Downloads e o nome do cliente só renomeia (responde no chat ou "Jarvis, o cliente é ...").
  Corrigido também o `ata_trello_acao` (passava tuplas no lugar dos trechos). Cérebro: cartões remanejados
  (uso de hoje numa linha, "conferir" à direita, Trocar/Remover ao lado do botão).
- [ ] **Busca em português, ChatGPT no pop-up e OCR que cola** (branch `busca-pt-ocr-colar`, 22/12): Tavily com
  `country: brazil` + `language: pt` (tenta sem eles se a API recusar) e `_resposta_em_portugues` (o cérebro reescreve o
  resumo do Tavily, que vem em inglês). "Jarvis, pergunta pro ChatGPT ..." abre `chatgpt.com/?q=` numa janelinha
  (`_navegador_windows` acha o Chrome/Edge fora do PATH). OCR: `lembrar_janela` guarda onde o cursor estava (Ctrl+Alt+S
  e "lê a tela") e `colar_na_janela` volta e aperta Ctrl+V (config `ocr_colar`, chave em Comportamento > Ilha e tela);
  `_copiar_texto` com argtypes completos. A chave do Tavily foi gravada no `jarvis_config.json` do PC de casa (fora do git).
- [ ] **Busca rápida e sem "não tenho acesso"** (branch `busca-rapida`, 22/12): no PC o Groq deu 403 e o Gemini 503 a cada
  pedido, e tudo caía no Gemma (resposta em ~1 min). Agora `_DESCANSO` tira da fila por 30 min a IA que recusou a chave
  (401/403) e por 2 min a lotada (429/503). `_resposta_em_portugues` só usa nuvem e tem prazo de 6 s; senão usa um
  trecho em português dos resultados (`_trecho_portugues`). Perguntas de coisa atual (`_RE_ATUAL`: jogo, placar,
  notícia, preço...) vão direto para a busca, e se o cérebro responder "não tenho acesso/tempo real" (`_sem_acesso`)
  a busca roda no lugar.
- [ ] **Busca com uma IA só** (branch `busca-simples`, 22/12, pedido do dono: "passando por várias IAs"): o Tavily não
  gera mais resumo (`include_answer: False`), só devolve os resultados do Brasil/pt. `_resposta_em_portugues` faz uma
  tentativa só com o Groq (ou o Gemini se não houver chave do Groq), prazo de 4 s, sem troca de IA e sem Gemma;
  se não vier, mostra o melhor trecho em português (`_trecho_portugues`) com a fonte.
  Mesmo branch: "busque/pesquise/procure no ChatGPT X", "pesquisa X no ChatGPT" e "abre o ChatGPT" (antes só "pergunta
  pro ChatGPT" funcionava); o termo vai com os acentos da fala.
- [ ] **Fonte clicável e trecho limpo** (branch `busca-fonte`, 22/12): no PC o "Abrir fonte" não abria e o trecho vinha de
  descrição do YouTube (markdown e "Transcript"). Agora o cartão inteiro da pesquisa abre a fonte (`_abrir_link`, com
  `os.startfile` numa thread e log "[ilha] abrindo fonte"), `jarvis_busca.limpar_trecho` tira #, links e transcrição, e
  sites de texto vêm antes de vídeo/rede social (`_e_video`). ChatGPT: a voz escreve "chat GT"; agora aceita e também
  "X no ChatGPT" sem verbo. Falta validar no PC se o clique abre (se não abrir, o log mostra se o clique chegou).
- [ ] **Groq dava 403 com a chave certa** (branch `groq-403`, 22/12): `_http_json` não mandava User-Agent, o urllib ia como
  "Python-urllib" e o Cloudflare do Groq recusava (403 sem mensagem). O teste da chave (`jarvis_conexoes`) mandava
  "Jarvis" e passava, por isso a chave parecia boa. Agora vai "Jarvis-desktop/1.0". Falta confirmar no PC.
- [ ] **Notícias que não pulavam** (branch `noticias-pular`, 22/12): cada notícia é falada em 2 pedaços (título + resumo) e o
  "pular" só parava o pedaço que tocava; agora `_CORTE_FALA` corta a fala inteira. Com as notícias abertas, "pula",
  "próxima", "passa" sozinhos pulam a notícia (sem responder "tá na mão"); "próxima música" continua indo para a música.
  Na rotina, o passo de notícias espera a leitura acabar antes do próximo (antes um passo falava por cima). O feed do G1
  vinha cheio de "Previsão do tempo hoje para <cidade>": `_noticia_lixo` tira essas, loterias, horóscopo e títulos repetidos.
- [ ] **Busca no Google Notícias** (branch `busca-google-noticias`, 22/12, pedido do dono: "puxar do Google"): a busca
  do Google não tem API grátis (fecha em 01/2027) e raspar a página é bloqueado, mas o Google Notícias tem RSS de busca
  (`jarvis_busca.noticias_google`, `news.google.com/rss/search?...hl=pt-BR&gl=BR`). Perguntas de coisa atual
  (`_RE_ATUAL`) vão primeiro nele; gerais vão primeiro no Tavily; se um não achar, tenta o outro. Sem o Groq, a resposta é
  a manchete mais recente com o site. Falta validar no PC.  Miniatura: o RSS do Google Notícias não traz foto, então o Tavily roda em paralelo só para a imagem (espera até 3 s).
- [ ] **Tradução sem JSON** (branch `traducao-limpa`, 22/12): o Traduzir do Ctrl+Alt+S mostrava o JSON cru do cérebro
  (`{"translation": "...\n..."}`), porque o `perguntar` sempre pede JSON. Agora `jarvis_voz.traduzir_texto` pede
  `{"traducao": ...}` pelo `perguntar_longo` (não corta texto longo) e `_texto_de_json` tira o texto de dentro, mesmo
  com crases ou JSON cortado. Falta validar no PC.
- [ ] **Ilha recolhe ao clicar fora** (branch `ilha-clique-fora`, 22/12): aberta por clique, a ilha ficava fixada até o
  mouse ficar 6 s longe. Agora `_clique_fora` (chamado no `_sanear`, a cada quadro com a ilha aberta) lê o botão do
  mouse no Windows (`GetAsyncKeyState`) e recolhe na hora se o clique foi fora. Não recolhe com menu aberto, arrastando
  arquivo/volume ou com texto digitado numa caixa da ilha. Falta validar no PC.
- [ ] **Gmail só de pessoas** (branch `gmail-so-pessoas`, 22/12): "tenho e-mail novo?", "lê o último e-mail", o aviso de
  e-mail na ilha e o resumo da rotina liam todos os não lidos (Promoções, Social, avisos de sistema). Agora
  `_gmail_nao_lidos` usa a busca do Gmail por IMAP (`X-GM-RAW "is:unread category:primary -from:noreply ..."`, lista em
  `_GMAIL_AUTOMATICOS`); se o servidor recusar, volta ao `UNSEEN`. Config `gmail_so_pessoas` (padrão ligado); por voz,
  "todos os e-mails, inclusive promoções" manda `"todos": true`. Buscar por remetente ("e-mail da Fulana") continua em
  tudo. Sem chave na Central: a página Comportamento não tem espaço livre. Falta validar no PC.
- [ ] **Gmail: plano B da busca** (branch `gmail-plano-b`, 26/12): faltava o `import imaplib` em `_gmail_buscar`; quando a busca do Gmail
  falhava, dava `NameError` em vez de cair no `UNSEEN`. Testado com servidor simulado; falta validar no PC.
- [ ] **Gmail: enviar a resposta** (branch `gmail-enviar`, 26/12): pelo login do Google o envio sempre falhava e o aviso mandava
  reconectar em "Ajustes > Gmail", que não existe. O `smtplib` não manda o EHLO sozinho no `auth()`, o Gmail respondia 503 e recusava
  o envio (530). Agora `_smtp_enviar` chama `s.ehlo()` antes, e os avisos dizem Central > Conexões > Gmail. Ler e enviar usam a
  mesma permissão, então não é preciso reconectar. Testado com servidor simulado; falta validar no PC com um envio real.
- [ ] **Cartão próprio do Gmail** (branch `cartao-gmail`, 26/12, rascunho aprovado): em Central > Conexões, o cartão "Google" virou dois,
  "Gmail" e "Google Agenda", cada um com o próprio estado e a conta ligada. Conectar abre a mesma tela do Google; Desconectar tira só
  o escolhido (`_desconectar_google`), e o acesso inteiro só é cancelado quando o outro não usa. Falta validar no PC.
- [ ] **Tradução lado a lado** (branch `traducao-lado-a-lado`, 22/12, rascunho aprovado): `jarvis_tradutor.py` (Ctrl+Alt+T,
  `Ponte.tradutor`, hotkey 8). Original à esquerda com o idioma detectado, tradução à direita com Português/Inglês/
  Espanhol, setinha que inverte, Ouvir/Copiar/"Colar onde eu estava" (`lembrar_janela` ao abrir). Traduz 0,8 s depois de
  parar de digitar (`jarvis_voz.traduzir_detectar`, uma chamada devolve origem + tradução; se o texto já estiver no
  destino, vai para o inglês). O Traduzir do Ctrl+Alt+S abre essa caixa com o texto lido. Renderizado fora da tela;
  falta validar no PC.
- [ ] **Miniatura da busca e estado de cada IA** (branch `busca-foto-status`, 22/12): no PC a busca do Corinthians saiu sem
  foto. Agora `_consulta_limpa` tira "busca para mim / pesquisa / me diz..." antes de buscar; a foto do Tavily tem até 6 s
  desde o início (antes eram 3 s depois do Google Notícias); sem foto no Tavily, `jarvis_busca.imagem_da_pagina` pega o
  og:image do primeiro site; o log mostra "[busca] foto: ok/sem foto". Central > Cérebro: `_registrar_limite` guarda o
  código da última resposta (`status`, `status_t`) e o cartão mostra "Chave recusada às HH:MM" (401/403), "Lotada" (429/503)
  ou "✓ ok às HH:MM". No log do PC (22/12, 01:5x) o Groq respondia **401 Invalid API Key**: a chave salva é inválida.
- [ ] **Calculadora ao vivo** (branch `calculadora-ao-vivo`, 22/12, rascunho aprovado): enquanto você fala uma conta, a ilha
  mostra o cartão `calc` (`_aviso_calc`, aparece até no estado "ouvindo") com a conta sendo escrita e o resultado parcial;
  no fim, o resultado grande em verde e clique copia. `Ouvinte._parcial` relê o áudio a cada ~0,6 s com o Parakeet (só ele;
  com Whisper/Groq não há parcial), só depois do nome ou com o Jarvis acordado, e para se em 2,5 s não for conta.
  `jarvis_calc.conta_ao_vivo` entende "soma X com Y e divide por Z" = (X+Y)/Z e números por extenso até 100. A resposta
  falada usa o mesmo valor do cartão. Trava `_TRAVA_DECODE` no `jarvis_stt` (um Parakeet por vez). Config `calc_ao_vivo`.
  Renderizado fora da tela; falta validar no PC.
- [ ] **"Jarvis, calcule"** (branch `calcule-abre`, 22/12, ideia do dono): "calcule", "calcula aí", "abre a calculadora" ou "faz
  uma conta" sozinhos (`_RE_SO_CALCULE`) abrem o cartão da calculadora vazio ("Fale a conta"), falam "Pode falar a conta" e
  deixam o microfone aberto 15 s sem precisar do nome. `CALC_MODO` (20 s) faz o `conta_ao_vivo(..., modo_calc=True)` aceitar a
  conta sem "quanto é" ("2535 mais 365 dividido por 3"). Falta validar no PC.
- [ ] **Calculadora pela fala comum e cérebro sem tropeço** (branch `calcule-frases`, 22/12): no PC, "faz um cálculo para mim"
  foi para o cérebro e levou 17 s (Groq 401 + Gemini lento) e mostrou "Troquei de IA". Agora `_RE_SO_CALCULE` aceita "faz um
  cálculo", "resolve essa conta", "preciso fazer uma conta", "me ajuda com uma conta", "quero uma calculadora". Chave recusada
  (401) fica guardada em `ia_chave_recusada` (fim da chave) e essa IA é pulada até a chave mudar (`_chave_recusada`), com um
  aviso único "Chave do X recusada · troque em Central > Cérebro". O cartão "Troquei de IA" saiu (só no log).
  `_GEMINI_ESPERA` 15 → 7 s. Falta validar no PC.
- [ ] **Tradução lado a lado: mover como janela** (branch `tradutor-mover`, 22/12): clicar e arrastar em qualquer parte vazia
  da caixa (título, bordas, entre os botões) move ela (`startSystemMove`, com arrasto manual de reserva). A posição fica em
  `tradutor_pos` no config e a caixa reabre ali (volta para baixo da ilha se a tela mudou). Falta validar no PC.
- [ ] **Som suave no fim do foco** (branch `foco-som-suave`, 22/12): o fim do bloco de foco e da pausa tocava 3 apitos de 1100 Hz
  (`winsound.Beep`), estridentes. Agora `jarvis_habitos._sino_suave`: acorde de sino (dó-mi-sol, 523/659/784 Hz) com entrada
  macia, menos de 1 s, volume baixo, pelo sounddevice. Config `som_foco`: "suave" (padrão), "apito" (o antigo) ou
  "nenhum". Lembretes e alarmes continuam com o apito de antes de propósito. Falta validar no PC.
- [x] **IA do Jarvis, sem chave** (validado no PC em 22/12: respondeu em 2,9 s, sem chave) (branch `ia-do-jarvis`, 22/12, pedido do dono: "não quero mais ter que ficar colocando chave"):
  quem entra na conta do Jarvis usa a IA sem configurar nada. A Edge Function `cerebro` do Supabase
  (`supabase/functions/cerebro/index.ts`, publicada) guarda as chaves grátis do dono nos segredos do Supabase
  (`GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`), confere o login (JWT) e a cota do dia
  (`supabase/ia_jarvis.sql`: `uso_ia`, `ia_cota_especial`, `ia_gastar`; 30 pedidos/dia, o dono tem 500) e tenta
  Groq → Gemini → OpenRouter (`openrouter/free`). No app: cérebro `"jarvis"` (`_chamar_jarvis`, padrão para quem está
  logado e não escolheu outro, `ia_jarvis_escolha`); com chave própria, a IA do Jarvis vira reserva. Central > Cérebro
  tem o cartão "IA do Jarvis" com "Restam X de Y hoje"; o primeiro uso logado mostra "Sua IA já está pronta".
  Tudo grátis: Groq Free, Gemini "Nível gratuito", OpenRouter sem saldo (chave com limite de US$ 1) e Supabase Free,
  **nenhuma conta com cartão**. Não cadastrar cartão em nenhuma. Falta validar no PC.
- [x] **Jarvis fechava sozinho com o microfone mudo** (validado no PC em 22/12: abre com o headset desligado) (branch `mic-sem-crash`, 22/12): no PC o log mostrou 67 reaberturas do
  microfone em 45 min (mic sem som) e depois "terminou codigo -1073740940" (0xC0000374, memória corrompida). Cada reabertura
  reiniciava o PortAudio (`sd._terminate/_initialize`) e testava todos os microfones. Agora `Ouvinte.reabrir` espera cada vez
  mais (1, 2, 4, 8 até 15 min, `_reaberturas` zera quando volta som), só reinicia o PortAudio se abrir o microfone falhar, e a
  procura por outro microfone roda uma vez só. **O Jarvis abre sem microfone**: se o `Ouvinte` não abrir (headset desligado, sem permissão), a ilha/atalhos/chat seguem e a escuta tenta de novo a cada 30 s; a calibração do ruído espera no máximo 3 s (antes travava a abertura com microfone que não manda som ou com o Jarvis mudo). Falta validar no PC.
- [ ] **Cérebro sem chaves à mostra** (branch `cerebro-simples`, 22/12, pedido do dono): com a IA do Jarvis em uso, Central >
  Cérebro mostra só o cartão dela e "Sua IA já está pronta"; os cartões de Groq/Gemini/ChatGPT/Claude/Gemma (com chave)
  ficam atrás de "Tenho minha própria chave (avançado) ›" (`cb_avancado`), com "‹ Mostrar só a IA do Jarvis" para voltar.
  Quem usa chave própria continua vendo a grade inteira. Renderizado fora da tela; falta validar no PC.
- [x] **Pedido com vários passos ia inteiro para o YouTube** (branch `pedido-composto`, 22/12): no PC, "Spotify, toque minha playlist
  favorita, depois abra o YouTube, coloque no canal da Fraga TV e faça uma pesquisa no ChatGPT" virou um `tocar_youtube` com a
  frase toda, porque `_pedido_composto` só valia se a frase começasse com verbo. Agora também conta quando há um pedido antes de
  "depois / em seguida / e também / então" + verbo; aí os atalhos saem da frente e o cérebro monta a lista (`varias`).
  `_VERBO_PEDIDO` ganhou "faz/faça". "toca Chitãozinho e Xororó" e "toca a música depois do sol" continuam um pedido só. Falta validar no PC.
- [x] **Pedido com vários passos: o cérebro (validado no PC em 22/12: todos os passos e o play no Spotify) fazia só o primeiro** (branch `pedido-passos`, 22/12): no PC, "abra o Spotify, toque minha
  playlist favorita, depois abre o YouTube, coloca na Frog TV e abre o Claude" voltou só `abrir_app Spotify` (a IA respondeu "fazendo
  tudo", mas mandou uma ação). Agora `_partes_pedido` corta a frase em partes (antes de cada verbo de pedido depois de vírgula/"e"/
  "depois"/"então"; "Spotify, toque..." vira "toque ... no Spotify") e o pedido ao cérebro leva "Este pedido tem N partes... LISTA,
  nesta ordem: 1) ... 2) ...". `MAX_ACOES_SEGUIDAS` 4 → 6. Em `_executar_varias`, "abrir Spotify" sai da lista quando há
  `tocar_spotify` (ele já abre e dá o play) e a espera entre abrir app/site/Spotify e o passo seguinte subiu para 2 s. Falta validar no PC.
- [ ] **IA do Jarvis "fora do ar" num pedido grande** (branch `cerebro-servidor-firme`, 22/12): o log da função `cerebro` mostrou
  as três falhando no mesmo pedido: Groq 400 "Failed to validate JSON" (o gpt-oss pensa antes e o pensamento come o limite:
  JSON cortado), Gemini 400 "invalid argument" e OpenRouter estourou 12 s. Agora: Groq com `reasoning_effort: low`, folga de
  +1024 tokens e, se o JSON falhar, tenta de novo sem exigir JSON; Gemini tira o `thinkingConfig` e tenta de novo no 400 e a
  conversa sempre começa pelo usuário; OpenRouter espera até 20 s. **Já publicado no Supabase** (22/12, ~03:20). No app,
  `ia_jarvis_cota` volta o cartão para "ok" quando o servidor responde (antes ficava "Fora do ar" até reiniciar). Falta validar no PC.
- [ ] **IA do Jarvis escolhe a IA pelo tipo de pedido** (branch `ia-por-tipo`, 22/12, pedido do dono): o app manda `tipo` para a função
  `cerebro` (`tipo_pedido()` + `_TIPO_PEDIDO` por thread; `tokens >= 1500` = "longo"; pedido com 2+ partes ou mais de 160 letras =
  "pensar"; o resto = "rapido"). No servidor: rapido → Gemini Flash-Lite → Groq → Gemini Flash → OpenRouter; pensar → Groq gpt-oss-120b
  → Gemini Flash → Flash-Lite → OpenRouter; longo → Gemini Flash → Flash-Lite → Groq → OpenRouter (segredo opcional
  `GEMINI_MODELO_FORTE`). O log da função registra quando teve de trocar ("respondeu pelo X depois de: ..."). Motivo: o Groq grátis
  aguenta ~8 mil tokens por minuto e o prompt do Jarvis tem ~4 mil, então pedidos comuns vão para o Gemini Lite. **Servidor já
  publicado** (app antigo sem `tipo` = pensar, igual a antes). Chat/pergunta rápida também manda as partes. Falta validar no PC.
- [ ] **Voz mais rápida e medida de verdade** (branch `voz-rapida`, 22/12): o "gerar voz 4,9 s" do log era enganoso (o valor ficava velho
  quando a frase vinha do cache, e a pré-geração em segundo plano sobrescrevia). Agora o log mostra `voz comecou em X s` (`ESPERA_VOZ`,
  do pedido de fala até o som) e, a cada frase nova da Microsoft, `[voz] Microsoft: 1o pedaco em X s, frase inteira em Y s`
  (`_gerar_edge` usa o `stream()` do edge-tts). `adiantar_voz` começa a gerar a fala enquanto a ação roda (atalhos e cérebro);
  `gerar_voz` não pede a mesma frase duas vezes ao mesmo tempo (`_VOZ_ANDAMENTO`, a segunda espera a primeira e pega do cache).
  `_pre_gerar` também deixa prontas as respostas dos comandos diretos ("Boa. Tocando suas favoritas.", "Fechou. Abrindo." ...,
  5 × 6 frases). A abertura mostra a voz em uso de verdade ("voz: Microsoft pt-BR-FranciscaNeural"), não mais "voz ElevenLabs".
  Próximo passo, se a medição mostrar que o 1º pedaço chega bem antes da frase inteira: tocar enquanto o áudio chega. Falta validar no PC.
- [ ] **Calculadora ao vivo mais firme** (branch `calc-ao-vivo-firme`, 22/12): no PC a conta só aparecia no fim. `conta_ao_vivo`
  agora entende número por extenso inteiro (`extenso_para_digitos`: centenas, mil, milhão), operador pela metade ("dividido",
  "multiplicado"), ignora a última palavra ainda sendo dita e, com a calculadora aberta, palavras soltas ("hum", "para mim").
  Com a calculadora aberta o parcial não desiste depois de 2,5 s; o cartão vazio fica 20 s. Log `[calc] ao vivo: ...` a cada
  mudança. Validados no PC em 22/12: Cérebro simples e diagnóstico do PC. Falta validar a calculadora no PC.
- [ ] **Alarme de prioridade máxima por voz** (branch `alarme-prioridade`, 22/12): qualquer frase com "alarme" ia para o timer comum
  (3 apitos), então "coloca um alarme de prioridade máxima às 15h" nunca ligava o AlarmeMax. Agora `_lembrete_atalho` aceita
  "alarme/despertador" quando há prioridade (`HAB._RE_PRIORIDADE`: prioridade máxima, urgente, sem falta...) e manda para
  `lembrete_criar`/`lembrete_em` com a marca de prioridade; "urgente" ocupa a tela toda. Sem prioridade, "alarme de 5 minutos"
  continua timer. O prompt pede a fala inteira no `lembrete_criar`. Testado sem a ilha; falta validar no PC (apito, Ok, +5 min).
- [ ] **Lembrete de água de verdade** (branch `agua-lembrete`, 22/12): lembrava só quando o dia estava "atrasado" na meta e um erro
  no `_tick_todoist` calava a água (todos os ticks no mesmo try). Agora cada tick tem o próprio try (erro no log a cada 10 min no
  máximo), lembra a cada `agua_lembrete_min` (padrão 60, 0 desliga) das 8h às 22h até bater a meta, com som de gota (`_gota`,
  config `agua_som`). Central > Comportamento > "Ditado, alarmes e água" (Não / 30 min / 1 h / 2 h) e por voz ("me lembra de
  beber água a cada 40 minutos", "para de me lembrar de beber água": `HAB.agua_intervalo`). Falta validar no PC.
- [ ] **Soltar arquivo na conversa** (branch `conversa-arrastar`, 22/12): a `ChatJanela` não chamava `setAcceptDrops(True)`, então
  soltar não fazia nada. Agora aceita (o campo não engole o arquivo), borda verde tracejada ao arrastar e etiqueta do arquivo com
  "x" (`_tirar_arquivo`); texto/link arrastado vai para o campo. Falta validar no PC.
- [ ] **Alarme de prioridade máxima no modelo do cartão da pesquisa** (branch `alarme-visual`, 22/12, pedido do dono com print):
  fundo da ilha, faixa vermelha com a sirene, "PRIORIDADE MÁXIMA · hora", tarefa em destaque, rodapé "apitando até você
  clicar" + "+5 min" e "Ok" (cor de destaque) (`AlarmeMax._pintar_cartao_ilha`). O alarme em si já foi testado pelo dono (apitou). Falta aprovar o visual no PC.
- [ ] **Baixar vídeo por link** (branch `baixar-video`, 22/12, rascunho aprovado): `jarvis_video.py` (achar_link, informacoes,
  baixar) usa o `yt-dlp.exe` oficial baixado sozinho para `<Jarvis>/ferramentas` na 1ª vez (sem ffmpeg: formato mp4 já junto, ou
  m4a). Link colado na conversa → cartão `video` na ilha (`_aviso_video`: miniatura, título, plataforma · duração, Baixar vídeo /
  Só o áudio, barra de progresso, Abrir / Mostrar na pasta, erro com Tentar de novo). "baixa esse vídeo <link>" ou "só o áudio
  <link>" já baixa. Vai para Downloads. Não testado com download real (YouTube bloqueado no ambiente do Claude); falta no PC.
- Bateria do fone Redragon H510 Pro e do teclado K616 Fizz Pro no 2.4 GHz: descartado em 22/12 (o receptor não manda a bateria);
  pelo Bluetooth o Windows já informa e o Jarvis já mostra.
- [ ] **Vídeo do YouTube, água com horário e cartões com botões** (branch `video-youtube-agua-janela`, 22/12): no PC o TikTok baixou,
  mas o YouTube falhou (o YouTube exige um interpretador de JavaScript desde o fim de 2025). Agora, se o YouTube recusar, o
  `jarvis_video` baixa o `deno.exe` oficial para `ferramentas/` e tenta de novo com `--js-runtimes deno:...`; o erro completo do
  yt-dlp vai para o log ("[video] yt-dlp disse:"). "Lembre-me de tomar água das 8 às 20" virava timer de 20 h: agora liga o
  lembrete de água com a faixa (`agua_inicio`/`agua_fim`, padrão 8 e 22). "Mostrar na pasta" abria a ilha: `_cc_interativo`
  agora vale para cartões com botões (vídeo, calculadora, pesquisa, `botoes`), então passar o mouse não expande o painel.
  Falta validar no PC.
- [ ] **Tradução sem o "Ouvir"** (branch `tradutor-sem-ouvir`, 22/12, pedido do dono): o botão "Ouvir" chamava `falar()`, que segura a
  voz do Jarvis até o fim da leitura, e a escuta parecia travar. O botão está escondido (`b_ouvir.hide()`). A versão que lê à parte
  com voz nativa e botão "■ Parar" (`ler_em_idioma`, `parar_leitura`) ficou no branch `tradutor-ler-sem-travar`, fora da main,
  para quando o dono quiser a leitura de volta. Falta validar no PC.
- [ ] **"Procurar atualização" travava a tela** (branch `att-sem-travar`, 22/12): `_procurar_agora` (clique do botão, na thread da
  interface) chamava `jv.falar("Procurando atualização.")` direto, e o `falar` gera e toca a voz (e espera o `_FALA_LOCK`), congelando
  a ilha e a Central por segundos. Agora essa fala vai dentro da thread da busca. Falta validar no PC.
- [ ] **Botões do lembrete de água na ilha** (branch `agua-botoes-ilha`, 22/12, rascunho aprovado): na página de hidratação
  (`_pagina_habitos`), abaixo do "+250 ml / +500 / Desfazer", "LEMBRAR DE BEBER ÁGUA" com a faixa de horário e os chips
  Não / 30 min / 1 h / 2 h (`HAB.agua_intervalo`, o mesmo `agua_lembrete_min` da Central e da voz). Falta validar no PC.
- [ ] **Alarme de urgência** (branch `alarme-urgencia`, 24/12): "urgência" não estava em `HAB._RE_PRIORIDADE`, então "criar alarme de
  urgência para daqui uma hora" virava timer comum. Agora entra; "de urgência/com prioridade máxima" sai do rótulo e volta padronizado.
  "Eu não pedi timer, quero lembrete de X" (até 3 min depois do timer) apaga esse timer e cria o alarme com o tempo que faltava
  (`_ULTIMO_TIMER`, `_timer_recente_vira_lembrete`). Testado sem a ilha; falta validar no PC.
- [ ] **Conversa abre compacta** (branch `chat-compacto`, 24/12, rascunho aprovado): a `ChatJanela` abre só com a caixa e mostra só a
  última troca desde que abriu (`aberto_em`, `todas` x `msgs`); o botão de setas ao lado do X (`_alternar_expandido`) mostra o
  histórico inteiro. Toda abertura volta ao compacto. Falta validar no PC.
- [ ] **IA vê imagens e PDF sem texto** (branch `ia-ve-imagens`, 24/12): PDF com letras em contorno (manual de marca) ou escaneado vira
  páginas JPEG (`paginas_pdf_imagens`, pypdfium2 instalado sozinho, até 12 páginas) e vai como `images` para a IA. Com imagem, só
  IA do Jarvis / Gemini / ChatGPT são tentadas (`_tem_imagens`). A função `cerebro` nova (tipo "imagem" → Gemini com `inline_data`)
  **foi publicada no Supabase em 24/12** pelo painel.
  Falta validar no PC.
- [ ] **PDF vira imagem sem o Pillow** (branch `pdf-sem-pillow`, 24/12): no PC deu `No module named 'PIL'` e o PDF voltava
  "não consegui abrir as páginas". `paginas_pdf_imagens` agora renderiza em BGRA pelo pypdfium2 e grava o JPEG pelo Qt
  (`_jpeg_b64_qt`). Testado aqui sem o Pillow: 12 páginas em 1,4 s. Falta validar no PC.
- [ ] **Prévia do arquivo na conversa** (branch `chat-anexo-previa`, 24/12, rascunho aprovado): antes de enviar, o cartão do arquivo
  (miniatura da 1ª página ou da imagem, nome, "PDF · N páginas · tamanho", x para tirar) fica dentro da caixa, acima do campo
  (`_anexo_pendente`, `_desenhar_anexo`); a etiqueta pequena de baixo saiu. Ao enviar, `registrar_chat` grava `arquivo` na
  1ª mensagem (`_ANEXO_MOSTRADO`) e o cartão aparece embaixo da sua mensagem; clicar abre o arquivo. Falta validar no PC.

### Incidente de 24/12 (Lume) e conserto (25/12, Claude)

- O commit `6674892` ("Ponte Lume opcional", Lume, 24/12 17:47) foi feito sobre uma cópia **antiga** de `jarvis_voz.py` e
  `jarvis_central.py` (versões de 21/12 à noite, `0ee0c7e`/`2573bfc`). Ao subir, apagou tudo de 22 a 24/12 nesses dois arquivos:
  IA do Jarvis sem chave, microfone sem crash (espera crescente), alarme de urgência, água, vídeo, PDF como imagem, prévia do
  arquivo, Central nova etc. Com o microfone voltando a reabrir a cada 25 s, o Jarvis caiu com `-1073740940` (0xC0000374) em 25/12.
- Conserto (branch `conserta-lume`): os dois arquivos voltaram à versão de `d8fc1fc` (a última antes do estrago) e as mudanças
  reais da Lume foram reaplicadas por cima: `jarvis_ponte.py`, `_ponte_enfileirar` (tarefa, nota, lembrete, ata) e o
  cartão "Lume (ponte)" nas Conexões (Ligar/Desligar). As mudanças dela na ilha e nos painéis (robô do KV, Início novo,
  tema claro, ícones) não foram mexidas.
- **Regra para as duas IAs:** antes de commitar, `git pull` e confira o `git diff --stat`. Um arquivo com milhares de linhas
  a menos é sinal de cópia velha: pare e avise o dono.
- [ ] **Ilha menor, letras legíveis e Limpar no WhatsApp** (branch `ilha-menor`, 26/12, rascunho aprovado): a ilha em repouso
  voltou a `SUTIL_H` 34 (a arte da Lume de 24/12 tinha 44), robô 22, hora `_HORA_PT` 12,5 e data `_DATA_PT` 7,5. O Tamanho
  (`escala`) vai de 80% a 160%; abaixo de 100% as letras encolhem só metade (`escala_texto`, `_ESC_TXT` em `fonte()`).
  Início > WhatsApp: "Limpar" no cabeçalho (`jarvis_whatsapp.limpar_caixa()`) e a conversa respondida pelo Jarvis sai
  sozinha (`_enviar_thread` → `limpar_caixa(contato)`). Falta validar no PC.
- [ ] **Letras legíveis com a ilha em 80%** (branch `letras-ilha-80`, 26/12, rascunho aprovado): `Ilha.esc_base` é o Tamanho escolhido e
  `Ilha.esc` virou a escala em uso: recolhida = `esc_base`; painel aberto nunca abaixo de `PAINEL_ESC_MIN` (90%), acompanhando a altura
  para não dar salto. Na ilha recolhida a letra não encolhe (`escala_texto(..., inteira=True)`) e a pílula alarga. A partir de 100% nada
  muda. A Central agora também para em 80%. Para mostrar o Tamanho, leia `esc_base`, não `esc`. Falta validar no PC.
- [ ] **Origem do compromisso no "A seguir"** (branch `icone-agenda`, 26/12, pedido do dono, rascunho aprovado): no Início, o próximo
  compromisso mostra o ícone do Google Agenda, o título e "Google Agenda · horário" embaixo (`_icone_google_agenda`). O ícone só aparece
  quando o evento veio do Google (`jarvis_voz.AGENDA_GOOGLE`: login ou iCal do Google); de outra agenda, só "Agenda". Falta validar no PC.
- [ ] **Todas as páginas no tamanho do Início** (branch `paginas-como-inicio`, 26/12, rascunho aprovado): `_alvo` usa `_tamanho_inicio`
  para qualquer página; `_painel` desenha as outras páginas no quadro do Início (sem a fileira de ícones de cima) e o que
  não cabe rola dentro (`_pg_rolagem`, altura por página em `_ALTURA_PAGINA`, padrão 404; só os cliques visíveis valem).
  Barra flutuante: página atual destacada com o nome + vizinhas da ordem de Páginas da ilha + WhatsApp fixo. Roda do mouse
  no painel (`_roda_paginas`): rola o conteúdo e, na ponta (pausa de 0,45 s), passa para a próxima/anterior. O pino e o
  sair do topo antigo não aparecem mais. Falta validar no PC.
- [ ] **Páginas deslizam na horizontal** (branch `paginas-deslizar`, 26/12, rascunho aprovado; substitui a rolagem para baixo de
  `paginas-como-inicio`): roda do mouse ou deslize de dois dedos no painel (`_roda_paginas`, junta os pedaços do touchpad, uma
  troca por vez) e clique na barra (`_ir_para`) trocam de página deslizando em 0,42 s (`_DUR_TROCA`, saída rápida e chegada
  suave, a que sai some). Página comprida vira 2 ou 3 telas lado a lado (`_n_telas`, `_desenhar_tela`, pontinhos embaixo).
  Página que já cabe: `_ALTURA_PAGINA` = 0. Falta validar no PC (fluidez).
- [ ] **Sistema numa tela** (branch `sistema-compacto`, 26/12, rascunho aprovado): `jarvis_paineis.pagina_sistema` com 6 métricas
  numa fileira (`_metrica_compacta`), "Mais usam memória" em lista e o cartão "Otimizar memória" clicável ao lado. Falta validar no PC.
- [ ] **Uma tela por pagina + faixa fixa** (branch `paginas-uma-tela`, 26/12, junta o `topo-fixo`): as paginas antigas viravam 2 "telas"
  lado a lado que pareciam duplicadas. Agora toda pagina cabe numa tela so (`_ALTURA_PAGINA = {}`), embaixo da faixa fixa
  (hora, Wi-Fi, volume, lua, sino, engrenagem; `topo_inicio`, `TOPO_FIXO_H`). Refeitas para caber: Foco (compacto), Copiados e
  Rotinas, Dispositivos, Timers e Saida de audio em colunas, com "+N" quando nao cabe; Robo em duas colunas; Aparencia em duas
  colunas; Ilha com "Restaurar padrao" ao lado; Ajustes virou 8 atalhos para a Central (`_AJ_ATALHOS`; o antigo ficou em
  `_pagina_ajustes_antiga`). Na Conversa a roda rola as mensagens (deslize de lado troca de pagina). Clique no cartao da musica
  abre o Inicio (antes ia para a Letra). Renderizado fora da tela; falta validar no PC.
- [ ] **Modo claro legivel e barra flutuante em todas as paginas** (branch `claro-e-barra`, 26/12): as paginas antigas foram feitas para
  o fundo escuro (texto branco fixo). No modo claro, `_desenhar_tela` passa um `_PintorClaro` que troca texto claro por escuro e
  veus brancos por pretos; cores de destaque ficam; texto branco em botao escuro fica (`_escuro`). SVG usa `_qp`/`_cor_icone`.
  O painel separado da barra flutuante (respiro transparente) agora vale para todas as paginas, nao so o Inicio; o volume da
  faixa fixa responde em qualquer pagina. Renderizado fora da tela; falta validar no PC.
- [ ] **Paginas dao a volta** (branch `paginas-volta`, 26/12, pedido do dono): no `_roda_paginas`, depois da ultima pagina (Robo) a roda
  volta para o Inicio, e antes do Inicio vem a ultima. Falta validar no PC.
- [ ] **Página Atalhos sai da ilha** (branch `sem-pagina-atalhos`, 26/12, pedido do dono): `_menu` deixa de fora "atalhos" (como "chat"); os
  atalhos continuam em Central > Atalhos e no cartão "Atalhos" da página Ajustes. Falta validar no PC.
- [ ] **Instalador 1.0.31** (branch `instalador-1.0.31`, publicado em 26/12, autorizado pelo dono para a viagem, só consertos): `requirements.txt` com
  versões fixas (em 5 dias o kokoro-onnx e o edge-tts já tinham mudado sozinhos); a etapa `-SoBase` usa as mesmas versões; `pypdfium2`
  já vem instalado e `_instalar_pacote` usa o `uv.exe` da pasta (PC novo não tem uv nem pip). Para atualizar uma biblioteca, troque a
  versão e rode o teste do branch `teste-instalador-limpo` (não publica). Falta validar no PC.
- [ ] **Atualizador troca todos ou nenhum** (branch `atualizador-tudo-ou-nada`, 26/12): se o Windows bloqueasse um arquivo na troca, o
  Jarvis ficava com parte nova e parte velha e mesmo assim marcava a versão como instalada. Agora `_trocar_tudo` prepara tudo ao
  lado, troca e, se um falhar, devolve os outros e não grava a versão (tenta de novo na próxima). `python jarvis_atualizar.py
  --autoteste` simula arquivo em uso e queda de internet. O atualizador não atualiza a si mesmo: só chega aos PCs com um
  instalador novo. Falta validar no PC.
- [ ] **Certificado pelo Windows e IA sem chave no primeiro uso** (branch `instalador-1.0.32`, 28/12): num PC novo a etapa do cérebro pedia
  chave e o Groq dava "Confira a internet (CERTIFICATE_VERIFY_FAILED)". (1) As telas do `jarvis_setup` são montadas antes do login, então quem
  entrava na conta ali nunca via a IA do Jarvis; agora `_ir(CEREBRO)` remonta a tela (`_refazer_cerebro`) quando o login muda. (2) `jarvis_rede.py`
  (truststore) faz todo o app conferir certificados pelo Windows, com a conferência ligada; **importe-o antes de usar a rede** em qualquer
  arquivo que rode sozinho. `erro_certificado`/`aviso_certificado` dão a mensagem certa. Falta validar no PC.
- [ ] **Erro não fecha mais o Jarvis** (branch `ilha-nao-fecha`, 1.0.33, 28/12): no PC de um cliente o Jarvis fechava depois de um pedido, sem
  mensagem. `jarvis_ilha.iniciar` rodava o `main()` com `finally: _sair_limpo()` (`os._exit(0)`), então qualquer erro na escuta fechava tudo com
  código 0 e nada no log. Agora cada pedido tem o próprio try, `falar` nunca derruba a escuta, o Whisper tenta de novo se não carregar, e
  erro fora disso só avisa na ilha. "Tchau"/"sair" só fecham com o nome. `jarvis_silencioso.cmd` guarda `jarvis_log_anterior.txt`. A causa
  exata naquele PC não foi confirmada (falta o log). Teste com microfone simulado: ramo `teste-abertura` (não publica). Falta validar no PC.
- [ ] **PC do cliente, 28/12** (na main; voz e pedidos confirmados lá pelo dono):
  - `erros-claros` (`ac37e90`): foco dava "Deu erro ao executar: 'foco'" porque hábitos, timers, rotinas e agenda só ligavam depois de a voz
    carregar. Agora `_ligar_servicos()` roda antes; `_erro_claro` troca o texto técnico (fica só no log); `_abrir_atalho` abre programas do menu
    Iniciar sem PowerShell.
  - `voz-endereco-nosso` (`5239df5`): o Hugging Face recusava o modelo de voz (429). `modelo_whisper()` baixa do release `modelos-de-voz` deste
    repositório (pré-lançamento, **não apagar**), confere o sha256 e continua download interrompido; o Hugging Face virou reserva.
  - `cidade-do-usuario` (`a3720df`): sem cidade fixa. Central > Comportamento > "Sua cidade" ou "minha cidade é X, UF" (`definir_cidade`,
    `cidade_local`). Sem cidade, o Jarvis pergunta em vez de inventar.
  - `microfone-e-cidade`: Central > Voz > "Microfone" (lista, nível ao vivo, troca na hora: `definir_microfone`, `Ouvinte._trocar_agora`). O ditado e
    a reunião usam o mesmo microfone. `listar_audio`/`trocar_audio_id` falam direto com o Windows (pycaw), sem o módulo AudioDeviceCmdlets.
    Testado num Windows com áudio virtual (ramo `teste-abertura`); falta validar no PC com dois microfones.
  - `cidade-lista`: em "Sua cidade" a pessoa digita e escolhe numa lista. `jarvis_cidades.py` tem os 5.570 municípios com a posição (MIT, sem internet) e aceita
    qualquer jeito de escrever, inclusive com erro (`buscar`, `exata`; `--autoteste`). A voz usa a mesma lista; outros países vão pelo Open-Meteo.
  - `clima-chuva`: a chance de chuva era a do dia inteiro, com a madrugada que já passou (91% às 16h49, pico à 1h). `chuva_que_vem` usa as horas que faltam,
    diz a hora do pico e só fala do guarda-chuva se for das 7h às 23h; o cartão mostra "CHUVA 17H". A fonte continua o Open-Meteo. Falta validar no PC.
  - `atalho-falar`: Ctrl+Alt+O (de "ouvir") abre a escuta na hora, sem dizer "Jarvis" (`ouvir_agora`, `FALAR_ATE`, 15 s; também na bandeja). Corta a fala em
    andamento, desliga o mudo e joga fora o que o microfone pegou antes. Ctrl+Alt+J continua abrindo a conversa. O Ctrl+Alt+Espaço não voltou porque
    o dono já tinha tirado ele na 1.0.25. Falta validar no PC.
  - `deezer`: "toca X no Deezer" (música, artista, álbum, playlist, favoritas, Flow). A API do Deezer não aceita apps novos, então `jarvis_deezer.py` abre a busca do
    programa (`deezer://`) e aperta o Tocar pela acessibilidade do Windows, num processo à parte. O Deezer só mostra os botões se abrir com
    `--force-renderer-accessibility`: se já estava aberto sem isso, o Jarvis pergunta antes de fechar e reabrir. Sem senha, cookie nem chave. Sem o Spotify
    conectado e com o Deezer instalado, "toca X" vai para o Deezer. Testado até a tela de login e, na versão web (mesma tela), até apertar o Tocar;
    **o som com conta de verdade, as favoritas e o Flow faltam validar no PC**. O log mostra "[deezer]" quando não acha o botão.
  - Clima do Google: a Weather API exige conta de cobrança (cartão). O dono decidiu em 28/12 ficar no Open-Meteo por enquanto.
  - `instalador-1.0.34`: instalador com tudo acima. O atualizador insiste até 3 vezes quando o GitHub responde 503/429 (só chega com instalador novo) e, sem placa
    NVIDIA (`_tem_nvidia`), a voz escolhe o modelo antes de baixar (o PC fraco não baixa mais o "small" à toa).
  - `que-horas`: em PC simples o modelo de voz leve escreve "que aora são"; `_resposta_hora` agora aceita, em vez de mandar para o cérebro.
  - `tirinha` (30/12, pedido do Heitor com prints do Nusa, **na main com o OK dele**): com uma janela maximizada na frente, a ilha vira uma
    tirinha de 92x6 na borda de cima (`_na_tirinha`, `jarvis_barra.janela_maximizada_na_frente`, olhado a cada 0,3 s). Só aparece quando o Jarvis é chamado (voz, atalho ou
    clique na tirinha; passar o mouse não abre). Timer, agenda, água e alarme ainda aparecem; prévia do WhatsApp, notificação, troca de música, Bluetooth e aviso de memória não. Config `ilha_tirinha` (padrão ligado; `"sempre"` recolhe até na área de trabalho), chave em Central > Comportamento > Ilha e tela. Falta validar no PC.
  - `boleto-whatsapp` (31/12, pedido do cliente, **ramo separado, espera o OK do Heitor**): "manda o boleto da Maria" acha um PDF que já existe na pasta (`boletos_pasta`) ou num anexo do
    Gmail (`jarvis_boleto.py`, `--autoteste`), pergunta qual e o número (guardado em `contatos_whatsapp` só depois de enviar) e manda pelo WhatsApp do computador com o ok. `_enviar_arquivo`
    confere na tela a conversa e o arquivo antes do Enter; sem conferir, não envia. Não cria boleto. Testado num Windows com imitação do WhatsApp; falta validar com o WhatsApp e o Gmail reais.

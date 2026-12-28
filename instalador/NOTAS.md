## Novidades da 1.0.34

- **Falar por atalho:** Ctrl+Alt+O faz o Jarvis ouvir na hora, sem dizer "Jarvis". O Ctrl+Alt+J continua abrindo a conversa.
- **Deezer:** "toca Rebirth do Angra no Deezer". Usa o programa do Deezer, com a conta que já está logada nele.
- **Clima da sua cidade:** escolha numa lista em Central › Comportamento. A chance de chuva agora conta só as próximas horas e diz o horário.
- **Escolha do microfone:** em Central › Voz, com o nível ao vivo.
- **Voz que baixa em qualquer internet:** o reconhecimento de fala vem do endereço do próprio Jarvis. Em PC mais simples, já baixa direto a versão leve.
- **Atualização mais insistente:** se o GitHub estiver cheio por um instante, o Jarvis tenta de novo.
- **Modo foco, timers e abrir programas** funcionam mesmo enquanto a voz ainda está sendo preparada.

## Da 1.0.33

- **O Jarvis não fecha mais por causa de um erro:** antes, qualquer erro num pedido por voz, ou ao preparar o reconhecimento de fala, fechava tudo sem aviso. Agora ele avisa e continua aberto.
- **"Tchau" só fecha com o nome:** "Jarvis, tchau". Um "tchau" solto na conversa não fecha mais o Jarvis.
- **Registro guardado:** ao abrir de novo, o registro da vez anterior fica em `jarvis_log_anterior.txt`.

## Da 1.0.32

- **IA sem chave já no primeiro uso:** quem entra na conta durante a instalação vê "Sua IA já está pronta". Antes, a tela pedia uma chave sem precisar.
- **Conexão segura conferida pelo Windows:** o Jarvis passa a aceitar os mesmos certificados que o navegador aceita, inclusive com antivírus que inspeciona a internet. Site falso continua recusado.
- **Aviso certo:** quando o problema é o certificado, a mensagem não fala mais em "Confira a internet".

## Da 1.0.31

- **Instalação sempre igual:** o instalador baixa versões fixas das bibliotecas, as mesmas que passaram no teste automático. Antes, cada instalação pegava as mais novas do dia.
- **Atualização mais segura:** se o Windows bloquear um arquivo no meio da atualização, o Jarvis volta tudo como estava e tenta de novo na próxima vez.
- **Leitura de PDF escaneado em PC novo:** o leitor já vem na instalação.
- **E-mail:** corrigido o envio de respostas pelo login do Google. Em Central › Conexões, o Gmail e o Google Agenda agora têm um cartão cada.
- **Letras legíveis com a ilha em 80%** e origem do compromisso no "A seguir".

## Da 1.0.28

- **O robozinho voltou às telas grandes:** cartão de boas-vindas da Central e tela de primeiro uso, como era antes. O quadradinho fica só na ilha, onde o espaço é pequeno.

## Da 1.0.26

- **Versão certa em Aplicativos instalados:** as atualizações automáticas não mudavam o número que o Windows mostra na lista de desinstalar (ficava em 1.0.18). Agora o Jarvis acerta esse número sempre que abre.

## Da 1.0.25

- **Pergunta rápida agora é Ctrl+Alt+J:** aperte, escreva e dê Enter; a resposta aparece escrita na ilha. O Ctrl+Alt+Espaço deixou de funcionar, e o painel da ilha abre só com um clique.

## Da 1.0.24

- **O ícone do app voltou a ser o robô:** atalho, barra de tarefas e instalador ficam com o ícone de sempre. O quadradinho continua na Central, na tela de primeiro uso e na ilha.

## Da 1.0.23

- **Mascote novo:** o robô antigo saiu do cartão de boas-vindas da Central e da tela de primeiro uso. No lugar dele está o quadradinho com dois olhos. O robô antigo ainda pode ser escolhido em Robô › Estilo.
- **Confirmação do lembrete com o visual da ilha:** o alerta "Você já realizou a tarefa?" agora tem o fundo escuro da ilha, e só a sirene fica em vermelho.

## Da 1.0.22

- **Confirmação dos lembretes diários:** 5 minutos depois do horário de um lembrete que se repete (por exemplo, "tomar o remédio todo dia às 10h"), aparece um alerta vermelho com uma sirene perguntando "Você já realizou a tarefa?". Clique em "Sim, realizei a tarefa" para marcar como feita (no Todoist também) ou em "Adiar alarme 5 min" para ser lembrado de novo. Por voz também vale: "sim", "já fiz", "realizei". Lembretes de uma vez só não pedem confirmação.

## Da 1.0.21

- **Mascote novo também no painel:** o quadradinho do Kobi, com uma aura na sua cor, aparece no Início, na aba Robô e no cabeçalho. O robô antigo continua em Robô › Estilo › "Robô clássico".
- **Ícones de verdade nos atalhos rápidos:** Chrome, Photoshop, Spotify e qualquer app do menu Iniciar mostram o próprio ícone, não mais uma letra.
- **Arraste as páginas na própria ilha:** segure um ícone da barra do painel e solte onde quiser. Com o botão direito num ícone dá para ocultar a página, mostrar as ocultas ou voltar à ordem padrão.

## Da 1.0.20

- **Diagnóstico do PC por voz:** diga "faz um diagnóstico do PC", "como está o PC" ou "o PC tá lento". O Jarvis lê memória, processador, disco e placa de vídeo, fala o resumo e mostra um cartão com "Ver sistema" e "Otimizar".
- **O mascote voltou a ter as 13 expressões** (feliz, apaixonado, piscadinha, bocejo, tonto, comemorando, surpreso, irritado, dormindo, triste, desconfiado, envergonhado e pensativo) e agora segue a cor que você escolheu.
- **Pomodoro com o ciclo visível, mesmo com música:** a ilha mostra Foco ou Pausa, as 4 bolinhas do ciclo, o anel e o tempo. A letra da música não esconde mais o foco.
- **Ilha expandida no modelo do Kobi:** passe o mouse na ilha e aparece o cartão da música (ou o relógio, se nada estiver tocando). Clique para abrir o painel completo.
- **Pergunta rápida:** aperte Ctrl+Alt+Espaço (Ctrl+Alt+J a partir da 1.0.25), escreva e dê Enter. A resposta aparece escrita na ilha, sem voz.
- **Páginas da ilha do seu jeito:** em Ajustes › Páginas da ilha, mude a ordem com as setas e esconda as que não usa.

## Da 1.0.19

- **Todoist em um clique:** clique em "Conectar com Todoist", entre como você já entra no Todoist (pode ser com "Continuar com Google") e clique em Permitir. Sem copiar token. O Jarvis renova o acesso sozinho.
- **Ilha igual à do Kobi:** o mascote virou um quadradinho branco com dois olhos. A linha recolhida ficou fina, com ponto ciano, capa, equalizador, título e artista.
- **Modo escuta novo:** barra mais larga com contorno lilás, pontinhos que pulam com a sua voz e três botões (cancelar, abrir a conversa e fechar). O X agora funciona.
- **Som ao executar um comando:** duas notas curtas e suaves, sem cortar a voz do Jarvis.
- **Procurar atualização:** no botão direito da ilha, no ícone perto do relógio, em Ajustes ou por voz ("procura atualização"). O Jarvis avisa se já está na versão mais nova ou se baixou uma nova. O menu mostra o número da versão (1.0.19).

## Da 1.0.18

- **Ilha nova, no estilo do Kobi:** recolhida ela fica numa linha só, mais alta e com mais espaço. Com música, mostra a capa, o equalizador, o **título** e o artista.
- **A ilha mostra que entendeu:** quando você termina de falar um comando, uma luz na cor de destaque atravessa a ilha e ela estica um pouquinho.
- **Respostas em cartão:** "que horas são?" ou "que dia é hoje?" responde na hora e mostra um relógio com o dia e a data. Ao trocar, pausar ou tocar música, aparece um cartão com a capa grande, o título, o artista e a barra de progresso.

## Da 1.0.17

- **Cérebro "Automático grátis":** o Jarvis usa o Groq e, se ele chegar no limite ou falhar, passa sozinho para o Gemini. É o recomendado no primeiro uso; basta colar a chave (o Jarvis reconhece de quem ela é). O cérebro local (Gemma) continua disponível, mas não é mais recomendado.
- **Entende melhor a sua voz:** novo reconhecimento Parakeet, mais rápido e preciso em comandos curtos. Ele é baixado na primeira vez (~490 MB) e, se algo der errado, o Jarvis segue com o Whisper. Com a chave do Groq, só o seu pedido (depois do nome) vai para a nuvem; o nome é sempre reconhecido no seu PC.
- **Dê outro nome ao assistente:** em Configurações › Cérebro, troque "Jarvis" pelo nome que quiser. Ele atende por "ei/oi + nome" e tolera um pequeno erro de pronúncia.
- **Configurações › Cérebro de cara nova:** duas colunas, "Quem responde" e "Quem entende sua voz". E agora dá para buscar qualquer ajuste com **Ctrl+K**.
- **Ilha mais macia:** ao abrir ela passa um pouquinho do tamanho e volta, ao fechar não quica, e o conteúdo entra suave.
- **Board de referências por voz:** "monta um board da pasta X" abre no navegador um mural com as imagens da pasta (nada é alterado nela).
- O cérebro local agora fica dentro da pasta do Jarvis: sem instalar o Ollama no Windows, sem ícone na bandeja e sem iniciar com o PC. Ele só liga quando é usado, e desinstalar o Jarvis apaga tudo.

## Da 1.0.16

- **O Jarvis tem nome próprio no Gerenciador de Tarefas:** aparece como "Jarvis", com o ícone do robô, num processo só (antes eram dois "Python"). Ele fica em "Processos em segundo plano", porque a ilha não tem botão na barra de tarefas.
- **Capa da música maior e nítida** na ilha recolhida: quase da altura da ilha, com cantos arredondados.
- **WhatsApp com a foto do contato:** com o WhatsApp conectado pelo WAHA, o card de envio mostra a foto de perfil de quem vai receber.
- **Mensagem para você mesmo:** "manda mensagem pra mim dizendo...", "me manda uma mensagem com o lembrete de..." vai para a sua conversa "Você" no WhatsApp (pelo WAHA). Se você não disser o texto, o Jarvis pergunta o que escrever.
- WhatsApp por voz mais esperto: entende quando o reconhecimento escreve "enviu" ou "envio", e "mensagem com o lembrete de..." não vira mais um lembrete do Jarvis.

## Da 1.0.15

- **Rotinas novas, no estilo da Alexa:** em Configurações › Rotinas, escolha **Quando** (uma frase sua, como "Jarvis, cheguei", um horário com os dias da semana, ou ao ligar o PC) e o que **o Jarvis vai** fazer, numa grade de 16 ações prontas (bom dia completo, clima, agenda, tarefas, música, volume de um programa, abrir app ou site, foco, WhatsApp, esperar...).
- **Rotinas na sua conta:** entre com a mesma conta em outro computador e suas rotinas aparecem lá.
- **WhatsApp em rotina com confirmação:** o Jarvis pergunta antes de enviar, diz se a mensagem foi enviada e, se você cancelar, avisa "rotina interrompida".
- **Calculadora e câmbio por voz:** "quanto é 100 dólares em reais", "quanto tá o euro", "23 vezes 47", "15% de 200". Cotação em tempo real (dólar, euro, libra, iene, peso argentino, bitcoin).
- **Aviso antes dos compromissos:** 10 minutos antes de cada compromisso da agenda, o Jarvis avisa por voz e na ilha.
- Menos memória (cerca de 500 MB a menos em PCs com muitos núcleos), ícone do Jarvis na barra de tarefas, capa da música sem achatar, e fechar o Jarvis não mostra mais aviso de erro à toa.
- Instalador: não trava mais em "Preparando seu espaço" quando o Ollama já está instalado e desligado.

## Da 1.0.14

- **Conectar com Google:** um clique e o Google pergunta se o Jarvis pode ver a sua agenda e os seus e-mails. Sem copiar endereço iCal nem criar senha de app. Quem entra com o Google já recebe essa tela logo depois do login. Em "Suas ferramentas", a Agenda e o Gmail viraram um cartão só. A agenda é só leitura, lê todas as agendas marcadas na sua lista, e o acesso fica guardado só no seu PC.
- Enquanto o Google analisa o app, ele mostra o aviso "O Google não verificou este app". Clique em **Continuar**.

## Da 1.0.13

- **WhatsApp pelo WAHA (em teste):** em "Suas ferramentas" (primeiro uso) ou em Ajustes › WhatsApp, o Jarvis instala o Docker e conecta o seu WhatsApp pelo código QR. As mensagens saem sem abrir o WhatsApp nem mexer no teclado, e o card mostra o nome real do contato antes de enviar. Ocupa cerca de 3 GB; na primeira vez o Windows pede permissão de administrador e pode ser preciso reiniciar o PC (depois o Jarvis continua sozinho). O Docker é grátis para uso pessoal e para empresas com menos de 250 pessoas.
- WhatsApp mais seguro: o "sim" por voz só vale como resposta curta ("sim", "pode mandar"), e uma frase solta da conversa ao lado não confirma mais o envio. Com o WAHA conectado, se o contato não for achado, o Jarvis avisa em vez de abrir o primeiro resultado da busca.
- Perguntas saem direto para a pessoa: "pergunta pra Júlia se ela vem hoje" vira "Você vem hoje?".

## Da 1.0.12

- Correção: com o Controle Inteligente de Aplicativos do Windows 11 ligado, a ilha não abria depois da instalação.
- Cérebro obrigatório: a chave da IA é testada na hora (com link para a chave grátis do Gemini), e o cérebro local só conclui quando o Ollama e o Gemma estão instalados.

## Como instalar

1. Baixe o **JarvisSetup-(versão).exe** aqui embaixo, em *Assets*.
2. Abra o arquivo. Se o Windows mostrar "O Windows protegeu o seu computador", clique em **Mais informações** e depois em **Executar assim mesmo** (o instalador ainda não tem assinatura digital paga).
3. Escolha as opções (atalho, abrir com o Windows, cérebro local) e clique em **Instalar**.
4. A janela verde **Preparando o Jarvis** baixa o Python e as bibliotecas só para o Jarvis (3 a 10 minutos, precisa de internet). Se a conexão cair, ela tenta de novo sozinha; se não der, aparece o botão **Tentar de novo**.
5. O Jarvis abre com a tela de boas-vindas: entre ou crie sua conta (e-mail com código, Google ou GitHub) e escolha sua rotina, as ferramentas e a voz. Por último, conecte o cérebro: cole a chave de uma IA (a do Gemini é grátis) ou escolha o cérebro local.

Não precisa de administrador. A conta guarda só nome, e-mail, nascimento e CPF; conversas, notas e configurações ficam no seu PC. Tudo fica em `%LOCALAPPDATA%\Programs\Jarvis`, e as atualizações chegam sozinhas ao abrir.

**Desinstalar:** Configurações do Windows › Aplicativos › Jarvis › Desinstalar.

**Tinha a versão antiga (pasta Documentos\jarvis-voz)?** Não precisa fazer nada: o instalador encontra e pergunta se você quer trazer suas configurações. A versão antiga vai para a Lixeira.

`Limpar_instalacao_antiga.cmd` (+ `.ps1`, na mesma pasta): só para quem quer apagar TUDO antes, inclusive Python, Ollama e modelos. Pede confirmação e manda para a Lixeira.

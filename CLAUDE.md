# Jarvis — contexto do projeto

Jarvis é um assistente de desktop para **Windows** que vive numa "ilha" no topo da tela (estilo notch / Dynamic Island). Ele é controlado por voz e por atalhos, e age sobre o PC e os apps do usuário.

Responda sempre em **português do Brasil**. O usuário é designer: explique em linguagem simples e sem jargão desnecessário.

## Documentos de referência (claude.ai)

- Jarvis x Kobi — comparação e cronograma: https://claude.ai/artifact/AD8EGBvXbnA7RdvEb7UTjJ
- Jarvis x Nusa — comparativo e cronograma: https://claude.ai/artifact/9PF9NUWFANi5eWAXH3EDuw

Esses documentos guardam o cronograma oficial. Quando um item for concluído e validado no PC, atualize o documento correspondente.

## O que o Jarvis já tem

- **Voz:** chamar por "Jarvis" (Whisper local), ditado em qualquer app (Ctrl + Win), microfone aberto por 20 s depois das boas-vindas.
- **Cérebro (IA):** Gemma local via Ollama (`gemma4:e4b`), ou nuvem: Gemini, ChatGPT ou Claude. O primeiro uso recomenda o cérebro conforme a memória do PC e pode ligar o **cérebro local como reserva** caso a internet ou a chave falhe (`cerebro_reserva_local`). O Ollama só sobe quando o cérebro local está em uso.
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

## Pendências atuais (atualizado na 1.0.13, 17/12/2026)

**Próximo:** Google Agenda por "Conectar com Google" (OAuth, só leitura) no lugar do endereço iCal, em modo de teste até a verificação do Google. Gmail continua com senha de app (ler e-mails é escopo restrito, exige auditoria anual paga).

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
- [ ] Calculadora e câmbio na ilha e por voz ("quanto é 100 dólares em reais"), com cotação de fonte gratuita
- [ ] Atalho de pergunta rápida: caixa na ilha, resposta escrita
- [ ] OCR de tela por atalho (OCR nativo do Windows, offline)
- [ ] Tradução lado a lado com detecção de idioma (PT, EN, ES)
- [ ] Páginas da ilha reordenáveis e ocultáveis nos Ajustes
- [ ] Borda luminosa fina no vidro e luz do clima na cor do céu
- [ ] Pomodoro com o ciclo inteiro visível e lembretes suaves
- [ ] Lembrete antes de cada compromisso da agenda
- [ ] Validar no PC o alarme de prioridade máxima (apito, tela toda, "Ok, tomei")
- [ ] Aviso de atualização com progresso na ilha; economia de bateria reagindo ao modo do Windows

**Validar no PC**
- [ ] Uso de CPU no Gerenciador de Tarefas
- [ ] Mini capa e próxima faixa, hidratação, data, atalhos por voz, 13 expressões, confirmação por voz antes de apagar ou fechar
- [ ] WhatsApp em outros PCs (versão da Store, contato sem número, outro idioma e tela) e primeiro uso guiado
- [ ] WhatsApp pelo WAHA (1.0.13, em teste): `jarvis_waha.py`, cartão em "Suas ferramentas", Ajustes > WhatsApp ou `--conectar-whatsapp`.
  - Como funciona:
    - A janela instala o WSL, com um pedido de administrador, e o Docker Desktop só para o usuário, sem administrador. Pede para reiniciar quando preciso e continua sozinha quando o Jarvis abre de novo (`waha_pendente`).
    - Roda o container `jarvis-waha` (motor GOWS, só em 127.0.0.1:3790), mostra o QR e envia com "digitando…".
    - Com o WAHA conectado, um contato que ele não acha não cai na busca às cegas do WhatsApp Desktop.
  - Validado no PC em 17/12: a instalação do WSL e do Docker pela janela, até o pedido de reinício.
  - Falta validar no PC: o Docker ligar depois de reiniciar, a imagem, o QR, um envio real e o fluxo por voz completo.
- [ ] Ver se a resposta lenta (~20 s) do Gemini é cota estourada

**A definir**
- Rotina de mensagem no WhatsApp (agendada ou como passo de rotina)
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
- Autotestes offline: `python jarvis_disco.py --autoteste`, `python jarvis_teclas.py --autoteste`, `python jarvis_vozstudio.py --autoteste`, `python jarvis_conexoes.py --autoteste`, `python jarvis_waha.py --autoteste`.
- Checagem rápida (a mesma da CI): `python -m py_compile jarvis_*.py`.
- A maior parte do Jarvis (microfone, ilha, Windows APIs) **só roda no Windows**. Fora dele, valide com `py_compile` e autotestes, e deixe o item como "falta validar no PC".

## Publicação — cuidado

- **Todo `jarvis_*.py` enviado para `main` chega aos usuários** na próxima vez que eles abrirem o Jarvis, porque `jarvis_atualizar.py` baixa o último commit da `main`. Nunca envie para `main` código quebrado ou não testado: trabalhe num branch e só junte depois de testar no PC.
- Mudar o número em `instalador/VERSAO` e enviar para `main` **publica um release novo** do instalador (GitHub Actions, `.github/workflows/instalador.yml`).
- Rode `python -m py_compile jarvis_*.py` antes de todo commit.
- Mensagens de commit em português, curtas, no estilo das existentes (ex.: "Instalador 1.0.9: fechar_jarvis poupa o próprio desinstalador").

<p align="center"><img src="jarvis_icone.png" width="120" alt="Jarvis"></p>

# Jarvis

Assistente de voz para Windows, com uma "ilha" no topo da tela (estilo Dynamic Island) e um robozinho que reage ao que acontece. Você chama por **"Jarvis"** e fala; ele responde em voz alta e faz coisas no computador.

## O que ele faz

- Escuta só depois do nome "Jarvis" e responde com voz natural (online ou 100% offline).
- Cérebro à escolha: **Gemma local** (Ollama, grátis e privado) ou nuvem (**Gemini**, **ChatGPT** ou **Claude**).
- Spotify, Google Agenda (iCal), Trello, Gmail (ler e rascunhar/enviar respostas com aprovação), lembretes, timers, hábitos, notas e rotinas.
- Integração opcional com o **Obsidian** (lê e guarda notas) e com o **Claude Code** (aprovar permissões pela ilha).
- Bluetooth: avisa na ilha quando um controle, fone, teclado ou mouse conecta (com ícone) e mostra a bateria dos dispositivos na aba Bluetooth. Teste com `jarvis.cmd --testar-bluetooth`.
- Atalhos: **Ctrl+Alt+J** abre a conversa por escrito e **Ctrl+Alt+O** faz ele ouvir na hora, sem dizer "Jarvis".
- Botão de mudo (Ctrl+Alt+M, microfone da ilha, bandeja ou "Jarvis, fica mudo") para reuniões: ele para de ouvir e de falar, e a ilha mostra que está mudo.
- Personalização na aba Robô: cor de destaque (inclui verde-limão), mascote, tamanho, formato da ilha e voz.

## Instalação (Windows 10/11)

1. Baixe o projeto: botão **Code › Download ZIP** (ou `git clone`) e extraia numa pasta.
2. Dê dois cliques em **`instalar.bat`**. Ele cria o ambiente, instala as dependências e cria o atalho **Jarvis** na área de trabalho. Se não houver Python, instala pelo winget (depois é só abrir o `instalar.bat` de novo).
3. Abra o atalho **Jarvis**. Na primeira vez aparece a **tela de configuração**: seu nome, voz, cérebro e, se quiser, a pasta do Obsidian.

Precisa de microfone. Para o cérebro local, o instalador oferece o Ollama e o modelo `gemma4:e4b` (alguns GB).

## Conexões (opcionais, em Ajustes)

| Serviço | Como ligar |
|---|---|
| Gemini / ChatGPT / Claude | Ajustes › Cérebro (IA) › cole a chave de API |
| Gmail | Ajustes › Gmail › e-mail + senha de app (16 letras) |
| Agenda | Ajustes › Agenda › link iCal secreto |
| Spotify | Ajustes › Spotify (Client ID do seu app no Spotify for Developers) |
| Trello | rode `jarvis.cmd --conectar-trello` |

Suas chaves e dados ficam **só no seu computador**, em `jarvis_config.json` (não vai para o GitHub). Para rodar a configuração de novo: `jarvis.cmd --setup`.

## Privacidade

A conta (nome, e-mail, nascimento e CPF) fica num banco protegido no Supabase, onde só você vê os seus dados. Sem telemetria; conversas, notas e configurações ficam no PC. A voz e o texto só saem do PC se você escolher um cérebro de nuvem ou a voz online.

## Estrutura

- `jarvis_voz.py`: escuta, cérebro, ações e integrações
- `jarvis_ilha.py`: interface (ilha, painel, robô)
- `jarvis_setup.py`: tela de primeira configuração
- `jarvis_habitos.py`, `jarvis_claude.py`, `jarvis_hook.py`: hábitos, ponte com Claude, hook do Claude Code

## Licença

MIT. Veja `LICENSE`.

## Voz local (VoiceStudio) e limpeza de disco

**Voz do Jarvis com o VoiceStudio** (opcional, 100% local e gratuito)
1. Abra o VoiceStudio (app instalado no PC) e deixe-o rodando; ele serve uma API compatível com OpenAI.
2. Crie o perfil de voz do Jarvis dentro do VoiceStudio (aba de vozes/clonagem) e anote o id do perfil.
3. No `jarvis_config.json` coloque: `"voz_motor": "voicestudio"`, `"voicestudio_voz": "<id do perfil>"` e, se a porta não for a padrão, `"voicestudio_url": "http://localhost:3900"`.
4. Teste sem o VoiceStudio aberto: `python jarvis_vozstudio.py --autoteste`. Se o VoiceStudio estiver fora do ar, o Jarvis avisa uma vez na ilha e responde só em texto (não troca para outra voz).
5. Licença: os pesos padrão do modelo (OmniVoice) são **CC-BY-NC**, só uso não comercial; o app VoiceStudio é AGPL-3.0.

**Limpeza de disco** (`jarvis_disco.py`)
- Diga "analisa meu disco". Ele só **lê** Downloads e Área de Trabalho: instaladores com 90+ dias, duplicados (mesmo conteúdo) e arquivos de 500 MB+ (estes só informativo).
- A ilha mostra "Limpar X do disco?" com **Negar / Aprovar**. Só ao aprovar os arquivos vão para a **Lixeira** (dá pra restaurar). Nada de registro nem "otimização automática".
- Demo/teste offline: `python jarvis_disco.py --autoteste` (teste) · `python jarvis_disco.py "C:\Users\voce\Downloads"` (só relatório).

**Personalidade**: "modo sarcástico", "modo amigo" ou "modo formal" por voz. O sarcástico (voz de mordomo, papo de mano) fica sério em erro/assunto sério e nunca inventa resultado.

## Atalhos por voz, fechar programas, água e expressões

- **Atalhos de teclado**: "copia", "cola", "desfaz", "salva", "nova aba", "fecha a aba", "reabre a aba", "tira um print", "mostra a área de trabalho", "troca de janela", "gerenciador de tarefas"… ou "aperta control shift N". Os seus no config: `"atalhos_voz": {"modo escuro": "ctrl+shift+d"}`. Teste: `python jarvis_teclas.py --autoteste`.
- **Fechar programa**: "fecha o Chrome" só pergunta; fecha com "sim" ou no botão da ilha. Fecha do jeito normal (o app pode pedir para salvar), nunca à força, e não mexe em processos do sistema.
- **Ponto de restauração**: "cria um ponto de restauração" → confirmar na ilha → o Windows pede administrador.
- **Ilha em repouso**: hora, data e copos de água (ex.: 3/8). Desliga com `"ilha_data": false` / `"ilha_agua": false`. Com música, aparece a mini capa.
- **Lembrete de água**: cartão silencioso entre 8h e 22h quando o dia está atrasado em relação à meta. Intervalo em `"agua_lembrete_min"` (padrão 90; 0 desliga).
- **Expressões do robô (13)**: feliz, apaixonado, piscadinha, bocejo, tonto, comemorando, surpreso, irritado, dormindo, triste, desconfiado, envergonhado, pensativo.

## Primeiro uso

Na primeira vez, o Jarvis abre a tela de boas-vindas: entrar ou criar conta (obrigatória, com código por e-mail; também dá para entrar com Google ou GitHub, e tem "Esqueci minha senha") → sua rotina (foco, tarefas, mensagens, rotina de trabalho) → integrações (opcional: agenda, Todoist, Gmail, Spotify, Trello e a pasta do Obsidian) → voz e atalhos → cérebro → espaço de trabalho. As escolhas ficam no `jarvis_config.json` deste PC. Para ver de novo: `jarvis --setup`.

## Instalar (usuário final)

Baixe o **JarvisSetup.exe** em [Releases](https://github.com/heitormota20-alt/Jarvis/releases/latest) e abra. Ele instala sem administrador, baixa o próprio Python e as bibliotecas, cria os atalhos e abre a tela de boas-vindas. Desinstalar: Configurações › Aplicativos › Jarvis.

Quem tinha a versão antiga (pasta `Documentos\jarvis-voz`): rode `Limpar_instalacao_antiga.cmd` (também no Release) antes. Ele manda tudo para a Lixeira.

Gerar um release novo: mude o número em `instalador/VERSAO` e envie para o main (o GitHub Actions monta e publica o instalador).


## Busca web em dois modos

- **Rapido** (resposta curta na ilha, sem abrir navegador): pergunta normal
  ("pesquisa X", "o que e X"). Se houver chave da Tavily em
  `jarvis_config.json` -> `"tavily_api_key"` (plano gratuito, 1.000
  buscas/mes), a resposta vem da API com fontes; sem chave, cai para
  DuckDuckGo/Wikipedia como antes.
- **Avancado** (abre o assunto no navegador com a pergunta pronta):
  "pesquisa X no grok", "pesquisa X no bing", "pesquisa X no google em
  pop-up". O pop-up e uma janela estilo app do Chrome, flutuante e sem
  barra de abas. Teste offline: `python jarvis_busca.py --autoteste`.

## Reuniao: gravar call, ata em PDF e tarefas no Trello

Sem robo na call: o Jarvis grava pelo seu computador (microfone = "eu", som do
sistema via WASAPI loopback = "os outros"), funciona em Meet, Zoom, Teams etc.

- "Jarvis, grava a reuniao" — comeca a gravar (avise quem esta na call: LGPD).
- "Jarvis, encerra a reuniao" — transcreve com faster-whisper separando eu/outros,
  monta a ata (resumo, decisoes, tarefas com responsavel e prazo, pendencias) e
  salva em `reunioes/ata-AAAA-MM-DD_HHMM.md` e `.pdf`.
- "Jarvis, manda pro Trello" — so depois da sua aprovacao, cria um cartao por
  tarefa da ata, com prazo e a ata citada na descricao.

Autoteste: `python jarvis_reuniao.py --autoteste`

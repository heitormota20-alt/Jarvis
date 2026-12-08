<p align="center"><img src="jarvis_icone.png" width="120" alt="Jarvis"></p>

# Jarvis

Assistente de voz para Windows, com uma "ilha" no topo da tela (estilo Dynamic Island) e um robozinho que reage ao que acontece. Você chama por **"Jarvis"** e fala; ele responde em voz alta e faz coisas no computador.

## O que ele faz

- Escuta só depois do nome "Jarvis" e responde com voz natural (online ou 100% offline).
- Cérebro à escolha: **Gemma local** (Ollama, grátis e privado) ou nuvem (**Gemini**, **ChatGPT** ou **Claude**).
- Spotify, Google Agenda (iCal), Trello, Gmail (ler e rascunhar/enviar respostas com aprovação), lembretes, timers, hábitos, notas e rotinas.
- Integração opcional com o **Obsidian** (lê e guarda notas) e com o **Claude Code** (aprovar permissões pela ilha).
- Bluetooth: avisa na ilha quando um controle, fone, teclado ou mouse conecta (com ícone) e mostra a bateria dos dispositivos na aba Bluetooth. Teste com `jarvis.cmd --testar-bluetooth`.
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

Sem contas, sem servidor próprio, sem telemetria. A voz e o texto só saem do PC se você escolher um cérebro de nuvem ou a voz online.

## Estrutura

- `jarvis_voz.py`: escuta, cérebro, ações e integrações
- `jarvis_ilha.py`: interface (ilha, painel, robô)
- `jarvis_setup.py`: tela de primeira configuração
- `jarvis_habitos.py`, `jarvis_claude.py`, `jarvis_hook.py`: hábitos, ponte com Claude, hook do Claude Code

## Licença

MIT. Veja `LICENSE`.

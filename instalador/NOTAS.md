## Novidades da 1.0.11

- Primeiro uso todo redesenhado: entrar, criar conta, confirmar o e-mail, "Esqueci minha senha", sua rotina, integrações, voz, cérebro e espaço de trabalho.
- Conta obrigatória: e-mail com código, ou entrar com Google ou GitHub.
- Lembretes: só vira alarme o que foi criado pelo Jarvis (lembretes antigos do Todoist não tocam mais).
- Mais leve em PC sem placa de vídeo NVIDIA ou com pouca memória.
- Correção: em instalação nova, a ilha às vezes não abria.

## Como instalar

1. Baixe o **JarvisSetup-(versão).exe** aqui embaixo, em *Assets*.
2. Abra o arquivo. Se o Windows mostrar "O Windows protegeu o seu computador", clique em **Mais informações** e depois em **Executar assim mesmo** (o instalador ainda não tem assinatura digital paga).
3. Escolha as opções (atalho, abrir com o Windows, cérebro local) e clique em **Instalar**.
4. A janela verde **Preparando o Jarvis** baixa o Python e as bibliotecas só para o Jarvis (3 a 10 minutos, precisa de internet). Se a conexão cair, ela tenta de novo sozinha; se não der, aparece o botão **Tentar de novo**.
5. O Jarvis abre com a tela de boas-vindas: entre ou crie sua conta (e-mail com código, Google ou GitHub) e escolha sua rotina, as ferramentas, a voz e o cérebro.

Não precisa de administrador. A conta guarda só nome, e-mail, nascimento e CPF; conversas, notas e configurações ficam no seu PC. Tudo fica em `%LOCALAPPDATA%\Programs\Jarvis`, e as atualizações chegam sozinhas ao abrir.

**Desinstalar:** Configurações do Windows › Aplicativos › Jarvis › Desinstalar.

**Tinha a versão antiga (pasta Documentos\jarvis-voz)?** Não precisa fazer nada: o instalador encontra e pergunta se você quer trazer suas configurações. A versão antiga vai para a Lixeira.

`Limpar_instalacao_antiga.cmd` (+ `.ps1`, na mesma pasta): só para quem quer apagar TUDO antes, inclusive Python, Ollama e modelos. Pede confirmação e manda para a Lixeira.

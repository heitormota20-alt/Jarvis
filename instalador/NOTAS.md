## Como instalar

1. Baixe o **JarvisSetup-(versão).exe** aqui embaixo, em *Assets*.
2. Abra o arquivo. Se o Windows mostrar "O Windows protegeu o seu computador", clique em **Mais informações** e depois em **Executar assim mesmo** (o instalador ainda não tem assinatura digital paga).
3. Escolha as opções (atalho, abrir com o Windows, cérebro local) e clique em **Instalar**.
4. A janela verde **Preparando o Jarvis** baixa o Python e as bibliotecas só para o Jarvis (3 a 10 minutos, precisa de internet). Se a conexão cair, ela tenta de novo sozinha; se não der, aparece o botão **Tentar de novo**.
5. O Jarvis abre com a tela de boas-vindas: seu nome, sua rotina, a voz e o cérebro.

Não precisa de administrador, nem de conta. Tudo fica em `%LOCALAPPDATA%\Programs\Jarvis`, e as atualizações chegam sozinhas ao abrir.

**Desinstalar:** Configurações do Windows › Aplicativos › Jarvis › Desinstalar.

**Tinha a versão antiga (pasta Documentos\jarvis-voz)?** Não precisa fazer nada: o instalador encontra e pergunta se você quer trazer suas configurações. A versão antiga vai para a Lixeira.

`Limpar_instalacao_antiga.cmd` (+ `.ps1`, na mesma pasta): só para quem quer apagar TUDO antes, inclusive Python, Ollama e modelos. Pede confirmação e manda para a Lixeira.

# Pop-up de conversa (Ctrl+Alt+J / Ctrl+Alt+C)

Este é o pop-up de conversa por texto do Jarvis, no modelo aprovado ("Rascunho v2"). Fica numa caixa embaixo, no centro, com o avatar do robô no meio da borda de cima e o aviso "Pressione Esc para ignorar". Ao conversar, a caixa vira um **painel único** que cresce para cima, com a conversa dentro dele. Os balões nunca ficam soltos na área de trabalho: isso foi pedido pelo dono em 21/12.

![Sem conversa](pop-up-vazio.png) ![Com conversa](pop-up-conversa.png)

O código fica em `jarvis_ilha.py`, na classe `ChatJanela`. O nome e os métodos públicos continuam os mesmos, então o resto do Jarvis não mudou: `mostrar()`, `atualizar()`, `hide()` e o atributo `campo`.

## Por que a versão anterior saía quebrada

A versão anterior aparecia como um retângulo escuro com um círculo lima solto em cima e o canto cinza aparecendo. Isso vinha de três causas:

1. **A folha de estilo pintava a janela inteira.** A janela usava `QWidget { background: #14161d; }`. Esse seletor vale para a janela e para todos os widgets dentro dela. A janela é transparente para ter os cantos arredondados, mas o estilo pintava um retângulo por cima, e os cantos sumiam.
2. **O avatar era um widget separado.** Ele era um `QLabel` com fundo lima, posicionado à mão, enquanto o robô era desenhado em outro lugar. O resultado era um círculo lima vazio, desalinhado do desenho.
3. **A conversa ficava num `QTextBrowser`.** Ele é sempre retangular e tem o próprio fundo, e o HTML dele não aceita cantos arredondados nem bolhas de verdade.

## Como funciona agora

**Uma janela transparente, quase tudo desenhado à mão.** A janela tem `Qt.FramelessWindowHint`, `Qt.WindowStaysOnTopHint`, `Qt.Tool` e `WA_TranslucentBackground`. O `paintEvent` desenha:

- a caixa arredondada (fundo `#242424`, borda branca a 10% e uma sombra suave);
- os botões X, +, microfone e enviar, como ícones vetoriais;
- o avatar: círculo lima com o robô (antena, orelhas, rosto escuro e olhos que piscam);
- o aviso "Pressione Esc para ignorar", só quando não há conversa;
- as bolhas da conversa.

**O único widget de verdade é o campo de texto** (`QLineEdit`). O estilo dele é aplicado **só a ele**, pelo nome (`QLineEdit#campo`), e com `background: transparent`. Assim ele não pinta nada fora do próprio retângulo.

**Os botões não são `QPushButton`.** Cada botão desenhado registra o seu retângulo em `self.alvos`, junto com a função que deve rodar. O `mousePressEvent` procura o retângulo clicado e chama a função. O `mouseMoveEvent` troca o cursor para a mãozinha em cima dos botões.

## Medidas (constantes no começo da classe)

| Constante | Valor | O que é |
|---|---|---|
| `LARG` | 640 | Largura da caixa |
| `MARG` | 18 | Folga em volta da caixa, para a sombra |
| `CARD_H` | 132 | Altura da caixa |
| `AV_R` | 25 | Raio do avatar, centralizado na borda de cima da caixa |
| `PILL_H` | 30 | Altura do aviso "Pressione Esc" |
| `LIMA` | `#C6EC24` | Avatar, botão enviar e bolhas de quem escreve |

Dentro da caixa:

- **X:** 32 px, em cima à direita.
- **Campo de texto:** 40 px abaixo do topo da caixa.
- **Linha de baixo:** + à esquerda; microfone e enviar à direita. O botão enviar tem 38 px.

## A conversa cresce para cima

- `_medidas()` calcula a altura de cada bolha. O texto quebra em até 72% da largura da caixa, e cada bolha ganha uma linha de hora embaixo.
- `_redimensionar()` define a altura da janela: margem, conversa, avatar, caixa e margem. Com a janela aberta, ele **mantém a borda de baixo parada** (`setGeometry` com o mesmo `bottom`). Por isso a janela cresce para cima.
- A conversa ocupa no máximo **55% da altura da tela**. Passando disso, a roda do mouse rola a conversa (`self.rolagem`), e o topo some num degradê da própria cor do painel.
- **Com conversa, tudo fica dentro de um painel só** (fundo `#242424`, cantos de 22 px). O avatar fica na borda de cima do painel, o X vai para o canto de cima à direita, e uma linha fina separa a conversa da caixa de mensagem. A caixa fica mais baixa, com 100 px, porque o X saiu dela (`_card_h()`). Sem conversa, só a caixa aparece, com o aviso do Esc em cima.
- `_desenhar_conversa()` desenha de baixo para cima, então a mensagem mais nova fica logo acima do avatar. As suas mensagens ficam à direita, em lima, e as do Jarvis à esquerda, em cinza (`#323232`).
- Enquanto o Jarvis pensa (estado `pensando`, com a última mensagem sendo sua), aparece uma bolha com três pontinhos animados.

## Interações

| Ação | O que acontece |
|---|---|
| Enter ou botão enviar | `jarvis_voz.processar_texto(texto)`, numa thread |
| Esc ou X | Fecha (`hide`) |
| + | Escolhe um arquivo (`ARQUIVO_ATUAL`); o nome aparece ao lado do + |
| Microfone | `_ui("ouvindo")`; o ícone fica lima enquanto escuta |
| Duplo clique numa bolha | Copia o texto e mostra "Copiado" |
| Roda do mouse | Rola a conversa |

O histórico vem de `jarvis_voz._CHAT`, que guarda as últimas 60 mensagens. Ele se atualiza sozinho pelo sinal `ponte.chat`, e o estado (ouvindo, pensando, falando) chega pelo `ponte.estado`.

## Desempenho

A animação (piscar do robô e pontinhos do "pensando") roda num `QTimer` a cerca de 15 quadros por segundo, **só com o pop-up aberto**. O `hideEvent` para o timer, então fechado ele não gasta nada.

## Como testar sem o Windows

Dá para renderizar o pop-up fora da tela e salvar uma imagem:

```python
import os, sys, types, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.modules["sounddevice"] = types.ModuleType("sounddevice")
from PySide6.QtWidgets import QApplication
app = QApplication([])
import jarvis_voz as jv, jarvis_ilha as jl
w = jl.ChatJanela(jl.Ponte())
jv._CHAT.append({"papel": "voce", "texto": "oi", "quando": time.time()})
w.atualizar(); w.mostrar(); app.processEvents()
w.grab().save("pop-up.png")
```

Falta validar no PC: posição na tela com a barra de tarefas, foco do teclado ao abrir pelo atalho e a nitidez em telas com escala de 125% ou 150%.

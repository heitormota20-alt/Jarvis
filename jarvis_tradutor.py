"""Tradução lado a lado (Ctrl+Alt+T), no rascunho aprovado em 22/12/2026.

Caixa escura logo abaixo da ilha: texto original à esquerda (o idioma é descoberto sozinho), tradução à direita,
com Português / Inglês / Espanhol para escolher o destino, a setinha que inverte os lados e os botões
Ouvir, Copiar e "Colar onde eu estava". A tradução começa sozinha quando você para de digitar.
"""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
                               QWidget)

LIMA = "#C6FA33"
FUNDO = QColor(14, 14, 14, 250)
CAIXA = "#1b1b1b"
CHIP = "#2a2a2a"
TEXTO = "#f2f2f2"
CINZA = "#8a8a8a"
LARG, ALT = 660, 300
ESPERA_MS = 800          # tempo parado sem digitar antes de traduzir
_NOMES = {"pt": "Português", "en": "Inglês", "es": "Espanhol"}


def _jv():
    import jarvis_voz
    return jarvis_voz


class _Sinal(QObject):
    pronto = Signal(int, dict)


def _chip_css(ativo: bool) -> str:
    if ativo:
        return (f"QPushButton{{background:{LIMA};color:#1a2a00;border:none;border-radius:13px;"
                "padding:0 13px;font-size:12px;font-weight:600;}")
    return (f"QPushButton{{background:{CHIP};color:#bdbdbd;border:none;border-radius:13px;padding:0 13px;"
            "font-size:12px;}QPushButton:hover{background:#353535;color:#ffffff;}")


def _botao_css(destaque: bool = False) -> str:
    if destaque:
        return (f"QPushButton{{background:{LIMA};color:#1a2a00;border:none;border-radius:17px;padding:0 18px;"
                "font-size:12px;font-weight:600;}QPushButton:hover{background:#d4ff5c;}")
    return (f"QPushButton{{background:{CHIP};color:#e0e0e0;border:none;border-radius:17px;padding:0 18px;"
            "font-size:12px;}QPushButton:hover{background:#353535;}")


_CAMPO_CSS = (f"QPlainTextEdit{{background:transparent;color:{TEXTO};border:none;font-size:13px;"
              "selection-background-color:#4d5f1a;}")


class Tradutor(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(LARG, ALT)
        self.destino = "pt"
        self.pedido = 0                     # cada traducao ganha um numero; resposta velha e ignorada
        self.traducao = ""
        self.sinal = _Sinal()
        self.sinal.pronto.connect(self._mostrar_resultado)
        self.relogio = QTimer(self)
        self.relogio.setSingleShot(True)
        self.relogio.timeout.connect(self._traduzir)
        self.relogio_pos = QTimer(self)
        self.relogio_pos.setSingleShot(True)
        self.relogio_pos.timeout.connect(self._salvar_pos)
        self._arraste = None

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(18, 14, 18, 16)
        raiz.setSpacing(10)

        topo = QHBoxLayout()
        marca = QLabel()
        marca.setFixedSize(16, 16)
        marca.setStyleSheet(f"background:{LIMA};border-radius:4px;")
        titulo = QLabel("Tradução")
        titulo.setStyleSheet(f"color:{TEXTO};font-size:14px;font-weight:600;")
        dica = QLabel("Arraste para mover · Esc fecha")
        dica.setStyleSheet(f"color:{CINZA};font-size:11px;")
        fechar = QPushButton("✕")
        fechar.setCursor(Qt.PointingHandCursor)
        fechar.setFixedSize(24, 24)
        fechar.setStyleSheet(f"QPushButton{{background:transparent;color:{CINZA};border:none;font-size:13px;}}"
                             "QPushButton:hover{color:#ffffff;}")
        fechar.clicked.connect(self.hide)
        topo.addWidget(marca)
        topo.addSpacing(6)
        topo.addWidget(titulo)
        topo.addStretch(1)
        topo.addWidget(dica)
        topo.addSpacing(8)
        topo.addWidget(fechar)
        raiz.addLayout(topo)

        meio = QHBoxLayout()
        meio.setSpacing(8)
        # lado esquerdo: original
        self.esq = QWidget()
        self.esq.setObjectName("caixa")
        self.esq.setAttribute(Qt.WA_StyledBackground)
        self.esq.setStyleSheet(f"#caixa{{background:{CAIXA};border-radius:14px;}}")
        le = QVBoxLayout(self.esq)
        le.setContentsMargins(12, 10, 12, 10)
        le.setSpacing(6)
        self.rot_origem = QLabel("Detectar idioma")
        self.rot_origem.setStyleSheet(f"background:{CHIP};color:{LIMA};border-radius:13px;padding:0 13px;font-size:12px;")
        self.rot_origem.setFixedHeight(26)
        linha = QHBoxLayout()
        linha.addWidget(self.rot_origem)
        linha.addStretch(1)
        le.addLayout(linha)
        self.original = QPlainTextEdit()
        self.original.setPlaceholderText("Cole, digite ou use Ctrl+Alt+S para pegar da tela")
        self.original.setStyleSheet(_CAMPO_CSS)
        self.original.textChanged.connect(self._digitou)
        le.addWidget(self.original)
        # setinha do meio
        self.trocar = QPushButton("⇄")
        self.trocar.setCursor(Qt.PointingHandCursor)
        self.trocar.setFixedSize(30, 30)
        self.trocar.setToolTip("Inverter: a tradução vira o original")
        self.trocar.setStyleSheet(f"QPushButton{{background:{CHIP};color:#cfcfcf;border:none;border-radius:15px;"
                                  "font-size:15px;}QPushButton:hover{background:#353535;color:#ffffff;}")
        self.trocar.clicked.connect(self._inverter)
        # lado direito: traducao
        self.dir = QWidget()
        self.dir.setObjectName("caixa")
        self.dir.setAttribute(Qt.WA_StyledBackground)
        self.dir.setStyleSheet(f"#caixa{{background:{CAIXA};border-radius:14px;}}")
        ld = QVBoxLayout(self.dir)
        ld.setContentsMargins(12, 10, 12, 10)
        ld.setSpacing(6)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chips = {}
        for cod, nome in _NOMES.items():
            b = QPushButton(nome)
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(26)
            b.clicked.connect(lambda _c=False, c=cod: self._escolher(c))
            chips.addWidget(b)
            self.chips[cod] = b
        chips.addStretch(1)
        ld.addLayout(chips)
        self.resultado = QPlainTextEdit()
        self.resultado.setReadOnly(True)
        self.resultado.setStyleSheet(_CAMPO_CSS)
        ld.addWidget(self.resultado)
        meio.addWidget(self.esq, 1)
        meio.addWidget(self.trocar, 0, Qt.AlignVCenter)
        meio.addWidget(self.dir, 1)
        raiz.addLayout(meio, 1)

        baixo = QHBoxLayout()
        self.aviso = QLabel("")
        self.aviso.setStyleSheet(f"color:{CINZA};font-size:11px;")
        baixo.addWidget(self.aviso)
        baixo.addStretch(1)
        self.b_ouvir = QPushButton("Ouvir")
        self.b_copiar = QPushButton("Copiar")
        self.b_colar = QPushButton("Colar onde eu estava")
        for b, dest in ((self.b_ouvir, False), (self.b_copiar, False), (self.b_colar, True)):
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(34)
            b.setStyleSheet(_botao_css(dest))
            baixo.addWidget(b)
        self.b_ouvir.clicked.connect(self._ouvir)
        self.b_copiar.clicked.connect(self._copiar)
        self.b_colar.clicked.connect(self._colar)
        raiz.addLayout(baixo)
        self._pintar_chips()

    # ---------------------------------------------------------------- abrir
    def mostrar(self, texto: str = "") -> None:
        """Abre a caixa logo abaixo da ilha. Com texto (vindo do Ctrl+Alt+S), ja traduz."""
        if not self.isVisible():
            try:
                _jv().lembrar_janela()          # para o "Colar onde eu estava"
            except Exception:  # noqa: BLE001
                pass
        tela = QGuiApplication.primaryScreen().availableGeometry()
        x, y = tela.x() + (tela.width() - LARG) // 2, tela.y() + 62
        try:     # abre onde voce deixou da ultima vez (se ainda couber numa tela)
            px, py = _jv()._config().get("tradutor_pos") or (None, None)
            if px is not None and any(t.availableGeometry().adjusted(-40, -10, 40, 10).contains(int(px) + 40, int(py) + 20)
                                      for t in QGuiApplication.screens()):
                x, y = int(px), int(py)
        except Exception:  # noqa: BLE001
            pass
        self.move(x, y)
        if texto:
            self.original.blockSignals(True)
            self.original.setPlainText(texto)
            self.original.blockSignals(False)
            self._traduzir()
        self.show()
        self.raise_()
        self.activateWindow()
        self.original.setFocus()
        self.original.moveCursor(self.original.textCursor().MoveOperation.End)

    def alternar(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.mostrar()

    # ------------------------------------------------- mover como uma janela
    def mousePressEvent(self, e):
        """Clicar e arrastar em qualquer parte vazia (titulo, bordas, entre os botoes) move a caixa."""
        if e.button() == Qt.LeftButton:
            alca = self.windowHandle()
            if alca is not None and alca.startSystemMove():   # move nativo do Windows (encaixa e e suave)
                e.accept()
                return
            self._arraste = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):
        if getattr(self, "_arraste", None) is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._arraste)
            e.accept()

    def mouseReleaseEvent(self, e):
        self._arraste = None

    def moveEvent(self, e):
        super().moveEvent(e)
        if self.isVisible():
            self.relogio_pos.start(600)        # guarda a posicao quando voce para de arrastar

    def _salvar_pos(self) -> None:
        try:
            jv = _jv()
            c = jv._config()
            c["tradutor_pos"] = [self.x(), self.y()]
            jv._salvar_config(c)
        except Exception:  # noqa: BLE001
            pass

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPainterPath()
        c.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 22, 22)
        p.fillPath(c, FUNDO)

    # -------------------------------------------------------------- traduzir
    def _pintar_chips(self) -> None:
        for cod, b in self.chips.items():
            b.setStyleSheet(_chip_css(cod == self.destino))

    def _escolher(self, cod: str) -> None:
        if cod != self.destino:
            self.destino = cod
            self._pintar_chips()
            self._traduzir()

    def _digitou(self) -> None:
        self.relogio.start(ESPERA_MS)

    def _traduzir(self) -> None:
        self.relogio.stop()
        texto = self.original.toPlainText().strip()
        self.pedido += 1
        n = self.pedido
        if not texto:
            self.resultado.setPlainText("")
            self.traducao = ""
            self.rot_origem.setText("Detectar idioma")
            self.aviso.setText("")
            return
        self.aviso.setText("Traduzindo…")
        destino = self.destino

        def run():
            try:
                r = _jv().traduzir_detectar(texto[:6000], destino)
            except Exception as ex:  # noqa: BLE001
                r = {"erro": str(ex)[:80]}
            self.sinal.pronto.emit(n, r)

        threading.Thread(target=run, daemon=True).start()

    def _mostrar_resultado(self, n: int, r: dict) -> None:
        if n != self.pedido:
            return                              # o texto mudou depois deste pedido
        if r.get("erro") or not r.get("traducao"):
            self.aviso.setText("Não consegui traduzir agora. Confira o cérebro na Central.")
            return
        self.traducao = r["traducao"]
        self.resultado.setPlainText(self.traducao)
        origem = r.get("origem") or "Idioma"
        self.rot_origem.setText(f"{origem} · detectado")
        if r.get("destino") in self.chips and r["destino"] != self.destino:   # o texto ja estava no destino
            self.destino = r["destino"]
            self._pintar_chips()
        self.aviso.setText("")

    def _inverter(self) -> None:
        if not self.traducao:
            return
        antigo = self.original.toPlainText()
        self.original.blockSignals(True)
        self.original.setPlainText(self.traducao)
        self.original.blockSignals(False)
        self.resultado.setPlainText(antigo)
        self.traducao = antigo
        origem = self.rot_origem.text().split(" ·")[0]
        volta = next((c for c, nome in _NOMES.items() if nome.lower() == origem.lower()), "")
        self.rot_origem.setText(f"{_NOMES[self.destino]} · detectado")
        if volta:
            self.destino = volta
            self._pintar_chips()
        else:
            self._traduzir()

    def hideEvent(self, e):          # fechou a caixa: para de ler a traducao
        try:
            _jv().parar_leitura()
        except Exception:  # noqa: BLE001
            pass
        super().hideEvent(e)

    # ---------------------------------------------------------------- botoes
    def _ouvir(self) -> None:
        """Ouvir / Parar: o mesmo botao. Lendo, ele vira "■ Parar" e corta a leitura na hora."""
        if getattr(self, "_lendo", False):
            _jv().parar_leitura()
            return
        if not self.traducao:
            return
        self._lendo = True
        self.b_ouvir.setText("■ Parar")

        def ler():           # voz nativa do idioma da traducao, sem segurar o Jarvis (antes travava a escuta)
            try:
                _jv().ler_em_idioma(self.traducao, self.destino)
            finally:
                self._lendo = False
        threading.Thread(target=ler, daemon=True).start()
        if not hasattr(self, "_relogio_ouvir"):
            self._relogio_ouvir = QTimer(self)
            self._relogio_ouvir.timeout.connect(self._olhar_leitura)
        self._relogio_ouvir.start(150)

    def _olhar_leitura(self) -> None:
        if not getattr(self, "_lendo", False):          # acabou (ou foi cortada): o botao volta a "Ouvir"
            self.b_ouvir.setText("Ouvir")
            self._relogio_ouvir.stop()

    def _copiar(self) -> None:
        if self.traducao:
            QApplication.clipboard().setText(self.traducao)
            self.aviso.setText("Copiado. É só colar.")
            QTimer.singleShot(2000, lambda: self.aviso.setText(""))

    def _colar(self) -> None:
        if not self.traducao:
            return
        QApplication.clipboard().setText(self.traducao)
        self.hide()

        def run():
            time.sleep(0.15)
            if not _jv().colar_na_janela():
                print("[tradutor] nao havia onde colar; ficou copiado")

        threading.Thread(target=run, daemon=True).start()


if __name__ == "__main__":       # teste visual fora do Jarvis: python jarvis_tradutor.py
    import sys
    app = QApplication(sys.argv)
    t = Tradutor()
    t.mostrar()
    sys.exit(app.exec())

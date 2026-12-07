"""Tela de primeira configuracao do Jarvis (roda uma vez por computador).

Pergunta: seu nome, a voz (online ou offline), o cerebro (local ou nuvem) e, se quiser, a pasta do Obsidian.
Grava tudo em jarvis_config.json (chave setup_ok = true ao concluir). Tudo pode ser mudado depois em Ajustes.
Nao ha conta nem servidor: os dados ficam so neste computador.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.request

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_CONFIG = os.path.join(PASTA, "jarvis_config.json")
LIMAO = "#92E32A"

KOKORO_URLS = [
    ("kokoro-v1.0.onnx", "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"),
    ("voices-v1.0.bin", "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"),
]


def _ler() -> dict:
    try:
        with open(ARQ_CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _gravar(cfg: dict) -> None:
    with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def precisa() -> bool:
    """True quando este computador ainda nao passou pela primeira configuracao."""
    return not _ler().get("setup_ok") or "--setup" in sys.argv


def baixar_kokoro(progresso=None) -> bool:
    """Baixa os modelos da voz offline (~350 MB) para a pasta modelos/. progresso(fracao, texto)."""
    pasta = os.path.join(PASTA, "modelos")
    os.makedirs(pasta, exist_ok=True)
    try:
        for i, (nome, url) in enumerate(KOKORO_URLS):
            destino = os.path.join(pasta, nome)
            if os.path.exists(destino) and os.path.getsize(destino) > 1_000_000:
                continue
            tmp = destino + ".parte"
            with urllib.request.urlopen(url, timeout=30) as r, open(tmp, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                lido = 0
                while True:
                    bloco = r.read(1 << 18)
                    if not bloco:
                        break
                    f.write(bloco)
                    lido += len(bloco)
                    if progresso and total:
                        progresso((i + lido / total) / len(KOKORO_URLS), f"Baixando a voz offline… {int(100 * (i + lido / total) / len(KOKORO_URLS))}%")
            os.replace(tmp, destino)
        return True
    except Exception as e:  # noqa: BLE001
        if progresso:
            progresso(0, f"Não consegui baixar ({e}). Você pode tentar de novo depois, em Ajustes › Voz.")
        return False


def executar() -> bool:
    """Mostra a tela e espera ate concluir. Devolve True se o usuario terminou (ou False se fechou a janela)."""
    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen
    from PySide6.QtWidgets import (QApplication, QButtonGroup, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
                                   QPushButton, QRadioButton, QStackedWidget, QVBoxLayout, QWidget)

    app = QApplication.instance() or QApplication(sys.argv)

    class Sinais(QObject):
        prog = Signal(float, str)
        teste = Signal(str)

    class Robo(QWidget):
        """Robozinho branco com olhos verde-limao (o mesmo do icone)."""

        def __init__(self):
            super().__init__()
            self.setFixedSize(96, 96)

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(96 / 256, 96 / 256)
            p.setPen(Qt.NoPen)
            lime = QColor(LIMAO)
            p.setBrush(QColor(235, 240, 248))
            p.drawRoundedRect(124, 34, 8, 30, 4, 4)
            p.setBrush(lime)
            p.drawEllipse(115, 19, 26, 26)
            p.setBrush(QColor(200, 208, 222))
            p.drawRoundedRect(26, 112, 26, 60, 12, 12)
            p.drawRoundedRect(204, 112, 26, 60, 12, 12)
            p.setBrush(QColor(246, 248, 252))
            p.drawRoundedRect(44, 64, 168, 148, 52, 52)
            p.setBrush(QColor(22, 25, 34))
            p.drawRoundedRect(62, 90, 132, 76, 34, 34)
            p.setBrush(lime)
            for cx in (101, 155):
                p.drawRoundedRect(cx - 12, 114, 24, 28, 10, 10)
            p.drawRoundedRect(112, 184, 32, 6, 3, 3)

    class Janela(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Jarvis - Primeira configuração")
            ico = os.path.join(PASTA, "jarvis.ico")
            if os.path.exists(ico):
                self.setWindowIcon(QIcon(ico))
            self.setFixedSize(560, 520)
            self.concluido = False
            self.sinais = Sinais()
            self.sinais.prog.connect(self._prog)
            self.sinais.teste.connect(self._teste)
            self.baixando = False
            self.voz_ok = False
            self.setStyleSheet(f"""
                QWidget {{ background:#14161d; color:#e6e9f2; font-family:'Segoe UI'; font-size:10.5pt; }}
                QLabel#t {{ font-size:19pt; font-weight:700; color:#fff; }}
                QLabel#s {{ color:#9aa3bd; }}
                QLabel#ok {{ color:{LIMAO}; }}
                QLabel#er {{ color:#ff7a8a; }}
                QLineEdit {{ background:#1f2330; border:1px solid #2c3142; border-radius:10px; padding:9px 12px; color:#fff; }}
                QLineEdit:focus {{ border:1px solid {LIMAO}; }}
                QPushButton {{ background:{LIMAO}; color:#10140a; border:none; border-radius:10px; padding:10px 20px; font-weight:700; }}
                QPushButton:hover {{ background:#a6f23f; }}
                QPushButton:disabled {{ background:#2a2f3d; color:#6b7389; }}
                QPushButton#fraco {{ background:#232838; color:#aab1c8; font-weight:400; }}
                QPushButton#fraco:hover {{ background:#2c3245; }}
                QRadioButton {{ padding:10px 12px; border:1px solid #2c3142; border-radius:12px; background:#1a1d27; }}
                QRadioButton:checked {{ border:1px solid {LIMAO}; background:#202a14; }}
                QRadioButton::indicator {{ width:0; height:0; }}
                QProgressBar {{ background:#1f2330; border:none; border-radius:5px; height:10px; text-align:center; color:transparent; }}
                QProgressBar::chunk {{ background:{LIMAO}; border-radius:5px; }}
            """)
            raiz = QVBoxLayout(self)
            raiz.setContentsMargins(34, 28, 34, 24)
            self.pontos = QLabel("")
            self.pontos.setObjectName("s")
            raiz.addWidget(self.pontos)
            self.pilha = QStackedWidget()
            raiz.addWidget(self.pilha, 1)
            self._pag_nome()
            self._pag_voz()
            self._pag_cerebro()
            self._pag_obsidian()
            self._pag_fim()
            barra = QHBoxLayout()
            self.b_voltar = QPushButton("Voltar")
            self.b_voltar.setObjectName("fraco")
            self.b_voltar.clicked.connect(lambda: self._ir(self.pilha.currentIndex() - 1))
            self.b_prox = QPushButton("Continuar")
            self.b_prox.clicked.connect(self._avancar)
            barra.addWidget(self.b_voltar)
            barra.addStretch(1)
            barra.addWidget(self.b_prox)
            raiz.addLayout(barra)
            self._ir(0)

        # ---------- paginas ----------
        def _cab(self, titulo, sub):
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 8, 0, 0)
            t = QLabel(titulo)
            t.setObjectName("t")
            t.setWordWrap(True)
            s = QLabel(sub)
            s.setObjectName("s")
            s.setWordWrap(True)
            v.addWidget(t)
            v.addWidget(s)
            v.addSpacing(10)
            self.pilha.addWidget(w)
            return v

        def _pag_nome(self):
            v = self._cab("Olá! Eu sou o Jarvis", "Seu assistente de voz para o computador. Vamos deixar tudo do seu jeito, leva menos de um minuto.")
            h = QHBoxLayout()
            h.addStretch(1)
            h.addWidget(Robo())
            h.addStretch(1)
            v.addLayout(h)
            v.addSpacing(8)
            v.addWidget(QLabel("Como devo te chamar?"))
            self.nome = QLineEdit()
            self.nome.setPlaceholderText("Seu nome")
            self.nome.setText(_ler().get("usuario_nome", ""))
            self.nome.textChanged.connect(self._validar)
            v.addWidget(self.nome)
            v.addStretch(1)

        def _opcao(self, grupo, v, chave, titulo, desc, marcado=False):
            r = QRadioButton(f"{titulo}\n{desc}")
            r.setProperty("chave", chave)
            r.setChecked(marcado)
            grupo.addButton(r)
            v.addWidget(r)
            return r

        def _pag_voz(self):
            v = self._cab("Como o Jarvis vai falar?", "Você pode trocar a voz depois, em Ajustes › Voz.")
            self.g_voz = QButtonGroup(self)
            self._opcao(self.g_voz, v, "edge", "Voz online (rápida de configurar)", "Voz natural da Microsoft. Precisa de internet para falar.", True)
            self._opcao(self.g_voz, v, "kokoro", "Voz offline (funciona sem internet)", "Baixa uns 350 MB agora, uma única vez. Voz local, mais robótica.")
            self.barra_voz = QProgressBar()
            self.barra_voz.setRange(0, 1000)
            self.barra_voz.hide()
            self.txt_voz = QLabel("")
            self.txt_voz.setObjectName("s")
            self.txt_voz.setWordWrap(True)
            v.addSpacing(6)
            v.addWidget(self.barra_voz)
            v.addWidget(self.txt_voz)
            v.addStretch(1)

        def _pag_cerebro(self):
            v = self._cab("Qual cérebro usar?", "É quem entende e responde. Dá para mudar quando quiser, em Ajustes › Cérebro (IA).")
            self.g_cer = QButtonGroup(self)
            self._opcao(self.g_cer, v, "local", "Local (grátis e privado)", "Gemma no seu PC, via Ollama (ollama.com).", True)
            self._opcao(self.g_cer, v, "gemini", "Gemini (tem plano grátis)", "Mais leve para o PC. Você cola uma chave do Google AI Studio.")
            self._opcao(self.g_cer, v, "openai", "ChatGPT", "Você cola uma chave da OpenAI.")
            self._opcao(self.g_cer, v, "claude", "Claude", "Você cola uma chave da Anthropic.")
            self.chave = QLineEdit()
            self.chave.setPlaceholderText("Cole a chave aqui (ou deixe em branco e faça depois)")
            self.chave.setEchoMode(QLineEdit.Password)
            self.chave.hide()
            v.addWidget(self.chave)
            self.txt_cer = QLabel("")
            self.txt_cer.setObjectName("s")
            self.txt_cer.setWordWrap(True)
            v.addWidget(self.txt_cer)
            v.addStretch(1)
            self.g_cer.buttonClicked.connect(self._cerebro_mudou)

        def _pag_obsidian(self):
            v = self._cab("Tem um cofre do Obsidian? (opcional)", "O Jarvis pode ler suas notas para responder com o que você já anotou e guardar fatos novos lá.")
            h = QHBoxLayout()
            self.vault = QLineEdit()
            self.vault.setPlaceholderText("Pasta do cofre (deixe em branco para pular)")
            b = QPushButton("Escolher…")
            b.setObjectName("fraco")
            b.clicked.connect(self._escolher_vault)
            h.addWidget(self.vault, 1)
            h.addWidget(b)
            v.addLayout(h)
            v.addStretch(1)

        def _pag_fim(self):
            v = self._cab("Tudo pronto!", "")
            self.txt_fim = QLabel("")
            self.txt_fim.setWordWrap(True)
            v.addWidget(self.txt_fim)
            self.txt_fim2 = QLabel("")
            self.txt_fim2.setObjectName("s")
            self.txt_fim2.setWordWrap(True)
            v.addWidget(self.txt_fim2)
            v.addStretch(1)

        # ---------- logica ----------
        def _escolher_vault(self):
            d = QFileDialog.getExistingDirectory(self, "Pasta do cofre do Obsidian")
            if d:
                self.vault.setText(d.replace("/", os.sep))

        def _cerebro_mudou(self, b):
            c = b.property("chave")
            self.chave.setVisible(c != "local")
            self.txt_cer.setText("" if c != "local" else ("Ollama encontrado neste PC. O modelo é baixado na primeira vez que usar." if shutil.which("ollama")
                                                          else "Ollama não encontrado. Instale em ollama.com/download; o Jarvis liga sozinho depois."))

        def _escolha(self, grupo):
            b = grupo.checkedButton()
            return b.property("chave") if b else ""

        def _validar(self):
            if self.pilha.currentIndex() == 0:
                self.b_prox.setEnabled(bool(self.nome.text().strip()))

        def _ir(self, i):
            i = max(0, min(self.pilha.count() - 1, i))
            self.pilha.setCurrentIndex(i)
            self.pontos.setText("●  " * (i + 1) + "○  " * (self.pilha.count() - 1 - i))
            self.b_voltar.setVisible(0 < i < self.pilha.count() - 1)
            self.b_prox.setText("Começar a usar" if i == self.pilha.count() - 1 else "Continuar")
            self.b_prox.setEnabled(not self.baixando)
            if i == 0:
                self._validar()
            if i == 2:
                self._cerebro_mudou(self.g_cer.checkedButton())

        def _avancar(self):
            i = self.pilha.currentIndex()
            if i == 1 and self._escolha(self.g_voz) == "kokoro" and not self.voz_ok:
                self._baixar_voz()
                return
            if i == 3:
                self._concluir()
                return
            if i == self.pilha.count() - 1:
                self.concluido = True
                self.close()
                return
            self._ir(i + 1)

        def _baixar_voz(self):
            self.baixando = True
            self.b_prox.setEnabled(False)
            self.b_voltar.setEnabled(False)
            self.barra_voz.show()

            def run():
                ok = baixar_kokoro(lambda f, t: self.sinais.prog.emit(f, t))
                self.sinais.prog.emit(1.0 if ok else -1.0, "Voz offline pronta." if ok else self.txt_voz.text())

            threading.Thread(target=run, daemon=True).start()

        def _prog(self, f, texto):
            self.txt_voz.setText(texto)
            if f >= 1.0:
                self.voz_ok = True
                self.baixando = False
                self.b_voltar.setEnabled(True)
                self._ir(2)
            elif f < 0:
                self.baixando = False
                self.b_prox.setEnabled(True)
                self.b_voltar.setEnabled(True)
                self.b_prox.setText("Tentar de novo")
            else:
                self.barra_voz.setValue(int(f * 1000))

        def _concluir(self):
            cfg = _ler()
            cfg["usuario_nome"] = self.nome.text().strip()[:30]
            cfg["acento"] = cfg.get("acento") or LIMAO
            v = self.vault.text().strip()
            if v:
                cfg["obsidian_vault"] = v
            kokoro = self._escolha(self.g_voz) == "kokoro" and self.voz_ok
            cfg["voz"] = "dora-jarvis" if kokoro else "thalita"
            cfg["efeito"] = "jarvis" if kokoro else "nenhum"
            if kokoro:
                cfg["voz_kokoro"], cfg["velocidade_kokoro"], cfg["tom_kokoro"] = "pf_dora", 1.0, 1.0
            else:
                cfg["voz_kokoro"] = ""
                cfg["voz_edge"], cfg["velocidade_edge"], cfg["tom_edge"] = "pt-BR-ThalitaMultilingualNeural", "+0%", "+0Hz"
            cer = self._escolha(self.g_cer)
            chave = self.chave.text().strip().strip("\"'")
            cfg["cerebro"] = cer
            msg = ""
            if cer != "local":
                mod = sys.modules.get("jarvis_voz")
                if chave and mod is not None and hasattr(mod, "cerebro_conectar"):
                    _gravar(cfg)
                    self.b_prox.setEnabled(False)
                    self.b_prox.setText("Testando a chave…")
                    QApplication.processEvents()
                    try:
                        msg = mod.cerebro_conectar(cer, chave) or ""
                    except Exception as e:  # noqa: BLE001
                        msg = str(e)
                    cfg = _ler()
                    cfg["usuario_nome"] = self.nome.text().strip()[:30]
                    if (getattr(mod, "CEREBRO_ESTADO", ["", ""]) or ["", ""])[0] == "erro":
                        cfg["cerebro"] = "local"
                        msg = "A chave não funcionou, então ficou o cérebro local. Tente de novo em Ajustes › Cérebro (IA)."
                else:
                    cfg["cerebro"] = "local"
                    msg = "Sem chave por enquanto: usarei o cérebro local. Para usar a nuvem, vá em Ajustes › Cérebro (IA)."
            cfg["setup_ok"] = True
            _gravar(cfg)
            nome = cfg["usuario_nome"]
            self.txt_fim.setText(f"Prazer, {nome}! Chame por “Jarvis” e fale o que precisa.")
            extra = [msg] if msg else []
            if cfg.get("cerebro") == "local" and not shutil.which("ollama"):
                extra.append("Para o cérebro local, instale o Ollama em ollama.com/download.")
            extra.append("Tudo isso pode ser mudado em Ajustes, no menu da ilha.")
            self.txt_fim2.setText("\n\n".join(extra))
            self.b_prox.setEnabled(True)
            self._ir(self.pilha.count() - 1)

        def _teste(self, _t):
            pass

        def closeEvent(self, e):
            e.accept()

    janela = Janela()
    janela.show()
    janela.raise_()
    laco = app.processEvents
    from PySide6.QtCore import QEventLoop

    el = QEventLoop()
    janela.destroyed.connect(el.quit)
    orig = janela.closeEvent

    def fechar(ev):
        orig(ev)
        el.quit()

    janela.closeEvent = fechar
    el.exec()
    laco()
    return bool(janela.concluido and _ler().get("setup_ok"))


if __name__ == "__main__":
    ok = executar()
    print("concluido" if ok else "cancelado")

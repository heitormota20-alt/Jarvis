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
        with open(ARQ_CONFIG, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _gravar(cfg: dict) -> None:
    with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


INSTALANDO = "--instalacao" in sys.argv     # aberto pelo instalador: escolhas ANTES do download grande


def _ram_gb() -> float:
    """Memoria total do PC em GB (0 se nao der para saber)."""
    try:
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MS()
        m.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return round(m.ullTotalPhys / 1024 ** 3, 1)
    except Exception:  # noqa: BLE001
        return 0.0


RAM_MINIMA_LOCAL = 12.0


def deps_ok() -> bool:
    """O download grande (voz, reconhecimento de fala...) ja terminou para este requirements.txt?"""
    try:
        import hashlib
        with open(os.path.join(PASTA, "requirements.txt"), "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest().upper()
        with open(os.path.join(PASTA, ".deps_ok"), encoding="utf-8-sig") as f:
            return f.read().strip().upper() == h
    except OSError:
        return False


def ollama_exe() -> str:
    c = shutil.which("ollama")
    if c:
        return c
    cand = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return cand if os.path.exists(cand) else ""


def abrir_jarvis() -> None:
    vbs = os.path.join(PASTA, "Jarvis.vbs")
    try:
        subprocess.Popen([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "wscript.exe"), vbs],
                         cwd=PASTA, creationflags=0x08000000)
    except OSError:
        pass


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
            progresso(0, f"Não consegui baixar ({e}). Você pode tentar de novo depois, em Robô › Voz.")
        return False


LIMA = "#C5F832"          # verde-limao da identidade (telas de onboarding)
ESCURO = "#111812"
VERDE_ESC = "#729224"
AJUDA_URL = "https://github.com/heitormota20-alt/Jarvis#readme"

OBJETIVOS = [   # chave, texto do cartao, (titulo, subtitulo) da "ilha" do painel verde, dica do final
    ("foco", "Aumentar o meu foco", ("Modo foco", "Blocos de 25 minutos sem distração"),
     "Foco: diga “modo foco 25 minutos”."),
    ("tarefas", "Me lembrar das minhas tarefas", ("Criar lembrete", "Lembre-se das tarefas no momento certo"),
     "Tarefas: “me lembra de pagar a conta amanhã às 9”."),
    ("mensagens", "Me auxiliar com mensagens", ("Mensagens", "Leia e responda o WhatsApp pela voz"),
     "Mensagens: “manda pro João que chego em 10 minutos” (sempre pergunto antes de enviar)."),
    ("rotina", "Melhorar a minha rotina de trabalho", ("Criação de tarefas", "Transforme seus planos em tarefas"),
     "Rotina: diga “bom dia” para clima, agenda e notícias; “analisa meu disco” para limpar o PC."),
]


def executar() -> bool:
    """Mostra o primeiro uso (nome, rotina, voz, cerebro, notas) e espera concluir. True se terminou."""
    import math
    import time
    import webbrowser

    sys.path.insert(0, PASTA)
    import jarvis_conexoes

    from PySide6.QtCore import QEventLoop, QObject, QPointF, QRectF, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen
    from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel,
                                   QLineEdit, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

    app = QApplication.instance() or QApplication(sys.argv)

    def fonte(tam, peso=QFont.Normal, tipo="texto"):
        f = QFont()
        fam = {"titulo": ["Manrope", "Inter Display", "Segoe UI Variable Display", "Segoe UI", "Arial"],
               "mono": ["JetBrains Mono", "Cascadia Mono", "Consolas", "Courier New"]}.get(tipo, ["Inter", "Segoe UI", "Arial"])
        f.setFamilies(fam)
        f.setPointSizeF(tam)
        f.setWeight(peso)
        if tipo == "mono":
            f.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
        return f

    class Sinais(QObject):
        prog = Signal(float, str)

    # ------------------------------------------------------------------ pecas
    class Botao(QPushButton):
        """Botao largo: texto a esquerda, seta a direita. Verde quando ativo, cinza quando desligado."""

        def __init__(self, texto):
            super().__init__(texto)
            self.setFixedHeight(48)
            self.setCursor(Qt.PointingHandCursor)

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            ativo = self.isEnabled()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LIMA).lighter(104 if self.underMouse() and ativo else 100) if ativo else QColor("#DFE1DC"))
            p.drawRoundedRect(r, 10, 10)
            cor = QColor(ESCURO) if ativo else QColor("#7E837A")
            p.setPen(cor)
            p.setFont(fonte(10.5, QFont.DemiBold))
            p.drawText(r.adjusted(18, 0, -40, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())
            p.setPen(QPen(cor, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            cx, cy = r.right() - 24, r.center().y()
            p.drawLine(QPointF(cx - 7, cy), QPointF(cx + 6, cy))
            p.drawLine(QPointF(cx + 1, cy - 5), QPointF(cx + 6, cy))
            p.drawLine(QPointF(cx + 1, cy + 5), QPointF(cx + 6, cy))

    class Opcao(QAbstractButton):
        """Linha de escolha (caixinha de marcar ou bolinha), com descricao opcional embaixo."""

        def __init__(self, titulo, desc="", radio=False, chave=""):
            super().__init__()
            self.titulo, self.desc, self.radio, self.chave = titulo, desc, radio, chave
            self.setCheckable(True)
            self.setCursor(Qt.PointingHandCursor)
            self.setFixedHeight(52 if desc else 44)

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            ck = self.isChecked()
            p.setPen(QPen(QColor(VERDE_ESC) if ck else QColor("#DCDDD6"), 1))
            p.setBrush(QColor("#F7FBEA") if ck else QColor("#FCFCFA"))
            p.drawRoundedRect(r, 9, 9)
            cy = 19 if self.desc else r.center().y()
            caixa = QRectF(16, cy - 8, 16, 16)
            if self.radio:
                p.setPen(QPen(QColor(VERDE_ESC) if ck else QColor("#9EA39A"), 1.3))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(caixa)
                if ck:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(VERDE_ESC))
                    p.drawEllipse(caixa.center(), 4.2, 4.2)
            else:
                p.setPen(QPen(QColor(VERDE_ESC) if ck else QColor("#9EA39A"), 1.3))
                p.setBrush(QColor(LIMA) if ck else Qt.NoBrush)
                p.drawRoundedRect(caixa, 3, 3)
                if ck:
                    p.setPen(QPen(QColor(ESCURO), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                    p.drawLine(QPointF(caixa.left() + 3.5, cy), QPointF(caixa.left() + 7, cy + 3.5))
                    p.drawLine(QPointF(caixa.left() + 7, cy + 3.5), QPointF(caixa.left() + 13.5, cy - 4.5))
            p.setPen(QColor("#1B201A"))
            p.setFont(fonte(10, QFont.Medium))
            p.drawText(QRectF(44, cy - 10, r.width() - 56, 20), Qt.AlignVCenter | Qt.AlignLeft, self.titulo)
            if self.desc:
                p.setPen(QColor("#73786F"))
                p.setFont(fonte(8.8))
                p.drawText(QRectF(44, cy + 8, r.width() - 56, 18), Qt.AlignVCenter | Qt.AlignLeft,
                           QFontMetrics(p.font()).elidedText(self.desc, Qt.ElideRight, int(r.width() - 56)))

    class Link(QPushButton):
        def __init__(self, texto):
            super().__init__(texto)
            self.setCursor(Qt.PointingHandCursor)
            self.setFlat(True)
            self.setStyleSheet("QPushButton{border:none;background:transparent;color:#4A5046;text-align:left;padding:2px 0;}"
                               "QPushButton:hover{color:#111812;}")
            self.setFont(fonte(9.2))

    class Cabeca(QWidget):
        """Linha do topo do painel branco: "● 01 / SEU NOME" e os tracinhos de progresso."""

        def __init__(self):
            super().__init__()
            self.setFixedHeight(22)
            self.rotulo, self.passo, self.total = "", 0, 6

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#7FB51F"))
            p.drawEllipse(QPointF(4, 11), 3, 3)
            p.setPen(QColor("#4A5046"))
            p.setFont(fonte(8, QFont.Medium, "mono"))
            p.drawText(QRectF(14, 0, 300, 22), Qt.AlignVCenter | Qt.AlignLeft, self.rotulo)
            w = 22
            x = self.width() - self.total * (w + 6) + 6
            for k in range(self.total):
                p.setBrush(QColor(VERDE_ESC) if k == self.passo else QColor("#CBD3C4"))
                p.drawRoundedRect(QRectF(x + k * (w + 6), 10, w, 3), 1.5, 1.5)

    # ------------------------------------------------------------------ janela
    class Janela(QWidget):
        ESQ = 0.49          # fracao da largura do painel verde
        BARRA = 40          # barra de titulo escura

        def __init__(self):
            super().__init__()
            self.setWindowTitle("Jarvis")
            ico = os.path.join(PASTA, "jarvis.ico")
            if os.path.exists(ico):
                self.setWindowIcon(QIcon(ico))
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setFixedSize(1120, 680)
            self.concluido = False
            self.sinais = Sinais()
            self.sinais.prog.connect(self._prog)
            self.baixando, self.voz_ok = False, False
            self.arrasto = None
            self.olhos = "onda"
            self.ilha_txt = ("Boas-vindas ao Jarvis!", "Como eu posso te chamar?")
            self.t0 = time.time()
            self._montar()
            self.anim = QTimer(self)
            self.anim.timeout.connect(lambda: self.update(0, 0, int(self.width() * self.ESQ) + 2, self.height()))
            self.anim.start(40)
            if INSTALANDO and _ler().get("setup_ok") and not deps_ok():
                self.nome.setText(str(_ler().get("usuario_nome", ""))[:30])
                self._ir(self.PREP)
            else:
                self._ir(0)

        # --- montagem
        def _montar(self):
            for txt, fn, dx in (("—", self.showMinimized, 76), ("✕", self.close, 40)):
                b = QPushButton(txt, self)
                b.setFlat(True)
                b.setCursor(Qt.PointingHandCursor)
                b.setStyleSheet("QPushButton{border:none;background:transparent;color:#AEB5A8;font-size:11pt;}"
                                "QPushButton:hover{color:#FFFFFF;}")
                b.setGeometry(self.width() - dx, 6, 32, 28)
                b.clicked.connect(fn)
            x0 = int(self.width() * self.ESQ)
            direita = QWidget(self)
            direita.setGeometry(x0 + 96, self.BARRA + 34, self.width() - x0 - 96 * 2, self.height() - self.BARRA - 34 - 22)
            direita.setStyleSheet(
                "QLabel{background:transparent;}"
                "QLineEdit{background:#FCFCFA;border:1px solid #DCDDD6;border-radius:10px;padding:0 14px;min-height:44px;"
                "color:#151a14;font-size:10.5pt;selection-background-color:#C5F832;selection-color:#111812;}"
                "QLineEdit:focus{border:1px solid #729224;}"
                "QProgressBar{background:#E9EBE4;border:none;border-radius:4px;max-height:8px;color:transparent;}"
                "QProgressBar::chunk{background:#729224;border-radius:4px;}")
            v = QVBoxLayout(direita)
            v.setContentsMargins(0, 0, 0, 0)
            self.cab = Cabeca()
            v.addWidget(self.cab)
            v.addStretch(1)
            self.pilha = QStackedWidget()
            self.pilha.setStyleSheet("QStackedWidget{background:transparent;}")
            v.addWidget(self.pilha)
            self.b_voltar = Link("←  Voltar")
            self.b_voltar.clicked.connect(lambda: self._ir(self.pilha.currentIndex() - 1))
            v.addStretch(1)
            linha = QWidget()
            linha.setFixedHeight(1)
            linha.setStyleSheet("background:#DEDED9;")
            v.addWidget(linha)
            rod = QHBoxLayout()
            rod.setContentsMargins(0, 8, 0, 0)
            ajuda = Link("ⓘ  Precisa de ajuda?")
            ajuda.clicked.connect(lambda: webbrowser.open(AJUDA_URL))
            rod.addWidget(ajuda)
            rod.addStretch(1)
            rod.addWidget(self.b_voltar)
            rod.addSpacing(18)
            marca = QLabel("JARVIS DESKTOP")
            marca.setFont(fonte(7.2, QFont.Medium, "mono"))
            marca.setStyleSheet("color:#4A5046;")
            rod.addWidget(marca)
            v.addLayout(rod)
            self._pag_nome()
            self._pag_rotina()
            self._pag_ferramentas()
            self._pag_voz()
            self._pag_cerebro()
            self._pag_notas()
            self._pag_prep()
            self._pag_fim()

        def _pagina(self, titulo, sub):
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(0)
            t = QLabel(titulo)
            t.setFont(fonte(23, QFont.Bold, "titulo"))
            t.setStyleSheet("color:#121712;")
            t.setWordWrap(True)
            v.addWidget(t)
            v.addSpacing(6)
            s = QLabel(sub)
            s.setFont(fonte(10))
            s.setStyleSheet("color:#5E635A;")
            s.setWordWrap(True)
            v.addWidget(s)
            v.addSpacing(18)
            self.pilha.addWidget(w)
            w.titulo, w.sub = t, s
            return v

        def _rotulo(self, v, txt):
            r = QLabel(txt)
            r.setFont(fonte(9.5, QFont.DemiBold))
            r.setStyleSheet("color:#151a14;")
            v.addWidget(r)
            v.addSpacing(6)

        def _pag_nome(self):
            v = self._pagina("Olá, como eu posso\nte chamar?", "Vou usar esse nome para conversar com você.")
            self._rotulo(v, "Seu nome *")
            self.nome = QLineEdit()
            self.nome.setPlaceholderText("Digite seu nome")
            self.nome.setMaxLength(30)
            self.nome.setText(_ler().get("usuario_nome", ""))
            self.nome.textChanged.connect(self._validar)
            self.nome.returnPressed.connect(lambda: self.b1.isEnabled() and self._avancar())
            v.addWidget(self.nome)
            pv = QLabel("Fica só neste computador. O Jarvis não tem conta nem servidor.")
            pv.setFont(fonte(8.6))
            pv.setStyleSheet("color:#7A7F75;")
            v.addSpacing(8)
            v.addWidget(pv)
            v.addSpacing(18)
            self.b1 = Botao("Continuar")
            self.b1.clicked.connect(self._avancar)
            v.addWidget(self.b1)
            v.addStretch(1)

        def _pag_rotina(self):
            v = self._pagina("Como eu posso te auxiliar\nna sua rotina?", "Escolha quantas opções fizerem sentido para você.")
            self.pag_rotina = self.pilha.widget(self.pilha.count() - 1)
            ja = set(_ler().get("objetivos") or [])
            self.ops_rotina = []
            for chave, txt, _ilha, _dica in OBJETIVOS:
                o = Opcao(txt, chave=chave)
                o.setChecked(chave in ja)
                o.toggled.connect(lambda ck, c=chave: self._rotina_mudou(c, ck))
                self.ops_rotina.append(o)
                v.addWidget(o)
                v.addSpacing(8)
            v.addSpacing(10)
            b = Botao("Continuar")
            b.clicked.connect(self._avancar)
            v.addWidget(b)
            v.addStretch(1)

        _FERR = [("todoist", "tarefas"), ("agenda", "rotina"), ("gmail", "mensagens"), ("spotify", "foco"), ("trello", "")]

        def _pag_ferramentas(self):
            v = self._pagina("Quais ferramentas você\nquer conectar?",
                             "Pode ser agora ou depois, em Ajustes. Marquei as que combinam com a sua rotina.")
            self.pag_ferr = self.pilha.widget(self.pilha.count() - 1)
            self.linhas_ferr = {}
            for tipo, _obj in self._FERR:
                fr = QFrame()
                fr.setObjectName("ferr")
                fr.setFixedHeight(56)
                fr.setStyleSheet("QFrame#ferr{background:#FCFCFA;border:1px solid #DCDDD6;border-radius:9px;}")
                h = QHBoxLayout(fr)
                h.setContentsMargins(16, 6, 10, 6)
                col = QVBoxLayout()
                col.setSpacing(0)
                t = QLabel()
                t.setFont(fonte(10, QFont.Medium))
                t.setStyleSheet("color:#1B201A;border:none;")
                d = QLabel(jarvis_conexoes.FERRAMENTAS[tipo]["desc"])
                d.setFont(fonte(8.8))
                d.setStyleSheet("color:#73786F;border:none;")
                col.addWidget(t)
                col.addWidget(d)
                h.addLayout(col, 1)
                b = QPushButton()
                b.setCursor(Qt.PointingHandCursor)
                b.setFixedHeight(32)
                b.setMinimumWidth(122)
                b.setFont(fonte(9.2, QFont.DemiBold))
                b.clicked.connect(lambda _c=False, tp=tipo: self._conectar(tp))
                h.addWidget(b)
                self.linhas_ferr[tipo] = (fr, t, b)
                v.addWidget(fr)
                v.addSpacing(6)
            v.addSpacing(10)
            b = Botao("Continuar")
            b.clicked.connect(self._avancar)
            v.addWidget(b)
            v.addStretch(1)

        def _atualizar_ferr(self):
            objetivos = {o.chave for o in self.ops_rotina if o.isChecked()}
            for tipo, obj in self._FERR:
                fr, t, b = self.linhas_ferr[tipo]
                ok = jarvis_conexoes.conectado(tipo)
                rec = bool(obj) and (obj in objetivos) and not ok
                t.setText(jarvis_conexoes.FERRAMENTAS[tipo]["nome"] + ("   \u2022 recomendado" if rec else ""))
                fr.setStyleSheet("QFrame#ferr{background:%s;border:1px solid %s;border-radius:9px;}"
                                 % (("#F7FBEA", "#729224") if (rec or ok) else ("#FCFCFA", "#DCDDD6")))
                b.setText("\u2713 Conectado" if ok else "Conectar")
                b.setStyleSheet("QPushButton{border-radius:8px;padding:0 12px;%s}"
                                % ("background:transparent;color:#4E7A12;border:none;" if ok else
                                   "background:#C5F832;color:#111812;border:none;" if rec else
                                   "background:#FFFFFF;color:#111812;border:1px solid #DCDDD6;"))

        def _conectar(self, tipo):
            try:
                jarvis_conexoes.dialogo(tipo, self)
            except Exception as e:  # noqa: BLE001
                print("conexao falhou:", e)
            self._atualizar_ferr()

        def _grupo(self, v, itens):
            g = QButtonGroup(self)
            g.setExclusive(True)
            for k, (chave, tit, desc) in enumerate(itens):
                o = Opcao(tit, desc, radio=True, chave=chave)
                o.setChecked(k == 0)
                g.addButton(o)
                v.addWidget(o)
                v.addSpacing(6)
            return g

        def _pag_voz(self):
            v = self._pagina("Como eu vou falar?", "Dá para trocar depois, em Robô › Voz.")
            self.g_voz = self._grupo(v, [("edge", "Voz online", "Natural, da Microsoft. Precisa de internet."),
                                         ("kokoro", "Voz offline", "Sem internet. Baixa uns 350 MB, uma vez só.")])
            self.barra_voz = QProgressBar()
            self.barra_voz.setRange(0, 1000)
            self.barra_voz.hide()
            self.txt_voz = QLabel("")
            self.txt_voz.setFont(fonte(8.8))
            self.txt_voz.setStyleSheet("color:#5E635A;")
            self.txt_voz.setWordWrap(True)
            v.addWidget(self.barra_voz)
            v.addWidget(self.txt_voz)
            v.addSpacing(10)
            self.b_voz = Botao("Continuar")
            self.b_voz.clicked.connect(self._avancar)
            v.addWidget(self.b_voz)
            v.addStretch(1)

        def _pag_cerebro(self):
            v = self._pagina("Qual cérebro eu uso?", "É quem entende e responde. Muda depois em Ajustes.")
            self.ram = _ram_gb()
            cabe_local = self.ram == 0 or self.ram >= RAM_MINIMA_LOCAL
            ram_txt = f"{self.ram:g} GB" if self.ram else "memória desconhecida"
            local_desc = ("Gemma no seu PC, funciona sem internet. Baixa ~10 GB." if cabe_local else
                          f"Seu PC tem {ram_txt}; o local precisa de {RAM_MINIMA_LOCAL:g} GB. Fica lento.")
            itens = [("gemini", "Gemini  ·  Recomendado" if not cabe_local else "Gemini", "Grátis, rápido e leve no PC. Pede uma chave do Google."),
                     ("local", "Local, grátis e privado  ·  Recomendado" if cabe_local and self.ram >= 16 else "Local, grátis e privado", local_desc),
                     ("openai", "ChatGPT", "Precisa de uma chave da OpenAI."),
                     ("claude", "Claude", "Precisa de uma chave da Anthropic.")]
            if cabe_local and self.ram >= 16:
                itens = [itens[1], itens[0]] + itens[2:]
            self.g_cer = self._grupo(v, itens)
            self.chave = QLineEdit()
            self.chave.setPlaceholderText("Cole a chave (pode deixar para depois)")
            self.chave.setEchoMode(QLineEdit.Password)
            self.chave.hide()
            v.addWidget(self.chave)
            v.addSpacing(6)
            self.op_reserva = Opcao("Cérebro local como reserva", "Se a internet ou a chave falhar, o Gemma responde (~10 GB).")
            self.op_reserva.setChecked(cabe_local and self.ram >= 16)
            self.op_reserva.setVisible(cabe_local)
            v.addWidget(self.op_reserva)
            self.txt_cer = QLabel("")
            self.txt_cer.setFont(fonte(8.8))
            self.txt_cer.setStyleSheet("color:#5E635A;")
            self.txt_cer.setWordWrap(True)
            self.txt_cer.hide()
            v.addSpacing(10)
            self.b_cer = Botao("Continuar")
            self.b_cer.clicked.connect(self._avancar)
            v.addWidget(self.b_cer)
            v.addStretch(1)
            self.g_cer.buttonClicked.connect(self._cerebro_mudou)

        def _pag_notas(self):
            v = self._pagina("Usa o Obsidian?", "Opcional. Eu leio suas notas para responder com o que você já anotou.")
            self._rotulo(v, "Pasta do cofre")
            h = QHBoxLayout()
            self.vault = QLineEdit()
            self.vault.setPlaceholderText("Deixe em branco para pular")
            self.vault.setText(_ler().get("obsidian_vault", ""))
            esc = QPushButton("Escolher…")
            esc.setCursor(Qt.PointingHandCursor)
            esc.setFixedHeight(46)
            esc.setStyleSheet("QPushButton{background:#FCFCFA;border:1px solid #DCDDD6;border-radius:10px;padding:0 16px;color:#151a14;}"
                              "QPushButton:hover{border:1px solid #729224;}")
            esc.clicked.connect(self._escolher_vault)
            h.addWidget(self.vault, 1)
            h.addSpacing(8)
            h.addWidget(esc)
            v.addLayout(h)
            v.addSpacing(18)
            self.b_notas = Botao("Concluir")
            self.b_notas.clicked.connect(self._avancar)
            v.addWidget(self.b_notas)
            v.addStretch(1)

        def _pag_prep(self):
            v = self._pagina("Preparando seu espaço", "Estou baixando a voz, o reconhecimento de fala e o que você escolheu. "
                                                      "Leva de 3 a 15 minutos, conforme a internet. Pode usar o PC enquanto isso.")
            self.pag_prep = self.pilha.widget(self.pilha.count() - 1)
            self.prep_passo = QLabel("Começando…")
            self.prep_passo.setFont(fonte(10.5, QFont.DemiBold))
            self.prep_passo.setStyleSheet("color:#151a14;")
            v.addWidget(self.prep_passo)
            v.addSpacing(10)
            self.prep_barra = QProgressBar()
            self.prep_barra.setRange(0, 1000)
            v.addWidget(self.prep_barra)
            v.addSpacing(8)
            self.prep_det = QLabel("")
            self.prep_det.setFont(fonte(8.6))
            self.prep_det.setStyleSheet("color:#5E635A;")
            self.prep_det.setWordWrap(True)
            self.prep_det.setFixedHeight(40)
            v.addWidget(self.prep_det)
            v.addSpacing(12)
            linha = QHBoxLayout()
            self.prep_log = Link("Ver detalhes")
            self.prep_log.clicked.connect(lambda: os.startfile(os.path.join(PASTA, "instalacao_log.txt")) if hasattr(os, "startfile") else None)
            self.prep_log.hide()
            linha.addWidget(self.prep_log)
            linha.addStretch(1)
            v.addLayout(linha)
            self.b_prep = Botao("Tentar de novo")
            self.b_prep.clicked.connect(self._preparar)
            self.b_prep.hide()
            v.addWidget(self.b_prep)
            v.addStretch(1)
            self.prep_proc = None
            self.prep_timer = QTimer(self)
            self.prep_timer.timeout.connect(self._prep_ler)

        def _quer_ollama(self) -> bool:
            cer = self._escolha(self.g_cer) or _ler().get("cerebro", "")
            reserva = self.op_reserva.isChecked() and self.op_reserva.isVisible()
            return (cer == "local" or reserva or bool(_ler().get("cerebro_reserva_local"))) and not ollama_exe() and not _ler().get("_ollama_pronto")

        def _preparar(self):
            self.b_prep.hide()
            self.prep_log.hide()
            self.prep_det.setStyleSheet("color:#5E635A;")
            self.baixando = True
            self.b_voltar.hide()
            self.prep_arq = os.path.join(PASTA, "instalacao_progresso.json")
            try:
                os.remove(self.prep_arq)
            except OSError:
                pass
            ps1 = os.path.join(PASTA, "instalar_dependencias.ps1")
            args = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA", "-WindowStyle", "Hidden", "-File", ps1,
                    "-Resto", "-Progresso", self.prep_arq]
            cer = _ler().get("cerebro", "")
            if cer == "local" or _ler().get("cerebro_reserva_local"):
                args.append("-Ollama")
            try:
                self.prep_proc = subprocess.Popen(args, cwd=PASTA, creationflags=0x08000000)
            except OSError as e:
                self._prep_erro(f"Não consegui começar: {e}")
                return
            self.prep_t0 = time.time()
            self.prep_timer.start(400)

        def _prep_ler(self):
            d = {}
            try:
                with open(self.prep_arq, encoding="utf-8-sig") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                pass
            if d:
                self.prep_barra.setValue(int(max(0, min(100, d.get("pct", 0))) * 10))
                if d.get("passo"):
                    self.prep_passo.setText(str(d["passo"]))
                self.prep_det.setText(str(d.get("det") or "")[:140])
            fim = self.prep_proc is not None and self.prep_proc.poll() is not None
            if d.get("fim") or (fim and self.prep_proc.returncode == 0 and deps_ok()):
                self.prep_timer.stop()
                self.baixando = False
                self.prep_barra.setValue(1000)
                self.prep_passo.setText("Tudo pronto!")
                self.prep_det.setText("")
                QTimer.singleShot(700, lambda: self._ir(self.pilha.count() - 1))
            elif fim:
                self.prep_timer.stop()
                self._prep_erro(str(d.get("erro") or "A preparação parou.") + " Confira a internet e clique em Tentar de novo.")

        def _prep_erro(self, msg):
            self.baixando = False
            self.prep_det.setStyleSheet("color:#B42318;")
            self.prep_det.setText(msg)
            self.b_prep.show()
            self.prep_log.show()

        def _pag_fim(self):
            v = self._pagina("Tudo pronto!", "")
            self.pag_fim = self.pilha.widget(self.pilha.count() - 1)
            self.txt_fim = QLabel("")
            self.txt_fim.setFont(fonte(10))
            self.txt_fim.setStyleSheet("color:#2A2F27;")
            self.txt_fim.setWordWrap(True)
            v.addWidget(self.txt_fim)
            v.addSpacing(18)
            b = Botao("Começar a usar")
            b.clicked.connect(self._avancar)
            v.addWidget(b)
            v.addStretch(1)

        # --- logica
        _ROTULOS = ["01 / SEU NOME", "02 / SUA ROTINA", "03 / FERRAMENTAS", "04 / VOZ", "05 / CÉREBRO", "06 / NOTAS",
                    "PREPARANDO", "PRONTO"]
        NOME, ROTINA, FERR, VOZ, CEREBRO, NOTAS, PREP = range(7)

        def _ir(self, i):
            i = max(0, min(self.pilha.count() - 1, i))
            self.pilha.setCurrentIndex(i)
            self.cab.rotulo, self.cab.passo = self._ROTULOS[i], min(i, 5)
            self.cab.update()
            self.b_voltar.setVisible(0 < i < self.pilha.count() - 1 and not self.baixando)
            nome = self.nome.text().strip() or "você"
            if i == 0:
                self._validar()
            elif i == 1:
                self.pag_rotina.titulo.setText(f"Olá, {nome}, como eu posso\nte auxiliar na sua rotina?")
                marcados = [o.chave for o in self.ops_rotina if o.isChecked()]
                self._rotina_mudou(marcados[-1] if marcados else "", bool(marcados))
            elif i == self.FERR:
                self.olhos, self.ilha_txt = "linhas", ("Suas ferramentas", "Tarefas, agenda, e-mail e música")
                self._atualizar_ferr()
            elif i == self.VOZ:
                self.olhos, self.ilha_txt = "onda", ("Minha voz", "Escolha como eu falo com você")
            elif i == self.CEREBRO:
                self.olhos, self.ilha_txt = "olhos", ("Meu cérebro", "Quem entende e responde")
                self._cerebro_mudou(self.g_cer.checkedButton())
            elif i == self.NOTAS:
                self.olhos, self.ilha_txt = "linhas", ("Suas notas", "Respostas com o que você já anotou")
            elif i == self.PREP:
                self.olhos, self.ilha_txt = "onda", ("Preparando seu espaço", "Já já a gente começa")
                self.b_voltar.hide()
                if self.prep_proc is None or self.prep_proc.poll() is not None:
                    if not self.b_prep.isVisible():
                        self._preparar()
            else:
                self.olhos, self.ilha_txt = "feliz", (f"Prazer, {nome}!", "Me chame de “Jarvis”")
            if i == 0:
                self.ilha_txt = ("Boas-vindas ao Jarvis!", "Como eu posso te chamar?")
            self.update()

        def _validar(self):
            ok = bool(self.nome.text().strip())
            self.b1.setEnabled(ok)
            self.olhos = "olhos" if ok else "onda"

        def _rotina_mudou(self, chave, marcado):
            self.olhos = "linhas"
            info = {c: ilha for c, _t, ilha, _d in OBJETIVOS}
            marcados = [o.chave for o in self.ops_rotina if o.isChecked()]
            if marcado and chave in info:
                self.ilha_txt = info[chave]
            elif marcados:
                self.ilha_txt = info[marcados[-1]]
            else:
                self.ilha_txt = ("Sua rotina", "Me conte no que posso ajudar")
            self.update()

        def _cerebro_mudou(self, b):
            c = b.chave if b else "local"
            self.chave.setVisible(c != "local")
            cabe = self.ram == 0 or self.ram >= RAM_MINIMA_LOCAL
            self.op_reserva.setVisible(c != "local" and cabe)

        def _escolha(self, grupo):
            b = grupo.checkedButton()
            return b.chave if b else ""

        def _escolher_vault(self):
            d = QFileDialog.getExistingDirectory(self, "Pasta do cofre do Obsidian")
            if d:
                self.vault.setText(d.replace("/", os.sep))

        def _avancar(self):
            i = self.pilha.currentIndex()
            if i == 0 and not self.nome.text().strip():
                return
            if i == self.VOZ and self._escolha(self.g_voz) == "kokoro" and not self.voz_ok:
                self._baixar_voz()
                return
            if i == self.NOTAS:
                self._concluir()
                return
            if i == self.pilha.count() - 1:
                self.concluido = True
                self.close()
                return
            self._ir(i + 1)

        def _baixar_voz(self):
            self.baixando = True
            self.b_voz.setEnabled(False)
            self.b_voltar.hide()
            self.barra_voz.show()

            def run():
                ok = baixar_kokoro(lambda f, t: self.sinais.prog.emit(f, t))
                self.sinais.prog.emit(1.0 if ok else -1.0, "Voz offline pronta." if ok else self.txt_voz.text())
            threading.Thread(target=run, daemon=True).start()

        def _prog(self, f, texto):
            self.txt_voz.setText(texto)
            if f >= 1.0:
                self.voz_ok, self.baixando = True, False
                self.b_voz.setEnabled(True)
                self._ir(self.CEREBRO)
            elif f < 0:
                self.baixando = False
                self.b_voz.setEnabled(True)
                self.b_voz.setText("Tentar de novo")
                self.b_voltar.show()
            else:
                self.barra_voz.setValue(int(f * 1000))

        def _concluir(self):
            nome = self.nome.text().strip()[:30]
            objetivos = [o.chave for o in self.ops_rotina if o.isChecked()]
            cfg = _ler()
            cfg["usuario_nome"] = nome
            cfg["objetivos"] = objetivos
            cfg["acento"] = cfg.get("acento") or LIMAO
            vault = self.vault.text().strip()
            if vault:
                cfg["obsidian_vault"] = vault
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
            cfg["cerebro_reserva_local"] = bool(cer != "local" and self.op_reserva.isVisible() and self.op_reserva.isChecked())
            msg = ""
            _CHAVES = {"gemini": ("gemini_api_key", ("AIza", "AQ.")), "openai": ("openai_api_key", ("sk-",)),
                       "claude": ("anthropic_api_key", ("sk-ant-",))}
            if cer != "local" and chave and sys.modules.get("jarvis_voz") is None and cer in _CHAVES:
                k, pref = _CHAVES[cer]
                if chave.startswith(pref) and len(chave) >= 20:
                    cfg[k] = chave            # o Jarvis testa e descobre o modelo na primeira conversa
                    cfg.pop("modelo_" + cer, None)
                else:
                    msg = "Essa chave não parece certa; dá para colar de novo em Ajustes › Cérebro (IA)."
                    cfg["cerebro"] = "local" if (cfg["cerebro_reserva_local"]) else cer
            elif cer != "local":
                mod = sys.modules.get("jarvis_voz")
                if chave and mod is not None and hasattr(mod, "cerebro_conectar"):
                    _gravar(cfg)
                    self.b_notas.setEnabled(False)
                    self.b_notas.setText("Testando a chave…")
                    QApplication.processEvents()
                    try:
                        msg = mod.cerebro_conectar(cer, chave) or ""
                    except Exception as e:  # noqa: BLE001
                        msg = str(e)
                    cfg = {**_ler(), "usuario_nome": nome, "objetivos": objetivos}
                    if (getattr(mod, "CEREBRO_ESTADO", ["", ""]) or ["", ""])[0] == "erro":
                        cfg["cerebro"] = "local"
                        msg = "A chave não funcionou, então fiquei com o cérebro local. Tente de novo em Ajustes › Cérebro (IA)."
                    self.b_notas.setEnabled(True)
                    self.b_notas.setText("Concluir")
                elif not chave:
                    nomes = {"gemini": "Gemini", "openai": "ChatGPT", "claude": "Claude"}
                    msg = (f"Falta a chave do {nomes.get(cer, cer)}: cole em Ajustes › Cérebro (IA). "
                           + ("Até lá, o cérebro local responde." if cfg.get("cerebro_reserva_local") else "Até lá, faço só os comandos diretos."))
            cfg["setup_ok"] = True
            _gravar(cfg)
            self.pag_fim.titulo.setText(f"Tudo pronto, {nome}!")
            self.pag_fim.sub.setText("Me chame de “Jarvis” e fale o que precisa.")
            dicas = [d for c, _t, _i, d in OBJETIVOS if c in objetivos] or [OBJETIVOS[3][3]]
            extra = [msg] if msg else []
            self.extra_fim = extra
            extra.append("Tudo isso muda depois em Ajustes, no menu da ilha.")
            self.txt_fim.setText("\n\n".join(["• " + d for d in dicas] + extra))
            if INSTALANDO and not deps_ok():
                self._ir(self.PREP)
            else:
                self._ir(self.pilha.count() - 1)

        # --- arrastar pela barra de titulo
        def mousePressEvent(self, e):
            if e.button() == Qt.LeftButton and e.position().y() < self.BARRA:
                self.arrasto = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

        def mouseMoveEvent(self, e):
            if self.arrasto is not None:
                self.move(e.globalPosition().toPoint() - self.arrasto)

        def mouseReleaseEvent(self, _e):
            self.arrasto = None

        # --- desenho
        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            W, H = self.width(), self.height()
            forma = QPainterPath()
            forma.addRoundedRect(QRectF(0, 0, W, H), 16, 16)
            p.setClipPath(forma)
            x0 = int(W * self.ESQ)
            p.fillRect(QRectF(0, 0, W, H), QColor("#FAFAF8"))
            p.fillRect(QRectF(0, self.BARRA, x0, H - self.BARRA), QColor(LIMA))
            p.fillRect(QRectF(0, 0, W, self.BARRA), QColor(ESCURO))
            # barra de titulo
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LIMA))
            p.drawEllipse(QPointF(22, self.BARRA / 2), 3.2, 3.2)
            p.setPen(QColor("#E6EAE2"))
            p.setFont(fonte(9.5, QFont.Medium))
            p.drawText(QRectF(34, 0, 200, self.BARRA), Qt.AlignVCenter | Qt.AlignLeft, "Jarvis")
            p.setPen(QColor("#7D8579"))
            f = fonte(7.2, QFont.Medium, "mono")
            f.setLetterSpacing(QFont.AbsoluteSpacing, 4.5)
            p.setFont(f)
            p.drawText(QRectF(0, 0, W, self.BARRA), Qt.AlignCenter, "APLICATIVO DESKTOP")
            self._painel_verde(p, QRectF(0, self.BARRA, x0, H - self.BARRA), time.time() - self.t0)

        def _painel_verde(self, p, r, t):
            cx, cy = r.center().x(), r.top() + r.height() * 0.47
            # meio-tom: pontinhos que diminuem para a borda
            raio = min(r.width(), r.height()) * 0.47
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(132, 178, 8, 175))
            passo = 12.5
            ny = int(raio / passo) + 1
            for iy in range(-ny, ny + 1):
                for ix in range(-ny, ny + 1):
                    x, y = cx + ix * passo + (passo / 2 if iy % 2 else 0), cy + iy * passo * 0.88
                    d = math.hypot(x - cx, (y - cy) * 1.05) / raio
                    if d < 1.0:
                        p.drawEllipse(QPointF(x, y), 0.6 + 3.0 * (1 - d) ** 0.8, 0.6 + 3.0 * (1 - d) ** 0.8)
            # robo
            self._robo(p, cx, cy + 10, 1.0, t)
            # selo "assistente pessoal"
            sel = QRectF(cx - 86, cy + 128, 172, 26)
            p.setBrush(QColor(ESCURO))
            p.drawRoundedRect(sel, 13, 13)
            p.setBrush(QColor(LIMA))
            p.drawEllipse(QPointF(sel.left() + 18, sel.center().y()), 2.6, 2.6)
            p.setPen(QColor("#D9F58A"))
            f = fonte(7, QFont.Medium, "mono")
            p.setFont(f)
            p.drawText(sel.adjusted(26, 0, -10, 0), Qt.AlignCenter, "ASSISTENTE PESSOAL")
            # logo
            ly = r.bottom() - 52
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(ESCURO))
            lf = fonte(19, QFont.Bold, "titulo")
            larg = QFontMetrics(lf).horizontalAdvance("Jarvis")
            lx = cx - (larg + 40) / 2
            p.drawRoundedRect(QRectF(lx, ly - 9, 30, 20), 7, 7)
            p.drawRect(QRectF(lx + 14, ly - 16, 2.5, 8))
            p.drawEllipse(QPointF(lx + 15.2, ly - 16), 3, 3)
            p.setBrush(QColor(LIMA))
            p.drawEllipse(QPointF(lx + 9.5, ly + 1), 3, 3)
            p.drawEllipse(QPointF(lx + 20.5, ly + 1), 3, 3)
            p.setPen(QColor(ESCURO))
            p.setFont(lf)
            p.drawText(QRectF(lx + 38, ly - 20, larg + 10, 40), Qt.AlignVCenter | Qt.AlignLeft, "Jarvis")
            # "ilha" no topo
            tit, sub = self.ilha_txt
            fm1, fm2 = QFontMetrics(fonte(9.5, QFont.Medium)), QFontMetrics(fonte(8.6))
            w = max(250, fm1.horizontalAdvance(tit) + 50, fm2.horizontalAdvance(sub) + 40)
            il = QRectF(cx - w / 2, r.top() - 14, w, 76)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(ESCURO))
            p.drawRoundedRect(il, 16, 16)
            p.setBrush(QColor(LIMA))
            tx = cx - (fm1.horizontalAdvance(tit) + 14) / 2
            p.drawEllipse(QPointF(tx + 3, r.top() + 22), 3, 3)
            p.setPen(QColor("#F2F5EE"))
            p.setFont(fonte(9.5, QFont.Medium))
            p.drawText(QRectF(tx + 14, r.top() + 12, w, 20), Qt.AlignVCenter | Qt.AlignLeft, tit)
            p.setPen(QColor("#AEB5A8"))
            p.setFont(fonte(8.6))
            p.drawText(QRectF(il.left(), r.top() + 34, w, 20), Qt.AlignCenter, sub)

        def _robo(self, p, cx, cy, k, t):
            preto, lima = QColor(ESCURO), QColor(LIMA)
            p.save()
            p.translate(cx, cy + math.sin(t * 1.8) * 3)
            p.setPen(Qt.NoPen)
            p.setBrush(preto)
            p.drawRect(QRectF(-5, -128, 10, 50))
            p.drawEllipse(QPointF(0, -128), 19, 19)
            p.drawRoundedRect(QRectF(-158, -38, 46, 86), 14, 14)
            p.drawRoundedRect(QRectF(112, -38, 46, 86), 14, 14)
            p.drawRoundedRect(QRectF(-128, -84, 256, 176), 62, 62)
            vis = QRectF(-96, -56, 192, 120)
            p.setBrush(lima)
            p.drawRoundedRect(vis, 34, 34)
            p.setBrush(preto)
            o = self.olhos
            if o == "onda":                               # ouvindo: barrinhas que mexem
                for lado in (-1, 1):
                    for j, base in enumerate((0.45, 0.9, 0.6, 0.25)):
                        a = base * (0.55 + 0.45 * abs(math.sin(t * 5 + j * 1.3 + lado)))
                        hh = 10 + 34 * a
                        x = lado * 44 + (j - 1.5) * 12 * lado
                        p.drawRoundedRect(QRectF(x - 3, -hh / 2 + 4, 6, hh), 3, 3)
            elif o == "linhas":                           # lista de tarefas
                for j, wl in enumerate((78, 66, 72)):
                    y = -22 + j * 22
                    p.drawEllipse(QPointF(-52, y), 4, 4)
                    p.drawRoundedRect(QRectF(-38, y - 3, wl, 6), 3, 3)
            elif o == "feliz":
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(preto, 9, Qt.SolidLine, Qt.RoundCap))
                for lado in (-1, 1):
                    p.drawArc(QRectF(lado * 42 - 20, -14, 40, 34), 20 * 16, 140 * 16)
            else:                                         # olhos normais (piscam de vez em quando)
                fech = 0.15 if (t % 4.2) < 0.13 else 1.0
                for lado in (-1, 1):
                    p.drawRoundedRect(QRectF(lado * 42 - 17, 4 - 21 * fech, 34, 42 * fech), 15, 15)
            p.restore()

        def closeEvent(self, e):
            self.anim.stop()
            e.accept()

    janela = Janela()
    tela = app.primaryScreen().availableGeometry() if app.primaryScreen() else None
    if tela is not None:
        janela.move(tela.center().x() - janela.width() // 2, tela.center().y() - janela.height() // 2)
    janela.show()
    janela.raise_()
    janela.activateWindow()
    el = QEventLoop()
    orig = janela.closeEvent

    def fechar(ev):
        orig(ev)
        el.quit()

    janela.closeEvent = fechar
    el.exec()
    app.processEvents()
    return bool(janela.concluido and _ler().get("setup_ok"))


if __name__ == "__main__":
    if INSTALANDO and _ler().get("setup_ok") and deps_ok():
        abrir_jarvis()          # reinstalacao/atualizacao: nada a perguntar nem a baixar
        sys.exit(0)
    ok = executar()
    print("concluido" if ok else "cancelado")
    if INSTALANDO and ok and deps_ok():
        abrir_jarvis()

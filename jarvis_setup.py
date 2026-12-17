"""Tela de primeira configuracao do Jarvis (roda uma vez por computador).

Comeca pela conta (obrigatoria): cadastro com nome, e-mail, nascimento, CPF, senha e aceite de privacidade,
codigo por e-mail, login e "Esqueci a senha" (Supabase, ver jarvis_conta.py). Depois pergunta a rotina,
a voz (online ou offline), o cerebro (local ou nuvem) e, se quiser, a pasta do Obsidian.
Grava as escolhas em jarvis_config.json (chave setup_ok = true ao concluir). Tudo pode ser mudado depois em Ajustes.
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


ARQ_ILHA_ABERTA = os.path.join(PASTA, ".ilha_aberta")    # a ilha grava este arquivo quando aparece na tela
JA_ABRIU = [False]


def ilha_ja_aberta() -> bool:
    """Ja tem um Jarvis rodando? (a ilha segura a porta 47831 enquanto esta aberta)"""
    import socket
    sk = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sk.bind(("127.0.0.1", 47831))
        return False
    except OSError:
        return True
    finally:
        sk.close()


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
    import jarvis_conta
    from jarvis_conta import ErroConta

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
        rede = Signal(object)          # (botao, texto_antigo, depois, resultado) de uma chamada a conta

    AVISO_PRIVACIDADE = (
        "Para criar sua conta, o Jarvis guarda nome, e-mail, data de nascimento, CPF e os objetivos que você "
        "escolher. Eles ficam num banco protegido (Supabase), onde só você vê e muda os seus dados.\n\n"
        "Para que servem: identificar sua conta, recuperar o acesso e evitar contas repetidas (o CPF).\n\n"
        "O resto (conversas, notas, tarefas, configurações) continua só neste computador. "
        "Não vendemos nem compartilhamos seus dados.\n\n"
        "Pela LGPD, você pode pedir para ver, corrigir ou apagar seus dados a qualquer momento.")

    def _formatar(txt, mascara):
        """Encaixa os digitos digitados na mascara ('##/##/####', '###.###.###-##')."""
        dig, out = jarvis_conta.so_digitos(txt), ""
        for ch in mascara:
            if not dig:
                break
            if ch == "#":
                out, dig = out + dig[0], dig[1:]
            else:
                out += ch
        return out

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
            self.sinais.rede.connect(self._rede_fim)
            self.pendente = None          # dados do perfil esperando o codigo do e-mail
            self.completar = False        # logado, mas o perfil ainda nao existe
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
                self._ir(self.CADASTRO)
                if jarvis_conta.logado():
                    self._pos_login(self.b1)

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
            self.b_voltar.clicked.connect(self._voltar)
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
            self._pag_cadastro()
            self._pag_codigo()
            self._pag_entrar()
            self._pag_recuperar()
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

        # --- conta
        def _campo(self, v, dica, senha=False, maximo=80):
            c = QLineEdit()
            c.setPlaceholderText(dica)
            c.setMaxLength(maximo)
            if senha:
                c.setEchoMode(QLineEdit.Password)
            if v is not None:
                v.addWidget(c)
                v.addSpacing(8)
            return c

        def _erro_lbl(self, v):
            e = QLabel("")
            e.setFont(fonte(8.8))
            e.setStyleSheet("color:#B42318;")
            e.setWordWrap(True)
            v.addWidget(e)
            return e

        def _sociais(self, v):
            """Linha "Continuar com Google | GitHub" + divisoria "ou". Devolve os botoes."""
            caixa = QWidget()
            cv = QVBoxLayout(caixa)
            cv.setContentsMargins(0, 0, 0, 0)
            cv.setSpacing(0)
            h = QHBoxLayout()
            h.setSpacing(8)
            botoes = []
            for prov, rot in (("google", "G   Continuar com Google"), ("github", "◐   Continuar com GitHub")):
                b = QPushButton(rot)
                b.setCursor(Qt.PointingHandCursor)
                b.setFixedHeight(42)
                b.setFont(fonte(9.4, QFont.DemiBold))
                b.setStyleSheet("QPushButton{background:#FFFFFF;border:1px solid #DCDDD6;border-radius:10px;color:#151a14;}"
                                "QPushButton:hover{border:1px solid #729224;}"
                                "QPushButton:disabled{color:#9EA39A;}")
                b.clicked.connect(lambda _c=False, p=prov, bb=b: self._entrar_com(p, bb))
                h.addWidget(b)
                botoes.append(b)
            cv.addLayout(h)
            cv.addSpacing(8)
            ou = QHBoxLayout()
            for k in range(3):
                if k == 1:
                    t = QLabel("ou")
                    t.setFont(fonte(8.6))
                    t.setStyleSheet("color:#7A7F75;")
                    ou.addWidget(t)
                else:
                    ln = QFrame()
                    ln.setFixedHeight(1)
                    ln.setStyleSheet("background:#DEDED9;")
                    ou.addWidget(ln, 1)
            cv.addLayout(ou)
            cv.addSpacing(8)
            v.addWidget(caixa)
            return caixa

        def _entrar_com(self, prov, botao):
            nomes = {"google": "Google", "github": "GitHub"}
            erro_lbl = self.ent_erro if self.pilha.currentIndex() == self.ENTRAR else self.cad_erro
            erro_lbl.setStyleSheet("color:#4A5046;")
            erro_lbl.setText(f"Abri o navegador: entre com o {nomes[prov]} e volte para cá.")

            def depois(r):
                erro_lbl.setStyleSheet("color:#B42318;")
                if isinstance(r, ErroConta):
                    erro_lbl.setText(str(r))
                    return
                erro_lbl.setText("")
                self.pendente = None
                if not self.nome.text().strip():
                    self.nome.setText(str(jarvis_conta.sessao().get("nome", ""))[:30])
                self._pos_login(botao)
            self._rede(botao, lambda: jarvis_conta.entrar_com(prov), depois)

        def _pag_cadastro(self):
            v = self._pagina("Crie sua conta", "Todos os campos são obrigatórios.")
            self.pag_cad = self.pilha.widget(self.pilha.count() - 1)
            self.cad_sociais = self._sociais(v)
            self.nome = self._campo(v, "Como eu posso te chamar? (seu nome)", maximo=30)
            self.nome.setText(_ler().get("usuario_nome", ""))
            he = QHBoxLayout()
            he.setSpacing(8)
            self.cad_email = self._campo(None, "Seu e-mail")
            self.cad_senha = self._campo(None, "Senha (mín. 8 caracteres)", senha=True)
            he.addWidget(self.cad_email, 3)
            he.addWidget(self.cad_senha, 2)
            v.addLayout(he)
            v.addSpacing(8)
            h = QHBoxLayout()
            h.setSpacing(8)
            self.cad_nasc = self._campo(None, "Nascimento (dd/mm/aaaa)", maximo=10)
            self.cad_nasc.textEdited.connect(lambda t: self.cad_nasc.setText(_formatar(t, "##/##/####")))
            self.cad_cpf = self._campo(None, "CPF", maximo=14)
            self.cad_cpf.textEdited.connect(lambda t: self.cad_cpf.setText(_formatar(t, "###.###.###-##")))
            h.addWidget(self.cad_nasc)
            h.addWidget(self.cad_cpf)
            v.addLayout(h)
            v.addSpacing(8)
            self.cad_aceite = Opcao("Li e aceito o aviso de privacidade (LGPD)")
            v.addWidget(self.cad_aceite)
            ler = Link("Ler o aviso de privacidade")
            ler.clicked.connect(self._mostrar_aviso)
            v.addWidget(ler)
            self.cad_erro = self._erro_lbl(v)
            v.addSpacing(6)
            self.b1 = Botao("Criar conta")
            self.b1.clicked.connect(self._criar_conta)
            v.addWidget(self.b1)
            v.addSpacing(6)
            self.cad_entrar = Link("Já tenho conta  ·  Entrar")
            self.cad_entrar.clicked.connect(lambda: self._ir(self.ENTRAR))
            v.addWidget(self.cad_entrar)
            for c in (self.nome, self.cad_email, self.cad_nasc, self.cad_cpf, self.cad_senha):
                c.textChanged.connect(self._validar)
                c.returnPressed.connect(lambda: self.b1.isEnabled() and self._criar_conta())
            self.cad_aceite.toggled.connect(self._validar)
            v.addStretch(1)

        def _pag_codigo(self):
            v = self._pagina("Confirme seu e-mail", "")
            self.pag_cod = self.pilha.widget(self.pilha.count() - 1)
            self.cod = self._campo(v, "Código de 6 dígitos", maximo=6)
            self.cod.returnPressed.connect(self._confirmar_codigo)
            self.cod_erro = self._erro_lbl(v)
            v.addSpacing(6)
            self.b_cod = Botao("Confirmar")
            self.b_cod.clicked.connect(self._confirmar_codigo)
            v.addWidget(self.b_cod)
            v.addSpacing(6)
            self.cod_reenviar = Link("Não chegou? Reenviar código")
            self.cod_reenviar.clicked.connect(self._reenviar)
            v.addWidget(self.cod_reenviar)
            v.addStretch(1)

        def _pag_entrar(self):
            v = self._pagina("Entrar na sua conta", "Use o Google, o GitHub ou o e-mail e a senha do seu cadastro.")
            self._sociais(v)
            self.ent_email = self._campo(v, "Seu e-mail")
            self.ent_senha = self._campo(v, "Sua senha", senha=True)
            for c in (self.ent_email, self.ent_senha):
                c.returnPressed.connect(self._entrar)
            self.ent_erro = self._erro_lbl(v)
            v.addSpacing(6)
            self.b_ent = Botao("Entrar")
            self.b_ent.clicked.connect(self._entrar)
            v.addWidget(self.b_ent)
            v.addSpacing(6)
            h = QHBoxLayout()
            esq = Link("Esqueci a senha")
            esq.clicked.connect(self._abrir_recuperar)
            criar = Link("Criar conta")
            criar.clicked.connect(lambda: self._ir(self.CADASTRO))
            h.addWidget(esq)
            h.addStretch(1)
            h.addWidget(criar)
            v.addLayout(h)
            v.addStretch(1)

        def _pag_recuperar(self):
            v = self._pagina("Esqueci a senha", "Digite seu e-mail. Vou mandar um código para você criar uma senha nova.")
            self.pag_rec = self.pilha.widget(self.pilha.count() - 1)
            self.rec_email = self._campo(v, "Seu e-mail")
            self.rec_cod = self._campo(v, "Código de 6 dígitos", maximo=6)
            self.rec_senha = self._campo(v, "Senha nova (mínimo 8 caracteres)", senha=True)
            for c in (self.rec_email, self.rec_cod, self.rec_senha):
                c.returnPressed.connect(self._recuperar)
            self.rec_erro = self._erro_lbl(v)
            v.addSpacing(6)
            self.b_rec = Botao("Enviar código")
            self.b_rec.clicked.connect(self._recuperar)
            v.addWidget(self.b_rec)
            v.addStretch(1)

        def _mostrar_aviso(self):
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(self, "Aviso de privacidade", AVISO_PRIVACIDADE)
            self.cad_aceite.setFocus()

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
                if self.isMinimized():        # minimizaram durante o download: volta para a frente no "Tudo pronto"
                    self.showNormal()
                    self.raise_()
                    self.activateWindow()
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
            self.b_fim = Botao("Começar a usar")
            self.b_fim.clicked.connect(self._avancar)
            v.addWidget(self.b_fim)
            v.addSpacing(8)
            self.fim_erro = QLabel("")
            self.fim_erro.setFont(fonte(8.8))
            self.fim_erro.setStyleSheet("color:#B42318;")
            self.fim_erro.setWordWrap(True)
            v.addWidget(self.fim_erro)
            self.fim_log = Link("Ver detalhes")
            self.fim_log.clicked.connect(lambda: os.startfile(os.path.join(PASTA, "jarvis_log.txt")) if hasattr(os, "startfile") else None)
            self.fim_log.hide()
            v.addWidget(self.fim_log)
            v.addStretch(1)
            self.esperando_ilha = False
            self.t_espera = 0.0
            self.espera_timer = QTimer(self)
            self.espera_timer.timeout.connect(self._conferir_ilha)

        ESPERA_ILHA_S = 120      # primeira abertura carrega o reconhecimento de voz: pode demorar

        def _abrir_e_esperar(self):
            """Abre o Jarvis e so fecha esta janela quando a ilha aparecer no topo da tela."""
            if self.esperando_ilha:
                return
            self.fim_erro.setText("")
            self.fim_log.hide()
            self.b_fim.setEnabled(False)
            self.b_fim.setText("Abrindo o Jarvis…")
            self.olhos, self.ilha_txt = "onda", ("Abrindo a ilha…", "Ela aparece no topo da tela")
            self.update()
            if ilha_ja_aberta():
                self._ilha_apareceu()
                return
            try:
                os.remove(ARQ_ILHA_ABERTA)
            except OSError:
                pass
            self.esperando_ilha, self.t_espera = True, time.time()
            abrir_jarvis()
            JA_ABRIU[0] = True
            self.espera_timer.start(500)

        def _conferir_ilha(self):
            if os.path.exists(ARQ_ILHA_ABERTA):
                self._ilha_apareceu()
            elif time.time() - self.t_espera > self.ESPERA_ILHA_S:
                self.espera_timer.stop()
                self.esperando_ilha = False
                self.b_fim.setEnabled(True)
                self.b_fim.setText("Tentar de novo")
                self.fim_erro.setText("A ilha não apareceu. Confira o ícone do Jarvis perto do relógio; "
                                      "se não estiver lá, clique em Tentar de novo ou veja os detalhes.")
                self.fim_log.show()
                JA_ABRIU[0] = False

        def _ilha_apareceu(self):
            self.espera_timer.stop()
            self.esperando_ilha = False
            self.concluido = True
            self.b_fim.setText("Pronto!")
            QTimer.singleShot(600, self.close)

        # --- logica
        _ROTULOS = ["01 / SUA CONTA", "01 / SEU E-MAIL", "01 / ENTRAR", "01 / NOVA SENHA", "02 / SUA ROTINA",
                    "03 / FERRAMENTAS", "04 / VOZ", "05 / CÉREBRO", "06 / NOTAS", "PREPARANDO", "PRONTO"]
        CADASTRO, CODIGO, ENTRAR, RECUPERAR, ROTINA, FERR, VOZ, CEREBRO, NOTAS, PREP = range(10)

        def _voltar(self):
            i = self.pilha.currentIndex()
            if i == self.RECUPERAR:
                self._ir(self.ENTRAR)
            elif i in (self.CODIGO, self.ENTRAR):
                self._ir(self.CADASTRO)
            else:
                self._ir(i - 1)

        def _ir(self, i):
            i = max(0, min(self.pilha.count() - 1, i))
            self.pilha.setCurrentIndex(i)
            self.cab.rotulo, self.cab.passo = self._ROTULOS[i], 0 if i < self.ROTINA else min(i - 3, 5)
            self.cab.update()
            fim = self.pilha.count() - 1
            self.b_voltar.setVisible(i in (self.CODIGO, self.ENTRAR, self.RECUPERAR)
                                     or (self.ROTINA < i < fim and not self.baixando))
            nome = self.nome.text().strip() or "você"
            if i == self.CADASTRO:
                self._validar()
            elif i == self.CODIGO:
                self.olhos, self.ilha_txt = "linhas", ("Confira seu e-mail", "O código chega em instantes")
                self.cod.setFocus()
            elif i == self.ENTRAR:
                self.olhos, self.ilha_txt = "olhos", ("Que bom te ver!", "Entre na sua conta")
                if not self.ent_email.text():
                    self.ent_email.setText(self.cad_email.text())
            elif i == self.RECUPERAR:
                self.olhos, self.ilha_txt = "linhas", ("Nova senha", "Eu te ajudo a voltar")
            elif i == self.ROTINA:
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
            if i == self.CADASTRO:
                self.ilha_txt = ("Boas-vindas ao Jarvis!", "Vamos criar sua conta")
            self.update()

        def _validar(self):
            ok = bool(self.nome.text().strip()) and self.cad_aceite.isChecked() and bool(self.cad_nasc.text()) \
                and bool(self.cad_cpf.text()) and (self.completar or (bool(self.cad_email.text()) and bool(self.cad_senha.text())))
            self.b1.setEnabled(ok)
            self.olhos = "olhos" if ok else "onda"

        # --- conta: chamadas em segundo plano (a janela nao trava)
        def _rede(self, botao, fn, depois):
            antigo = botao.text()
            botao.setEnabled(False)
            botao.setText("Aguarde…")

            def run():
                try:
                    res = fn()
                except ErroConta as e:
                    res = e
                except Exception as e:  # noqa: BLE001
                    res = ErroConta(f"Algo deu errado: {e}")
                self.sinais.rede.emit((botao, antigo, depois, res))
            threading.Thread(target=run, daemon=True).start()

        def _rede_fim(self, pacote):
            botao, antigo, depois, res = pacote
            botao.setText(antigo)
            botao.setEnabled(True)
            depois(res)

        def _dados_cadastro(self):
            """Confere os campos. Devolve (nome, nascimento, cpf) ou None, mostrando o erro."""
            nome = self.nome.text().strip()
            nasc = jarvis_conta.data_nascimento(self.cad_nasc.text())
            cpf = self.cad_cpf.text()
            erro = ("Digite seu nome." if not nome else
                    "" if self.completar or jarvis_conta.email_valido(self.cad_email.text()) else "Esse e-mail não parece certo.")
            erro = erro or ("Data de nascimento inválida (use dd/mm/aaaa)." if nasc is None else
                            "Esse CPF não é válido. Confira os números." if not jarvis_conta.cpf_valido(cpf) else
                            "" if self.completar else jarvis_conta.problema_senha(self.cad_senha.text()))
            erro = erro or ("" if self.cad_aceite.isChecked() else "Para continuar, aceite o aviso de privacidade.")
            self.cad_erro.setText(erro)
            return None if erro else (nome, nasc, cpf)

        def _criar_conta(self):
            dados = self._dados_cadastro()
            if not dados:
                return
            self.pendente = dados
            if self.completar:
                self._pos_login(self.b1)
                return
            email, senha = self.cad_email.text().strip(), self.cad_senha.text()

            def depois(r):
                if isinstance(r, ErroConta):
                    if r.codigo == "ja_existe":
                        self.ent_email.setText(email)
                    self.cad_erro.setText(str(r))
                    return
                if jarvis_conta.logado():          # projeto sem confirmacao por e-mail
                    self._pos_login(self.b1)
                else:
                    self._abrir_codigo(email)
            self._rede(self.b1, lambda: jarvis_conta.cadastrar(email, senha, dados[0]), depois)

        def _abrir_codigo(self, email):
            self.cod_email = email
            self.cod.clear()
            self.cod_erro.setText("")
            self.pag_cod.sub.setText(f"Enviei um código de 6 dígitos para {email}. Ele vale por 1 hora. "
                                     "Olhe também a caixa de spam.")
            self._ir(self.CODIGO)

        def _confirmar_codigo(self):
            cod = jarvis_conta.so_digitos(self.cod.text())
            if len(cod) != 6:
                self.cod_erro.setText("O código tem 6 dígitos.")
                return

            def depois(r):
                if isinstance(r, ErroConta):
                    self.cod_erro.setText(str(r))
                else:
                    self._pos_login(self.b_cod)
            self._rede(self.b_cod, lambda: jarvis_conta.confirmar_codigo(self.cod_email, cod), depois)

        def _reenviar(self):
            def depois(r):
                self.cod_erro.setStyleSheet("color:#B42318;" if isinstance(r, ErroConta) else "color:#4E7A12;")
                self.cod_erro.setText(str(r) if isinstance(r, ErroConta) else "Pronto, mandei um código novo.")
            self._rede(self.cod_reenviar, lambda: jarvis_conta.reenviar_codigo(self.cod_email), depois)

        def _entrar(self):
            email, senha = self.ent_email.text().strip(), self.ent_senha.text()
            if not jarvis_conta.email_valido(email) or not senha:
                self.ent_erro.setText("Digite seu e-mail e sua senha.")
                return
            self.ent_erro.setText("")

            def depois(r):
                if isinstance(r, ErroConta):
                    if r.codigo == "nao_confirmado":
                        self._rede(self.b_ent, lambda: jarvis_conta.reenviar_codigo(email), lambda _r: self._abrir_codigo(email))
                    else:
                        self.ent_erro.setText(str(r))
                    return
                self.pendente = None
                self._pos_login(self.b_ent)
            self._rede(self.b_ent, lambda: jarvis_conta.entrar(email, senha), depois)

        def _abrir_recuperar(self):
            self.rec_email.setText(self.ent_email.text())
            self.rec_cod.hide()
            self.rec_senha.hide()
            self.rec_erro.setText("")
            self.b_rec.setText("Enviar código")
            self._ir(self.RECUPERAR)

        def _recuperar(self):
            email = self.rec_email.text().strip()
            if not jarvis_conta.email_valido(email):
                self.rec_erro.setText("Esse e-mail não parece certo.")
                return
            if self.rec_cod.isHidden():
                def depois(r):
                    if isinstance(r, ErroConta):
                        self.rec_erro.setText(str(r))
                        return
                    self.pag_rec.sub.setText(f"Se {email} tiver conta, o código chega em instantes. "
                                             "Digite o código e a senha nova.")
                    self.rec_cod.show()
                    self.rec_senha.show()
                    self.rec_cod.setFocus()
                    self.b_rec.setText("Salvar senha nova")
                self._rede(self.b_rec, lambda: jarvis_conta.pedir_recuperacao(email), depois)
                return
            cod, nova = jarvis_conta.so_digitos(self.rec_cod.text()), self.rec_senha.text()
            erro = "O código tem 6 dígitos." if len(cod) != 6 else jarvis_conta.problema_senha(nova)
            self.rec_erro.setText(erro)
            if erro:
                return

            def depois2(r):
                if isinstance(r, ErroConta):
                    self.rec_erro.setText(str(r))
                else:
                    self.pendente = None
                    self._pos_login(self.b_rec)
            self._rede(self.b_rec, lambda: jarvis_conta.redefinir_senha(email, cod, nova), depois2)

        def _pos_login(self, botao):
            """Ja tem sessao: grava o perfil pendente ou busca o existente, e segue para a rotina."""
            pend = self.pendente

            def fn():
                if pend:
                    jarvis_conta.salvar_perfil(*pend)
                    return {"nome": pend[0]}
                return jarvis_conta.perfil()

            def depois(r):
                erro_lbl = self.cad_erro if self.pilha.currentIndex() == self.CADASTRO else (
                    self.cod_erro if self.pilha.currentIndex() == self.CODIGO else
                    self.rec_erro if self.pilha.currentIndex() == self.RECUPERAR else self.ent_erro)
                if isinstance(r, ErroConta):
                    if r.codigo == "rede" and _ler().get("usuario_nome") and not pend:
                        self._ir(self.ROTINA)      # sem internet, mas ja tinha conta neste PC: deixa seguir
                        return
                    if pend:                        # ex.: CPF repetido; volta ao cadastro para corrigir
                        self._modo_completar()
                        self.cad_erro.setText(str(r))
                    else:
                        erro_lbl.setText(str(r))
                    return
                if not r:                            # logou, mas o perfil ainda nao existe
                    self._modo_completar()
                    self.cad_erro.setText("Falta completar seu cadastro.")
                    return
                self.pendente, self.completar = None, False
                self.nome.setText(str(r.get("nome", ""))[:30])
                cfg = _ler()
                cfg["usuario_nome"] = self.nome.text().strip()
                cfg["conta_email"] = jarvis_conta.sessao().get("email", "")
                _gravar(cfg)
                if r.get("objetivos"):
                    for o in self.ops_rotina:
                        o.setChecked(o.chave in r["objetivos"])
                self._ir(self.ROTINA)
            self._rede(botao, fn, depois)

        def _modo_completar(self):
            """Logado sem perfil: o cadastro pede so nome, nascimento, CPF e o aceite."""
            self.completar = True
            self.cad_email.hide()
            self.cad_senha.hide()
            self.cad_entrar.hide()
            self.cad_sociais.hide()
            if not self.nome.text().strip():
                self.nome.setText(str(jarvis_conta.sessao().get("nome", ""))[:30])
            self.pag_cad.titulo.setText("Complete seu cadastro")
            em = jarvis_conta.sessao().get("email", "")
            self.pag_cad.sub.setText((f"Conta: {em}. " if em else "") + "Faltam só estes dados. Todos são obrigatórios.")
            self.b1.setText("Salvar e continuar")
            self._ir(self.CADASTRO)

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
            if i < self.ROTINA:
                return
            if i == self.VOZ and self._escolha(self.g_voz) == "kokoro" and not self.voz_ok:
                self._baixar_voz()
                return
            if i == self.NOTAS:
                self._concluir()
                return
            if i == self.pilha.count() - 1:
                if INSTALANDO:
                    self._abrir_e_esperar()
                else:              # aberto pelo proprio Jarvis: a ilha sobe logo em seguida, neste mesmo programa
                    self.concluido = True
                    self.close()
                return
            self._ir(i + 1)

        @staticmethod
        def _objetivos_na_conta(objetivos):
            try:
                jarvis_conta.salvar_objetivos(objetivos)
            except Exception as e:  # noqa: BLE001  (sem internet: fica so no PC, tudo bem)
                print("objetivos na conta:", e)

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
            threading.Thread(target=lambda: self._objetivos_na_conta(objetivos), daemon=True).start()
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
            i = self.pilha.currentIndex()
            if INSTALANDO and not self.concluido and _ler().get("setup_ok") and i >= self.PREP:
                # depois das escolhas, o X nao some com a tela: na preparacao so minimiza (o download continua);
                # em "Tudo pronto" vale como "Comecar a usar" e a janela espera a ilha aparecer
                e.ignore()
                if i == self.PREP:
                    self.showMinimized()
                else:
                    self._abrir_e_esperar()
                return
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
    if INSTALANDO and _ler().get("setup_ok") and not janela.concluido:
        # fechou no X em "Preparando seu espaco" ou em "Tudo pronto": as escolhas ja foram feitas,
        # entao espera o download terminar (escondido) e conta como concluido para a ilha abrir
        p = janela.prep_proc
        if p is not None and p.poll() is None:
            p.wait()
        janela.concluido = deps_ok()
    return bool(janela.concluido and _ler().get("setup_ok"))


if __name__ == "__main__":
    if INSTALANDO and _ler().get("setup_ok") and deps_ok():
        abrir_jarvis()          # reinstalacao/atualizacao: nada a perguntar nem a baixar
        sys.exit(0)
    ok = executar()
    print("concluido" if ok else "cancelado")
    if INSTALANDO and ok and not JA_ABRIU[0]:
        abrir_jarvis()          # se ainda faltar biblioteca, o jarvis_silencioso.cmd volta para a preparacao

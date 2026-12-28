"""Tela de primeira configuracao do Jarvis (roda uma vez por computador).

Segue as telas do Figma "JARVIS": login, cadastro (nome, e-mail, nascimento, CPF, senha e aceite de privacidade),
codigo por e-mail, "Esqueci a senha" em quatro passos (Supabase, ver jarvis_conta.py), rotina, integracoes,
voz e atalhos, cerebro, "Preparando seu espaco" e o espaco de trabalho do final.
Fontes e icones da marca ficam em jarvis_marca.py. Grava as escolhas em jarvis_config.json (setup_ok = true ao
concluir). Tudo pode ser mudado depois em Ajustes.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.request

import jarvis_rede  # noqa: F401  (certificados pelo Windows)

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
    for cand in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
                 os.path.join(PASTA, "ollama", "ollama.exe")):          # portatil, baixado pelo Jarvis
        if os.path.exists(cand):
            return cand
    return ""


def abrir_jarvis() -> None:
    vbs = os.path.join(PASTA, "Jarvis.vbs")
    try:
        subprocess.Popen([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "wscript.exe"), vbs],
                         cwd=PASTA, creationflags=0x08000000)
    except OSError:
        pass


_CAPTURA_MODAL = [""]      # so no teste visual (--captura): arquivo onde salvar o proximo modal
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


def falta_cerebro() -> bool:
    """Ja configurado, mas sem nenhum cerebro que responda (nuvem sem chave e sem o Gemma local instalado).

    Sem cerebro o Jarvis ouve e fica mudo; entao ele abre direto na escolha do cerebro e so segue depois de conectar.
    """
    try:
        import jarvis_conexoes
        return bool(_ler().get("setup_ok")) and not jarvis_conexoes.cerebro_pronto()
    except Exception:  # noqa: BLE001
        return False


def precisa() -> bool:
    """True quando este computador ainda nao passou pela primeira configuracao (ou esta sem cerebro)."""
    return not _ler().get("setup_ok") or "--setup" in sys.argv or falta_cerebro()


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


# ---------------------------------------------------------------- identidade (Figma "JARVIS")
LIMA = "#C6FA33"          # verde-limao da marca
ESCURO = "#0D100A"        # preto do robo
TINTA = "#141C13"         # titulos
CINZA = "#495445"         # textos de apoio
MUSGO = "#42563A"         # links e rotulos mono
VERDE = "#567425"         # passo atual, borda de foco e de selecionado
ERRO = "#B42318"
AJUDA_URL = "https://github.com/heitormota20-alt/Jarvis#readme"
ATALHO_PAINEL = "Ctrl + Alt + J"      # atalho global real (jarvis_ilha._hotkey): pergunta rapida

OBJETIVOS = [   # chave, texto do cartao, (titulo, subtitulo) da "ilha" do painel verde, dica do final, icone da ilha
    ("foco", "Aumentar o meu foco", ("Modo foco", "Mantenha a atenção no que importa"),
     "Foco: diga “modo foco 25 minutos”.", "alvo"),
    ("tarefas", "Me lembrar das minhas tarefas", ("Criar lembrete", "Lembre-se das tarefas no momento certo"),
     "Tarefas: “me lembra de pagar a conta amanhã às 9”.", "sino"),
    ("mensagens", "Me auxiliar com mensagens", ("Auxílio com mensagens", "Escreva e revise suas mensagens"),
     "Mensagens: “manda pro João que chego em 10 minutos” (sempre pergunto antes de enviar).", "balao"),
    ("rotina", "Melhorar a minha rotina de trabalho", ("Criação de tarefas", "Transforme seus planos em tarefas"),
     "Rotina: diga “bom dia” para clima, agenda e notícias; “analisa meu disco” para limpar o PC.", "lista"),
]

# paginas (ordem do QStackedWidget); FIM = espaco de trabalho, que troca a janela inteira
ENTRAR, CADASTRO, CODIGO, REC_EMAIL, REC_COD, REC_NOVA, REC_OK, ROTINA, FERR, VOZ, CEREBRO, PREP, FIM = range(13)
RECUPERACAO = (REC_EMAIL, REC_COD, REC_NOVA, REC_OK)
CABECALHO = {   # rotulo, quantos tracinhos, qual esta ativo
    ENTRAR: ("01 / ACESSO", 2, 0), CADASTRO: ("01 / SEU NOME", 5, 0), CODIGO: ("CONFIRMAÇÃO / CADASTRO", 0, 0),
    REC_EMAIL: ("01 / RECUPERAÇÃO", 4, 0), REC_COD: ("02 / RECUPERAÇÃO", 4, 1), REC_NOVA: ("03 / RECUPERAÇÃO", 4, 2),
    REC_OK: ("04 / RECUPERAÇÃO", 4, 3), ROTINA: ("02 / SUA ROTINA", 5, 1), FERR: ("03 / INTEGRAÇÕES", 5, 2),
    VOZ: ("04 / VOZ E ATALHOS", 5, 3), CEREBRO: ("05 / CÉREBRO DO JARVIS", 5, 4), PREP: ("CONFIGURAÇÃO / FINALIZAÇÃO", 5, 4),
}

AVISO_PRIVACIDADE = [
    "Para criar sua conta, o Jarvis guarda nome, e-mail, data de nascimento, CPF e os objetivos que você escolher. "
    "Eles ficam num banco protegido (Supabase), onde só você vê e muda os seus dados.",
    "Para que servem: identificar sua conta, recuperar o acesso e evitar contas repetidas (o CPF).",
    "Suas rotinas também ficam guardadas na sua conta, para aparecerem em outro computador quando você entrar. "
    "Elas podem ter nomes de contatos e textos de mensagens que você mesmo escreveu.",
    "O resto (conversas, notas, tarefas, configurações) continua só neste computador. "
    "Não vendemos nem compartilhamos seus dados.",
    "Pela LGPD, você pode pedir para ver, corrigir ou apagar seus dados a qualquer momento.",
]

AJUDA_FAQ = [
    ("O código não chegou. E agora?", "Confira a pasta de spam e o endereço informado antes de pedir outro código."),
    ("Como recupero minha senha?", "No login, clique em “Esqueci minha senha” e siga as instruções enviadas por e-mail."),
    ("Preciso conectar minhas ferramentas?",
     "Não. Integrações e acesso ao microfone são opcionais. Você pode ajustar as permissões depois."),
]


def executar() -> bool:
    """Mostra o primeiro uso (conta, rotina, integracoes, voz, cerebro) e espera concluir. True se terminou."""
    import array
    import math
    import time
    from collections import deque

    sys.path.insert(0, PASTA)
    import jarvis_conexoes
    import jarvis_conta
    import jarvis_marca
    from jarvis_conta import ErroConta

    from PySide6.QtCore import QEventLoop, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
    from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetricsF, QIcon, QKeySequence, QLinearGradient, QPainter,
                               QPainterPath, QPalette, QPen)
    from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QDialog, QFileDialog, QFrame, QHBoxLayout,
                                   QLabel, QLineEdit, QMenu, QPushButton, QScrollArea, QSizePolicy, QSpacerItem,
                                   QStackedWidget, QVBoxLayout, QWidget)

    app = QApplication.instance() or QApplication(sys.argv)
    FAM = jarvis_marca.carregar_fontes()
    tela0 = app.primaryScreen()
    disp = tela0.availableGeometry() if tela0 else None
    # a janela do Figma tem 1264 x 756; em tela menor tudo encolhe junto (K)
    K = 1.0 if disp is None else max(0.6, min(1.0, (disp.width() - 24) / 1264, (disp.height() - 24) / 756))
    if os.environ.get("JARVIS_ESCALA_TESTE"):      # so para conferir telas pequenas no teste visual
        K = max(0.6, min(1.0, float(os.environ["JARVIS_ESCALA_TESTE"])))
    DPR = tela0.devicePixelRatio() if tela0 else 1.0

    def s(v):
        return int(round(v * K))

    def sf(v):
        return v * K

    _RESERVA = {"inter": ["Segoe UI", "Arial"], "grotesk": ["Segoe UI Semibold", "Segoe UI", "Arial"],
                "mono": ["Cascadia Mono", "Consolas", "Courier New"]}

    def F(px, peso=400, tipo="inter", track=0.0, escala=True):
        """Fonte do Figma em pixels. escala=False: para desenhar com o pintor ja escalado (coordenadas do Figma)."""
        k = K if escala else 1.0
        f = QFont()
        fams = FAM.get(tipo, {})
        fam = fams.get(peso) or (next(iter(fams.values())) if fams else None)
        f.setFamilies(([fam] if fam else []) + _RESERVA[tipo])
        f.setPixelSize(max(6, int(round(px * k))) if escala else max(1, int(round(px))))
        f.setWeight(QFont.Weight(peso))
        if track:
            f.setLetterSpacing(QFont.AbsoluteSpacing, track * k)
        return f

    _pix = {}

    def pix(nome, larg, alt=0, cor="", design=False):
        """Icone do Figma nitido. design=True: tamanho em coordenadas do Figma (pintor ja escalado por K)."""
        chave = (nome, larg, alt, cor, design)
        if chave not in _pix:
            if design:
                _pix[chave] = jarvis_marca.pixmap(nome, larg, alt, cor, DPR * K)
            else:
                _pix[chave] = jarvis_marca.pixmap(nome, sf(larg), sf(alt) if alt else 0, cor, DPR)
        return _pix[chave]

    def cantos(r, tl=0.0, tr=0.0, br=0.0, bl=0.0):
        x, y, w, h = r.x(), r.y(), r.width(), r.height()
        p = QPainterPath()
        p.moveTo(x + tl, y)
        p.lineTo(x + w - tr, y)
        if tr:
            p.arcTo(x + w - 2 * tr, y, 2 * tr, 2 * tr, 90, -90)
        p.lineTo(x + w, y + h - br)
        if br:
            p.arcTo(x + w - 2 * br, y + h - 2 * br, 2 * br, 2 * br, 0, -90)
        p.lineTo(x + bl, y + h)
        if bl:
            p.arcTo(x, y + h - 2 * bl, 2 * bl, 2 * bl, 270, -90)
        p.lineTo(x, y + tl)
        if tl:
            p.arcTo(x, y, 2 * tl, 2 * tl, 180, -90)
        p.closeSubpath()
        return p

    def caixa_marcar(p, x, y, marcada, k=K):
        """Caixa de selecao do Figma (17 px). Marcada: traco verde-limao que sai da caixa."""
        p.setPen(QPen(QColor("#869571" if marcada else "#7B8771"), max(1.0, k)))
        p.setBrush(QColor("#FFFFFF" if marcada else "#FCFCFC"))
        p.drawRoundedRect(QRectF(x + 0.5 * k, y + 0.5 * k, 16 * k, 16 * k), 3.5 * k, 3.5 * k)
        if marcada:
            p.setPen(QPen(QColor("#C6FF10"), 4 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            c = QPainterPath(QPointF(x + 4 * k, y + 6.93 * k))
            c.lineTo(x + 9.73 * k, y + 13 * k)
            c.lineTo(x + 22 * k, y)
            p.drawPath(c)

    def seta(p, x, y, cor, k=K):
        """Seta para a direita do Figma (20 x 20, traco 1.375)."""
        p.setPen(QPen(QColor(cor), 1.375 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        c = QPainterPath(QPointF(x + 3.33 * k, y + 10 * k))
        c.lineTo(x + 15.83 * k, y + 10 * k)
        c.moveTo(x + 10.83 * k, y + 15 * k)
        c.lineTo(x + 15.83 * k, y + 10 * k)
        c.lineTo(x + 10.83 * k, y + 5 * k)
        p.drawPath(c)

    class Sinais(QObject):
        prog = Signal(float, str)
        rede = Signal(object)          # (botao, texto_antigo, depois, resultado) de uma chamada a conta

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

    # ---------------------------------------------------------------- animacao do robo (Figma, 6,1 s)
    def _suave(u):
        return u * u * (3 - 2 * u)

    def _chaves(t, ch):
        if t <= ch[0][0]:
            return ch[0][1]
        for (t0, v0), (t1, v1) in zip(ch, ch[1:]):
            if t <= t1:
                return v0 + (v1 - v0) * _suave((t - t0) / (t1 - t0) if t1 > t0 else 1.0)
        return ch[-1][1]

    def pose_robo(t):
        """(x, y, giro em graus, escala, opacidade): entrada de 1,5 s e depois o balanco em laco."""
        if t < 2.3:
            rot = _chaves(t, [(0, -8), (0.83, 5), (1.44, -2), (2.3, 0)])
        else:
            rot = _chaves((t - 2.3) % 3.8, [(0, 0), (0.95, 3), (2.22, -3), (3.6, 0), (3.8, 0)])
        if t < 1.5:
            x = _chaves(t, [(0, -26), (0.84, 5), (1.5, 0)])
        else:
            x = _chaves((t - 1.5) % 4.6, [(0, 0), (1.4, 5), (2.8, -4), (4.4, 0), (4.6, 0)])
        if t < 1.52:
            y = _chaves(t, [(0, 22), (0.86, -9), (1.52, 0)])
        else:
            y = _chaves((t - 1.52) % 4.58, [(0, 0), (1.23, -7), (2.51, 2), (3.63, -5), (4.38, 0), (4.58, 0)])
        esc = _chaves(t, [(0, 0.83), (0.86, 1.03), (1.48, 1.0)])
        op = _chaves(t, [(0, 0.26), (0.56, 1.0)])
        return x, y, rot, esc, op

    def desenhar_robo(p, t, expr, lapis=None):
        """Robo de 268 x 220 na origem (coordenadas do Figma). expr: onda, olhos, anotacoes, check."""
        preto = QColor(ESCURO)
        p.setPen(Qt.NoPen)
        p.setBrush(preto)
        p.drawRoundedRect(QRectF(128, 19, 12, 70), 6, 6)              # antena
        p.drawEllipse(QPointF(134, 20), 20, 20)
        p.drawRoundedRect(QRectF(0, 120, 40, 68), 15, 15)             # orelhas
        p.drawRoundedRect(QRectF(228, 120, 40, 68), 15, 15)
        p.drawRoundedRect(QRectF(26, 70, 216, 150), 53, 53)           # cabeca
        p.setBrush(QColor(LIMA))
        p.drawRoundedRect(QRectF(50, 95, 168, 100), 32, 32)           # visor
        p.setBrush(preto)
        if expr == "onda":
            for i, (x, h) in enumerate(((16, 17), (29, 35), (42, 26), (55, 13), (85, 13), (98, 26), (111, 35), (124, 18))):
                hh = max(8.0, h * (0.55 + 0.45 * abs(math.sin(t * 3.1 + i * 0.85))))
                p.drawRoundedRect(QRectF(60 + x, 142 - hh / 2, 8, hh), 4, 4)
        elif expr == "olhos":
            fech = 0.12 if (t % 4.2) > 4.06 else 1.0
            for cx in (99.5, 168.5):
                p.drawEllipse(QPointF(cx, 142.5), 15.5, 17.5 * fech)
        elif expr == "check":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(preto, 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            c = QPainterPath(QPointF(120.5, 145.5))
            c.lineTo(129.5, 154.5)
            c.lineTo(147.5, 135.5)
            p.drawPath(c)
        elif expr == "anotacoes":                                  # o lapis escreve as tres linhas
            ciclo = t % 4.2
            larguras = (68, 82, 57)
            pos_lapis = None
            for j, wl in enumerate(larguras):
                ini = 0.3 + j * 1.0
                f = max(0.0, min(1.0, (ciclo - ini) / 0.85))
                y = 110 + 15 + j * 18
                p.setBrush(QColor(13, 16, 10, 171))
                p.drawEllipse(QRectF(84, y - 0.75, 6, 6))
                p.setBrush(preto)
                if f > 0:
                    p.drawRoundedRect(QRectF(98, y, wl * f, 4.5), 2.25, 2.25)
                if 0 < f < 1:
                    pos_lapis = (98 + wl * f, y + 2.25)
            if pos_lapis and lapis is not None:
                p.drawPixmap(QRectF(pos_lapis[0] - 1, pos_lapis[1] - 25, 32, 32), lapis, QRectF(lapis.rect()))

    # ---------------------------------------------------------------- pecas
    class Texto(QWidget):
        """Texto com quebra de linha e altura de linha exatas, como no Figma. Some quando fica vazio."""

        def __init__(self, texto="", px=15, peso=400, tipo="inter", cor=CINZA, linha=None, track=0.0, largura=400,
                     alinhar=Qt.AlignLeft, min_px=0, max_linhas=0):
            super().__init__()
            self._px, self._peso, self._tipo, self._track = px, peso, tipo, track
            self.cor = QColor(cor)
            self.lh = linha or round(px * 1.35)
            self.larg, self.alinhar = largura, alinhar
            self.min_px, self.max_linhas = min_px, max_linhas
            self.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.setText(texto)

        def text(self):
            return self.txt

        def setText(self, t):
            self.txt = str(t or "")
            px = self._px
            while True:
                self.f = F(px, self._peso, self._tipo, self._track)
                self.linhas = self._quebrar()
                if not (self.max_linhas and self.min_px and len(self.linhas) > self.max_linhas and px > self.min_px):
                    break
                px -= 1
            self.alt_linha = sf(self.lh * px / self._px)
            self.setFixedSize(int(math.ceil(sf(self.larg))), int(math.ceil(len(self.linhas) * self.alt_linha)) if self.txt else 0)
            self.setVisible(bool(self.txt))
            self.update()

        def setCor(self, c):
            self.cor = QColor(c)
            self.update()

        def _quebrar(self):
            fm = QFontMetricsF(self.f)
            larg = sf(self.larg)
            linhas = []
            for par in self.txt.split("\n"):
                atual = ""
                for pal in par.split(" "):
                    tent = f"{atual} {pal}" if atual else pal
                    if not atual or fm.horizontalAdvance(tent) <= larg + 0.5:
                        atual = tent
                    else:
                        linhas.append(atual)
                        atual = pal
                linhas.append(atual)
            return linhas

        def paintEvent(self, _e):
            if not self.txt:
                return
            p = QPainter(self)
            p.setRenderHint(QPainter.TextAntialiasing)
            p.setFont(self.f)
            p.setPen(self.cor)
            for i, ln in enumerate(self.linhas):
                p.drawText(QRectF(0, i * self.alt_linha, self.width(), self.alt_linha), self.alinhar | Qt.AlignVCenter, ln)

    class Aviso(QWidget):
        """Mensagem (erro ou aviso) que so ocupa espaco quando tem texto."""

        def __init__(self, px=12, peso=600, cor=ERRO, linha=17, topo=8, largura=400):
            super().__init__()
            lay = QVBoxLayout(self)
            lay.setContentsMargins(0, s(topo), 0, 0)
            lay.setSpacing(0)
            self.t = Texto("", px, peso, cor=cor, linha=linha, largura=largura)
            lay.addWidget(self.t)
            self.hide()

        def text(self):
            return self.t.text()

        def setText(self, txt):
            self.t.setText(txt)
            self.setVisible(bool(txt))

        def setCor(self, c):
            self.t.setCor(c)

    class Entrada(QLineEdit):
        def __init__(self, moldura):
            super().__init__()
            self.moldura = moldura

        def focusInEvent(self, e):
            super().focusInEvent(e)
            self.moldura.update()

        def focusOutEvent(self, e):
            super().focusOutEvent(e)
            self.moldura.update()

    class Moldura(QWidget):
        """Caixa do campo: borda verde no foco e vermelha no erro."""

        def __init__(self, altura, fundo, borda):
            super().__init__()
            self.setFixedHeight(s(altura))
            self.fundo, self.borda, self.erro, self.entrada = QColor(fundo), QColor(borda), False, None
            self.setCursor(Qt.IBeamCursor)

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            foco = self.entrada is not None and self.entrada.hasFocus()
            p.setPen(QPen(QColor(ERRO) if self.erro else QColor(VERDE) if foco else self.borda, max(1.0, K)))
            p.setBrush(self.fundo)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), sf(10), sf(10))

        def mousePressEvent(self, _e):
            if self.entrada is not None:
                self.entrada.setFocus()

    class Campo(QWidget):
        """Rotulo + caixa de texto (+ icone, + olho da senha) + mensagem de erro embaixo."""

        def __init__(self, rotulo, dica, icone="", senha=False, altura=52, rot_px=13, fundo="#FDFDFD", borda="#D5D7D2",
                     largura=400, maximo=80, gap=6):
            super().__init__()
            self.setFixedWidth(s(largura))
            v = QVBoxLayout(self)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(0)
            self.rot = Texto(rotulo, rot_px, 600, cor=TINTA, linha=19 if rot_px >= 14 else 18, largura=largura)
            v.addWidget(self.rot)
            if rotulo:
                v.addSpacing(s(gap))
            self.mol = Moldura(altura, fundo, borda)
            h = QHBoxLayout(self.mol)
            h.setContentsMargins(s(15 if icone else 16), 0, s(14), 0)
            h.setSpacing(s(10))
            if icone:
                ic = QPushButton()
                ic.setFlat(True)
                ic.setFocusPolicy(Qt.NoFocus)
                ic.setStyleSheet("QPushButton{border:none;background:transparent;padding:0;}")
                pm = pix(icone, 18)
                if pm is not None:
                    ic.setIcon(QIcon(pm))
                ic.setIconSize(QSize(s(18), s(18)))
                ic.setFixedSize(s(18), s(18))
                ic.clicked.connect(lambda: self.ent.setFocus())
                h.addWidget(ic)
            self.ent = Entrada(self.mol)
            self.mol.entrada = self.ent
            self.ent.setPlaceholderText(dica)
            self.ent.setMaxLength(maximo)
            self.ent.setFrame(False)
            self.ent.setFont(F(14 if altura >= 50 or rot_px >= 14 else 13))
            self.ent.setStyleSheet("QLineEdit{background:transparent;border:none;color:#141C13;padding:0;"
                                   "selection-background-color:#C6FA33;selection-color:#141C13;}")
            pal = self.ent.palette()
            pal.setColor(QPalette.PlaceholderText, QColor("#596654"))
            self.ent.setPalette(pal)
            h.addWidget(self.ent, 1)
            if senha:
                self.ent.setEchoMode(QLineEdit.Password)
                olho = QPushButton()
                olho.setFlat(True)
                olho.setFocusPolicy(Qt.NoFocus)
                olho.setCursor(Qt.PointingHandCursor)
                olho.setToolTip("Mostrar ou esconder a senha")
                olho.setStyleSheet("QPushButton{border:none;background:transparent;padding:0;}")
                pm = pix("olho_senha", 19)
                if pm is not None:
                    olho.setIcon(QIcon(pm))
                olho.setIconSize(QSize(s(19), s(19)))
                olho.setFixedSize(s(22), s(22))
                olho.clicked.connect(lambda: self.ent.setEchoMode(
                    QLineEdit.Normal if self.ent.echoMode() == QLineEdit.Password else QLineEdit.Password))
                h.addWidget(olho)
            v.addWidget(self.mol)
            self.caixa_erro = QWidget()
            ve = QVBoxLayout(self.caixa_erro)
            ve.setContentsMargins(0, s(5), 0, 0)
            self.err = Texto("", 11, 600, cor=ERRO, linha=16, largura=largura)
            ve.addWidget(self.err)
            self.caixa_erro.hide()
            v.addWidget(self.caixa_erro)
            self.ent.textEdited.connect(lambda _t: self.erro(""))

        def text(self):
            return self.ent.text()

        def setText(self, t):
            self.ent.setText(t)

        def erro(self, msg):
            self.mol.erro = bool(msg)
            self.err.setText(msg)
            self.caixa_erro.setVisible(bool(msg))
            self.mol.update()

    class Botao(QPushButton):
        """Botao principal: verde-limao com seta; cinza quando desligado; escuro no espaco de trabalho."""

        def __init__(self, texto, altura=52, com_seta=True, centro=False, escuro=False, largura=400):
            super().__init__(texto)
            self.altura, self.com_seta, self.centro, self.escuro = altura, com_seta, centro, escuro
            self.setFixedHeight(s(altura))
            if largura:
                self.setFixedWidth(s(largura))
            self.setCursor(Qt.PointingHandCursor)
            self.setFont(F(15 if altura >= 50 else 14, 600))

        def enterEvent(self, e):
            super().enterEvent(e)
            self.update()

        def leaveEvent(self, e):
            super().leaveEvent(e)
            self.update()

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            ok, sobre = self.isEnabled(), self.isEnabled() and self.underMouse()
            if self.escuro:
                fundo, borda, cor = QColor("#26331F" if sobre else TINTA), QColor(TINTA), QColor(LIMA)
            elif ok:
                fundo, borda, cor = QColor("#D3FF5C" if sobre else LIMA), QColor("#A9DA1C"), QColor("#18200B")
            else:
                fundo, borda, cor = QColor("#E1E3DD"), QColor("#CFD3CA"), QColor("#595F52")
            p.setPen(QPen(borda, max(1.0, K)))
            p.setBrush(fundo)
            raio = sf(10 if self.altura >= 50 else 9)
            p.drawRoundedRect(r, raio, raio)
            p.setFont(self.font())
            p.setPen(cor)
            if self.centro:
                p.drawText(r, Qt.AlignCenter, self.text())
            else:
                p.drawText(r.adjusted(sf(17), 0, -sf(44), 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())
            if self.com_seta:
                seta(p, r.right() - sf(17) - sf(20), r.center().y() - sf(10),
                     LIMA if self.escuro else "#26340D" if ok else "#595F52")

    class Link(QPushButton):
        def __init__(self, texto, cor=MUSGO, sublinhado=True, px=13, peso=600):
            super().__init__(texto)
            self.setFlat(True)
            self.setCursor(Qt.PointingHandCursor)
            f = F(px, peso)
            f.setUnderline(sublinhado)
            self.setFont(f)
            self.setStyleSheet(f"QPushButton{{border:none;background:transparent;color:{cor};padding:0;text-align:left;}}"
                               f"QPushButton:hover{{color:{TINTA};}}QPushButton:disabled{{color:{CINZA};}}")
            self.setFixedHeight(s(20))
            self._ajustar()

        def setText(self, t):
            super().setText(t)
            self._ajustar()

        def _ajustar(self):
            self.setFixedWidth(int(math.ceil(QFontMetricsF(self.font()).horizontalAdvance(self.text()))) + s(3))

    class Caixa(QAbstractButton):
        """Caixa de marcar com texto ao lado ("Lembrar de mim")."""

        def __init__(self, texto="", px=13, peso=500, cor=CINZA):
            super().__init__()
            self.setCheckable(True)
            self.setCursor(Qt.PointingHandCursor)
            self.setText(texto)
            self.setFont(F(px, peso))
            self.cor = QColor(cor)
            larg = sf(26) + (QFontMetricsF(self.font()).horizontalAdvance(texto) + sf(4) if texto else 0)
            self.setFixedSize(int(math.ceil(larg)), s(20))

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            caixa_marcar(p, 0, self.height() / 2 - sf(8.5), self.isChecked())
            if self.text():
                p.setFont(self.font())
                p.setPen(self.cor)
                p.drawText(QRectF(sf(26), 0, self.width() - sf(26), self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())

    class OpcaoRotina(QAbstractButton):
        """Cartao de escolha da etapa "Sua rotina" (49 px)."""

        def __init__(self, texto, chave):
            super().__init__()
            self.setText(texto)
            self.chave = chave
            self.setCheckable(True)
            self.setCursor(Qt.PointingHandCursor)
            self.setFixedSize(s(400), s(49))

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            ck = self.isChecked()
            p.setPen(QPen(QColor("#D2DAC3" if ck else "#A6B68B" if self.underMouse() else "#D5D7D2"), max(1.0, K)))
            p.setBrush(QColor("#F9FAF5" if ck else "#FDFDFD"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), sf(10), sf(10))
            caixa_marcar(p, sf(16), self.height() / 2 - sf(8.5), ck)
            p.setFont(F(14, 500))
            p.setPen(QColor(TINTA))
            p.drawText(QRectF(sf(46), 0, self.width() - sf(60), self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())

        def enterEvent(self, e):
            super().enterEvent(e)
            self.update()

        def leaveEvent(self, e):
            super().leaveEvent(e)
            self.update()

    class Cartao(QAbstractButton):
        """Cartao de 59 px (integracoes, voz e atalhos, cerebro): sigla, titulo, descricao e acao a direita."""

        def __init__(self, sigla, titulo, desc, acao, sigla_px=12, clicavel=True, chave=""):
            super().__init__()
            self.sigla, self.titulo, self.desc, self.acao, self.sigla_px = sigla, titulo, desc, acao, sigla_px
            self.selo, self.marcado, self.clicavel, self.chave = "", False, clicavel, chave
            self.setFixedHeight(s(59))
            self.setMinimumWidth(s(300))
            self.setCursor(Qt.PointingHandCursor if clicavel else Qt.ArrowCursor)
            if not clicavel:
                self.setFocusPolicy(Qt.NoFocus)

        def mudar(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)
            self.update()

        def enterEvent(self, e):
            super().enterEvent(e)
            self.update()

        def leaveEvent(self, e):
            super().leaveEvent(e)
            self.update()

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            marcado = self.marcado or (self.isCheckable() and self.isChecked())
            r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            borda = VERDE if marcado else ("#A6B68B" if self.clicavel and self.underMouse() else "#D5DACF")
            p.setPen(QPen(QColor(borda), max(1.0, K)))
            p.setBrush(QColor("#F1F7E4" if marcado else "#FCFCFC"))
            p.drawRoundedRect(r, sf(10), sf(10))
            sg = QRectF(sf(12), (self.height() - sf(31)) / 2, sf(31), sf(31))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#F4F7EF"))
            p.drawRoundedRect(sg, sf(7), sf(7))
            if self.sigla in ("●", "○"):
                cheio = self.sigla == "●"
                p.setPen(Qt.NoPen if cheio else QPen(QColor("#86917F"), max(1.0, sf(1.1))))
                p.setBrush(QColor("#26340D") if cheio else Qt.NoBrush)
                raio = sf(5 if cheio else 4.5)
                p.drawEllipse(sg.center(), raio, raio)
            else:
                p.setPen(QColor(MUSGO))
                p.setFont(F(self.sigla_px, 500, "mono"))
                p.drawText(sg, Qt.AlignCenter, self.sigla)
            p.setPen(QColor(MUSGO))
            fa = F(11, 600)
            larg_acao = QFontMetricsF(fa).horizontalAdvance(self.acao) if self.acao else 0
            p.setFont(fa)
            p.drawText(QRectF(0, 0, self.width() - sf(12), self.height()), Qt.AlignVCenter | Qt.AlignRight, self.acao)
            x0 = sf(54)
            larg = self.width() - x0 - larg_acao - sf(23)
            y0 = (self.height() - sf(34)) / 2
            ft = F(13, 600)
            fmt = QFontMetricsF(ft)
            tit = fmt.elidedText(self.titulo, Qt.ElideRight, larg)
            p.setFont(ft)
            p.setPen(QColor(TINTA))
            p.drawText(QRectF(x0, y0, larg, sf(17)), Qt.AlignVCenter | Qt.AlignLeft, tit)
            if self.selo:
                fs = F(11, 500)
                p.setFont(fs)
                p.setPen(QColor("#B42318") if self.selo.startswith("Não") else QColor(VERDE))
                xs = x0 + fmt.horizontalAdvance(tit) + sf(8)
                p.drawText(QRectF(xs, y0, max(0.0, x0 + larg - xs), sf(17)), Qt.AlignVCenter | Qt.AlignLeft,
                           QFontMetricsF(fs).elidedText(self.selo, Qt.ElideRight, max(0.0, x0 + larg - xs)))
            fd = F(11)
            p.setFont(fd)
            p.setPen(QColor(CINZA))
            p.drawText(QRectF(x0, y0 + sf(19), larg, sf(15)), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetricsF(fd).elidedText(self.desc, Qt.ElideRight, larg))

    class CampoCodigo(QWidget):
        """Seis caixas do codigo (58 x 56). Aceita digitar, apagar e colar."""
        mudou = Signal()
        enviar = Signal()

        def __init__(self):
            super().__init__()
            self.dig, self.erro = "", False
            self.setFocusPolicy(Qt.StrongFocus)
            self.setCursor(Qt.IBeamCursor)
            self.setFixedSize(s(58) * 6 + s(10) * 5, s(56))

        def text(self):
            return self.dig

        def clear(self):
            self.dig, self.erro = "", False
            self.update()

        def _colar(self, txt):
            self.dig = (self.dig + jarvis_conta.so_digitos(txt))[:6]
            self.erro = False
            self.update()
            self.mudou.emit()

        def keyPressEvent(self, e):
            if e.matches(QKeySequence.Paste):
                self._colar(QApplication.clipboard().text())
            elif e.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.enviar.emit()
            elif e.key() == Qt.Key_Backspace:
                self.dig, self.erro = self.dig[:-1], False
                self.update()
                self.mudou.emit()
            elif e.text() and e.text().isdigit():
                self._colar(e.text())
            else:
                super().keyPressEvent(e)

        def mousePressEvent(self, _e):
            self.setFocus()

        def focusInEvent(self, e):
            super().focusInEvent(e)
            self.update()

        def focusOutEvent(self, e):
            super().focusOutEvent(e)
            self.update()

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            atual = min(len(self.dig), 5)
            p.setFont(F(23, 500, "mono"))
            for i in range(6):
                r = QRectF(i * (s(58) + s(10)) + 0.5, 0.5, s(58) - 1, s(56) - 1)
                borda = ERRO if self.erro else (VERDE if self.hasFocus() and i == atual else "#D5DACF")
                p.setPen(QPen(QColor(borda), max(1.0, K)))
                p.setBrush(QColor("#FCFCFC"))
                p.drawRoundedRect(r, sf(10), sf(10))
                if i < len(self.dig):
                    p.setPen(QColor(TINTA))
                    p.drawText(r, Qt.AlignCenter, self.dig[i])
                elif self.hasFocus() and i == atual:
                    p.setPen(QPen(QColor(VERDE), max(1.0, sf(1.5))))
                    p.drawLine(QPointF(r.center().x(), r.center().y() - sf(11)), QPointF(r.center().x(), r.center().y() + sf(11)))

    class Reenvio(QPushButton):
        """'Reenviar em 00:28' que vira o link 'Reenviar código'."""

        def __init__(self):
            super().__init__("")
            self.setFlat(True)
            self.setFixedHeight(s(20))
            self.resta = 0
            self.timer = QTimer(self)
            self.timer.timeout.connect(self._tique)
            self._pintar()

        def iniciar(self, seg=30):
            self.resta = seg
            self.timer.start(1000)
            self._pintar()

        def _tique(self):
            self.resta -= 1
            if self.resta <= 0:
                self.timer.stop()
            self._pintar()

        def _pintar(self):
            espera = self.resta > 0
            f = F(13, 400 if espera else 600)
            f.setUnderline(not espera)
            self.setFont(f)
            self.setEnabled(not espera)
            self.setCursor(Qt.ArrowCursor if espera else Qt.PointingHandCursor)
            self.setText(f"Reenviar em 00:{self.resta:02d}" if espera else "Reenviar código")
            self.setStyleSheet(f"QPushButton{{border:none;background:transparent;padding:0;text-align:right;color:{MUSGO};}}"
                               f"QPushButton:disabled{{color:{CINZA};}}QPushButton:hover{{color:{TINTA};}}")
            self.setFixedWidth(int(math.ceil(QFontMetricsF(f).horizontalAdvance(self.text()))) + s(3))

    class Cabeca(QWidget):
        """Linha do topo do painel branco: "● 01 / SEU NOME" e os tracinhos de progresso."""

        def __init__(self):
            super().__init__()
            self.setFixedSize(s(400), s(28))
            self.rotulo, self.total, self.ativo = "", 0, 0

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            cy = self.height() / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#79A613"))
            p.drawRoundedRect(QRectF(0, cy - sf(3.5), sf(7), sf(7)), sf(3), sf(3))
            p.setPen(QColor("#46593D"))
            p.setFont(F(11, 500, "mono", 1.1))
            p.drawText(QRectF(sf(15), 0, self.width(), self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.rotulo)
            if not self.total:
                return
            larg = [25 if k == self.ativo else 15 for k in range(self.total)]
            x = self.width() - sf(sum(larg) + 5 * (self.total - 1))
            p.setPen(Qt.NoPen)
            for k, w in enumerate(larg):
                p.setBrush(QColor(VERDE if k == self.ativo else "#A6B68B" if k < self.ativo else "#D5DACF"))
                p.drawRoundedRect(QRectF(x, cy - sf(1.5), sf(w), sf(3)), sf(1.5), sf(1.5))
                x += sf(w + 5)

    class Bloco(QWidget):
        """Cartao claro dos modais (pergunta + resposta)."""

        def __init__(self, titulo, texto, largura=392):
            super().__init__()
            self.setFixedWidth(s(largura))
            v = QVBoxLayout(self)
            v.setContentsMargins(s(12), s(10), s(12), s(10))
            v.setSpacing(s(5))
            if titulo:
                v.addWidget(Texto(titulo, 13, 600, cor=TINTA, linha=18, largura=largura - 24))
            if texto:
                v.addWidget(Texto(texto, 12, cor=CINZA, linha=17, largura=largura - 24))

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#DCE2D6"), max(1.0, K)))
            p.setBrush(QColor("#F4F7EF"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), sf(9), sf(9))

    class Medidor(QWidget):
        """Nivel do microfone em 13 barrinhas (teste de voz)."""

        def __init__(self):
            super().__init__()
            self.setFixedSize(s(13 * 8 + 12 * 5), s(33))
            self.niveis = deque([0.0] * 13, maxlen=13)
            self.stream, self.ultimo = None, 0.0
            self.timer = QTimer(self)
            self.timer.timeout.connect(self._passo)

        def iniciar(self):
            """Abre o microfone. Devolve "" se deu certo ou a mensagem para mostrar."""
            try:
                import sounddevice as sd
            except Exception:  # noqa: BLE001
                return "O teste do microfone fica disponível quando a preparação terminar. Dá para testar depois, em Ajustes."
            try:
                self.stream = sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=1600, callback=self._cb)
                self.stream.start()
            except Exception:  # noqa: BLE001
                self.stream = None
                return "Não encontrei um microfone ligado. Confira o cabo ou o Bluetooth e tente de novo."
            self.timer.start(90)
            return ""

        def _cb(self, dados, _frames, _t, _st):
            a = array.array("h")
            a.frombytes(bytes(dados))
            if a:
                rms = math.sqrt(sum(x * x for x in a) / len(a))
                self.ultimo = max(0.0, min(1.0, (20 * math.log10(max(rms, 1.0) / 32768.0) + 58) / 46))

        def _passo(self):
            self.niveis.append(self.ultimo)
            self.update()

        def parar(self):
            self.timer.stop()
            if self.stream is not None:
                try:
                    self.stream.stop()
                    self.stream.close()
                except Exception:  # noqa: BLE001
                    pass
                self.stream = None

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            base = (8, 13, 20, 27, 31, 23, 16, 10, 15, 22, 17, 11, 7)       # desenho do Figma
            for i, n in enumerate(self.niveis):
                x = i * sf(13)
                h = sf(max(7, base[i]))
                p.setBrush(QColor("#DCE3D1"))                                  # trilho: a forma do Figma, apagada
                p.drawRoundedRect(QRectF(x, (self.height() - h) / 2, sf(8), h), sf(4), sf(4))
                h = sf(max(7.0, base[i] * min(1.0, n * 1.3)))                 # verde: o quanto o microfone escuta
                p.setBrush(QColor("#527A2B"))
                p.drawRoundedRect(QRectF(x, (self.height() - h) / 2, sf(8), h), sf(4), sf(4))

    class Modal(QDialog):
        """Janelinha do Figma (ajuda, teste de voz, privacidade): 440 px, cantos de 18."""

        def __init__(self, dono, rotulo, titulo, sub, botao="Entendi"):
            super().__init__(dono)
            self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setModal(True)
            self.setFixedWidth(s(440))
            v = QVBoxLayout(self)
            v.setContentsMargins(s(24), s(22), s(24), s(22))
            v.setSpacing(s(17))
            topo = QHBoxLayout()
            topo.setSpacing(s(7))
            ponto = QWidget()
            ponto.setFixedSize(s(7), s(7))
            ponto.setStyleSheet(f"background:#79A613;border-radius:{max(1, s(3))}px;")
            topo.addWidget(ponto)
            topo.addWidget(Texto(rotulo, 10, 500, "mono", cor=MUSGO, linha=16, track=1.0, largura=300))
            topo.addStretch(1)
            x = QPushButton("×")
            x.setCursor(Qt.PointingHandCursor)
            x.setFixedSize(s(30), s(30))
            x.setFont(F(21))
            x.setStyleSheet(f"QPushButton{{background:#F4F7EF;border:1px solid #D5DACF;border-radius:{s(7)}px;color:{MUSGO};"
                            f"padding:0 0 {s(3)}px 0;}}QPushButton:hover{{border:1px solid #A6B68B;}}")
            x.clicked.connect(self.reject)
            topo.addWidget(x)
            v.addLayout(topo)
            intro = QVBoxLayout()
            intro.setSpacing(s(4))
            intro.addWidget(Texto(titulo, 31, 700, "grotesk", cor=TINTA, linha=36, track=-1.0, largura=392))
            intro.addWidget(Texto(sub, 13, cor=CINZA, linha=20, largura=392))
            v.addLayout(intro)
            self.corpo = QVBoxLayout()
            self.corpo.setSpacing(s(9))
            v.addLayout(self.corpo)
            self.botao = Botao(botao, altura=44, com_seta=False, centro=True, largura=392)
            self.botao.clicked.connect(self.accept)
            v.addWidget(self.botao)

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#D5DACF"), max(1.0, K)))
            p.setBrush(QColor("#FCFCFC"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), sf(18), sf(18))

        def abrir(self):
            dono = self.parent()
            dono.sombra.setGeometry(dono.rect())
            dono.sombra.show()
            dono.sombra.raise_()
            self.adjustSize()
            g = dono.geometry()
            self.move(g.center().x() - self.width() // 2, g.center().y() - self.height() // 2)
            if _CAPTURA_MODAL[0]:                 # teste visual: salva a janela com o modal por cima e segue
                fundo = dono.grab()
                img = self.grab()
                p = QPainter(fundo)
                p.drawPixmap((fundo.width() - img.width()) // 2, (fundo.height() - img.height()) // 2, img)
                p.end()
                fundo.save(_CAPTURA_MODAL[0])
                _CAPTURA_MODAL[0] = ""
                dono.sombra.hide()
                return 0
            try:
                return self.exec()
            finally:
                dono.sombra.hide()

    class Sombra(QWidget):
        """Escurece a janela enquanto um modal esta aberto."""

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.fillPath(cantos(QRectF(self.rect()), sf(24), sf(24), sf(24), sf(24)), QColor(13, 20, 10, 95))

    # ---------------------------------------------------------------- painel verde (marca)
    class PainelMarca(QWidget):
        """Lado verde: retícula, robo animado, selo, ilha e (no acesso) a frase da marca."""

        def __init__(self):
            super().__init__()
            self.setFixedSize(s(624), s(712))
            self.setAttribute(Qt.WA_OpaquePaintEvent)
            self.modo, self.expr, self.logo_topo = "onboarding", "onda", False
            self.ilha, self.ciclo = ("Boas-vindas ao Jarvis!", "Como eu posso te chamar?"), []
            self.frase, self.contador = "O futuro,\ndo seu lado.", ""
            self.t0 = time.time()
            self._halo = {}
            self.lapis = pix("lapis", 32, 32, design=True)

        def reiniciar(self):
            self.t0 = time.time()
            self.update()

        def _reticula(self, cy):
            """Pontos da retícula do Figma (raio 290, grade de 11 px), desenhados uma vez e guardados."""
            if cy not in self._halo:
                from PySide6.QtGui import QPixmap
                pm = QPixmap(int(math.ceil(self.width() * DPR)), int(math.ceil(self.height() * DPR)))
                pm.setDevicePixelRatio(DPR)
                pm.fill(Qt.transparent)
                q = QPainter(pm)
                q.setRenderHint(QPainter.Antialiasing)
                q.scale(K, K)
                q.setPen(Qt.NoPen)
                q.setBrush(QColor(47, 66, 17, 97))          # #2F4211 com 38% de opacidade
                perfil = [(58, 0), (66, 0.47), (88, 2.17), (110, 3.18), (160, 3.18), (187, 2.82), (220, 1.97), (253, 0.97),
                          (286, 0.14), (292, 0)]
                cx = 312
                for j in range(53):
                    y = cy - 286 + 11 * j
                    x0 = cx - 286 + (5.5 if j % 2 else 0)
                    for i in range(53):
                        x = x0 + 11 * i
                        d = math.hypot(x - cx, y - cy)
                        if d <= 58 or d >= 292:
                            continue
                        for (d0, r0), (d1, r1) in zip(perfil, perfil[1:]):
                            if d <= d1:
                                r = r0 + (r1 - r0) * (d - d0) / (d1 - d0)
                                break
                        if r > 0.08:
                            q.drawEllipse(QPointF(x, y), r, r)
                q.end()
                self._halo[cy] = pm
            return self._halo[cy]

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(self.rect(), QColor("#151916"))
            p.fillPath(cantos(QRectF(self.rect()), bl=sf(24)), QColor(LIMA))
            acesso = self.modo == "acesso"
            p.drawPixmap(0, 0, self._reticula(308 if acesso else 332))
            p.scale(K, K)
            t = time.time() - self.t0
            topo = 195 if acesso else 230
            x, y, rot, esc, op = pose_robo(t)
            p.save()
            p.setOpacity(op)
            p.translate(178 + 134 + x, topo + 120 + y)
            p.rotate(rot)
            p.scale(esc, esc)
            p.translate(-134, -120)
            desenhar_robo(p, t, self.expr, self.lapis)
            p.restore()
            self._selo(p, 442 if acesso else 484)
            self._ilha(p, t)
            if acesso:
                if self.logo_topo:
                    lg = pix("logo", 136, 25.83, design=True)
                    if lg is not None:
                        p.drawPixmap(QRectF(42, 69, 136, 25.83), lg, QRectF(lg.rect()))
                p.setPen(QColor(ESCURO))
                p.setFont(F(50, 700, "grotesk", -2.4, escala=False))
                for i, ln in enumerate(self.frase.split("\n")):
                    p.drawText(QRectF(42, 520 + i * 49, 560, 49), Qt.AlignVCenter | Qt.AlignLeft, ln)
                p.setPen(QColor("#2B3818"))
                p.setFont(F(14, escala=False))
                p.drawText(QRectF(42, 634, 560, 20), Qt.AlignVCenter | Qt.AlignLeft,
                           "Seu assistente para transformar ideias em próximos passos.")
                p.fillRect(QRectF(42, 673, 540, 1), QColor(43, 56, 24, 99))
                p.setFont(F(9, 500, "mono", 0.9, escala=False))
                p.drawText(QRectF(42, 684, 540, 14), Qt.AlignVCenter | Qt.AlignLeft, "JARVIS / ESPAÇO DE TRABALHO")
                if self.contador:
                    p.drawText(QRectF(42, 684, 540, 14), Qt.AlignVCenter | Qt.AlignRight, self.contador)
            else:
                lg = pix("logo", 136, 25.83, design=True)
                if lg is not None:
                    p.drawPixmap(QRectF(241.5, 630, 136, 25.83), lg, QRectF(lg.rect()))

        def _selo(self, p, y):
            r = QRectF(223.5, y + 0.5, 172, 27)
            p.setPen(QPen(QColor("#3F5132"), 1))
            p.setBrush(QColor("#212D1D"))
            p.drawRoundedRect(r, 13.5, 13.5)
            f = F(9, 500, "mono", 0.65, escala=False)
            tw = QFontMetricsF(f).horizontalAdvance("ASSISTENTE PESSOAL")
            x0 = r.center().x() - (5 + 7 + tw) / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LIMA))
            p.drawEllipse(QRectF(x0, r.center().y() - 2.5, 5, 5))
            p.setPen(QColor("#C6EA9B"))
            p.setFont(f)
            p.drawText(QRectF(x0 + 12, r.top(), tw + 4, r.height()), Qt.AlignVCenter | Qt.AlignLeft, "ASSISTENTE PESSOAL")

        def _corpo_ilha(self, p, larg, alt, raio):
            r = QRectF(312 - larg / 2, 0, larg, alt)
            g = QLinearGradient(0, 0, 0, alt)
            g.setColorAt(0, QColor("#0C100D"))
            g.setColorAt(0.64, QColor("#121A12"))
            g.setColorAt(1, QColor("#202C18"))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawPath(cantos(r, br=raio, bl=raio))
            borda = QPainterPath(QPointF(r.left() + 0.5, 0))
            borda.lineTo(r.left() + 0.5, alt - raio)
            borda.arcTo(r.left() + 0.5, alt - 2 * raio - 0.5, 2 * raio, 2 * raio, 180, 90)
            borda.lineTo(r.right() - raio - 0.5, alt - 0.5)
            borda.arcTo(r.right() - 2 * raio - 0.5, alt - 2 * raio - 0.5, 2 * raio, 2 * raio, 270, 90)
            borda.lineTo(r.right() - 0.5, 0)
            p.setPen(QPen(QColor(156, 179, 115, 148), 1))
            p.setBrush(Qt.NoBrush)
            p.drawPath(borda)
            return r

        def _ilha(self, p, t):
            if self.ciclo:                                   # "Sua rotina": passa pelos objetivos marcados
                fase = (t / 2.6) % len(self.ciclo)
                icone, tit, sub = self.ciclo[int(fase)]
                alfa = min(1.0, (fase - int(fase)) * 2.6 / 0.3)
                f1, f2 = F(14, 500, escala=False), F(12, 500, escala=False)
                larg = max(292.0, QFontMetricsF(f1).horizontalAdvance(tit) + 26 + 60, QFontMetricsF(f2).horizontalAdvance(sub) + 60)
                r = self._corpo_ilha(p, larg, 62, 19)
                p.setOpacity(alfa)
                w1 = 18 + 8 + QFontMetricsF(f1).horizontalAdvance(tit)
                x1 = r.center().x() - w1 / 2
                ic = pix(icone, 18, 18, design=True)
                if ic is not None:
                    p.drawPixmap(QRectF(x1, 9, 18, 18), ic, QRectF(ic.rect()))
                p.setFont(f1)
                p.setPen(QColor("#F4F6EE"))
                p.drawText(QRectF(x1 + 26, 9, larg, 18), Qt.AlignVCenter | Qt.AlignLeft, tit)
                p.setFont(f2)
                p.setPen(QColor("#CDD9C1"))
                p.drawText(QRectF(r.left(), 34, larg, 15), Qt.AlignCenter, sub)
                p.setOpacity(1.0)
                return
            tit, sub = self.ilha
            f1, f2 = F(13, 500, escala=False), F(12, 500, escala=False)
            w1 = 6 + 9 + QFontMetricsF(f1).horizontalAdvance(tit)
            if sub:
                larg = max(292.0, w1 + 60, QFontMetricsF(f2).horizontalAdvance(sub) + 60)
                r = self._corpo_ilha(p, larg, 62, 19)
                ty = 12
            else:
                larg = max(179.0, w1 + 36)     # ilha de uma linha: 179 px no Figma
                r = self._corpo_ilha(p, larg, 34, 17)
                ty = 8.5
            x1 = r.center().x() - w1 / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LIMA))
            p.drawEllipse(QRectF(x1, ty + 5, 6, 6))
            p.setFont(f1)
            p.setPen(QColor("#F4F6EE"))
            p.drawText(QRectF(x1 + 15, ty, larg, 16), Qt.AlignVCenter | Qt.AlignLeft, tit)
            if sub:
                p.setFont(f2)
                p.setPen(QColor("#CDD9C1"))
                p.drawText(QRectF(r.left(), 35, larg, 15), Qt.AlignCenter, sub)

    # ---------------------------------------------------------------- espaco de trabalho (ultima tela)
    class Espaco(QWidget):
        """Tela final do Figma: barra lateral escura, boas-vindas e resumo da rotina."""

        def __init__(self, janela):
            super().__init__()
            self.janela = janela
            self.setFixedSize(s(1264), s(712))
            self.setAttribute(Qt.WA_OpaquePaintEvent)
            self.nome, self.tarefas, self.agenda = "você", False, False
            self.t0 = time.time()
            self.b_fim = Botao("Começar a usar", altura=38, escuro=True, largura=196)
            self.b_fim.setParent(self)
            self.b_fim.move(s(1226 - 12 - 196), s(521 + 11))      # dentro da faixa do atalho, a direita
            ajuda = QPushButton("ⓘ  Precisa de ajuda?", self)
            ajuda.setFlat(True)
            ajuda.setCursor(Qt.PointingHandCursor)
            ajuda.setFont(F(13))
            ajuda.setStyleSheet("QPushButton{border:none;background:transparent;color:#EDF1E7;text-align:left;padding:0;}"
                                "QPushButton:hover{color:#FFFFFF;}")
            ajuda.setGeometry(s(20), s(632), s(200), s(20))
            ajuda.clicked.connect(janela._ajuda)
            rod = QWidget(self)
            rod.setGeometry(s(280), s(597), s(946), s(84))
            v = QVBoxLayout(rod)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(s(6))
            self.info = Texto("", 13, cor=CINZA, linha=19, largura=946)
            self.erro = Texto("", 13, 600, cor=ERRO, linha=19, largura=946)
            self.log = Link("Ver detalhes")
            self.log.clicked.connect(lambda: os.startfile(os.path.join(PASTA, "jarvis_log.txt")) if hasattr(os, "startfile") else None)
            self.log.hide()
            for w in (self.info, self.erro, self.log):
                v.addWidget(w)
            v.addStretch(1)
            self.timer = QTimer(self)
            self.timer.timeout.connect(lambda: self.update(s(1000), s(110), s(210), s(170)))

        def mostrar(self, nome, tarefas, agenda):
            self.nome, self.tarefas, self.agenda = nome or "você", tarefas, agenda
            self.t0 = time.time()
            self.timer.start(50)
            self.update()

        def hideEvent(self, e):
            self.timer.stop()
            super().hideEvent(e)

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(self.rect(), QColor("#151916"))
            p.scale(K, K)
            p.fillPath(cantos(QRectF(0, 0, 242, 712), bl=24), QColor("#191D18"))
            p.fillPath(cantos(QRectF(242, 0, 1022, 712), br=24), QColor("#FCFCFC"))
            # barra lateral
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LIMA))
            p.drawEllipse(QRectF(20, 42.5, 9, 9))
            p.setPen(QColor("#FCFCFC"))
            p.setFont(F(29, 700, "grotesk", -1, escala=False))
            p.drawText(QRectF(38, 30, 200, 34), Qt.AlignVCenter | Qt.AlignLeft, "Jarvis")
            p.setPen(QColor("#A7B39E"))
            p.setFont(F(10, 500, "mono", 0.9, escala=False))
            p.drawText(QRectF(20, 89, 202, 16), Qt.AlignVCenter | Qt.AlignLeft, "ESPAÇO DE TRABALHO")
            for k, (ic, txt) in enumerate((("◈", "Visão geral"), ("≡", "Tarefas"), ("▦", "Agenda"), ("◉", "Configurações"))):
                y = 112 + k * 49
                if k == 0:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor("#323C29"))
                    p.drawRoundedRect(QRectF(20, y, 202, 42), 8, 8)
                p.setPen(QColor(LIMA if k == 0 else "#A7B39E"))
                fi = QFont()
                fi.setFamilies(["Segoe UI Symbol", "Segoe UI"])
                fi.setPixelSize(15 if k == 0 else 14)
                p.setFont(fi)
                p.drawText(QRectF(30, y, 20, 42), Qt.AlignCenter, ic)
                p.setPen(QColor("#F2F5EC"))
                p.setFont(F(13, 600, escala=False))
                p.drawText(QRectF(57, y, 160, 42), Qt.AlignVCenter | Qt.AlignLeft, txt)
            p.setPen(QColor("#A7B39E"))
            p.setFont(F(9, 500, "mono", 0.85, escala=False))
            p.drawText(QRectF(20, 667, 202, 15), Qt.AlignVCenter | Qt.AlignLeft, "JARVIS DESKTOP")
            # topo
            p.setPen(QColor(MUSGO))
            p.setFont(F(11, 500, "mono", 1.05, escala=False))
            p.drawText(QRectF(280, 34, 600, 26), Qt.AlignVCenter | Qt.AlignLeft, "JARVIS / VISÃO GERAL")
            fp = F(10, 500, "mono", 0.6, escala=False)
            sessao = self.nome.upper()[:24]
            wp = QFontMetricsF(fp).horizontalAdvance(sessao) + 20
            pil = QRectF(1226 - wp, 34, wp, 26)
            p.setPen(QPen(QColor("#D8E0D0"), 1))
            p.setBrush(QColor("#F0F4EA"))
            p.drawRoundedRect(pil.adjusted(0.5, 0.5, -0.5, -0.5), 13, 13)
            p.setPen(QColor(MUSGO))
            p.setFont(fp)
            p.drawText(pil, Qt.AlignCenter, sessao)
            # boas-vindas
            p.setPen(QPen(QColor("#A9DA1C"), 1))
            p.setBrush(QColor(LIMA))
            p.drawRoundedRect(QRectF(280.5, 84.5, 945, 219), 16, 16)
            p.setPen(QColor("#35451E"))
            p.setFont(F(11, 500, "mono", 1.0, escala=False))
            p.drawText(QRectF(308, 129.5, 520, 17), Qt.AlignVCenter | Qt.AlignLeft, "SEU ASSISTENTE PESSOAL")
            titulo = f"Olá, {self.nome}. Tudo pronto."
            tam = 46
            while tam > 28 and QFontMetricsF(F(tam, 700, "grotesk", -1.9 * tam / 46, escala=False)).horizontalAdvance(titulo) > 640:
                tam -= 1
            p.setPen(QColor(TINTA))
            p.setFont(F(tam, 700, "grotesk", -1.9 * tam / 46, escala=False))
            p.drawText(QRectF(308, 157.5, 700, 49), Qt.AlignVCenter | Qt.AlignLeft, titulo)
            p.setPen(QColor("#263819"))
            p.setFont(F(15, escala=False))
            for i, ln in enumerate(("Seu espaço de trabalho está pronto para organizar tarefas,", "lembretes e ideias.")):
                p.drawText(QRectF(308, 216 + i * 22, 560, 22), Qt.AlignVCenter | Qt.AlignLeft, ln)
            t = time.time() - self.t0
            p.save()
            p.translate(1015.76, 119.2 + math.sin(t * 1.3) * 2.5)
            p.scale(0.68, 0.68)
            desenhar_robo(p, t, "onda")
            p.restore()
            # sua rotina
            p.setPen(QColor(TINTA))
            p.setFont(F(26, 700, "grotesk", -0.6, escala=False))
            p.drawText(QRectF(280, 328, 400, 31), Qt.AlignVCenter | Qt.AlignLeft, "Sua rotina")
            cartoes = (
                ("01 / TAREFAS",
                 ("Todoist conectado", "Suas tarefas e lembretes aparecem na ilha e por voz.") if self.tarefas else
                 ("Nenhuma tarefa por aqui", "Peça por voz: “me lembra de pagar a conta amanhã às 9”.")),
                ("02 / AGENDA",
                 ("Google Agenda conectado", "Seus compromissos de hoje e de amanhã aparecem na ilha.") if self.agenda else
                 ("Nenhum evento para mostrar", "Conecte o Google Agenda em Ajustes, no menu da ilha, para trazer seus compromissos.")),
            )
            for k, (rot, (tit, desc)) in enumerate(cartoes):
                x = 280 + k * 480
                p.setPen(QPen(QColor("#D8E0D0"), 1))
                p.setBrush(QColor("#F6F8F3"))
                p.drawRoundedRect(QRectF(x + 0.5, 372.5, 465, 124), 12, 12)
                p.setPen(QColor(MUSGO))
                p.setFont(F(10, 500, "mono", 0.8, escala=False))
                p.drawText(QRectF(x + 17, 386, 420, 16), Qt.AlignVCenter | Qt.AlignLeft, rot)
                p.setPen(QColor(TINTA))
                p.setFont(F(16, 600, escala=False))
                p.drawText(QRectF(x + 17, 410, 420, 21), Qt.AlignVCenter | Qt.AlignLeft, tit)
                p.setPen(QColor(CINZA))
                p.setFont(F(12, escala=False))
                p.drawText(QRectF(x + 17, 439, 420, 36), Qt.AlignTop | Qt.AlignLeft | Qt.TextWordWrap, desc)
            # atalho
            p.setPen(QPen(QColor("#D8E0D0"), 1))
            p.setBrush(QColor("#F6F8F3"))
            p.drawRoundedRect(QRectF(280.5, 521.5, 945, 59), 10, 10)
            fc = F(11, 500, "mono", escala=False)
            wc = QFontMetricsF(fc).horizontalAdvance(ATALHO_PAINEL) + 18
            chip = QRectF(295.5, 538.5, wc, 25)
            p.setBrush(QColor("#FCFCFC"))
            p.drawRoundedRect(chip, 5, 5)
            p.setPen(QColor(MUSGO))
            p.setFont(fc)
            p.drawText(chip, Qt.AlignCenter, ATALHO_PAINEL)
            p.setPen(QColor(CINZA))
            p.setFont(F(13, escala=False))
            p.drawText(QRectF(chip.right() + 12, 521, 800, 60), Qt.AlignVCenter | Qt.AlignLeft,
                       "Pergunte por escrito de qualquer janela; a resposta aparece na ilha. Ou é só dizer “Jarvis”.")

    # ---------------------------------------------------------------- janela
    class PainelForm(QWidget):
        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(self.rect(), QColor("#151916"))
            p.fillPath(cantos(QRectF(self.rect()), br=sf(24)), QColor("#FDFDFD"))
            p.fillRect(QRectF(sf(120), sf(653), sf(400), max(1.0, sf(1))), QColor("#DAE1D4"))

    class Janela(QWidget):
        BARRA = 44

        def __init__(self):
            super().__init__()
            self.setWindowTitle("Jarvis")
            ico = os.path.join(PASTA, "jarvis.ico")
            if os.path.exists(ico):
                self.setWindowIcon(QIcon(ico))
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setFixedSize(s(1264), s(756))
            self.concluido = False
            self.sinais = Sinais()
            self.sinais.prog.connect(self._prog)
            self.sinais.rede.connect(self._rede_fim)
            self.pendente = None          # dados do perfil esperando o codigo do e-mail
            self.completar = False        # logado, mas o perfil ainda nao existe
            self.baixando, self.voz_ok, self.voz_escolha = False, False, "edge"
            self.rec_email_txt, self.rec_codigo = "", ""
            self.vault_escolhido = ""
            self.extra_fim = []
            self.arrasto = None
            self.atual = ENTRAR
            # ja configurado, mas sem cerebro: abre direto na escolha do cerebro (o resto da configuracao fica como esta)
            self.so_cerebro = not INSTALANDO and "--setup" not in sys.argv and falta_cerebro()
            self._montar()
            self.anim = QTimer(self)
            self.anim.timeout.connect(self._quadro)
            self.anim.start(33)
            if INSTALANDO and _ler().get("setup_ok") and not deps_ok():
                self.nome.setText(str(_ler().get("usuario_nome", ""))[:30])
                self._ir(PREP)
            elif self.so_cerebro:
                self.nome.setText(str(_ler().get("usuario_nome", ""))[:30])
                self._ir(CEREBRO)
            else:
                self._ir(ENTRAR)
                if jarvis_conta.logado():
                    self._pos_login(self.b_ent)

        def _quadro(self):
            # so redesenha o robo quando a janela esta visivel (poupa CPU)
            if self.isMinimized() or not self.isVisible():
                return
            if self.marca.isVisible():
                self.marca.update()

        # --- montagem
        def _montar(self):
            self.marca = PainelMarca()
            self.marca.setParent(self)
            self.marca.move(0, s(self.BARRA))
            self.form = PainelForm(self)
            self.form.setGeometry(s(624), s(self.BARRA), s(640), s(712))
            self.espaco = Espaco(self)
            self.espaco.setParent(self)
            self.espaco.move(0, s(self.BARRA))
            self.espaco.hide()
            self.espaco.b_fim.clicked.connect(self._avancar)
            for k, (nome, fn) in enumerate((("minimizar", self.showMinimized), ("maximizar", None), ("fechar", self.close))):
                b = QPushButton(self)
                b.setFlat(True)
                b.setFocusPolicy(Qt.NoFocus)
                pm = pix(nome, 14)
                if pm is not None:
                    b.setIcon(QIcon(pm))
                b.setIconSize(QSize(s(14), s(14)))
                b.setStyleSheet("QPushButton{border:none;background:transparent;border-radius:4px;}"
                                "QPushButton:hover{background:#2A3127;}" if fn else "QPushButton{border:none;background:transparent;}")
                b.setGeometry(s(1264 - 20 - 14 - (2 - k) * 32) - s(5), s(15) - s(5), s(24), s(24))
                if fn:
                    b.setCursor(Qt.PointingHandCursor)
                    b.clicked.connect(fn)
            self.cab = Cabeca()
            self.cab.setParent(self.form)
            self.cab.move(s(120), s(34))
            self.pilha = QStackedWidget(self.form)
            self.pilha.setGeometry(0, s(62), s(640), s(653 - 62))
            self.pilha.setStyleSheet("QStackedWidget{background:transparent;}")
            ajuda = QPushButton("  Precisa de ajuda?", self.form)
            ajuda.setFlat(True)
            ajuda.setCursor(Qt.PointingHandCursor)
            pm = pix("ajuda", 16)
            if pm is not None:
                ajuda.setIcon(QIcon(pm))
            ajuda.setIconSize(QSize(s(16), s(16)))
            ajuda.setFont(F(12, 500))
            ajuda.setStyleSheet("QPushButton{border:none;background:transparent;color:#42563A;text-align:left;padding:0;}"
                                "QPushButton:hover{color:#141C13;}")
            ajuda.setGeometry(s(120), s(667), s(170), s(24))
            ajuda.clicked.connect(self._ajuda)
            marca = Texto("JARVIS DESKTOP", 9, 500, "mono", cor="#596654", linha=24, track=0.8, largura=200, alinhar=Qt.AlignRight)
            marca.setParent(self.form)
            marca.move(s(320), s(667))
            self.rod_marca = marca
            self.sombra = Sombra(self)
            self.sombra.hide()
            self._pag_entrar()
            self._pag_cadastro()
            self._pag_codigo()
            self._pag_rec_email()
            self._pag_rec_cod()
            self._pag_rec_nova()
            self._pag_rec_ok()
            self._pag_rotina()
            self._pag_ferramentas()
            self._pag_voz()
            self._pag_cerebro()
            self._pag_prep()

        def _pagina(self, topo=0, centro=False):
            """Pagina do painel branco: coluna de 400 px a 120 px da borda. topo = y no Figma (painel inteiro)."""
            area = QScrollArea()
            area.setFrameShape(QFrame.NoFrame)
            area.setWidgetResizable(True)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            area.setStyleSheet("QScrollArea{background:transparent;border:none;}"
                               "QScrollBar:vertical{background:transparent;width:6px;margin:4px 0;}"
                               "QScrollBar::handle:vertical{background:#D5DACF;border-radius:3px;min-height:30px;}"
                               "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}"
                               "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}")
            w = QWidget()
            w.setStyleSheet("background:transparent;")
            v = QVBoxLayout(w)
            v.setContentsMargins(s(120), 0, s(110), s(8))
            v.setSpacing(0)
            if centro:
                v.addStretch(1)
            elif topo > 62:       # distancia do topo do Figma; encolhe quando aparece uma mensagem de erro
                v.addSpacerItem(QSpacerItem(0, s(topo - 62), QSizePolicy.Minimum, QSizePolicy.Preferred))
            area.setWidget(w)
            area.viewport().setStyleSheet("background:transparent;")
            self.pilha.addWidget(area)
            return v

        def _intro(self, v, titulo, sub, px=40, linha=45, track=-1.8, gap=8, min_px=0):
            t = Texto(titulo, px, 700, "grotesk", cor=TINTA, linha=linha, track=track, min_px=min_px, max_linhas=2 if min_px else 0)
            v.addWidget(t)
            v.addSpacing(s(gap))
            st = Texto(sub, 15, cor=CINZA, linha=23)
            v.addWidget(st)
            return t, st

        @staticmethod
        def _caixa(w, topo):
            """Embrulha um item com distancia acima: some junto com ele (sem deixar buraco)."""
            c = QWidget()
            lay = QVBoxLayout(c)
            lay.setContentsMargins(0, s(topo), 0, 0)
            lay.setSpacing(0)
            lay.addWidget(w)
            return c

        def _linha(self, v, *itens, gap=0, topo=False):
            h = QHBoxLayout()
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(s(gap))
            for it in itens:
                if it is None:
                    h.addStretch(1)
                elif topo:
                    h.addWidget(it, 0, Qt.AlignTop)
                else:
                    h.addWidget(it)
            caixa = QWidget()
            caixa.setFixedWidth(s(400))
            caixa.setLayout(h)
            v.addWidget(caixa)
            return caixa

        # --- acesso
        def _pag_entrar(self):
            v = self._pagina(topo=107)
            self._intro(v, "Bem-vindo de volta.", "Entre na sua conta para continuar no Jarvis.", linha=47, track=-1.9, gap=16)
            v.addSpacing(s(26))
            self.c_ent_email = Campo("E-mail", "nome@exemplo.com", icone="email")
            self.ent_email = self.c_ent_email.ent
            v.addWidget(self.c_ent_email)
            v.addSpacing(s(18))
            self.c_ent_senha = Campo("Senha", "Digite sua senha", icone="cadeado", senha=True)
            self.ent_senha = self.c_ent_senha.ent
            v.addWidget(self.c_ent_senha)
            v.addSpacing(s(18))
            self.lembrar = Caixa("Lembrar de mim")
            self.lembrar.setChecked(bool(_ler().get("lembrar_email")))
            esq = Link("Esqueci minha senha", cor="#294309", sublinhado=False)
            esq.clicked.connect(self._abrir_recuperar)
            self._linha(v, self.lembrar, None, esq)
            v.addSpacing(s(27))
            self.b_ent = Botao("Entrar")
            self.b_ent.clicked.connect(self._entrar)
            v.addWidget(self.b_ent)
            for c in (self.ent_email, self.ent_senha):
                c.returnPressed.connect(self._entrar)
            v.addSpacing(s(11))
            ou = QWidget()
            ou.setFixedSize(s(400), s(20))
            ou.paintEvent = lambda _e, w=ou: self._pintar_ou(w)
            v.addWidget(ou)
            v.addSpacing(s(11))
            sociais = []
            for prov, rot, ic in (("google", "Entrar com Google", "google"), ("github", "Entrar com GitHub", "github")):
                b = QPushButton("  " + rot)
                b.setCursor(Qt.PointingHandCursor)
                b.setFixedSize(s(194), s(46))
                pm = pix(ic, 18)
                if pm is not None:
                    b.setIcon(QIcon(pm))
                b.setIconSize(QSize(s(18), s(18)))
                b.setFont(F(13, 500))
                b.setStyleSheet(f"QPushButton{{background:#FDFDFD;border:1px solid #D5D7D2;border-radius:{s(10)}px;color:#141C13;"
                                f"padding:0 {s(8)}px;}}QPushButton:hover{{border:1px solid #A6B68B;}}"
                                f"QPushButton:disabled{{color:#9EA39A;}}")
                b.clicked.connect(lambda _c=False, p=prov, bb=b: self._entrar_com(p, bb))
                sociais.append(b)
            self._linha(v, sociais[0], None, sociais[1])
            self.ent_aviso = Texto("", 12, cor=CINZA, linha=17)
            v.addSpacing(s(8))
            v.addWidget(self.ent_aviso)
            v.addSpacing(s(7))
            criar = Link("Criar conta", cor="#294309", sublinhado=False)
            criar.clicked.connect(lambda: self._ir(CADASTRO))
            pergunta = Texto("Ainda não tem conta?", 13, cor=CINZA, linha=20, largura=0)
            pergunta.larg = QFontMetricsF(F(13)).horizontalAdvance("Ainda não tem conta?") / K + 2
            pergunta.setText(pergunta.text())
            self._linha(v, None, pergunta, criar, None, gap=6)
            v.addStretch(1)

        def _pintar_ou(self, w):
            p = QPainter(w)
            p.setRenderHint(QPainter.Antialiasing)
            f = F(12)
            tw = QFontMetricsF(f).horizontalAdvance("ou")
            cx, cy = w.width() / 2, w.height() / 2
            p.fillRect(QRectF(0, cy, cx - tw / 2 - sf(12), max(1.0, K)), QColor("#CDD4C3"))
            p.fillRect(QRectF(cx + tw / 2 + sf(12), cy, w.width(), max(1.0, K)), QColor("#CDD4C3"))
            p.setFont(f)
            p.setPen(QColor("#596654"))
            p.drawText(QRectF(0, 0, w.width(), w.height()), Qt.AlignCenter, "ou")

        def _pag_cadastro(self):
            v = self._pagina(topo=98)
            self.pag_cad_tit, self.pag_cad_sub = self._intro(v, "Olá, como eu posso\nte chamar?",
                                                             "Vou usar esse nome para conversar com você.",
                                                             px=37, linha=40, track=-1.9, gap=7)
            v.addSpacing(s(16))
            self.c_nome = Campo("Seu nome *", "Digite seu nome", altura=46, rot_px=14, gap=4, maximo=30)
            self.nome = self.c_nome.ent
            self.nome.setText(_ler().get("usuario_nome", ""))
            v.addWidget(self.c_nome)
            v.addSpacing(s(12))
            self.c_cad_email = Campo("E-mail *", "nome@exemplo.com", altura=46, rot_px=14, gap=4)
            self.cad_email = self.c_cad_email.ent
            v.addWidget(self.c_cad_email)
            self.esp_email = QWidget()
            self.esp_email.setFixedHeight(s(12))
            v.addWidget(self.esp_email)
            self.c_nasc = Campo("Data de nascimento *", "DD/MM/AAAA", altura=46, rot_px=14, gap=4, fundo="#F9FAF5",
                                largura=194, maximo=10)
            self.cad_nasc = self.c_nasc.ent
            self.cad_nasc.textEdited.connect(lambda t: self.cad_nasc.setText(_formatar(t, "##/##/####")))
            self.c_cpf = Campo("CPF *", "000.000.000-00", altura=46, rot_px=14, gap=4, fundo="#F9FAF5", largura=194, maximo=14)
            self.cad_cpf = self.c_cpf.ent
            self.cad_cpf.textEdited.connect(lambda t: self.cad_cpf.setText(_formatar(t, "###.###.###-##")))
            self._linha(v, self.c_nasc, None, self.c_cpf, topo=True)
            self.esp_senha = QWidget()
            self.esp_senha.setFixedHeight(s(12))
            v.addWidget(self.esp_senha)
            self.c_cad_senha = Campo("Crie uma senha *", "Pelo menos 8 caracteres", icone="cadeado", senha=True, altura=46,
                                     gap=4, fundo="#FCFCFC", borda="#D5DACF")
            self.cad_senha = self.c_cad_senha.ent
            v.addWidget(self.c_cad_senha)
            v.addSpacing(s(14))
            self.cad_aceite = Caixa("")
            termos = QLabel('Li e aceito os <a href="t" style="color:#495445;font-weight:600;">Termos de Uso</a> e a '
                            '<a href="p" style="color:#495445;font-weight:600;">Política de Privacidade</a>. *')
            termos.setFont(F(12))
            termos.setStyleSheet("color:#495445;background:transparent;")
            termos.setTextFormat(Qt.RichText)
            termos.setWordWrap(False)     # sem quebra: a pagina pode encolher o topo em vez de rolar
            termos.setFixedWidth(s(400 - 26))
            termos.linkActivated.connect(lambda _l: self._mostrar_aviso())
            termos.mousePressEvent = lambda e, f=termos.mousePressEvent: (f(e), None if termos.hasSelectedText() else None)
            self._linha(v, self.cad_aceite, termos, None, gap=0, topo=True)
            self.cad_erro = Aviso()
            v.addWidget(self.cad_erro)
            v.addSpacing(s(16))
            self.b1 = Botao("Continuar")
            self.b1.clicked.connect(self._criar_conta)
            v.addWidget(self.b1)
            # "Ja tem conta? Entrar" fica no rodape (no lugar de JARVIS DESKTOP), para a tela caber como no Figma
            self.cad_entrar = Link("Já tem conta? Entrar")
            self.cad_entrar.setParent(self.form)
            self.cad_entrar.move(s(520) - self.cad_entrar.width(), s(669))
            self.cad_entrar.clicked.connect(lambda: self._ir(ENTRAR))
            self.cad_entrar.hide()
            for c in (self.nome, self.cad_email, self.cad_nasc, self.cad_cpf, self.cad_senha):
                c.textChanged.connect(self._validar)
                c.returnPressed.connect(lambda: self.b1.isEnabled() and self._criar_conta())
            self.cad_aceite.toggled.connect(self._validar)
            v.addStretch(1)

        def _bloco_codigo(self, v, rotulo_botao, ao_enviar, ao_corrigir):
            v.addSpacing(s(21))
            v.addWidget(Texto("Código de verificação", 13, 600, cor=TINTA, linha=18))
            v.addSpacing(s(9))
            cod = CampoCodigo()
            cod.enviar.connect(ao_enviar)
            v.addWidget(cod)
            erro = Texto("", 11, 600, cor=ERRO, linha=16)
            v.addSpacing(s(6))
            v.addWidget(erro)
            v.addSpacing(s(15))
            b = Botao(rotulo_botao)
            b.clicked.connect(ao_enviar)
            v.addWidget(b)
            v.addSpacing(s(21))
            corrigir = Link("Corrigir e-mail")
            corrigir.clicked.connect(ao_corrigir)
            reenv = Reenvio()
            self._linha(v, corrigir, None, reenv)
            v.addStretch(1)
            return cod, erro, b, reenv

        def _pag_codigo(self):
            v = self._pagina(centro=True)
            _t, self.cod_sub = self._intro(v, "Confirme seu e-mail", "Enviamos um código de 6 dígitos para o seu e-mail.")
            self.cod, self.cod_erro, self.b_cod, self.cod_reenviar = self._bloco_codigo(
                v, "Confirmar e-mail", self._confirmar_codigo, lambda: self._ir(CADASTRO))
            self.cod_reenviar.clicked.connect(self._reenviar)

        def _pag_rec_email(self):
            v = self._pagina(centro=True)
            self._intro(v, "Recupere sua senha", "Informe o e-mail da sua conta para receber um código de recuperação.")
            v.addSpacing(s(21))
            self.c_rec_email = Campo("E-mail", "nome@exemplo.com", icone="email")
            self.rec_email = self.c_rec_email.ent
            self.rec_email.returnPressed.connect(self._recuperar)
            v.addWidget(self.c_rec_email)
            v.addSpacing(s(26))
            self.b_rec = Botao("Enviar código")
            self.b_rec.clicked.connect(self._recuperar)
            v.addWidget(self.b_rec)
            v.addSpacing(s(26))
            volta = Link("Voltar para o login")
            volta.clicked.connect(lambda: self._ir(ENTRAR))
            v.addWidget(volta)
            v.addStretch(1)

        def _pag_rec_cod(self):
            v = self._pagina(centro=True)
            self._intro(v, "Confira seu e-mail", "Se houver uma conta com esse e-mail, você receberá um código de 6 dígitos.")
            self.rec_cod, self.rec_cod_erro, self.b_rec_cod, self.rec_reenviar = self._bloco_codigo(
                v, "Verificar código", self._verificar_rec_codigo, lambda: self._ir(REC_EMAIL))
            self.rec_reenviar.clicked.connect(self._reenviar_rec)

        def _pag_rec_nova(self):
            v = self._pagina(centro=True)
            self._intro(v, "Crie uma nova senha", "Escolha uma senha exclusiva para voltar a acessar sua conta.")
            v.addSpacing(s(21))
            self.c_rec_senha = Campo("Nova senha", "Pelo menos 8 caracteres", senha=True, altura=48, rot_px=13,
                                     fundo="#FCFCFC", borda="#D5DACF", gap=6)
            self.rec_senha = self.c_rec_senha.ent
            v.addWidget(self.c_rec_senha)
            v.addSpacing(s(16))
            self.c_rec_senha2 = Campo("Confirmar nova senha", "Repita a nova senha", senha=True, altura=48, rot_px=13,
                                      fundo="#FCFCFC", borda="#D5DACF", gap=6)
            self.rec_senha2 = self.c_rec_senha2.ent
            v.addWidget(self.c_rec_senha2)
            for c in (self.rec_senha, self.rec_senha2):
                c.returnPressed.connect(self._salvar_nova_senha)
            self.rec_erro = Aviso()
            v.addWidget(self.rec_erro)
            v.addSpacing(s(21))
            self.b_rec_nova = Botao("Salvar nova senha")
            self.b_rec_nova.clicked.connect(self._salvar_nova_senha)
            v.addWidget(self.b_rec_nova)
            v.addSpacing(s(21))
            volta = Link("Voltar para o código")
            volta.clicked.connect(lambda: self._ir(REC_COD))
            v.addWidget(volta)
            v.addStretch(1)

        def _pag_rec_ok(self):
            v = self._pagina(centro=True)
            selo = QWidget()
            f = F(9, 500, "mono", 0.9)
            selo.setFixedSize(int(QFontMetricsF(f).horizontalAdvance("√   SENHA ATUALIZADA") + sf(28)), s(28))

            def pintar(_e, w=selo):
                p = QPainter(w)
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#EAF2D9"))
                p.drawRoundedRect(QRectF(w.rect()), sf(14), sf(14))
                p.setFont(f)
                p.setPen(QColor(MUSGO))
                r = QRectF(w.rect()).adjusted(sf(14), 0, -sf(14), 0)
                p.drawText(r, Qt.AlignVCenter | Qt.AlignRight, "SENHA ATUALIZADA")
                p.setPen(QPen(QColor(MUSGO), max(1.0, sf(1.3)), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                cy = w.height() / 2
                c = QPainterPath(QPointF(r.left(), cy))
                c.lineTo(r.left() + sf(2.6), cy + sf(2.8))
                c.lineTo(r.left() + sf(7.5), cy - sf(3.4))
                p.drawPath(c)
            selo.paintEvent = pintar
            v.addWidget(selo)
            v.addSpacing(s(16))
            self._intro(v, "Senha redefinida.", "Entre novamente usando a senha que você acabou de criar.")
            v.addSpacing(s(21))
            b = Botao("Voltar para o login")
            b.clicked.connect(self._voltar_login)
            v.addWidget(b)
            v.addStretch(1)

        # --- onboarding
        def _pag_rotina(self):
            v = self._pagina(topo=105)
            self.rot_tit, _s = self._intro(v, "Olá, como eu posso\nte auxiliar na sua rotina?",
                                           "Escolha quantas opções fizerem sentido para você.",
                                           px=36, linha=42, track=-1.9, gap=11, min_px=26)
            v.addSpacing(s(24))
            ja = set(_ler().get("objetivos") or [])
            self.ops_rotina = []
            for k, (chave, txt, _ilha, _dica, _ic) in enumerate(OBJETIVOS):
                o = OpcaoRotina(txt, chave)
                o.setChecked(chave in ja)
                o.toggled.connect(lambda ck, c=chave: self._rotina_mudou(c, ck))
                self.ops_rotina.append(o)
                if k:
                    v.addSpacing(s(9))
                v.addWidget(o)
            v.addSpacing(s(24))
            self.b_rot = Botao("Continuar")
            self.b_rot.clicked.connect(self._avancar)
            v.addWidget(self.b_rot)
            v.addStretch(1)

        _FERR = [("google", "GO", ("rotina", "mensagens")), ("todoist", "TD", "tarefas"),
                 ("whatsapp", "WA", "mensagens"), ("spotify", "SP", "foco"), ("trello", "TR", ""), ("obsidian", "OB", "")]

        def _pag_ferramentas(self):
            v = self._pagina(topo=108)
            self._intro(v, "Conecte sua rotina.",
                        "Escolha o que o Jarvis pode acessar. Você pode mudar ou revogar o acesso em Configurações.")
            v.addSpacing(s(21))
            lista = QScrollArea()
            lista.setFrameShape(QFrame.NoFrame)
            lista.setWidgetResizable(True)
            lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            lista.setFixedSize(s(410), s(4 * 59 + 3 * 8))
            lista.setStyleSheet("QScrollArea{background:transparent;border:none;}"
                                "QScrollBar:vertical{background:transparent;width:5px;margin:2px 0 2px 3px;}"
                                "QScrollBar::handle:vertical{background:#D5DACF;border-radius:2px;min-height:24px;}"
                                "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}"
                                "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}")
            dentro = QWidget()
            dentro.setStyleSheet("background:transparent;")
            self.lista_ferr = QVBoxLayout(dentro)
            self.lista_ferr.setContentsMargins(0, 0, s(410 - 400) - 5, 0)   # cartoes com 400 px; a barra fina fica do lado de fora
            self.lista_ferr.setSpacing(s(8))
            lista.setWidget(dentro)
            lista.viewport().setStyleSheet("background:transparent;")
            self.linhas_ferr = {}
            import jarvis_google
            if not jarvis_google.disponivel():      # sem o cliente do Google: Agenda (iCal) e Gmail (senha de app)
                self._FERR = [("agenda", "AG", "rotina"), ("gmail", "GM", "mensagens")] + self._FERR[1:]
            for tipo, sigla, _obj in self._FERR:
                if tipo == "obsidian":
                    c = Cartao(sigla, "Obsidian", "Respostas com o que você já anotou", "Escolher pasta", chave=tipo)
                    c.clicked.connect(self._escolher_vault)
                elif tipo == "google":              # um clique: Agenda + Gmail (jarvis_google.py)
                    c = Cartao(sigla, "Google Agenda e Gmail", "Compromissos e e-mails, num clique", "Conectar", chave=tipo)
                    c.clicked.connect(lambda _c=False: self._conectar("google"))
                elif tipo == "whatsapp":            # janela propria (instala o Docker e mostra o QR): jarvis_waha.py
                    c = Cartao(sigla, "WhatsApp", "Mandar mensagens, sempre com o seu OK", "Conectar", chave=tipo)
                    c.clicked.connect(lambda _c=False: self._conectar("whatsapp"))
                else:
                    info = jarvis_conexoes.FERRAMENTAS[tipo]
                    c = Cartao(sigla, info["nome"], info["desc"], "Conectar", chave=tipo)
                    c.clicked.connect(lambda _c=False, tp=tipo: self._conectar(tp))
                self.linhas_ferr[tipo] = c
            v.addWidget(lista)
            v.addSpacing(s(22))
            b = Botao("Continuar")
            b.clicked.connect(self._avancar)
            v.addWidget(b)
            v.addSpacing(s(21))
            volta, pular = Link("Voltar"), Link("Pular por agora")
            volta.clicked.connect(lambda: self._ir(ROTINA))
            pular.clicked.connect(lambda: self._ir(VOZ))
            self._linha(v, volta, None, pular)
            v.addStretch(1)

        def _atualizar_ferr(self):
            objetivos = {o.chave for o in self.ops_rotina if o.isChecked()}
            cfg = _ler()
            ordem = []
            for tipo, _sigla, obj in self._FERR:
                c = self.linhas_ferr[tipo]
                if tipo == "obsidian":
                    pasta = self.vault_escolhido or cfg.get("obsidian_vault", "")
                    c.mudar(marcado=bool(pasta), acao="Trocar pasta" if pasta else "Escolher pasta",
                            desc=(os.path.basename(pasta.rstrip("\\/")) or pasta) if pasta else "Respostas com o que você já anotou",
                            selo="")
                    ordem.append((2, c))
                    continue
                ok = jarvis_conexoes.conectado(tipo)
                objs = obj if isinstance(obj, tuple) else (obj,)
                rec = any(o and o in objetivos for o in objs) and not ok
                acao = "Conectado ✓" if ok else "Conectar"
                if tipo == "google" and not ok and self._google_auto.get("rodando"):
                    acao = "Aguardando…"
                c.mudar(marcado=ok, acao=acao, selo="Recomendado" if rec else "")
                ordem.append((0 if rec else 1, c))
            for _p, c in sorted(ordem, key=lambda x: x[0]):
                self.lista_ferr.removeWidget(c)
                self.lista_ferr.addWidget(c)

        def _conectar(self, tipo):
            try:
                jarvis_conexoes.dialogo(tipo, self)
            except Exception as e:  # noqa: BLE001
                print("conexao falhou:", e)
            self._atualizar_ferr()

        def _escolher_vault(self):
            d = QFileDialog.getExistingDirectory(self, "Pasta do cofre do Obsidian")
            if d:
                self.vault_escolhido = d.replace("/", os.sep)
            self._atualizar_ferr()

        def _pag_voz(self):
            v = self._pagina(topo=99)
            self._intro(v, "Fale com o Jarvis.", "Configure os comandos de voz agora ou continue usando o teclado.")
            v.addSpacing(s(21))
            self.c_mic = Cartao("MIC", "Microfone", "Teste se o Jarvis escuta você.", "Testar", sigla_px=8)
            self.c_mic.clicked.connect(self._teste_mic)
            self.c_voz = Cartao("VOZ", "Voz do Jarvis", "", "Alterar", sigla_px=8)
            self.c_voz.clicked.connect(self._menu_voz)
            atalho = Cartao("⌨", "Atalho global", "Pergunte por escrito de qualquer janela.", ATALHO_PAINEL, clicavel=False)
            for k, c in enumerate((self.c_mic, self.c_voz, atalho)):
                c.setFixedWidth(s(400))
                if k:
                    v.addSpacing(s(9))
                v.addWidget(c)
            self._voz_desc()
            v.addSpacing(s(21))
            info = Bloco("O microfone é opcional",
                         "Sem microfone, você usa o Jarvis pelo teclado e pelos atalhos.",
                         largura=400)
            v.addWidget(info)
            v.addSpacing(s(21))
            self.b_voz = Botao("Continuar")
            self.b_voz.clicked.connect(self._avancar)
            v.addWidget(self.b_voz)
            v.addSpacing(s(21))
            volta, pular = Link("Voltar"), Link("Pular por agora")
            volta.clicked.connect(lambda: self._ir(FERR))
            pular.clicked.connect(self._pular_voz)
            self.voz_links = self._linha(v, volta, None, pular)
            v.addStretch(1)

        def _voz_desc(self, extra=""):
            if extra:
                self.c_voz.mudar(desc=extra)
            elif self.voz_escolha == "kokoro":
                self.c_voz.mudar(desc="Português (Brasil) · Offline (baixa ~350 MB)" + (" · pronta" if self.voz_ok else ""))
            else:
                self.c_voz.mudar(desc="Português (Brasil) · Natural (online)")

        def _menu_voz(self):
            if self.baixando:
                return
            m = QMenu(self)
            m.setFont(F(13))
            m.setStyleSheet("QMenu{background:#FCFCFC;border:1px solid #D5DACF;border-radius:8px;padding:6px;}"
                            "QMenu::item{padding:8px 14px;border-radius:6px;color:#141C13;}"
                            "QMenu::item:selected{background:#F1F7E4;}")
            for chave, txt in (("edge", "Natural (online), da Microsoft. Precisa de internet."),
                               ("kokoro", "Offline, sem internet. Baixa uns 350 MB, uma vez só.")):
                a = m.addAction(("✓  " if chave == self.voz_escolha else "     ") + txt)
                a.triggered.connect(lambda _c=False, ch=chave: self._escolher_voz(ch))
            m.exec(self.c_voz.mapToGlobal(self.c_voz.rect().bottomRight()) - QPointF(m.sizeHint().width(), 0).toPoint())

        def _escolher_voz(self, chave):
            self.voz_escolha = chave
            self.b_voz.setText("Continuar")
            self._voz_desc()

        def _pular_voz(self):
            if not self.baixando:
                self.voz_escolha = "edge"
                self._voz_desc()
                self._ir(CEREBRO)

        def _teste_mic(self):
            m = Modal(self, "JARVIS / TESTE DE VOZ", "Teste seu microfone",
                      "Diga a frase abaixo. O indicador mostra se o Jarvis detecta sua voz.", "Concluir teste")
            caixa = QWidget()
            caixa.setFixedWidth(s(392))
            caixa.paintEvent = lambda _e, w=caixa: Bloco.paintEvent(w, _e)
            vb = QVBoxLayout(caixa)
            vb.setContentsMargins(s(12), s(17), s(12), s(17))
            vb.setSpacing(s(13))
            vb.addWidget(Texto("“Olá, Jarvis. Como está minha agenda?”", 13, 600, cor=TINTA, linha=18, largura=368))
            vb.addWidget(Texto("Nível de entrada do microfone", 12, cor=CINZA, linha=17, largura=368))
            med = Medidor()
            vb.addWidget(med)
            aviso = Texto("", 12, 600, cor=ERRO, linha=17, largura=368)
            vb.addWidget(aviso)
            m.corpo.addWidget(caixa)
            aviso.setText(med.iniciar())
            try:
                m.abrir()
            finally:
                med.parar()

        def _pag_cerebro(self):
            self.ram = _ram_gb()
            cabe_local = self.ram == 0 or self.ram >= RAM_MINIMA_LOCAL
            local_primeiro = False      # como no Kobi: o cerebro no PC e o ultimo e "Nao recomendado" (pesado e lento)
            v = self._pagina(topo=121)
            ia_jarvis = self.cer_com_ia = self._ia_jarvis_ok()
            self.cer_tit, self.cer_sub = self._intro(v, "Escolha meu cérebro.",
                        "Sem um cérebro conectado eu não consigo responder. Conecte a chave de uma IA ou o cérebro local."
                        if self.so_cerebro else
                        "Selecione o modelo de IA que o Jarvis vai usar para responder e ajudar nas suas tarefas.")
            g = 16 if cabe_local else 21        # com o quarto cartao (Local) os respiros encolhem para caber
            v.addSpacing(s(g))
            n_lista = v.count()                 # daqui para baixo: a lista completa ("avancado" quando ha IA do Jarvis)
            primeiro = (("jarvis", "IA do Jarvis", "Já vem pronta: sem chave e sem conta extra.") if ia_jarvis else
                        ("auto", "Automático grátis", "Groq e Gemini de graça; troca sozinho no limite."))
            itens = [primeiro,
                     ("openai", "GPT", "Assistência geral e tarefas do dia a dia."),
                     ("claude", "Claude", "Leitura, escrita e organização de textos.")]
            if cabe_local:
                itens.append(("local", "Local (Gemma)", "Roda no seu PC: precisa de PC forte, é mais lento e baixa ~10 GB."))
            recomendado = "jarvis" if ia_jarvis else "auto"
            self.g_cer = QButtonGroup(self)
            self.g_cer.setExclusive(True)
            for k, (chave, tit, desc) in enumerate(itens):
                c = Cartao("○", tit, desc, "Selecionar", chave=chave)
                c.setCheckable(True)
                c.setFixedWidth(s(400))
                if chave == recomendado:
                    c.selo = "Recomendado"
                elif chave == "local":
                    c.selo = "Não recomendado"
                self.g_cer.addButton(c)
                if k:
                    v.addSpacing(s(7 if cabe_local else 9))
                v.addWidget(c)
            atual = _ler().get("cerebro") or recomendado
            if atual in ("groq", "gemini"):
                atual = "auto"
            if ia_jarvis and atual in ("auto", "jarvis") and not _ler().get("ia_jarvis_escolha"):
                atual = "jarvis"
            for b in self.g_cer.buttons():
                b.setChecked(b.chave == atual)
            if self.g_cer.checkedButton() is None:
                self.g_cer.buttons()[0].setChecked(True)
            self.c_chave = Campo("", "Cole a chave", senha=True, altura=46, fundo="#FCFCFC",
                                 borda="#D5DACF", maximo=300)
            self.chave = self.c_chave.ent
            self.chave.returnPressed.connect(self._avancar)
            # a chave e obrigatoria: o link para pegar a chave fica dentro do campo, antes do olho (sem linha a mais)
            self.link_chave = Link("Pegar a chave  ↗", px=12)
            self.link_chave.setFocusPolicy(Qt.NoFocus)
            self.link_chave.clicked.connect(self._abrir_pagina_chave)
            lay_campo = self.c_chave.mol.layout()
            lay_campo.insertWidget(lay_campo.count() - 1, self.link_chave)
            self.box_chave = self._caixa(self.c_chave, 10 if cabe_local else 12)
            v.addWidget(self.box_chave)
            self.op_reserva = Caixa("Usar também o cérebro local como reserva (~10 GB)", px=12, peso=500)
            self.op_reserva.setChecked(local_primeiro)
            self.box_reserva = self._caixa(self.op_reserva, 10)
            v.addWidget(self.box_reserva)
            self.reserva_disp = False
            self.nota_cer = Texto("Você poderá trocar de modelo em Configurações.", 12, cor=CINZA, linha=18)
            self.box_nota = self._caixa(self.nota_cer, g)
            v.addWidget(self.box_nota)
            v.addSpacing(s(g))
            self.b_cer = Botao("Conectar e continuar" if self.so_cerebro else "Concluir configuração")
            self.b_cer.clicked.connect(self._avancar)
            v.addWidget(self.b_cer)
            v.addSpacing(s(14 if cabe_local else 21))
            volta = Link("Voltar")
            volta.clicked.connect(lambda: self._ir(VOZ))
            volta.setVisible(not self.so_cerebro)        # so o cerebro esta faltando: as outras etapas ja foram feitas
            v.addWidget(volta)
            v.addStretch(1)
            self.g_cer.buttonToggled.connect(lambda _b, _ck: self._cerebro_mudou())
            self.cer_simples = []
            if ia_jarvis:
                self._cerebro_simples(v, n_lista, volta)

        def _refazer_cerebro(self):
            """As telas sao montadas antes do login: quem acabou de entrar na conta ganha a IA do Jarvis, sem chave."""
            velha = self.pilha.widget(CEREBRO)
            self._pag_cerebro()
            nova = self.pilha.widget(self.pilha.count() - 1)
            self.pilha.removeWidget(nova)
            self.pilha.removeWidget(velha)
            self.pilha.insertWidget(CEREBRO, nova)
            velha.deleteLater()

        def _ia_jarvis_ok(self) -> bool:
            """A IA do Jarvis (sem chave) vale para quem ja entrou na conta do Jarvis."""
            try:
                return _ler().get("ia_jarvis", True) is not False and jarvis_conta.logado()
            except Exception:  # noqa: BLE001
                return False

        def _cerebro_simples(self, v, n_lista, volta):
            """Rascunho aprovado em 22/12: "Sua IA já está pronta" + Continuar; a lista de IAs fica em "avançado"."""
            lista = [v.itemAt(i).widget() for i in range(n_lista, v.count()) if v.itemAt(i) and v.itemAt(i).widget()]
            lista = [w for w in lista if w is not volta]
            self.cer_textos = (self.cer_tit.text(), self.cer_sub.text())
            self.cer_tit.setText("Sua IA já está pronta.")
            self.cer_sub.setText("O Jarvis já vem com inteligência. Não precisa criar conta nem colar chave nenhuma.")
            ok = Texto("✓  Conectado à IA do Jarvis", 14, 600, cor=MUSGO, linha=20)
            b = Botao("Conectar e continuar" if self.so_cerebro else "Concluir configuração")
            avancado = Link("Tenho minha própria chave (avançado)")
            caixas = [self._caixa(ok, 21), self._caixa(b, 21), self._caixa(avancado, 14)]
            for k, c in enumerate(caixas):
                v.insertWidget(n_lista + k, c)
            for w in lista:
                w.hide()

            def continuar():
                for bt in self.g_cer.buttons():
                    bt.setChecked(bt.chave == "jarvis")
                self._concluir()

            def mostrar_lista():
                for c in caixas:
                    c.hide()
                for w in lista:
                    w.show()
                self.cer_tit.setText(self.cer_textos[0])
                self.cer_sub.setText(self.cer_textos[1])
                self._cerebro_mudou()
            b.clicked.connect(continuar)
            avancado.clicked.connect(mostrar_lista)
            self.cer_simples = caixas

        _NOMES_CHAVE = {"auto": "Cole a chave grátis do Groq (ou do Gemini)",
                        "gemini": "Cole a chave do Gemini",
                        "openai": "Cole a chave da OpenAI",
                        "claude": "Cole a chave da Anthropic"}
        _LINK_CHAVE = {"auto": "Pegar grátis ↗", "gemini": "Pegar grátis ↗", "openai": "Pegar a chave ↗", "claude": "Pegar a chave ↗"}

        def _abrir_pagina_chave(self):
            import webbrowser
            esc = self._escolha(self.g_cer) or ""
            info = jarvis_conexoes.CEREBROS.get("groq" if esc == "auto" else esc)
            if info:
                webbrowser.open(info["url"])

        def _cerebro_mudou(self):
            c = self._escolha(self.g_cer) or "local"
            for b in self.g_cer.buttons():
                b.mudar(sigla="●" if b.isChecked() else "○", acao="Selecionado" if b.isChecked() else "Selecionar")
            self.box_chave.setVisible(c not in ("local", "jarvis"))
            self.link_chave.setText(self._LINK_CHAVE.get(c, ""))
            self.c_chave.erro("")
            self.chave.setPlaceholderText(self._NOMES_CHAVE.get(c, ""))
            cabe = self.ram == 0 or self.ram >= RAM_MINIMA_LOCAL
            self.reserva_disp = c not in ("local", "jarvis") and cabe
            self.box_reserva.setVisible(self.reserva_disp)
            self.box_nota.setVisible(not self.reserva_disp)

        def _pag_prep(self):
            v = self._pagina(topo=262)
            _t, self.prep_sub = self._intro(v, "Preparando seu espaço.", "Organizando seu espaço de trabalho…")
            v.addSpacing(s(21))
            self.prep_barra = QWidget()
            self.prep_barra.setFixedSize(s(400), s(6))
            self.prep_valor = 0.0

            def pintar(_e, w=self.prep_barra):
                p = QPainter(w)
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#E8EDDF"))
                p.drawRoundedRect(QRectF(w.rect()), sf(3), sf(3))
                if self.prep_valor > 0:
                    p.setBrush(QColor(LIMA))
                    p.drawRoundedRect(QRectF(0, 0, max(sf(6), w.width() * self.prep_valor), w.height()), sf(3), sf(3))
            self.prep_barra.paintEvent = pintar
            v.addWidget(self.prep_barra)
            v.addSpacing(s(21))
            self.prep_passo = Texto("COMEÇANDO…", 10, 500, "mono", cor=MUSGO, linha=15, track=0.85)
            v.addWidget(self.prep_passo)
            v.addSpacing(s(8))
            self.prep_det = Texto("Leva de 3 a 15 minutos, conforme a internet. Pode usar o PC enquanto isso.", 12, cor=CINZA, linha=17)
            v.addWidget(self.prep_det)
            v.addSpacing(s(14))
            self.b_prep = Botao("Tentar de novo")
            self.b_prep.clicked.connect(self._preparar)
            self.b_prep.hide()
            v.addWidget(self.b_prep)
            v.addSpacing(s(12))
            self.prep_log = Link("Ver detalhes")
            self.prep_log.clicked.connect(lambda: os.startfile(os.path.join(PASTA, "instalacao_log.txt")) if hasattr(os, "startfile") else None)
            self.prep_log.hide()
            v.addWidget(self.prep_log)
            v.addSpacing(s(8))
            self.prep_outro = Link("Escolher outro cérebro")       # o cerebro local nao instalou: da para ir de nuvem
            self.prep_outro.clicked.connect(lambda: self._ir(CEREBRO))
            self.prep_outro.hide()
            v.addWidget(self.prep_outro)
            v.addStretch(1)
            self.prep_proc = None
            self.prep_timer = QTimer(self)
            self.prep_timer.timeout.connect(self._prep_ler)
            self.esperando_ilha = False
            self.t_espera = 0.0
            self.espera_timer = QTimer(self)
            self.espera_timer.timeout.connect(self._conferir_ilha)

        def _barra(self, valor):
            self.prep_valor = max(0.0, min(1.0, valor))
            self.prep_barra.update()

        # --- ajuda e privacidade
        def _ajuda(self):
            m = Modal(self, "JARVIS / SUPORTE", "Precisa de ajuda?", "Respostas rápidas para continuar de onde parou.")
            for tit, txt in AJUDA_FAQ:
                m.corpo.addWidget(Bloco(tit, txt))
            m.abrir()

        def _mostrar_aviso(self):
            m = Modal(self, "JARVIS / PRIVACIDADE", "Termos e privacidade", "Como o Jarvis cuida dos seus dados.")
            for par in AVISO_PRIVACIDADE:
                m.corpo.addWidget(Bloco("", par))
            m.abrir()

        # --- preparacao (download grande)
        def _quer_ollama(self) -> bool:
            cer = self._escolha(self.g_cer) or _ler().get("cerebro", "")
            reserva = self.op_reserva.isChecked() and self.reserva_disp
            return (cer == "local" or reserva or bool(_ler().get("cerebro_reserva_local"))) and not jarvis_conexoes.ollama_pronto()

        def _preparar(self):
            self.b_prep.hide()
            self.prep_log.hide()
            self.prep_outro.hide()
            self.prep_det.setCor(CINZA)
            self.baixando = True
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
                self._barra(max(0, min(100, d.get("pct", 0))) / 100)
                if d.get("passo"):
                    self.prep_passo.setText(str(d["passo"]).upper())
                self.prep_det.setText(str(d.get("det") or "")[:140])
            fim = self.prep_proc is not None and self.prep_proc.poll() is not None
            if d.get("fim") or (fim and self.prep_proc.returncode == 0 and deps_ok()):
                self.prep_timer.stop()
                self.baixando = False
                if not jarvis_conexoes.cerebro_pronto() and not os.environ.get("JARVIS_TESTE_SEM_MODELO"):
                    # instalou o resto, mas o cerebro local (Ollama + Gemma) falhou: sem cerebro o Jarvis fica mudo
                    self.prep_passo.setText("FALTA O CÉREBRO")
                    self._prep_erro("O cérebro local (Ollama + Gemma) não ficou pronto. Tente de novo ou escolha um "
                                    "cérebro na nuvem.", outro=True)
                    return
                self._barra(1.0)
                self.prep_passo.setText("TUDO PRONTO!")
                self.prep_det.setText("")
                QTimer.singleShot(700, lambda: self._ir(FIM))
                if self.isMinimized():        # minimizaram durante o download: volta para a frente no "Tudo pronto"
                    self.showNormal()
                    self.raise_()
                    self.activateWindow()
            elif fim:
                self.prep_timer.stop()
                self._prep_erro(str(d.get("erro") or "A preparação parou.") + " Confira a internet e clique em Tentar de novo.")

        def _prep_erro(self, msg, outro=False):
            self.baixando = False
            self.prep_det.setCor(ERRO)
            self.prep_det.setText(msg)
            self.b_prep.show()
            self.prep_log.show()
            self.prep_outro.setVisible(outro or not jarvis_conexoes.cerebro_pronto())

        # --- final: abrir a ilha
        ESPERA_ILHA_S = 120      # primeira abertura carrega o reconhecimento de voz: pode demorar

        def _abrir_e_esperar(self):
            """Abre o Jarvis e so fecha esta janela quando a ilha aparecer no topo da tela."""
            if self.esperando_ilha:
                return
            e = self.espaco
            e.erro.setText("")
            e.log.hide()
            e.b_fim.setEnabled(False)
            e.b_fim.setText("Abrindo o Jarvis…")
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
                e = self.espaco
                e.b_fim.setEnabled(True)
                e.b_fim.setText("Tentar de novo")
                e.erro.setText("A ilha não apareceu. Confira o ícone do Jarvis perto do relógio; "
                               "se não estiver lá, clique em Tentar de novo ou veja os detalhes.")
                e.log.show()
                JA_ABRIU[0] = False

        def _ilha_apareceu(self):
            self.espera_timer.stop()
            self.esperando_ilha = False
            self.concluido = True
            self.espaco.b_fim.setText("Pronto!")
            QTimer.singleShot(600, self.close)

        # --- navegacao
        def _ir(self, i):
            if i == CEREBRO and self._ia_jarvis_ok() != self.cer_com_ia:
                self._refazer_cerebro()
            self.atual = i
            fim = i == FIM
            self.marca.setVisible(not fim)
            self.form.setVisible(not fim)
            self.espaco.setVisible(fim)
            nome = self.nome.text().strip() or "você"
            if fim:
                self.espaco.mostrar(nome, jarvis_conexoes.conectado("todoist"), jarvis_conexoes.conectado("agenda"))
                dicas = [d for c, _t, _i, d, _ic in OBJETIVOS if c in {o.chave for o in self.ops_rotina if o.isChecked()}]
                linhas = list(self.extra_fim) + (["Dica — " + dicas[0]] if dicas else [])
                self.espaco.info.setText("\n".join(linhas))
                return
            self.pilha.setCurrentIndex(i)
            self.cab.rotulo, self.cab.total, self.cab.ativo = CABECALHO[i]
            self.cab.update()
            m = self.marca
            m.modo = "acesso" if i == ENTRAR or i in RECUPERACAO else "onboarding"
            m.logo_topo = i in RECUPERACAO
            m.frase = "Calma, eu vou\nte ajudar com isso" if i in RECUPERACAO else "O futuro,\ndo seu lado."
            m.contador = f"0{RECUPERACAO.index(i) + 1} / 04" if i in RECUPERACAO else ""
            m.ciclo = []
            m.expr = "onda"
            no_cadastro = i == CADASTRO and not self.completar
            self.cad_entrar.setVisible(no_cadastro)
            self.rod_marca.setVisible(not no_cadastro)
            if m.modo == "acesso":
                m.expr = "olhos"
                m.ilha = ({REC_COD: "Confira seu e-mail.", REC_NOVA: "Uma nova senha.", REC_OK: "Senha redefinida."}
                          .get(i, "Olá, eu sou o Jarvis."), "")
            if i == ENTRAR:
                if not self.ent_email.text():
                    self.ent_email.setText(self.cad_email.text() or str(_ler().get("lembrar_email", "")))
                (self.ent_senha if self.ent_email.text() else self.ent_email).setFocus()
            elif i == CADASTRO:
                m.ilha = ("Boas-vindas ao Jarvis!", "Como eu posso te chamar?")
                self._validar()
            elif i == CODIGO:
                m.ilha = ("Confirme seu e-mail", "Mais uma etapa para proteger sua conta.")
                self.cod.setFocus()
            elif i == REC_EMAIL:
                self.rec_email.setFocus()
            elif i == REC_COD:
                self.rec_cod.setFocus()
            elif i == REC_NOVA:
                self.rec_senha.setFocus()
            elif i == ROTINA:
                m.expr = "anotacoes"
                self.rot_tit.setText(f"Olá, {nome}, como eu posso\nte auxiliar na sua rotina?")
                self._rotina_mudou("", False)
            elif i == FERR:
                m.ilha = ("Conecte suas ferramentas", "Você escolhe o que compartilhar.")
                self._atualizar_ferr()
            elif i == VOZ:
                m.ilha = ("Sua voz, seu ritmo", "Você também pode continuar pelo teclado.")
            elif i == CEREBRO:
                m.ilha = ("Escolha meu cérebro", "O modelo pode mudar quando você quiser.")
                self._cerebro_mudou()
            elif i == PREP:
                m.ilha = ("Só mais um instante", "Estou organizando seu espaço.")
                self.prep_sub.setText(f"Organizando seu espaço de trabalho, {nome}…")
                if self.prep_proc is None or self.prep_proc.poll() is not None:
                    if not self.b_prep.isVisible():
                        self._preparar()
            m.reiniciar()

        def _validar(self):
            ok = bool(self.nome.text().strip()) and self.cad_aceite.isChecked() and bool(self.cad_nasc.text()) \
                and bool(self.cad_cpf.text()) and (self.completar or (bool(self.cad_email.text()) and bool(self.cad_senha.text())))
            self.b1.setEnabled(ok)
            if self.atual == CADASTRO:
                self.marca.expr = "olhos" if ok else "onda"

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
            """Confere os campos. Devolve (nome, nascimento, cpf) ou None, mostrando o erro embaixo de cada campo."""
            nome = self.nome.text().strip()
            nasc = jarvis_conta.data_nascimento(self.cad_nasc.text())
            cpf = self.cad_cpf.text()
            erros = [
                (self.c_nome, "" if nome else "Digite seu nome."),
                (self.c_cad_email, "" if self.completar or jarvis_conta.email_valido(self.cad_email.text())
                 else "Esse e-mail não parece certo. Confira."),
                (self.c_nasc, "" if nasc is not None else "Data inválida. Use DD/MM/AAAA."),
                (self.c_cpf, "" if jarvis_conta.cpf_valido(cpf) else "CPF inválido. Confira os dígitos."),
                (self.c_cad_senha, "" if self.completar else jarvis_conta.problema_senha(self.cad_senha.text())),
            ]
            for campo, msg in erros:
                campo.erro(msg)
            aceite = "" if self.cad_aceite.isChecked() else "Para continuar, aceite os Termos de Uso e a Política de Privacidade."
            self.cad_erro.setText(aceite)
            return None if aceite or any(msg for _c, msg in erros) else (nome, nasc, cpf)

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
                        self.c_cad_email.erro("Este e-mail já está em uso. Tente entrar ou use outro.")
                    elif r.codigo == "senha":
                        self.c_cad_senha.erro(str(r))
                    else:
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
            self.cod_sub.setText(f"Enviamos um código de 6 dígitos para {email}.")
            self.cod_reenviar.iniciar(30)
            self._ir(CODIGO)

        def _confirmar_codigo(self):
            cod = jarvis_conta.so_digitos(self.cod.text())
            if len(cod) != 6:
                self.cod.erro = True
                self.cod.update()
                self.cod_erro.setText("O código tem 6 dígitos.")
                return
            self.cod_erro.setText("")

            def depois(r):
                if isinstance(r, ErroConta):
                    self.cod.erro = True
                    self.cod.update()
                    self.cod_erro.setText(str(r))
                else:
                    self._pos_login(self.b_cod)
            self._rede(self.b_cod, lambda: jarvis_conta.confirmar_codigo(self.cod_email, cod), depois)

        def _reenviar(self):
            def depois(r):
                self.cod_erro.setCor(ERRO if isinstance(r, ErroConta) else VERDE)
                self.cod_erro.setText(str(r) if isinstance(r, ErroConta) else "Pronto, mandei um código novo.")
                if not isinstance(r, ErroConta):
                    self.cod_reenviar.iniciar(30)
            self._rede(self.cod_reenviar, lambda: jarvis_conta.reenviar_codigo(self.cod_email), depois)

        def _entrar(self):
            email, senha = self.ent_email.text().strip(), self.ent_senha.text()
            self.c_ent_email.erro("" if jarvis_conta.email_valido(email) else "Digite o e-mail da sua conta.")
            self.c_ent_senha.erro("" if senha else "Digite sua senha.")
            if not jarvis_conta.email_valido(email) or not senha:
                return

            def depois(r):
                if isinstance(r, ErroConta):
                    if r.codigo == "nao_confirmado":
                        self._rede(self.b_ent, lambda: jarvis_conta.reenviar_codigo(email), lambda _r: self._abrir_codigo(email))
                    elif r.codigo == "credenciais":
                        self.c_ent_senha.erro("Senha incorreta. Tente novamente ou redefina sua senha.")
                    else:
                        self.c_ent_senha.erro(str(r))
                    return
                cfg = _ler()
                if self.lembrar.isChecked():
                    cfg["lembrar_email"] = email
                else:
                    cfg.pop("lembrar_email", None)
                _gravar(cfg)
                self.pendente = None
                self._pos_login(self.b_ent)
            self._rede(self.b_ent, lambda: jarvis_conta.entrar(email, senha), depois)

        def _entrar_com(self, prov, botao):
            nomes = {"google": "Google", "github": "GitHub"}
            self.ent_aviso.setCor(CINZA)
            self.ent_aviso.setText(f"Abri o navegador: entre com o {nomes[prov]} e volte para cá.")

            def depois(r):
                self.ent_aviso.setCor(ERRO)
                if isinstance(r, ErroConta):
                    self.ent_aviso.setText(str(r))
                    return
                self.ent_aviso.setText("")
                self.pendente = None
                if not self.nome.text().strip():
                    self.nome.setText(str(jarvis_conta.sessao().get("nome", ""))[:30])
                if prov == "google":
                    self._google_automatico(jarvis_conta.sessao().get("email", ""))
                self._pos_login(botao)
            self._rede(botao, lambda: jarvis_conta.entrar_com(prov), depois)

        _google_auto: dict = {}

        def _google_automatico(self, email):
            """Logo depois do Entrar com Google: o navegador ja abre a tela "Permitir Agenda e Gmail" com a mesma
            conta. Se a pessoa nao permitir, o login segue normal e o cartao do Google fica para depois."""
            import jarvis_google
            if not jarvis_google.disponivel() or jarvis_google.conectado() or self._google_auto.get("rodando"):
                return
            self._google_auto = {"rodando": True}

            def run():
                try:
                    jarvis_google.conectar(email)
                except Exception as e:  # noqa: BLE001
                    print("Conectar com Google falhou:", e)
                self._google_auto = {}
            threading.Thread(target=run, daemon=True).start()

            def olhar():
                if self.atual == FERR:
                    self._atualizar_ferr()
                if self._google_auto.get("rodando"):
                    QTimer.singleShot(800, olhar)
            QTimer.singleShot(800, olhar)

        # --- esqueci a senha (4 passos)
        def _abrir_recuperar(self):
            self.rec_email.setText(self.ent_email.text())
            self.c_rec_email.erro("")
            self._ir(REC_EMAIL)

        def _recuperar(self):
            email = self.rec_email.text().strip()
            if not jarvis_conta.email_valido(email):
                self.c_rec_email.erro("Esse e-mail não parece certo. Confira.")
                return

            def depois(r):
                if isinstance(r, ErroConta):
                    self.c_rec_email.erro(str(r))
                    return
                self.rec_email_txt = email
                self.rec_cod.clear()
                self.rec_cod_erro.setText("")
                self.rec_reenviar.iniciar(30)
                self._ir(REC_COD)
            self._rede(self.b_rec, lambda: jarvis_conta.pedir_recuperacao(email), depois)

        def _reenviar_rec(self):
            def depois(r):
                self.rec_cod_erro.setCor(ERRO if isinstance(r, ErroConta) else VERDE)
                self.rec_cod_erro.setText(str(r) if isinstance(r, ErroConta) else "Pronto, mandei um código novo.")
                if not isinstance(r, ErroConta):
                    self.rec_reenviar.iniciar(30)
            self._rede(self.rec_reenviar, lambda: jarvis_conta.pedir_recuperacao(self.rec_email_txt), depois)

        def _verificar_rec_codigo(self):
            cod = jarvis_conta.so_digitos(self.rec_cod.text())
            if len(cod) != 6:
                self.rec_cod.erro = True
                self.rec_cod.update()
                self.rec_cod_erro.setCor(ERRO)
                self.rec_cod_erro.setText("O código tem 6 dígitos.")
                return
            self.rec_codigo = cod             # o Supabase confere o codigo junto com a senha nova (proximo passo)
            self.rec_cod_erro.setText("")
            self.c_rec_senha.erro("")
            self.c_rec_senha2.erro("")
            self.rec_erro.setText("")
            self._ir(REC_NOVA)

        def _salvar_nova_senha(self):
            nova, rep = self.rec_senha.text(), self.rec_senha2.text()
            prob = jarvis_conta.problema_senha(nova)
            self.c_rec_senha.erro(prob)
            self.c_rec_senha2.erro("" if prob or nova == rep else "As senhas não são iguais.")
            if prob or nova != rep:
                return

            def depois(r):
                if isinstance(r, ErroConta):
                    if r.codigo == "codigo":
                        self.rec_cod.erro = True
                        self.rec_cod_erro.setCor(ERRO)
                        self.rec_cod_erro.setText(str(r))
                        self._ir(REC_COD)
                    elif r.codigo == "senha":
                        self.c_rec_senha.erro(str(r))
                    else:
                        self.rec_erro.setText(str(r))
                    return
                self.rec_senha.clear()
                self.rec_senha2.clear()
                self._ir(REC_OK)
            self._rede(self.b_rec_nova, lambda: jarvis_conta.redefinir_senha(self.rec_email_txt, self.rec_codigo, nova), depois)

        def _voltar_login(self):
            self.ent_email.setText(self.rec_email_txt or self.ent_email.text())
            self.ent_senha.clear()
            self.c_ent_senha.erro("")
            self._ir(ENTRAR)

        def _pos_login(self, botao):
            """Ja tem sessao: grava o perfil pendente ou busca o existente, e segue para a rotina."""
            pend = self.pendente

            def fn():
                if pend:
                    jarvis_conta.salvar_perfil(*pend)
                    return {"nome": pend[0]}
                r = jarvis_conta.perfil()
                if r:
                    try:                       # ja usou o Jarvis em outro PC? traz as configuracoes da conta
                        remoto = jarvis_conta.config_baixar()
                    except Exception:  # noqa: BLE001
                        remoto = None
                    r = {**r, "_cfg_conta": remoto}
                return r

            def depois(r):
                if isinstance(r, ErroConta):
                    if r.codigo == "rede" and _ler().get("usuario_nome") and not pend:
                        self._ir(ROTINA)      # sem internet, mas ja tinha conta neste PC: deixa seguir
                        return
                    if pend:                        # ex.: CPF repetido; volta ao cadastro para corrigir
                        self._modo_completar()
                        if r.codigo in ("cpf_repetido", "cpf"):
                            self.c_cpf.erro(str(r))
                        else:
                            self.cad_erro.setText(str(r))
                    elif self.atual == CODIGO:
                        self.cod_erro.setCor(ERRO)
                        self.cod_erro.setText(str(r))
                    elif self.atual == CADASTRO:
                        self.cad_erro.setText(str(r))
                    else:
                        self.c_ent_senha.erro(str(r))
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
                remoto = r.get("_cfg_conta")
                if remoto and remoto[0].get("cerebro") and not self.so_cerebro:
                    self._trazer_da_conta(remoto)
                    return
                self._ir(ROTINA)
            self._rede(botao, fn, depois)

        def _trazer_da_conta(self, remoto):
            """Conta que ja foi configurada em outro PC: pula rotina, ferramentas, voz e cerebro."""
            dados, alterado = remoto
            cfg = _ler()
            cfg.update(jarvis_conta.config_filtrar(dados))
            cfg["usuario_nome"] = self.nome.text().strip()[:30] or cfg.get("usuario_nome", "")
            cfg["config_conta_alterado"] = alterado
            cfg.pop("config_conta_hash", None)
            cfg["setup_ok"] = True
            _gravar(cfg)
            for b in self.g_cer.buttons():     # a preparacao olha o cerebro escolhido (local = baixar o Gemma)
                if getattr(b, "chave", "") == cfg.get("cerebro"):
                    b.setChecked(True)
            self.op_reserva.setChecked(bool(cfg.get("cerebro_reserva_local")))
            self.extra_fim = ["Trouxe da sua conta: nome, voz, cérebro e conexões que você já tinha configurado.",
                              "O WhatsApp e a senha do Gmail ficam só em cada PC: conecte de novo nos Ajustes se quiser.",
                              "Tudo isso muda depois em Ajustes, no menu da ilha."]
            if (INSTALANDO and not deps_ok()) or self._quer_ollama():
                self.b_prep.hide()
                self.prep_outro.hide()
                self._ir(PREP)
            else:
                self._ir(FIM)

        def _modo_completar(self):
            """Logado sem perfil: o cadastro pede so nome, nascimento, CPF e o aceite."""
            self.completar = True
            for w in (self.c_cad_email, self.esp_email, self.c_cad_senha, self.cad_entrar):
                w.hide()
            if not self.nome.text().strip():
                self.nome.setText(str(jarvis_conta.sessao().get("nome", ""))[:30])
            self.pag_cad_tit.setText("Complete seu\ncadastro")
            em = jarvis_conta.sessao().get("email", "")
            self.pag_cad_sub.setText((f"Conta: {em}. " if em else "") + "Faltam só estes dados.")
            self.b1.setText("Salvar e continuar")
            self._ir(CADASTRO)

        def _rotina_mudou(self, _chave, _marcado):
            info = {c: (ic, *ilha) for c, _t, ilha, _d, ic in OBJETIVOS}
            marcados = [o.chave for o in self.ops_rotina if o.isChecked()]
            self.marca.ciclo = [info[c] for c in (marcados or [o.chave for o in self.ops_rotina])]
            self.marca.ilha = ("Sua rotina", "Me conte no que posso ajudar")
            self.b_rot.setEnabled(bool(marcados))
            self.marca.update()

        @staticmethod
        def _escolha(grupo):
            b = grupo.checkedButton()
            return b.chave if b else ""

        def _avancar(self):
            i = self.atual
            if i == FIM:
                if INSTALANDO:
                    self._abrir_e_esperar()
                else:              # aberto pelo proprio Jarvis: a ilha sobe logo em seguida, neste mesmo programa
                    self.concluido = True
                    self.close()
                return
            if i < ROTINA:
                return
            if i == VOZ and self.voz_escolha == "kokoro" and not self.voz_ok:
                self._baixar_voz()
                return
            if i == CEREBRO:
                self._concluir()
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
            self.voz_links.setEnabled(False)
            self._voz_desc("Baixando a voz offline… 0%")

            def run():
                ok = baixar_kokoro(lambda f, t: self.sinais.prog.emit(f, t))
                self.sinais.prog.emit(1.0 if ok else -1.0, "Voz offline pronta." if ok else self.c_voz.desc)
            threading.Thread(target=run, daemon=True).start()

        def _prog(self, f, texto):
            if f >= 1.0:
                self.voz_ok, self.baixando = True, False
                self.b_voz.setEnabled(True)
                self.voz_links.setEnabled(True)
                self._voz_desc()
                self._ir(CEREBRO)
            elif f < 0:
                self.baixando = False
                self.b_voz.setEnabled(True)
                self.voz_links.setEnabled(True)
                self.b_voz.setText("Tentar de novo")
                self._voz_desc(texto)
            else:
                self._voz_desc(texto)

        def _concluir(self):
            """O cerebro e obrigatorio: sem ele o Jarvis ouve e fica mudo.

            Nuvem: so segue com a chave testada de verdade (resposta curtinha). Local: segue para a preparacao, que
            instala o Ollama + Gemma; ela so termina quando o cerebro local estiver pronto.
            """
            cer = self._escolha(self.g_cer) or "local"
            if cer in ("local", "jarvis"):
                self._salvar_escolhas(cer, {})
                return
            chave = self.chave.text().strip().strip("\"'")
            if not chave:
                nome_ia = "Groq (ou do Gemini)" if cer == "auto" else jarvis_conexoes.CEREBROS[cer]["nome"]
                self.c_chave.erro(f"Cole a chave do {nome_ia} para continuar. Sem cérebro, eu não consigo responder.")
                self.chave.setFocus()
                return
            # Automatico gratis: a chave diz de quem ela e (gsk_ = Groq; AIza/AQ. = Gemini)
            prov = ("gemini" if chave.startswith(jarvis_conexoes.CEREBROS["gemini"]["prefixo"]) else "groq") if cer == "auto" else cer
            self._rede(self.b_cer, lambda: jarvis_conexoes.testar_cerebro(prov, chave),
                       lambda res: self._cerebro_testado(cer, res))
            self.b_cer.setText("Testando a chave…")

        def _cerebro_testado(self, cer, res):
            if isinstance(res, Exception):
                self.c_chave.erro(str(res)[:160])
                return
            ok, msg, dados = res
            if not ok:
                self.c_chave.erro(msg)
                return
            if (self._escolha(self.g_cer) or "local") != cer:      # trocou de cerebro enquanto testava
                return
            self._salvar_escolhas(cer, dados)

        def _salvar_escolhas(self, cer, dados):
            cfg = _ler()
            objetivos = [o.chave for o in self.ops_rotina if o.isChecked()]
            if not self.so_cerebro:            # so faltava o cerebro: o resto da configuracao fica como estava
                cfg["usuario_nome"] = self.nome.text().strip()[:30]
                cfg["objetivos"] = objetivos
                cfg["acento"] = cfg.get("acento") or LIMAO
                if self.vault_escolhido:
                    cfg["obsidian_vault"] = self.vault_escolhido
                kokoro = self.voz_escolha == "kokoro" and self.voz_ok
                cfg["voz"] = "dora-jarvis" if kokoro else "thalita"
                cfg["efeito"] = "jarvis" if kokoro else "nenhum"
                if kokoro:
                    cfg["voz_kokoro"], cfg["velocidade_kokoro"], cfg["tom_kokoro"] = "pf_dora", 1.0, 1.0
                else:
                    cfg["voz_kokoro"] = ""
                    cfg["voz_edge"], cfg["velocidade_edge"], cfg["tom_edge"] = "pt-BR-ThalitaMultilingualNeural", "+0%", "+0Hz"
            cfg.update(dados)                  # chave testada + modelo descoberto
            cfg["cerebro"] = cer
            cfg["ia_jarvis_escolha"] = cer != "jarvis"
            cfg["cerebro_reserva_local"] = bool(cer != "local" and self.reserva_disp and self.op_reserva.isChecked())
            cfg["setup_ok"] = True
            _gravar(cfg)
            if not self.so_cerebro:
                threading.Thread(target=lambda: self._objetivos_na_conta(objetivos), daemon=True).start()
            info = jarvis_conexoes.CEREBROS.get(cer)
            if cer == "jarvis":
                feito = "Cérebro: IA do Jarvis, pronta (sem chave)."
            elif cer == "auto":
                feito = "Cérebro: Automático grátis, conectado."
            else:
                feito = f"Cérebro: {info['nome']}, conectado." if info else "Cérebro: local (Gemma), no seu PC."
            self.extra_fim = [feito,
                              "Tudo isso muda depois em Ajustes, no menu da ilha."]
            if (INSTALANDO and not deps_ok()) or self._quer_ollama():
                self.b_prep.hide()             # volta da escolha depois de um erro: comeca a preparacao de novo
                self.prep_outro.hide()
                self._ir(PREP)
            else:
                self._ir(FIM)

        # --- arrastar pela barra de titulo
        def mousePressEvent(self, e):
            if e.button() == Qt.LeftButton and e.position().y() < sf(self.BARRA):
                self.arrasto = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

        def mouseMoveEvent(self, e):
            if self.arrasto is not None:
                self.move(e.globalPosition().toPoint() - self.arrasto)

        def mouseReleaseEvent(self, _e):
            self.arrasto = None

        # --- desenho da moldura (barra de titulo)
        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            W, H = self.width(), self.height()
            p.fillPath(cantos(QRectF(0, 0, W, H), sf(24), sf(24), sf(24), sf(24)), QColor("#151916"))
            p.fillPath(cantos(QRectF(0, 0, W, sf(44)), sf(24), sf(24)), QColor("#181C18"))
            p.fillRect(QRectF(0, sf(43), W, max(1.0, K)), QColor("#363D34"))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LIMA))
            p.drawEllipse(QRectF(sf(20), sf(18.5), sf(7), sf(7)))
            p.setPen(QColor("#E0E6D9"))
            p.setFont(F(12))
            p.drawText(QRectF(sf(36), 0, sf(200), sf(44)), Qt.AlignVCenter | Qt.AlignLeft, "Jarvis")
            p.setPen(QColor("#86917F"))
            p.setFont(F(9, 500, "mono"))
            p.drawText(QRectF(sf(544), sf(15), sf(400), sf(14)), Qt.AlignVCenter | Qt.AlignLeft, "A P L I C A T I V O   D E S K T O P")
            p.setPen(QPen(QColor("#3B4236"), 1))
            p.setBrush(Qt.NoBrush)
            p.drawPath(cantos(QRectF(0.5, 0.5, W - 1, H - 1), sf(24), sf(24), sf(24), sf(24)))

        def closeEvent(self, e):
            if INSTALANDO and not self.concluido and _ler().get("setup_ok") and self.atual >= PREP:
                # depois das escolhas, o X nao some com a tela: na preparacao so minimiza (o download continua);
                # no espaco de trabalho vale como "Comecar a usar" e a janela espera a ilha aparecer
                e.ignore()
                if self.atual == PREP:
                    self.showMinimized()
                else:
                    self._abrir_e_esperar()
                return
            self.anim.stop()
            e.accept()

    janela = Janela()
    if disp is not None:
        janela.move(disp.center().x() - janela.width() // 2, disp.center().y() - janela.height() // 2)
    if "--captura" in sys.argv:                   # teste visual: salva cada tela num PNG e sai
        return _capturar(janela, app, QTimer, QCursor)
    janela.show()
    janela.raise_()
    janela.activateWindow()
    el = QEventLoop()
    orig = janela.closeEvent

    def fechar(ev):
        orig(ev)
        if ev.isAccepted():
            el.quit()

    janela.closeEvent = fechar
    el.exec()
    app.processEvents()
    if INSTALANDO and _ler().get("setup_ok") and not janela.concluido:
        # fechou no X em "Preparando seu espaco" ou no espaco de trabalho: as escolhas ja foram feitas,
        # entao espera o download terminar (escondido) e conta como concluido para a ilha abrir
        p = janela.prep_proc
        if p is not None and p.poll() is None:
            p.wait()
        janela.concluido = deps_ok()
    return bool(janela.concluido and _ler().get("setup_ok"))


def _capturar(janela, app, QTimer, _QCursor) -> bool:
    """Gera PNGs de todas as telas (pasta indicada depois de --captura). So para conferir o visual com o Figma."""
    destino = sys.argv[sys.argv.index("--captura") + 1] if len(sys.argv) > sys.argv.index("--captura") + 1 else PASTA
    os.makedirs(destino, exist_ok=True)
    janela.prep_proc = subprocess.Popen(["cmd", "/c", "exit", "0"], creationflags=0x08000000)   # nao baixa nada no teste
    janela.nome.setText("Alex")
    from PySide6.QtCore import Qt
    janela.setAttribute(Qt.WA_DontShowOnScreen)    # desenha sem aparecer na tela
    janela.show()
    nomes = {ENTRAR: "01_login", CADASTRO: "02_seu_nome", CODIGO: "04_confirmar_email", REC_EMAIL: "11_esqueci",
             REC_COD: "12_rec_codigo", REC_NOVA: "13_rec_nova", REC_OK: "14_rec_ok", ROTINA: "05_rotina",
             FERR: "06_integracoes", VOZ: "07_voz", CEREBRO: "08_cerebro", PREP: "09_preparando", FIM: "10_espaco"}
    for i, nome in nomes.items():
        janela._ir(i)
        if i == CODIGO:
            janela.cod_sub.setText("Enviamos um código de 6 dígitos para Alex@gmail.com.br.")
            janela.cod._colar("482719")
            janela.cod_reenviar.iniciar(28)
        if i == PREP:
            janela.prep_timer.stop()
            janela._barra(0.69)
            janela.prep_passo.setText("APLICANDO SUAS PREFERÊNCIAS")
        janela.marca.t0 -= 3.0                   # pula a entrada do robo (fica parado no meio do balanco)
        for _k in range(3):
            app.processEvents()
        janela.grab().save(os.path.join(destino, nome + ".png"))
        if i == ROTINA:
            for o in janela.ops_rotina:
                o.setChecked(True)
            app.processEvents()
            janela.grab().save(os.path.join(destino, "20_rotina_preenchida.png"))
    janela._ir(ENTRAR)
    janela.ent_email.setText("alex@gmail.com")
    janela.ent_senha.setText("12345678")
    janela.c_ent_senha.erro("Senha incorreta. Tente novamente ou redefina sua senha.")
    janela.marca.t0 -= 3.0
    app.processEvents()
    janela.grab().save(os.path.join(destino, "16_estado_senha.png"))
    janela._ir(CADASTRO)
    janela.cad_email.setText("Alex@gmail.com.br")
    janela.cad_nasc.setText("19/02/1993")
    janela.cad_cpf.setText("000.000.000-00")
    janela.cad_senha.setText("1234567890")
    janela.c_cad_email.erro("Este e-mail já está em uso. Tente entrar ou use outro.")
    janela.c_cpf.erro("CPF inválido. Confira os dígitos.")
    janela.marca.t0 -= 3.0
    app.processEvents()
    janela.grab().save(os.path.join(destino, "15_estado_cpf.png"))
    janela._ir(VOZ)
    janela.marca.t0 -= 3.0
    app.processEvents()
    _CAPTURA_MODAL[0] = os.path.join(destino, "18_teste_mic.png")
    janela._teste_mic()
    janela._ir(CADASTRO)
    janela.marca.t0 -= 3.0
    app.processEvents()
    _CAPTURA_MODAL[0] = os.path.join(destino, "17_suporte.png")
    janela._ajuda()
    janela.close()
    return False


if __name__ == "__main__":
    if INSTALANDO and _ler().get("setup_ok") and deps_ok():
        abrir_jarvis()          # reinstalacao/atualizacao: nada a perguntar nem a baixar
        sys.exit(0)
    ok = executar()
    print("concluido" if ok else "cancelado")
    if INSTALANDO and ok and not JA_ABRIU[0]:
        abrir_jarvis()          # se ainda faltar biblioteca, o jarvis_silencioso.cmd volta para a preparacao

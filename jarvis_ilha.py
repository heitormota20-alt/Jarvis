"""Ilha dinamica do Jarvis (v2, vidro): pilula flutuante no topo da tela com o robozinho.

Estados: ocioso | ouvindo | pensando | falando. Avisos: notificacoes do Windows, lembretes da agenda e respostas.
Passe o mouse para abrir o painel (musica, agenda, clima, notificacoes); clique para fixar aberto.
Botao direito: menu (fixar, ajustes, sair). Tudo se ajusta na aba de ajustes do proprio painel (ultimo icone).

Personalizar em jarvis_config.json:
  "mascote": {"cor": "#4da3ff", "estilo": "quadrado"}     (estilos: quadrado (Kobi, padrao) | robo | orbe)
  "estilo_ilha": "notch"                                 (notch = colada no topo da tela | ilha = flutuante | linha = so um tracinho ate o mouse chegar)
  "escala": 1.0                                          (0.7 a 1.6: tamanho de tudo)
  "notch_minimo": false                                  (true = em repouso vira uma tira pequena so com os olhinhos)
  "letra_no_notch": true                                 (mostra a linha da letra da musica na pilula recolhida)
  "vidro": true                                          (false = fundo escuro liso, sem desfocar a tela)
  "notificacoes": true                                   (false = nao ler as notificacoes do Windows)
"""
import bisect
import glob
import datetime as dt
import html
import json
import math
import ctypes
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser

from PySide6.QtCore import QByteArray, QFileInfo, QMimeData, QObject, QPointF, QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QCursor, QDrag, QFont, QFontMetrics, QGuiApplication, QIcon, QImage,
                           QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient)
try:
    from PySide6.QtSvg import QSvgRenderer
except Exception:  # noqa: BLE001
    QSvgRenderer = None
from PySide6.QtWidgets import QApplication, QFileIconProvider, QMenu, QSystemTrayIcon, QWidget

PASTA = os.path.dirname(os.path.abspath(__file__))
if PASTA not in sys.path:
    sys.path.insert(0, PASTA)
try:
    import jarvis_claude as CC
except Exception:  # noqa: BLE001
    CC = None
FAMILIAS = ["Segoe UI Variable Display", "Segoe UI", "Inter", "Arial"]

CORES = {"ocioso": "#7c9cff", "ouvindo": "#3ddc97", "pensando": "#ffb454", "falando": "#4dd6ff"}
ROTULOS = {"ocioso": "Jarvis", "ouvindo": "Ouvindo...", "pensando": "Pensando...", "falando": ""}

COMPACTO_H = 46
EXP_W, EXP_H = 860, 480
INICIO_W = 940          # pagina Inicio compacta (rascunho aprovado): painel + barra flutuante separada
INICIO_PAINEL_H = 256
INICIO_GAP = 12         # respiro transparente entre o painel e a barra flutuante
INICIO_BARRA_H = 44
INICIO_H = INICIO_PAINEL_H + INICIO_GAP + INICIO_BARRA_H
SIDE_W = 150   # menu lateral do painel
BARRA_H = 8    # folga no pe do painel
TIRINHA_W, TIRINHA_H = 92.0, 6.0   # a ilha quando ha uma janela maximizada: so uma tirinha na borda de cima
MINI_H = 26    # altura do notch minimo (so os olhinhos)
SUTIL_H = 34   # altura da ilha em repouso no visual sutil (modelo do Kobi: uma linha so, fina e com folga)
PAINEL_ESC_MIN = 0.9   # o painel aberto para de encolher aqui, mesmo com o Tamanho em 80%
SUTIL_X = 44   # onde comeca o conteudo da linha (depois do mascote e do ponto de status)
_HORA_PT = 12.5   # hora da ilha em repouso (a arte de 24/12 usava 17 e ficou grande)
_DATA_PT = 7.5
SUTIL_FIM = 16  # folga no fim da linha
TOPO = 10      # distancia da pilula ate o topo da tela
MARGEM = 24    # espaco em volta (sombra)
CORES_APP = {"WhatsApp": "#25d366", "Chrome": "#4d8dff", "Spotify": "#1ed760", "Agenda": "#7c9cff",
             "Teams": "#7b83eb", "Discord": "#5865f2", "Telegram": "#2aabee", "Outlook": "#0a78d4",
             "E-mail": "#ea4335", "Timer": "#ffb454", "Slack": "#e01e5a", "Pesquisa": "#ffb454", "ClickUp": "#7b68ee", "Trello": "#0079bf",
             "Claude": "#d97757", "Instagram": "#e4405f", "Notion": "#2b2b2b", "GitHub": "#24292f"}


_ESC_TXT = [1.0]    # tamanho da ilha (Ajustes > Ilha); abaixo de 100% as letras encolhem so metade, para continuar legiveis


def escala_texto(esc: float, inteira: bool = False) -> None:
    """inteira=True: a letra nao encolhe nada (ilha recolhida, que tem espaco para alargar)."""
    _ESC_TXT[0] = 1.0 if esc >= 1.0 else 1.0 / esc if inteira else 1.0 / math.sqrt(esc)


def fonte(tam: float, peso=QFont.Normal) -> QFont:
    f = QFont()
    f.setFamilies(FAMILIAS)
    f.setPointSizeF(tam * _ESC_TXT[0])
    f.setWeight(peso)
    return f


# Icones de marca: biblioteca Simple Icons (CC0), baixada uma vez e guardada na pasta "icones"
_SI = {"Claude": ("claude", "#d97757"), "Telegram": ("telegram", "#26a5e4"), "Discord": ("discord", "#5865f2"),
       "Trello": ("trello", "#0079bf"), "Agenda": ("googlecalendar", "#4285f4"), "E-mail": ("gmail", "#ea4335"),
       "Chrome": ("googlechrome", "#4285f4"), "Instagram": ("instagram", "#e4405f"), "ClickUp": ("clickup", "#7b68ee"),
       "Notion": ("notion", "#2b2b2b"), "GitHub": ("github", "#24292f")}
_SI_URL = "https://raw.githubusercontent.com/simple-icons/simple-icons/develop/icons/{}.svg"
_SI_CACHE = {}


def baixar_icones() -> None:
    import urllib.request
    pasta = os.path.join(PASTA, "icones")
    try:
        os.makedirs(pasta, exist_ok=True)
    except OSError:
        return
    for slug, _ in _SI.values():
        arq = os.path.join(pasta, slug + ".svg")
        if os.path.exists(arq):
            continue
        try:
            with urllib.request.urlopen(_SI_URL.format(slug), timeout=15) as r:
                dados = r.read()
            if b"<svg" in dados:
                with open(arq, "wb") as f:
                    f.write(dados)
        except Exception:  # noqa: BLE001
            pass


def _render_marca(slug):
    if QSvgRenderer is None:
        return None
    if slug in _SI_CACHE:
        return _SI_CACHE[slug]
    arq = os.path.join(PASTA, "icones", slug + ".svg")
    rend = None
    if os.path.exists(arq):
        try:
            txt = open(arq, encoding="utf-8-sig").read()
            txt = re.sub(r"<title>.*?</title>", "", txt, flags=re.S)
            txt = txt.replace("<svg ", '<svg fill="#ffffff" ', 1)
            r = QSvgRenderer(txt.encode("utf-8"))
            rend = r if r.isValid() else None
        except Exception:  # noqa: BLE001
            rend = None
        _SI_CACHE[slug] = rend
    return rend


def logo_app(p, app, cx, cy, d, base=None):
    """Icone do app da notificacao: logo desenhado (WhatsApp, Spotify) ou inicial colorida."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    R = d / 2.0
    cor = QColor(CORES_APP.get(app, _acento_base().name())) if base is None else base
    p.setPen(Qt.NoPen)
    if app == "WhatsApp":
        g = QLinearGradient(0, cy - R, 0, cy + R)
        g.setColorAt(0, QColor("#4ee27f"))
        g.setColorAt(1, QColor("#128c4a"))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), R, R)
        # balao branco com cauda no canto inferior esquerdo
        rb = R * 0.62
        bal = QPainterPath()
        bal.addEllipse(QPointF(cx, cy - R * 0.04), rb, rb)
        cauda = QPainterPath()
        cauda.moveTo(cx - rb * 0.95, cy + rb * 0.30)
        cauda.lineTo(cx - rb * 1.22, cy + rb * 1.12)
        cauda.lineTo(cx - rb * 0.30, cy + rb * 0.88)
        cauda.closeSubpath()
        p.setBrush(QColor(255, 255, 255))
        p.drawPath(bal.united(cauda))
        # telefone verde dentro do balao
        s = rb * 0.36
        fone = QPainterPath()
        fone.moveTo(cx - s * 0.95, cy - s * 1.05)
        fone.cubicTo(cx - s * 1.45, cy - s * 0.55, cx - s * 0.55, cy + s * 1.05, cx + s * 0.95, cy + s * 1.15)
        fone.cubicTo(cx + s * 1.35, cy + s * 1.15, cx + s * 1.45, cy + s * 0.55, cx + s * 1.15, cy + s * 0.32)
        fone.lineTo(cx + s * 0.55, cy + s * 0.05)
        fone.cubicTo(cx + s * 0.35, cy - s * 0.05, cx + s * 0.18, cy + s * 0.22, cx + s * 0.06, cy + s * 0.18)
        fone.cubicTo(cx - s * 0.3, cy + s * 0.05, cx - s * 0.5, cy - s * 0.25, cx - s * 0.48, cy - s * 0.42)
        fone.cubicTo(cx - s * 0.44, cy - s * 0.58, cx - s * 0.2, cy - s * 0.62, cx - s * 0.34, cy - s * 0.82)
        fone.lineTo(cx - s * 0.62, cy - s * 1.22)
        fone.closeSubpath()
        p.setBrush(QColor("#1faa59"))
        p.drawPath(fone)
    elif app == "Spotify":
        p.setBrush(QColor("#1ed760"))
        p.drawEllipse(QPointF(cx, cy), R, R)
        p.setBrush(Qt.NoBrush)
        for i, (larg, alt) in enumerate(((0.62, 0.18), (0.52, 0.15), (0.42, 0.12))):
            pen = QPen(QColor(10, 30, 15), max(1.2, d * (0.10 - i * 0.015)), Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            y0 = cy - R * 0.28 + i * R * 0.30
            arco = QPainterPath()
            arco.moveTo(cx - R * larg, y0)
            arco.quadTo(cx, y0 - R * alt * 2.1, cx + R * larg, y0)
            p.drawPath(arco)
    elif app in _SI and _render_marca(_SI[app][0]) is not None:
        fundo = QColor(_SI[app][1])
        g = QLinearGradient(0, cy - R, 0, cy + R)
        g.setColorAt(0, fundo.lighter(115))
        g.setColorAt(1, fundo.darker(110))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), R, R)
        k = R * 0.56
        _render_marca(_SI[app][0]).render(_qp(p), QRectF(cx - k, cy - k, 2 * k, 2 * k))
    else:
        g = QLinearGradient(0, cy - R, 0, cy + R)
        g.setColorAt(0, cor.lighter(120))
        g.setColorAt(1, cor.darker(115))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), R, R)
        p.setPen(QColor(255, 255, 255))
        p.setFont(fonte(max(7.0, d * 0.36), QFont.Bold))
        p.drawText(QRectF(cx - R, cy - R, d, d), Qt.AlignCenter, (app or "?")[:1].upper())
    p.restore()


_CFG = {"t": 0.0, "d": {}}


def _config() -> dict:
    agora = time.time()
    if agora - _CFG["t"] < 0.5:
        return _CFG["d"]
    try:
        with open(os.path.join(PASTA, "jarvis_config.json"), encoding="utf-8-sig") as f:
            _CFG["d"] = json.load(f)
    except (OSError, ValueError):
        _CFG["d"] = {}
    _CFG["t"] = agora
    return _CFG["d"]


def _salvar_config(chave: str, valor) -> None:
    arq = os.path.join(PASTA, "jarvis_config.json")
    try:
        with open(arq, encoding="utf-8-sig") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        dados = {}
    dados[chave] = valor
    try:
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
    except OSError:
        pass
    _CFG["t"] = 0.0


ARQ_SHELF = os.path.join(PASTA, "shelf_jarvis.json")


def _carregar_shelf() -> list:
    try:
        with open(ARQ_SHELF, encoding="utf-8-sig") as f:
            return [c for c in json.load(f) if os.path.exists(c)]
    except (OSError, ValueError):
        return []


def _salvar_shelf(lista: list) -> None:
    try:
        with open(ARQ_SHELF, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False)
    except OSError:
        pass


def _recorte_quadrado(pm) -> QRectF:
    """Quadrado central da imagem: miniatura de video (16:9) vira capa quadrada sem achatar."""
    w, h = pm.width(), pm.height()
    lado = min(w, h)
    return QRectF((w - lado) / 2, (h - lado) / 2, lado, lado)


def _cor_dominante(pm) -> QColor:
    """Cor do album: media das cores, favorecendo as saturadas, escurecida para servir de fundo."""
    if pm is None or pm.isNull():
        return QColor(40, 60, 120)
    img = pm.toImage().scaled(8, 8, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    r = g = b = peso = 0.0
    for y in range(8):
        for x in range(8):
            c = img.pixelColor(x, y)
            w = c.hsvSaturationF() + 0.08
            r += c.redF() * w
            g += c.greenF() * w
            b += c.blueF() * w
            peso += w
    base = QColor.fromRgbF(r / peso, g / peso, b / peso)
    h, sat, _, _ = base.getHsvF()
    return QColor.fromHsvF(max(0.0, h), min(1.0, max(sat, 0.35) * 1.1), 0.46)


def cor_estado(estado: str) -> QColor:
    masc = _config().get("mascote") or {}
    if estado == "ocioso" and masc.get("cor"):
        return QColor(masc["cor"])
    if estado == "ocioso":
        return QColor(_acento_base())
    return QColor(CORES.get(estado, CORES["ocioso"]))


_AC_CACHE = ["", QColor(124, 156, 255)]


def _acento_base() -> QColor:
    """Cor de destaque da interface (Ajustes > Aparencia). Padrao: azul."""
    hx = str(_config().get("acento") or "#7C9CFF").strip()
    if _AC_CACHE[0] != hx:
        c = QColor(hx)
        _AC_CACHE[:] = [hx, c if c.isValid() else QColor(124, 156, 255)]
    return _AC_CACHE[1]


def _ac(a: int = 255) -> QColor:
    c = QColor(_acento_base())
    c.setAlpha(int(a))
    return c


def _ac2(a: int = 255) -> QColor:
    c = _acento_base().lighter(122)
    c.setAlpha(int(a))
    return c



def com_alfa(c: QColor, a: float) -> QColor:
    x = QColor(c)
    x.setAlphaF(max(0.0, min(1.0, a)))
    return x


# --- tema claro/escuro: texto e linhas legiveis nos dois fundos (ilha recolhida, escuta, avisos)
def _claro() -> bool:
    return bool(_config().get("tema_claro"))


def _ctxt() -> QColor:      # texto principal
    return QColor(16, 20, 28) if _claro() else QColor(245, 247, 252)


def _ctxt2() -> QColor:     # texto secundario
    return QColor(50, 58, 74) if _claro() else QColor(198, 205, 224)


def _ctxt3() -> QColor:     # texto apagado, ainda legivel
    return QColor(82, 92, 110) if _claro() else QColor(150, 158, 182)


def _clinha(alfa: int) -> QColor:   # trilhos/bordas/fundos de chip (branco no escuro, preto no claro)
    return QColor(12, 16, 24, int(alfa)) if _claro() else QColor(255, 255, 255, int(alfa))


def _caviso(c: QColor) -> QColor:   # acento (ambar/verde/vermelho) legivel sobre fundo claro
    return c.darker(165) if _claro() else c


def desfocar(img: QImage, f: int = 10) -> QImage:
    """Desfoque barato: reduz e amplia com suavizacao, duas vezes."""
    w, h = img.width(), img.height()
    for fator in (f, max(2, f // 2)):
        pequeno = img.scaled(max(1, w // fator), max(1, h // fator), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        img = pequeno.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return img


# ------------------------------------------------------------------ mascote
def _coracao(p, cx, cy, s, cor):
    """Coracaozinho de olho (s = largura)."""
    c = QPainterPath()
    c.moveTo(cx, cy + s * 0.42)
    c.cubicTo(cx - s * 0.75, cy - s * 0.05, cx - s * 0.30, cy - s * 0.62, cx, cy - s * 0.18)
    c.cubicTo(cx + s * 0.30, cy - s * 0.62, cx + s * 0.75, cy - s * 0.05, cx, cy + s * 0.42)
    p.setPen(Qt.NoPen)
    p.setBrush(cor)
    p.drawPath(c)


def _espiral(p, cx, cy, r, t, cor, larg):
    """Olho de tonto: espiral girando."""
    c = QPainterPath()
    n = 26
    for k in range(n + 1):
        f = k / n
        ang = f * 5.2 * math.pi + t * 9
        rr = r * f
        pt = QPointF(cx + math.cos(ang) * rr, cy + math.sin(ang) * rr)
        c.moveTo(pt) if k == 0 else c.lineTo(pt)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(cor, larg, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(c)
    p.setPen(Qt.NoPen)


_TOQUE_T = [0.0]   # instante do ultimo toque no robozinho (para o "squish")


def _brilhos(p, cx, cy, tam, t, cor, n=4):
    """Estrelinhas que piscam em volta do robo quando ele esta de boa."""
    p.save()
    p.setPen(Qt.NoPen)
    for k in range(n):
        fase = (t * 0.45 + k * 0.27) % 1.0
        a = math.sin(fase * math.pi)
        ang = k * 2.4 + 0.7
        rx, ry = tam * (0.62 + 0.1 * (k % 2)), tam * (0.50 + 0.08 * (k % 3))
        x, y = cx + math.cos(ang) * rx, cy + math.sin(ang) * ry * 0.9 - tam * 0.1
        s = tam * (0.05 + 0.05 * a) * (1 + 0.3 * (k % 2))
        p.setBrush(com_alfa(cor.lighter(150), 0.15 + 0.8 * a))
        poly = QPolygonF([QPointF(x, y - s * 1.6), QPointF(x + s * 0.4, y - s * 0.4), QPointF(x + s * 1.6, y),
                          QPointF(x + s * 0.4, y + s * 0.4), QPointF(x, y + s * 1.6), QPointF(x - s * 0.4, y + s * 0.4),
                          QPointF(x - s * 1.6, y), QPointF(x - s * 0.4, y - s * 0.4)])
        p.drawPolygon(poly)
    p.restore()


def desenhar_robo(p: QPainter, cx: float, cy: float, tam: float, estado: str, t: float, cor: QColor, olhar=(0.0, 0.0), humor=None) -> None:
    if humor == "comemorando":
        _brilhos(p, cx, cy, tam, t * 2.2, QColor(255, 214, 90), 8)
    elif estado == "ocioso" and humor in (None, "feliz", "apaixonado", "piscadinha"):
        _brilhos(p, cx, cy, tam, t, cor)
    if humor == "irritado":
        cor = QColor(255, 105, 150)
    p.save()
    dt = time.time() - _TOQUE_T[0]
    sq = math.exp(-dt * 5.5) * math.sin(dt * 22) * 0.16 if dt < 1.0 else 0.0
    tremor = math.sin(t * 55) * tam * 0.025 if humor == "irritado" else 0.0
    pulo = -abs(math.sin(t * 8)) * tam * 0.09 if humor == "comemorando" else 0.0
    tonto = math.sin(t * 13) * tam * 0.035 if humor == "tonto" else 0.0
    p.translate(cx + tremor + tonto + olhar[0] * tam * 0.045, cy + math.sin(t * 2.0) * tam * 0.03 + tam * 0.3 * sq + pulo + olhar[1] * tam * 0.03)
    if humor == "tonto":
        p.rotate(math.sin(t * 9) * 5)
    p.scale(1 + sq * 0.9, 1 - sq)
    w, h = tam * 0.78, tam * 0.55
    pulso = 0.55 + 0.45 * math.sin(t * (7 if estado != "ocioso" else 2.5))
    topo_h = -h / 2
    ant_y = topo_h - h * 0.265                       # centro da bolinha da antena
    # antena: haste + bolinha (com brilho que pulsa)
    p.setPen(Qt.NoPen)
    p.setBrush(cor)
    p.drawRect(QRectF(-w * 0.045, ant_y, w * 0.09, h * 0.30))
    p.setBrush(com_alfa(cor, 0.30 * pulso))
    p.drawEllipse(QPointF(0, ant_y), w * 0.19, w * 0.19)
    p.setBrush(cor)
    p.drawEllipse(QPointF(0, ant_y), w * 0.124, w * 0.124)
    # orelhas (fone), um tom abaixo da cabeca
    p.setBrush(cor.darker(118))
    for lado in (-1, 1):
        ex0 = lado * (w / 2 + w * 0.133) - w * 0.093
        p.drawRoundedRect(QRectF(ex0, -h * 0.235 + h * 0.02, w * 0.186, h * 0.47), w * 0.09, w * 0.09)
    # cabeca chapada na cor do robo (como o icone do app) com a viseira escura
    p.setBrush(cor)
    p.drawRoundedRect(QRectF(-w / 2, topo_h, w, h), h * 0.30, h * 0.30)
    vis = QRectF(-w * 0.443, topo_h + h * 0.217, w * 0.886, h * 0.609)
    p.setBrush(QColor(10, 12, 18))
    p.drawRoundedRect(vis, h * 0.22, h * 0.22)
    p.setBrush(cor)                                   # o "degrau" no topo da viseira
    p.drawRoundedRect(QRectF(-w * 0.155, vis.top() - 1, w * 0.31, h * 0.07 + 1), h * 0.04, h * 0.04)
    ex, ey, ow, oh = w * 0.21, h * 0.054, w * 0.20, h * 0.29
    desloc = olhar[0] * w * 0.10
    ey += olhar[1] * h * 0.08
    if estado == "pensando":
        desloc = math.sin(t * 3.2) * w * 0.06
        oh *= 0.75
    elif estado == "ouvindo":
        oh *= 1.2
        ow *= 1.1
    elif estado == "falando":
        oh *= 0.9 + 0.1 * math.sin(t * 9)
    if 0.12 > (t % 4.3):
        oh *= 0.12
    for lado in (-1, 1):
        r = QRectF(lado * ex - ow / 2 + desloc, ey - oh / 2, ow, oh)
        if humor == "feliz":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(cor.lighter(125), tam * 0.06, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(lado * ex - ow * 0.75 + desloc, ey - oh * 0.05, ow * 1.5, oh * 0.95), 20 * 16, 140 * 16)
            p.setPen(Qt.NoPen)
            continue
        if humor == "dormindo":
            p.setPen(QPen(cor.lighter(115), tam * 0.05, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(lado * ex - ow * 0.6 + desloc, ey + oh * 0.12), QPointF(lado * ex + ow * 0.6 + desloc, ey + oh * 0.12))
            p.setPen(Qt.NoPen)
            continue
        if humor in ("feliz", "comemorando") or (humor == "piscadinha" and lado == 1):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(cor.lighter(125), tam * 0.06, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(lado * ex - ow * 0.75 + desloc, ey - oh * 0.05, ow * 1.5, oh * 0.95), 20 * 16, 140 * 16)
            p.setPen(Qt.NoPen)
            continue
        if humor == "apaixonado":
            _coracao(p, lado * ex + desloc, ey, ow * (2.0 + 0.25 * math.sin(t * 7)), QColor(255, 105, 150))
            continue
        if humor == "tonto":
            _espiral(p, lado * ex, ey, ow * 0.95, t * (1 if lado > 0 else -1), cor.lighter(125), tam * 0.035)
            continue
        if humor == "bocejo":
            p.setPen(QPen(cor.lighter(115), tam * 0.06, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(lado * ex - ow * 0.6, ey - oh * 0.1 + lado * oh * 0.05), QPointF(lado * ex + ow * 0.6, ey + oh * 0.12))
            p.setPen(Qt.NoPen)
            continue
        if humor == "irritado":
            p.setPen(QPen(cor.lighter(120), tam * 0.06, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(lado * ex - ow * 0.7, ey - oh * 0.35 - lado * oh * 0.22), QPointF(lado * ex + ow * 0.7, ey - oh * 0.35 + lado * oh * 0.22))
            p.drawLine(QPointF(lado * ex - ow * 0.55, ey + oh * 0.1), QPointF(lado * ex + ow * 0.55, ey + oh * 0.1))
            p.setPen(Qt.NoPen)
            continue
        if humor == "triste":                        # olhos caidos (sobrancelha inclinada para fora) + lagrima
            p.setPen(QPen(cor.lighter(120), tam * 0.05, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(lado * ex - lado * ow * 0.6, ey - oh * 0.62), QPointF(lado * ex + lado * ow * 0.6, ey - oh * 0.30))
            p.setPen(Qt.NoPen)
            r = QRectF(r.left(), r.top() + oh * 0.25, r.width(), oh * 0.62)
            if lado == 1:
                gy = ey + oh * 0.45 + (t * tam * 0.25) % (tam * 0.18)
                p.setBrush(QColor(110, 190, 255, 200))
                p.drawEllipse(QPointF(lado * ex + ow * 0.35, gy), tam * 0.025, tam * 0.035)
        elif humor == "desconfiado":                 # olhar de lado, um olho meio fechado (a cara do modo sarcastico)
            desl = w * 0.05
            r = QRectF(r.left() + desl, r.top() + (oh * 0.45 if lado == -1 else oh * 0.25), r.width(), oh * (0.42 if lado == -1 else 0.6))
            p.setPen(QPen(cor.lighter(120), tam * 0.05, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(lado * ex - ow * 0.6 + desl, r.top() - oh * 0.12), QPointF(lado * ex + ow * 0.6 + desl, r.top() - oh * 0.12 - (oh * 0.18 if lado == 1 else 0)))
            p.setPen(Qt.NoPen)
        elif humor == "envergonhado":                # olha para baixo
            r = r.translated(0, oh * 0.22).adjusted(ow * 0.08, oh * 0.15, -ow * 0.08, -oh * 0.05)
        elif humor == "pensativo":                   # olha para cima e para o lado
            r = r.translated(w * 0.06, -oh * 0.22).adjusted(ow * 0.05, oh * 0.08, -ow * 0.05, -oh * 0.08)
        if humor == "surpreso":
            r = r.adjusted(-ow * 0.12, -oh * 0.18, ow * 0.12, oh * 0.18)
        p.setBrush(com_alfa(cor, 0.22))
        p.drawRoundedRect(r.adjusted(-tam * 0.035, -tam * 0.035, tam * 0.035, tam * 0.035), ow * 0.62, ow * 0.62)
        p.setBrush(cor.lighter(110))
        p.drawRoundedRect(r, ow * 0.5, ow * 0.5)
    p.setBrush(cor)
    by = h * 0.27
    if humor == "feliz":
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, tam * 0.045, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(-w * 0.13, by - tam * 0.07, w * 0.26, tam * 0.14), 200 * 16, 140 * 16)
        p.setPen(Qt.NoPen)
    elif humor in ("apaixonado", "piscadinha"):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, tam * 0.045, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(-w * 0.13, by - tam * 0.07, w * 0.26, tam * 0.14), 200 * 16, 140 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 120, 160, 110))
        for lado in (-1, 1):
            p.drawEllipse(QPointF(lado * w * 0.30, by - tam * 0.02), tam * 0.075, tam * 0.045)
    elif humor == "comemorando":
        p.drawChord(QRectF(-w * 0.15, by - tam * 0.09, w * 0.30, tam * 0.20), 180 * 16, 180 * 16)
    elif humor == "bocejo":
        ab = 0.5 + 0.5 * math.sin(t * 3.2)
        p.drawEllipse(QPointF(0, by + tam * 0.01), tam * (0.07 + 0.05 * ab), tam * (0.06 + 0.10 * ab))
    elif humor == "tonto":
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, tam * 0.04, Qt.SolidLine, Qt.RoundCap))
        pts = QPainterPath()
        for k in range(13):
            x = -w * 0.14 + k * w * 0.28 / 12
            y = by + math.sin(k * 1.4 + t * 8) * tam * 0.025
            pts.moveTo(x, y) if k == 0 else pts.lineTo(x, y)
        p.drawPath(pts)
        p.setPen(Qt.NoPen)
    elif humor == "irritado":
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, tam * 0.045, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(-w * 0.12, by - tam * 0.02, w * 0.24, tam * 0.12), 20 * 16, 140 * 16)
        p.setPen(Qt.NoPen)
    elif humor == "triste":
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, tam * 0.045, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(-w * 0.12, by + tam * 0.01, w * 0.24, tam * 0.12), 30 * 16, 120 * 16)
        p.setPen(Qt.NoPen)
    elif humor == "desconfiado":
        p.setPen(QPen(cor, tam * 0.045, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-w * 0.08, by + tam * 0.01), QPointF(w * 0.13, by - tam * 0.03))
        p.setPen(Qt.NoPen)
    elif humor == "envergonhado":
        p.drawRoundedRect(QRectF(-w * 0.05, by - tam * 0.012, w * 0.10, tam * 0.024), 1.5, 1.5)
        p.setBrush(QColor(255, 120, 160, 130))
        for lado in (-1, 1):
            p.drawEllipse(QPointF(lado * w * 0.30, by - tam * 0.03), tam * 0.08, tam * 0.045)
    elif humor == "pensativo":
        p.setPen(QPen(cor, tam * 0.045, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(w * 0.0, by), QPointF(w * 0.14, by))
        p.setPen(Qt.NoPen)
        p.setBrush(com_alfa(cor, 0.75))
        for k in range(3):                       # "..." subindo
            fase = (t * 1.5 + k * 0.33) % 1.0
            p.drawEllipse(QPointF(w * 0.62 + k * w * 0.09, -h * 0.55 - k * h * 0.12), tam * 0.018 * (0.6 + fase), tam * 0.018 * (0.6 + fase))
    elif humor == "surpreso":
        p.drawEllipse(QPointF(0, by), tam * 0.07, tam * 0.08)
    elif humor == "dormindo":
        p.drawRoundedRect(QRectF(-w * 0.06, by - tam * 0.012, w * 0.12, tam * 0.024), 1.5, 1.5)
        p.setPen(com_alfa(cor, 0.9))
        op0 = p.opacity()                        # respeita o fade do painel (motion v2)
        for k in range(2):
            fase = ((t * 0.6 + k * 0.5) % 1.0)
            f = QFont()
            f.setFamilies(FAMILIAS)
            f.setPointSizeF(max(5.0, tam * (0.16 + 0.07 * k)))
            f.setBold(True)
            p.setFont(f)
            p.setOpacity(op0 * max(0.0, 1.0 - fase))
            p.drawText(QPointF(w * 0.30 + k * tam * 0.15 + fase * tam * 0.08, -h * 0.30 - fase * tam * 0.35 - k * tam * 0.12), "z")
        p.setOpacity(op0)
        p.setPen(Qt.NoPen)
    elif estado == "falando":
        for i in range(5):
            alt = tam * (0.02 + 0.04 * abs(math.sin(t * 11 + i * 1.3)))
            p.drawRoundedRect(QRectF(-w * 0.17 + i * w * 0.0705, by - alt / 2, w * 0.045, alt), 1.5, 1.5)
    elif estado == "ouvindo":
        p.drawEllipse(QPointF(0, by), tam * 0.05, tam * 0.05)
    else:
        p.drawRoundedRect(QRectF(-w * 0.10, by - tam * 0.015, w * 0.20, tam * 0.03), 1.5, 1.5)
    _acessorio(p, (_config().get("mascote") or {}).get("acessorio", ""), w, h, tam, cor, ey, ex, ow, oh)
    p.restore()


def _acessorio(p, nome, w, h, tam, cor, ey, ex, ow, oh):
    """Enfeites do robozinho (personalizacao): gorro, oculos, coroa, fone, laco."""
    if not nome:
        return
    p.setPen(Qt.NoPen)
    topo = -h / 2
    if nome == "gorro":
        base = QRectF(-w * 0.44, topo - tam * 0.035, w * 0.88, tam * 0.13)
        cone = QPainterPath()
        cone.moveTo(-w * 0.40, topo + tam * 0.01)
        cone.cubicTo(-w * 0.35, topo - tam * 0.30, w * 0.05, topo - tam * 0.46, w * 0.40, topo - tam * 0.34)
        cone.cubicTo(w * 0.30, topo - tam * 0.18, w * 0.38, topo - tam * 0.06, w * 0.40, topo + tam * 0.01)
        cone.closeSubpath()
        p.setBrush(QColor(224, 58, 70))
        p.drawPath(cone)
        p.setBrush(QColor(246, 247, 250))
        p.drawRoundedRect(base, tam * 0.06, tam * 0.06)
        p.drawEllipse(QPointF(w * 0.40, topo - tam * 0.34), tam * 0.075, tam * 0.075)
    elif nome == "oculos":
        p.setPen(QPen(cor.lighter(170), tam * 0.03))
        p.setBrush(com_alfa(cor, 0.62))
        for lado in (-1, 1):
            p.drawRoundedRect(QRectF(lado * ex - ow * 1.0, ey - oh * 0.66, ow * 2.0, oh * 1.32), tam * 0.08, tam * 0.08)
        p.drawLine(QPointF(-ex + ow * 1.0, ey - oh * 0.2), QPointF(ex - ow * 1.0, ey - oh * 0.2))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 55))
        for lado in (-1, 1):
            p.drawRoundedRect(QRectF(lado * ex - ow * 0.78, ey - oh * 0.5, ow * 0.9, oh * 0.2), tam * 0.03, tam * 0.03)
    elif nome == "coroa":
        c = QPainterPath()
        c.moveTo(-w * 0.30, topo + tam * 0.02)
        c.lineTo(-w * 0.34, topo - tam * 0.22)
        c.lineTo(-w * 0.15, topo - tam * 0.09)
        c.lineTo(0, topo - tam * 0.27)
        c.lineTo(w * 0.15, topo - tam * 0.09)
        c.lineTo(w * 0.34, topo - tam * 0.22)
        c.lineTo(w * 0.30, topo + tam * 0.02)
        c.closeSubpath()
        p.setBrush(QColor(255, 200, 70))
        p.drawPath(c)
        p.setBrush(QColor(224, 58, 70))
        p.drawEllipse(QPointF(0, topo - tam * 0.05), tam * 0.045, tam * 0.045)
    elif nome == "fone":
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(205, 210, 225), tam * 0.07, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(-w * 0.52, topo - tam * 0.2, w * 1.04, h * 0.95), 10 * 16, 160 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        for lado in (-1, 1):
            p.drawRoundedRect(QRectF(lado * w * 0.5 - tam * 0.07 + (tam * 0.03 if lado > 0 else -tam * 0.03), -tam * 0.14, tam * 0.14, tam * 0.30), tam * 0.06, tam * 0.06)
    elif nome == "laco":
        cx, cy = w * 0.30, topo - tam * 0.02
        p.setBrush(QColor(255, 110, 160))
        for lado in (-1, 1):
            q = QPainterPath()
            q.moveTo(cx, cy)
            q.lineTo(cx + lado * tam * 0.22, cy - tam * 0.12)
            q.lineTo(cx + lado * tam * 0.22, cy + tam * 0.12)
            q.closeSubpath()
            p.drawPath(q)
        p.setBrush(QColor(224, 70, 130))
        p.drawEllipse(QPointF(cx, cy), tam * 0.05, tam * 0.05)


def desenhar_orbe(p: QPainter, cx: float, cy: float, tam: float, estado: str, t: float, cor: QColor) -> None:
    p.save()
    p.translate(cx, cy)
    vel = {"ocioso": 1.6, "ouvindo": 4.0, "pensando": 6.0, "falando": 8.0}.get(estado, 2)
    r = tam * 0.34 * (1 + 0.10 * math.sin(t * vel))
    g = QRadialGradient(0, 0, r * 2.4)
    g.setColorAt(0, com_alfa(cor, 0.5))
    g.setColorAt(1, com_alfa(cor, 0.0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(0, 0), r * 2.4, r * 2.4)
    g2 = QRadialGradient(-r * 0.3, -r * 0.35, r * 1.4)
    g2.setColorAt(0, QColor(255, 255, 255, 230))
    g2.setColorAt(0.35, cor.lighter(125))
    g2.setColorAt(1, cor.darker(150))
    p.setBrush(QBrush(g2))
    p.drawEllipse(QPointF(0, 0), r, r)
    p.restore()


def estilo_mascote() -> str:
    """quadrado (modelo do Kobi, padrao) | robo (o antigo) | orbe. Um "robo" salvo antes da 1.0.21 vira quadrado:
    so vale robo quando a pessoa escolhe de novo (fica marcado com "v2")."""
    m = _config().get("mascote") or {}
    e = m.get("estilo") or "quadrado"
    if e == "robo" and not m.get("v2"):
        return "quadrado"
    return e


def _brilho_mascote(p, cx, cy, raio, cor, t):
    """Aura colorida atras do quadradinho grande (como no Personalizar do Kobi), na cor do usuario."""
    p.save()
    p.setPen(Qt.NoPen)
    for k, (dx, dy, c) in enumerate(((-0.35, -0.2, QColor(cor)), (0.4, -0.1, QColor(cor).lighter(135)),
                                     (0.0, 0.38, QColor(255, 140, 200)), (-0.3, 0.3, QColor(120, 220, 255)))):
        x = cx + raio * dx + math.sin(t * 0.8 + k * 1.7) * raio * 0.08
        y = cy + raio * dy + math.cos(t * 0.7 + k * 1.3) * raio * 0.08
        g = QRadialGradient(x, y, raio * 0.95)
        g.setColorAt(0, com_alfa(c, 0.30 if k == 0 else 0.18))
        g.setColorAt(1, com_alfa(c, 0.0))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(x, y), raio * 0.95, raio * 0.95)
    p.restore()


def desenhar_mascote(p, cx, cy, tam, estado, t, cor, olhar=(0.0, 0.0), humor=None):
    estilo = estilo_mascote()
    if estilo == "quadrado":
        if tam >= 50:
            _brilho_mascote(p, cx, cy, tam * 0.9, cor_estado("ocioso"), t)
        desenhar_robo_jarvis(p, cx, cy + math.sin(t * 2.0) * tam * 0.02, tam * 0.95, t, olhar, estado, humor,
                             cor_estado("ocioso"))
        return
    if estilo == "orbe":
        desenhar_orbe(p, cx, cy, tam, estado, t, cor)
    else:
        desenhar_robo(p, cx, cy, tam, estado, t, cor, olhar, humor)


LAVANDA = QColor(167, 139, 250)     # roxo do modelo do Kobi: escuta, pontinhos do microfone e brilho do comando
CIANO = QColor(56, 214, 224)       # ponto de status na ilha recolhida


def desenhar_robo_jarvis(p, cx, cy, larg, t, olhar=(0.0, 0.0), estado="ocioso", humor=None, cor=None):
    """Robo do Jarvis (KV): cabeca preta arredondada, blocos de ouvido, antena com bolinha,
    rosto na cor escolhida pelo usuario e olhos pretos redondos. Pisca e olha para o mouse."""
    lime = cor_estado("ocioso") if cor is None else QColor(cor)
    preto = QColor(10, 12, 10)
    alt = larg * 0.72
    p.save()
    p.translate(cx, cy + alt * 0.08)
    p.setPen(Qt.NoPen)
    # antena
    p.setBrush(lime)
    p.drawRoundedRect(QRectF(-larg * 0.035, -alt * 0.78, larg * 0.07, alt * 0.34), larg * 0.03, larg * 0.03)
    p.drawEllipse(QPointF(0, -alt * 0.82), larg * 0.11, larg * 0.11)
    # orelhas (blocos laterais bem visiveis, fora da cabeca)
    for s in (-1, 1):
        x0 = larg * 0.44 if s > 0 else -larg * 0.62
        p.drawRoundedRect(QRectF(x0, -alt * 0.20, larg * 0.18, alt * 0.46),
                          larg * 0.07, larg * 0.07)
    # cabeca
    p.drawRoundedRect(QRectF(-larg / 2, -alt / 2, larg, alt), larg * 0.30, larg * 0.30)
    # rosto
    rosto = QRectF(-larg * 0.38, -alt * 0.30, larg * 0.76, alt * 0.62)
    p.setBrush(preto)
    p.drawRoundedRect(rosto, larg * 0.20, larg * 0.20)
    # olhos
    dx, dy = olhar[0] * larg * 0.05, olhar[1] * alt * 0.05
    eh = larg * 0.13
    fase = (t + 0.7) % 3.9
    if fase < 0.13 and humor not in ("dormindo", "feliz"):
        eh *= max(0.15, abs(fase - 0.065) / 0.065)
    p.setBrush(lime)
    for s in (-1, 1):
        x = s * larg * 0.19 + dx
        if humor == "dormindo":
            p.setPen(QPen(lime, max(1.0, larg * 0.05), Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x - larg * 0.08, dy), QPointF(x + larg * 0.08, dy))
            p.setPen(Qt.NoPen)
        else:
            p.drawEllipse(QPointF(x, dy), larg * 0.085, eh / 2 + larg * 0.02)
    p.restore()

def desenhar_mascote_simples(p, cx, cy, larg, t, olhar=(0.0, 0.0), estado="ocioso", humor=None, cor=None):
    """Mascote do modelo do Kobi: um quadradinho com dois olhos, na cor escolhida pelo usuario (Ajustes > Mascote).
    Pisca, olha para o mouse, pensa de lado e faz as 13 expressoes (humor)."""
    if cor is None:
        cor = cor_estado("ocioso")
    corpo = QColor(cor)
    if humor == "irritado":
        corpo = QColor(255, 105, 150)
    # olho escuro em corpo claro e olho claro em corpo escuro (cor muito escura escolhida pelo usuario)
    escuro = corpo.lightnessF() > 0.42
    tinta = QColor(18, 20, 28) if escuro else QColor(246, 247, 251)
    p.save()
    dt_ = time.time() - _TOQUE_T[0]
    sq = math.exp(-dt_ * 5.5) * math.sin(dt_ * 22) * 0.14 if dt_ < 1.0 else 0.0
    ox = math.sin(t * 55) * larg * 0.03 if humor == "irritado" else 0.0
    oy = -abs(math.sin(t * 8)) * larg * 0.12 if humor == "comemorando" else 0.0
    if humor == "tonto":
        ox += math.sin(t * 13) * larg * 0.04
    p.translate(cx + ox, cy + oy + larg * 0.25 * sq)
    if humor == "tonto":
        p.rotate(math.sin(t * 9) * 6)
    p.scale(1 + sq * 0.8, 1 - sq)
    alt = larg * 0.74
    ret = QRectF(-larg / 2, -alt / 2, larg, alt)
    if humor == "comemorando":
        _brilhos(p, 0, 0, larg * 1.1, t * 2.2, QColor(255, 214, 90), 5)
    p.setPen(Qt.NoPen)
    p.setBrush(corpo)
    p.drawRoundedRect(ret, larg * 0.28, larg * 0.28)
    ew, eh = larg * 0.15, alt * 0.42
    gap = larg * 0.36
    dx = olhar[0] * larg * 0.07
    dy = olhar[1] * alt * 0.06
    if estado == "pensando":
        dx = math.sin(t * 3.2) * larg * 0.08
        eh *= 0.8
    elif estado == "ouvindo":
        eh *= 1.1
    elif estado == "falando":
        eh *= 0.88 + 0.12 * math.sin(t * 9)
    fase = (t + 0.7) % 3.9                     # pisca a cada ~4 s
    if fase < 0.13 and humor not in ("dormindo", "feliz", "comemorando", "apaixonado", "tonto"):
        eh *= max(0.15, abs(fase - 0.065) / 0.065)
    lw = max(1.0, larg * 0.085)
    caneta = QPen(tinta, lw, Qt.SolidLine, Qt.RoundCap)
    rosa = QColor(255, 120, 160, 150)

    def arco(x, cima=True):
        p.setBrush(Qt.NoBrush)
        p.setPen(caneta)
        rr = QRectF(x - ew * 1.05, -eh * 0.30 + (0 if cima else -eh * 0.2), ew * 2.1, eh * 0.9)
        p.drawArc(rr, (20 if cima else 200) * 16, 140 * 16)
        p.setPen(Qt.NoPen)

    def linha(x0, y0, x1, y1):
        p.setPen(caneta)
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        p.setPen(Qt.NoPen)

    for s in (-1, 1):
        x = s * gap / 2 + dx
        y = dy
        olho = QRectF(x - ew / 2, y - eh / 2, ew, eh)
        if humor == "dormindo":
            linha(x - ew, y + eh * 0.1, x + ew, y + eh * 0.1)
            continue
        if humor in ("feliz", "comemorando") or (humor == "piscadinha" and s == 1):
            arco(x)
            continue
        if humor == "apaixonado":
            _coracao(p, x, y, ew * (2.6 + 0.3 * math.sin(t * 7)), QColor(255, 80, 130))
            continue
        if humor == "tonto":
            _espiral(p, x, y, ew * 1.1, t * s, tinta, max(0.8, larg * 0.05))
            continue
        if humor == "bocejo":
            linha(x - ew * 0.9, y - eh * 0.05 + s * eh * 0.08, x + ew * 0.9, y + eh * 0.12)
            continue
        if humor == "irritado":                    # sobrancelha brava em V
            linha(x - ew * 1.0, y - eh * 0.55 - s * eh * 0.22, x + ew * 1.0, y - eh * 0.55 + s * eh * 0.22)
            olho = QRectF(x - ew / 2, y - eh * 0.25, ew, eh * 0.6)
        elif humor == "triste":                    # sobrancelha caida para fora + lagrima
            linha(x - s * ew * 0.9, y - eh * 0.75, x + s * ew * 0.9, y - eh * 0.45)
            olho = QRectF(x - ew / 2, y - eh * 0.2, ew, eh * 0.6)
            if s == 1:
                gy = y + eh * 0.4 + (t * larg * 0.35) % (larg * 0.25)
                p.setBrush(QColor(110, 190, 255, 220))
                p.drawEllipse(QPointF(x + ew * 0.6, gy), larg * 0.04, larg * 0.055)
        elif humor == "desconfiado":               # meio fechado, olhando de lado
            fech = 0.42 if s == -1 else 0.6
            olho = QRectF(x - ew / 2 + larg * 0.05, y + eh * (0.5 - fech) - eh * 0.0, ew, eh * fech)
            linha(olho.left() - ew * 0.4, olho.top() - lw, olho.right() + ew * 0.4, olho.top() - lw - (eh * 0.15 if s == 1 else 0))
        elif humor == "envergonhado":              # olha para baixo, bochecha rosada
            olho = QRectF(x - ew / 2, y - eh * 0.15, ew, eh * 0.7)
        elif humor == "pensativo":                 # olha para cima e para o lado
            olho = QRectF(x - ew / 2 + larg * 0.05, y - eh * 0.75, ew, eh * 0.8)
        elif humor == "surpreso":                  # olhos redondos e grandes
            olho = QRectF(x - ew * 0.95, y - eh * 0.62, ew * 1.9, eh * 1.24)
        p.setBrush(tinta)
        p.drawRoundedRect(olho, olho.width() / 2, olho.width() / 2)
    # bochechas, boca e extras pequenos (cabem no quadradinho de 17 px)
    if humor in ("apaixonado", "piscadinha", "envergonhado"):
        p.setBrush(rosa)
        for s in (-1, 1):
            p.drawEllipse(QPointF(s * larg * 0.33, alt * 0.24), larg * 0.08, larg * 0.05)
    if humor == "bocejo":
        ab = 0.5 + 0.5 * math.sin(t * 3.2)
        p.setBrush(tinta)
        p.drawEllipse(QPointF(0, alt * 0.27), larg * 0.06, larg * (0.04 + 0.04 * ab))
    elif humor == "surpreso":
        p.setBrush(tinta)
        p.drawEllipse(QPointF(0, alt * 0.30), larg * 0.05, larg * 0.06)
    elif humor == "comemorando":
        p.setBrush(tinta)
        p.drawChord(QRectF(-larg * 0.13, alt * 0.14, larg * 0.26, larg * 0.18), 180 * 16, 180 * 16)
    if humor == "dormindo":                        # "z" subindo
        op0 = p.opacity()
        f = QFont()
        f.setFamilies(FAMILIAS)
        f.setPointSizeF(max(4.5, larg * 0.32))
        f.setBold(True)
        p.setFont(f)
        p.setPen(com_alfa(corpo.lighter(130), 0.95))
        fz = (t * 0.6) % 1.0
        p.setOpacity(op0 * max(0.0, 1.0 - fz))
        p.drawText(QPointF(larg * 0.42 + fz * larg * 0.15, -alt * 0.35 - fz * larg * 0.45), "z")
        p.setOpacity(op0)
        p.setPen(Qt.NoPen)
    elif humor == "pensativo":
        p.setBrush(com_alfa(corpo.lighter(140), 0.85))
        for k in range(3):
            fz = (t * 1.5 + k * 0.33) % 1.0
            p.drawEllipse(QPointF(larg * 0.62 + k * larg * 0.13, -alt * 0.45 - k * larg * 0.1),
                          larg * 0.035 * (0.6 + fz), larg * 0.035 * (0.6 + fz))
    p.restore()


def desenhar_olhos_mini(p, cx, cy, h, estado, t, cor, olhar=(0.0, 0.0), humor=None):
    """Os dois olhinhos que vivem no notch minimo."""
    p.save()
    ew, eh = h * 0.2, h * 0.46
    gap = h * 0.62
    desloc = olhar[0] * h * 0.16
    if estado == "pensando":
        desloc = math.sin(t * 3.2) * h * 0.14
        eh *= 0.8
    elif estado == "ouvindo":
        eh *= 1.15
    elif estado == "falando":
        eh *= 0.88 + 0.12 * math.sin(t * 9)
    if 0.12 > (t % 4.3):
        eh *= 0.12
    p.setPen(Qt.NoPen)
    claro = QColor(235, 242, 255) if estado == "ocioso" and cor.lightness() < 200 else cor.lighter(140)
    humor_g = humor
    humor = {"comemorando": "feliz", "apaixonado": "feliz", "bocejo": "dormindo"}.get(humor, humor)
    for lado in (-1, 1):
        x = cx + lado * gap / 2 + desloc + (math.sin(t * 12) * h * 0.08 if humor_g == "tonto" else 0.0)
        if humor_g == "apaixonado":
            _coracao(p, x, cy, h * 0.38, QColor(255, 105, 150))
            continue
        if humor_g == "piscadinha" and lado == 1:
            humor_aux, humor = humor, "feliz"
        else:
            humor_aux = None
        if humor == "feliz":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(claro, h * 0.07, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(x - ew * 0.85, cy - eh * 0.25, ew * 1.7, eh * 0.9), 20 * 16, 140 * 16)
            p.setPen(Qt.NoPen)
            continue
        if humor == "irritado":
            p.setPen(QPen(QColor(255, 120, 160), h * 0.08, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x - ew * 0.9, cy - eh * 0.3 - lado * eh * 0.15), QPointF(x + ew * 0.9, cy - eh * 0.3 + lado * eh * 0.15))
            p.drawLine(QPointF(x - ew * 0.8, cy + eh * 0.1), QPointF(x + ew * 0.8, cy + eh * 0.1))
            p.setPen(Qt.NoPen)
            continue
        if humor == "dormindo":
            p.setPen(QPen(com_alfa(claro, 0.75), h * 0.07, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x - ew * 0.8, cy + eh * 0.1), QPointF(x + ew * 0.8, cy + eh * 0.1))
            p.setPen(Qt.NoPen)
            continue
        p.setBrush(com_alfa(cor, 0.30))
        p.drawEllipse(QPointF(x, cy), ew * 1.25, eh * 0.78)
        p.setBrush(claro)
        p.drawRoundedRect(QRectF(x - ew / 2, cy - eh / 2, ew, eh), ew / 2, ew / 2)
    p.restore()


def desenhar_icone_bt(p, tipo, cx, cy, s, cor):
    """Icones de dispositivos Bluetooth (controle, fone, teclado, mouse e o 'B' do Bluetooth), em traco fino."""
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(cor, max(1.2, s * 0.13), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    if tipo == "controle":
        p.drawRoundedRect(QRectF(-s * 1.0, -s * 0.55, s * 2.0, s * 1.15), s * 0.55, s * 0.55)
        p.drawLine(QPointF(-s * 0.55, -s * 0.12), QPointF(-s * 0.15, -s * 0.12))
        p.drawLine(QPointF(-s * 0.35, -s * 0.32), QPointF(-s * 0.35, s * 0.08))
        p.setBrush(cor)
        p.drawEllipse(QPointF(s * 0.38, -s * 0.22), s * 0.09, s * 0.09)
        p.drawEllipse(QPointF(s * 0.62, s * 0.02), s * 0.09, s * 0.09)
    elif tipo == "fone":
        p.drawArc(QRectF(-s * 0.82, -s * 0.95, s * 1.64, s * 1.7), 0, 180 * 16)
        p.setBrush(cor)
        p.drawRoundedRect(QRectF(-s * 0.98, -s * 0.05, s * 0.42, s * 0.82), s * 0.14, s * 0.14)
        p.drawRoundedRect(QRectF(s * 0.56, -s * 0.05, s * 0.42, s * 0.82), s * 0.14, s * 0.14)
    elif tipo == "teclado":
        p.drawRoundedRect(QRectF(-s, -s * 0.55, s * 2.0, s * 1.1), s * 0.18, s * 0.18)
        p.setBrush(cor)
        for k in range(4):
            p.drawEllipse(QPointF(-s * 0.6 + k * s * 0.4, -s * 0.22), s * 0.05, s * 0.05)
        for k in range(3):
            p.drawEllipse(QPointF(-s * 0.4 + k * s * 0.4, s * 0.04), s * 0.05, s * 0.05)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(-s * 0.45, s * 0.3), QPointF(s * 0.45, s * 0.3))
    elif tipo == "mouse":
        p.drawRoundedRect(QRectF(-s * 0.5, -s * 0.95, s * 1.0, s * 1.9), s * 0.5, s * 0.5)
        p.drawLine(QPointF(0, -s * 0.95), QPointF(0, -s * 0.2))
        p.drawLine(QPointF(-s * 0.5, -s * 0.2), QPointF(s * 0.5, -s * 0.2))
    else:   # bluetooth
        c = QPainterPath()
        c.moveTo(-s * 0.5, -s * 0.45)
        c.lineTo(s * 0.5, s * 0.45)
        c.lineTo(0, s * 0.95)
        c.lineTo(0, -s * 0.95)
        c.lineTo(s * 0.5, -s * 0.45)
        c.lineTo(-s * 0.5, s * 0.45)
        p.drawPath(c)
    p.restore()


def desenhar_bateria(p, x, y, w, h, frac, cor, fundo=QColor(255, 255, 255, 40)):
    """Bateriazinha horizontal: contorno fino, ponta e preenchimento proporcional."""
    p.save()
    p.setPen(QPen(QColor(210, 216, 232, 170), 1.1))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(x, y, w, h), h * 0.3, h * 0.3)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(210, 216, 232, 170))
    p.drawRoundedRect(QRectF(x + w + 1.2, y + h * 0.3, 2.2, h * 0.4), 1, 1)
    p.setBrush(cor)
    fr = max(0.0, min(1.0, frac))
    if fr > 0:
        p.drawRoundedRect(QRectF(x + 1.8, y + 1.8, max(2.0, (w - 3.6) * fr), h - 3.6), h * 0.18, h * 0.18)
    p.restore()


def _sair_limpo() -> None:
    """Fecha o Jarvis devolvendo a barra do Windows ao normal e guardando o que a rede de presenca aprendeu."""
    try:
        import jarvis_barra
        jarvis_barra.restaurar_barra_windows()
    except Exception:  # noqa: BLE001
        pass
    try:
        pr = getattr(_ILHA[0], "presenca", None)
        if pr is not None:
            pr.salvar()
    except Exception:  # noqa: BLE001
        pass
    os._exit(0)


_ILHA = [None]


# Icones SVG reais da internet (regra do Heitor 21/12: nada desenhado a mao na barra/topo).
# Linha: Lucide (lucide-static, ISC) via jsDelivr; WhatsApp: Simple Icons (oficial).
# currentColor e trocado pela cor pedida no desenho (claro/escuro/destaque).
_ICONES_SVG = {
    'busca': '<svg data-l="search" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="m21 21-4.34-4.34" /> <circle cx="11" cy="11" r="8" /> </svg>',
    'mic': '<svg data-l="mic" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M12 19v3" /> <path d="M19 10v2a7 7 0 0 1-14 0v-2" /> <rect x="9" y="2" width="6" height="13" rx="3" /> </svg>',
    'inicio': '<svg data-l="house" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8" /> <path d="M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /> </svg>',
    'musica': '<svg data-l="music" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M21 16V3a1 1 0 0 0-1.28-.96l-10 2.917a1 1 0 0 0-.72.96V19" /> <circle cx="18" cy="16" r="3" /> <circle cx="6" cy="19" r="3" /> </svg>',
    'calendario': '<svg data-l="calendar" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M8 2v3" /> <path d="M16 2v3" /> <rect x="3" y="3" width="18" height="18" rx="2" /> <path d="M3 9h18" /> </svg>',
    'whatsapp': '<svg role="img" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path fill="currentColor" d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/></svg>',
    'tarefas': '<svg data-l="list-checks" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M13 5h8" /> <path d="M13 12h8" /> <path d="M13 19h8" /> <path d="m3 17 2 2 4-4" /> <path d="m3 7 2 2 4-4" /> </svg>',
    'pasta': '<svg data-l="folder" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z" /> </svg>',
    'wifi': '<svg data-l="wifi" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M12 20h.01" /> <path d="M2 8.82a15 15 0 0 1 20 0" /> <path d="M5 12.859a10 10 0 0 1 14 0" /> <path d="M8.5 16.429a5 5 0 0 1 7 0" /> </svg>',
    'bluetooth': '<svg data-l="bluetooth" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="m7 7 10 10-5 5V2l5 5L7 17" /> </svg>',
    'audio': '<svg data-l="volume-2" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z" /> <path d="M16 9a5 5 0 0 1 0 6" /> <path d="M19.364 18.364a9 9 0 0 0 0-12.728" /> </svg>',
    'bateria': '<svg data-l="battery-medium" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M10 14v-4" /> <path d="M22 14v-4" /> <path d="M6 14v-4" /> <rect x="2" y="6" width="16" height="12" rx="2" /> </svg>',
    'lua': '<svg data-l="moon" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 8.268 8.268c.344-.215.825-.004.803.401" /> </svg>',
    'sol': '<svg data-l="sun" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <circle cx="12" cy="12" r="4" /> <path d="M12 2v2" /> <path d="M12 20v2" /> <path d="m4.93 4.93 1.41 1.41" /> <path d="m17.66 17.66 1.41 1.41" /> <path d="M2 12h2" /> <path d="M20 12h2" /> <path d="m6.34 17.66-1.41 1.41" /> <path d="m19.07 4.93-1.41 1.41" /> </svg>',
    'sino': '<svg data-l="bell" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M10.268 21a2 2 0 0 0 3.464 0" /> <path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326" /> </svg>',
    'engrenagem': '<svg data-l="settings" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915" /> <circle cx="12" cy="12" r="3" /> </svg>',
}
_ICONES_SVG['dispositivos'] = _ICONES_SVG['bluetooth']
_ICONES_SVG['lembretes'] = _ICONES_SVG['sino']
_SVG_CACHE = {}


class _PintorClaro:
    """Modo claro nas paginas antigas (feitas para o fundo escuro): repassa tudo ao QPainter, mas troca
    texto claro por escuro e os veus brancos translucidos por veus pretos. Cores de destaque ficam iguais."""

    def __init__(self, p):
        self._p = p
        self._escuro = False          # o ultimo fundo pintado e escuro (botao): o texto branco por cima fica branco

    def __getattr__(self, k):
        return getattr(self._p, k)

    @staticmethod
    def cor_texto(c: QColor) -> QColor:
        if c.saturation() > 70 and c.lightness() < 235:
            return c                                   # cor de destaque (verde, vermelho, azul): fica
        if c.alpha() < 120:
            return QColor(0, 0, 0, min(255, int(c.alpha() * 1.3))) if c.lightness() > 150 else c
        if c.lightness() >= 140:
            v = max(16, int((255 - c.lightness()) * 0.95))
            return QColor(v, v + 2, v + 8, c.alpha())
        return c

    @staticmethod
    def cor_fundo(c: QColor) -> QColor:
        if c.saturation() > 70 and c.lightness() < 235:
            return c
        if c.alpha() < 120 and c.lightness() > 150:
            return QColor(0, 0, 0, max(6, int(c.alpha() * 0.8)))
        if c.alpha() >= 200 and c.lightness() > 225:
            return QColor(222, 226, 234, c.alpha())   # botao branco (texto escuro por cima) continua aparecendo
        return c

    def setPen(self, x, *a):
        if self._escuro and isinstance(x, (QColor, QPen)):
            return self._p.setPen(x, *a)
        if isinstance(x, QColor):
            return self._p.setPen(self.cor_texto(x))
        if isinstance(x, QPen) and x.style() != Qt.NoPen:
            q = QPen(x)
            q.setColor(self.cor_texto(x.color()))
            return self._p.setPen(q)
        return self._p.setPen(x, *a)

    def setBrush(self, x, *a):
        if isinstance(x, QColor):
            c = self.cor_fundo(x)
            self._escuro = c.alpha() > 200 and c.lightness() < 90
            return self._p.setBrush(c)
        self._escuro = False
        return self._p.setBrush(x, *a)


def _qp(p):
    """O QPainter de verdade (para o Qt desenhar SVG), mesmo dentro do modo claro."""
    return getattr(p, "_p", p)


def _cor_icone(p, cor):
    return _PintorClaro.cor_texto(cor) if isinstance(p, _PintorClaro) else cor


def desenhar_icone_svg(p, nome, cx, cy, tam, cor):
    """Icone SVG real centrado em (cx, cy), tam = lado em px. Fallback: desenho antigo."""
    svg = _ICONES_SVG.get(nome)
    if svg is None or QSvgRenderer is None:
        return desenhar_icone(p, nome, cx, cy, tam / 2.6, cor)
    cor = _cor_icone(p, cor)
    chave = (nome, cor.name())
    rend = _SVG_CACHE.get(chave)
    if rend is None:
        rend = QSvgRenderer(QByteArray(svg.replace('currentColor', cor.name()).encode()))
        _SVG_CACHE[chave] = rend
    rend.render(_qp(p), QRectF(cx - tam / 2, cy - tam / 2, tam, tam))

def desenhar_icone(p, nome, cx, cy, s, cor):
    """Icones simples das paginas do painel (tracos, sem arquivos de imagem)."""
    p.save()
    p.translate(cx, cy)
    p.setPen(QPen(cor, max(1.5, s * 0.24), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    if nome == "dispositivos":
        p.restore()
        return desenhar_icone_bt(p, "bluetooth", cx, cy, s * 0.95, cor)
    if nome == "inicio":
        c = QPainterPath()
        c.moveTo(-s, -0.05 * s)
        c.lineTo(0, -s)
        c.lineTo(s, -0.05 * s)
        c.moveTo(-0.7 * s, -0.25 * s)
        c.lineTo(-0.7 * s, s)
        c.lineTo(0.7 * s, s)
        c.lineTo(0.7 * s, -0.25 * s)
        p.drawPath(c)
    elif nome == "letra":   # nota dupla: duas cabecas, hastes e feixe inclinado
        p.setBrush(cor)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(-0.48 * s, 0.66 * s), 0.36 * s, 0.28 * s)
        p.drawEllipse(QPointF(0.52 * s, 0.48 * s), 0.36 * s, 0.28 * s)
        p.drawPolygon(QPolygonF([QPointF(-0.16 * s, -0.95 * s), QPointF(0.86 * s, -1.12 * s),
                                 QPointF(0.86 * s, -0.78 * s), QPointF(-0.16 * s, -0.60 * s)]))
        p.setPen(QPen(cor, max(1.5, s * 0.24), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-0.16 * s, 0.62 * s), QPointF(-0.16 * s, -0.78 * s))
        p.drawLine(QPointF(0.86 * s, 0.44 * s), QPointF(0.86 * s, -0.95 * s))
        p.setBrush(Qt.NoBrush)
    elif nome == "copiados":
        p.drawRoundedRect(QRectF(-s, -0.35 * s, 1.35 * s, 1.35 * s), 2, 2)
        p.drawRoundedRect(QRectF(-0.35 * s, -s, 1.35 * s, 1.35 * s), 2, 2)
    elif nome == "shelf":
        c = QPainterPath()
        c.moveTo(-s, 0.25 * s)
        c.lineTo(-s, s)
        c.lineTo(s, s)
        c.lineTo(s, 0.25 * s)
        c.moveTo(0, -s)
        c.lineTo(0, 0.5 * s)
        c.moveTo(-0.5 * s, 0.0)
        c.lineTo(0, 0.55 * s)
        c.lineTo(0.5 * s, 0.0)
        p.drawPath(c)
    elif nome == "notas":
        p.drawRoundedRect(QRectF(-0.8 * s, -s, 1.6 * s, 2 * s), 2.5, 2.5)
        for k in range(3):
            y = -0.45 * s + k * 0.5 * s
            p.drawLine(QPointF(-0.4 * s, y), QPointF(0.4 * s if k < 2 else 0.1 * s, y))
    elif nome == "trello":
        p.drawRoundedRect(QRectF(-s, -s, 2 * s, 2 * s), 2.5, 2.5)
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        p.drawRoundedRect(QRectF(-0.62 * s, -0.55 * s, 0.5 * s, 1.25 * s), 1, 1)
        p.drawRoundedRect(QRectF(0.12 * s, -0.55 * s, 0.5 * s, 0.8 * s), 1, 1)
    elif nome == "todoist":   # lista de tarefas: check + linha, tres itens
        for k, y in enumerate((-0.68 * s, 0.0, 0.68 * s)):
            p.drawPolyline([QPointF(-0.98 * s, y + 0.02 * s), QPointF(-0.74 * s, y + 0.26 * s),
                            QPointF(-0.36 * s, y - 0.28 * s)])
            fim = 0.98 * s if k < 2 else 0.62 * s
            p.drawLine(QPointF(-0.10 * s, y), QPointF(fim, y))
    elif nome == "reuniao":
        p.setBrush(cor); p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(0, 0), 0.55 * s, 0.55 * s)
        p.setBrush(Qt.NoBrush); p.setPen(QPen(cor, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawEllipse(QPointF(0, 0), 0.95 * s, 0.95 * s)
    elif nome == "audio":
        c = QPainterPath()
        c.moveTo(-s, -0.35 * s)
        c.lineTo(-0.4 * s, -0.35 * s)
        c.lineTo(0.15 * s, -0.85 * s)
        c.lineTo(0.15 * s, 0.85 * s)
        c.lineTo(-0.4 * s, 0.35 * s)
        c.lineTo(-s, 0.35 * s)
        c.closeSubpath()
        p.drawPath(c)
        p.drawArc(QRectF(-0.25 * s, -0.5 * s, s, s), -45 * 16, 90 * 16)
        p.drawArc(QRectF(-0.5 * s, -0.95 * s, 1.9 * s, 1.9 * s), -45 * 16, 90 * 16)
    elif nome == "robo":
        p.drawRoundedRect(QRectF(-s, -0.75 * s, 2 * s, 1.5 * s), 0.5 * s, 0.5 * s)     # o quadradinho do Kobi
        p.setBrush(cor)
        p.setPen(Qt.NoPen)
        for lado in (-1, 1):
            p.drawRoundedRect(QRectF(lado * 0.36 * s - 0.12 * s, -0.3 * s, 0.24 * s, 0.6 * s), 0.12 * s, 0.12 * s)
        p.setBrush(Qt.NoBrush)
    elif nome == "chat":
        c = QPainterPath()
        c.addRoundedRect(QRectF(-s, -0.8 * s, 2 * s, 1.35 * s), 0.35 * s, 0.35 * s)
        c.moveTo(-0.35 * s, 0.55 * s)
        c.lineTo(-0.6 * s, 1.0 * s)
        c.lineTo(0.0, 0.55 * s)
        p.drawPath(c)
    elif nome == "foco":
        p.drawEllipse(QPointF(0, 0), s, s)
        p.drawEllipse(QPointF(0, 0), 0.55 * s, 0.55 * s)
        p.setBrush(cor)
        p.drawEllipse(QPointF(0, 0), 0.16 * s, 0.16 * s)
        p.setBrush(Qt.NoBrush)
    elif nome == "habitos":
        c = QPainterPath()
        c.moveTo(0, -s)
        c.cubicTo(0.2 * s, -0.5 * s, 0.85 * s, 0.1 * s, 0.85 * s, 0.45 * s)
        c.cubicTo(0.85 * s, 0.9 * s, 0.45 * s, s, 0, s)
        c.cubicTo(-0.45 * s, s, -0.85 * s, 0.9 * s, -0.85 * s, 0.45 * s)
        c.cubicTo(-0.85 * s, 0.1 * s, -0.2 * s, -0.5 * s, 0, -s)
        p.drawPath(c)
    elif nome == "lembretes":
        c = QPainterPath()
        c.moveTo(-0.8 * s, 0.55 * s)
        c.lineTo(0.8 * s, 0.55 * s)
        c.cubicTo(0.5 * s, 0.3 * s, 0.6 * s, -0.2 * s, 0.45 * s, -0.5 * s)
        c.cubicTo(0.3 * s, -0.9 * s, -0.3 * s, -0.9 * s, -0.45 * s, -0.5 * s)
        c.cubicTo(-0.6 * s, -0.2 * s, -0.5 * s, 0.3 * s, -0.8 * s, 0.55 * s)
        p.drawPath(c)
        p.drawLine(QPointF(-0.25 * s, 0.85 * s), QPointF(0.25 * s, 0.85 * s))
    elif nome == "timers":
        p.drawEllipse(QPointF(0, 0.12 * s), 0.85 * s, 0.85 * s)
        p.drawLine(QPointF(0, 0.12 * s), QPointF(0, -0.38 * s))
        p.drawLine(QPointF(0, 0.12 * s), QPointF(0.35 * s, 0.35 * s))
        p.drawLine(QPointF(-0.25 * s, -0.95 * s), QPointF(0.25 * s, -0.95 * s))
    elif nome == "memoria":
        pts = [(-0.8, 0.5), (0.0, -0.8), (0.85, 0.35), (0.05, 0.1)]
        for a_, b_ in ((0, 1), (1, 2), (0, 3), (3, 2), (1, 3)):
            p.drawLine(QPointF(pts[a_][0] * s, pts[a_][1] * s), QPointF(pts[b_][0] * s, pts[b_][1] * s))
        p.setBrush(cor)
        for x_, y_ in pts:
            p.drawEllipse(QPointF(x_ * s, y_ * s), 0.26 * s, 0.26 * s)
    elif nome == "rotinas":
        for k in range(3):
            y = (-0.75 + k * 0.75) * s
            p.drawLine(QPointF(-s, y), QPointF(0.1 * s, y))
        tri = QPainterPath()
        tri.moveTo(0.35 * s, 0.1 * s)
        tri.lineTo(0.35 * s, 1.0 * s)
        tri.lineTo(1.05 * s, 0.55 * s)
        tri.closeSubpath()
        p.drawPath(tri)
    elif nome == "ajustes":
        for k, kx in enumerate((-0.35, 0.4, -0.1)):
            y = (-0.7 + k * 0.7) * s
            p.drawLine(QPointF(-s, y), QPointF(s, y))
            p.setBrush(cor)
            p.drawEllipse(QPointF(kx * s, y), 0.24 * s, 0.24 * s)
            p.setBrush(Qt.NoBrush)
    elif nome == "sistema":
        c = QPainterPath()
        c.moveTo(-s, 0.1 * s)
        c.lineTo(-0.45 * s, 0.1 * s)
        c.lineTo(-0.2 * s, -0.85 * s)
        c.lineTo(0.25 * s, 0.85 * s)
        c.lineTo(0.5 * s, 0.1 * s)
        c.lineTo(s, 0.1 * s)
        p.drawPath(c)
    elif nome == "atalhos":
        for gx in (-0.55, 0.55):
            for gy in (-0.55, 0.55):
                p.drawRoundedRect(QRectF((gx - 0.38) * s, (gy - 0.38) * s, 0.76 * s, 0.76 * s), 1.6, 1.6)
    elif nome == "calendario":   # calendario: argolas, faixa do mes e grade de dias
        p.drawRoundedRect(QRectF(-s, -0.78 * s, 2 * s, 1.78 * s), 0.28 * s, 0.28 * s)
        p.drawLine(QPointF(-s, -0.22 * s), QPointF(s, -0.22 * s))
        p.setBrush(cor); p.setPen(Qt.NoPen)
        for gx in (-0.48 * s, 0.48 * s):   # argolas cheias no topo
            p.drawRoundedRect(QRectF(gx - 0.11 * s, -1.08 * s, 0.22 * s, 0.52 * s), 0.11 * s, 0.11 * s)
        for gx in (-0.52, 0.0, 0.52):
            for gy in (0.22, 0.66):
                p.drawEllipse(QPointF(gx * s, gy * s), 0.145 * s, 0.145 * s)
        p.setBrush(Qt.NoBrush)
    elif nome == "whatsapp":   # balao de conversa com fone dentro
        c = QPainterPath()
        c.addEllipse(QRectF(-0.95 * s, -0.98 * s, 1.9 * s, 1.9 * s))
        c.moveTo(-0.60 * s, 0.70 * s)
        c.lineTo(-0.98 * s, 1.08 * s)
        c.lineTo(-0.24 * s, 0.86 * s)
        p.drawPath(c)
        fone = QPainterPath()   # fone classico na diagonal: crescente com as duas pontas
        fone.moveTo(-0.40 * s, -0.48 * s)
        fone.cubicTo(-0.58 * s, 0.02 * s, -0.06 * s, 0.58 * s, 0.46 * s, 0.44 * s)
        fone.lineTo(0.36 * s, 0.16 * s)
        fone.cubicTo(0.02 * s, 0.26 * s, -0.30 * s, -0.04 * s, -0.14 * s, -0.40 * s)
        fone.closeSubpath()
        p.setBrush(cor); p.setPen(Qt.NoPen)
        p.drawPath(fone)
        p.drawEllipse(QPointF(-0.40 * s, -0.44 * s), 0.17 * s, 0.17 * s)
        p.drawEllipse(QPointF(0.44 * s, 0.38 * s), 0.17 * s, 0.17 * s)
        p.setBrush(Qt.NoBrush)
    elif nome == "pasta":   # pasta com aba e frente aberta
        c = QPainterPath()
        c.moveTo(-s, 0.82 * s)
        c.lineTo(-s, -0.58 * s)
        c.lineTo(-0.28 * s, -0.58 * s)
        c.lineTo(0.02 * s, -0.28 * s)
        c.lineTo(s, -0.28 * s)
        c.lineTo(s, 0.82 * s)
        c.closeSubpath()
        p.drawPath(c)
        p.drawLine(QPointF(-s, 0.08 * s), QPointF(s, 0.08 * s))   # frente da pasta
    elif nome == "lua":
        c = QPainterPath()
        c.arcMoveTo(QRectF(-s, -s, 2 * s, 2 * s), 115)
        c.arcTo(QRectF(-s, -s, 2 * s, 2 * s), 115, 290)
        c.arcTo(QRectF(-0.35 * s, -0.95 * s, 1.7 * s, 1.9 * s), 65, -230)
        c.closeSubpath()
        p.drawPath(c)
    elif nome == "sol":
        p.drawEllipse(QPointF(0, 0), 0.5 * s, 0.5 * s)
        for k in range(8):
            a = k * math.pi / 4
            p.drawLine(QPointF(math.cos(a) * 0.72 * s, math.sin(a) * 0.72 * s),
                       QPointF(math.cos(a) * s, math.sin(a) * s))
    elif nome == "wifi":
        for r_ in (1.05, 0.72, 0.4):
            p.drawArc(QRectF(-r_ * s, 0.55 * s - r_ * s, 2 * r_ * s, 2 * r_ * s), 40 * 16, 100 * 16)
        p.setBrush(cor); p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(0, 0.62 * s), 0.14 * s, 0.14 * s)
        p.setBrush(Qt.NoBrush)
    elif nome == "engrenagem":
        p.drawEllipse(QPointF(0, 0), 0.38 * s, 0.38 * s)
        for k in range(8):
            a = k * math.pi / 4
            p.drawLine(QPointF(math.cos(a) * 0.62 * s, math.sin(a) * 0.62 * s),
                       QPointF(math.cos(a) * 0.95 * s, math.sin(a) * 0.95 * s))
    elif nome == "bateria":
        p.drawRoundedRect(QRectF(-s, -0.5 * s, 1.75 * s, s), 0.22 * s, 0.22 * s)
        p.drawLine(QPointF(0.9 * s, -0.2 * s), QPointF(0.9 * s, 0.2 * s))
    elif nome == "prev" or nome == "next":
        lado = -1 if nome == "prev" else 1
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        p.drawPolygon(QPolygonF([QPointF(lado * -s, -0.8 * s), QPointF(lado * -s, 0.8 * s), QPointF(lado * 0.05 * s, 0)]))
        p.drawPolygon(QPolygonF([QPointF(lado * 0.05 * s, -0.8 * s), QPointF(lado * 0.05 * s, 0.8 * s), QPointF(lado * s, 0)]))
    elif nome == "play":
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        p.drawPolygon(QPolygonF([QPointF(-0.6 * s, -s), QPointF(-0.6 * s, s), QPointF(s, 0)]))
    elif nome == "pause":
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        p.drawRoundedRect(QRectF(-0.8 * s, -s, 0.55 * s, 2 * s), 1, 1)
        p.drawRoundedRect(QRectF(0.25 * s, -s, 0.55 * s, 2 * s), 1, 1)
    p.restore()


def icone_clima(p: QPainter, cx: float, cy: float, s: float, codigo: int) -> None:
    """Sol, nuvem, chuva ou raio, desenhados em vetor."""
    p.save()
    p.setPen(Qt.NoPen)
    tem_sol = codigo in (0, 1, 2)
    tem_nuvem = codigo >= 2
    chuva = 51 <= codigo <= 67 or 80 <= codigo <= 82
    raio = codigo >= 95
    if tem_sol:
        ox, oy = (-s * 0.18, -s * 0.16) if tem_nuvem else (0, 0)
        g = QRadialGradient(cx + ox, cy + oy, s * 0.6)
        g.setColorAt(0, QColor(255, 205, 80, 120))
        g.setColorAt(1, QColor(255, 205, 80, 0))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx + ox, cy + oy), s * 0.6, s * 0.6)
        p.setBrush(QColor(255, 200, 70))
        p.drawEllipse(QPointF(cx + ox, cy + oy), s * 0.24, s * 0.24)
        p.setPen(QPen(QColor(255, 200, 70), s * 0.045, Qt.SolidLine, Qt.RoundCap))
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(cx + ox + math.cos(a) * s * 0.34, cy + oy + math.sin(a) * s * 0.34),
                       QPointF(cx + ox + math.cos(a) * s * 0.44, cy + oy + math.sin(a) * s * 0.44))
        p.setPen(Qt.NoPen)
    if tem_nuvem:
        y0 = cy + s * 0.10
        caminho = QPainterPath()
        caminho.addRoundedRect(QRectF(cx - s * 0.42, y0 - s * 0.06, s * 0.84, s * 0.30), s * 0.15, s * 0.15)
        caminho.addEllipse(QPointF(cx - s * 0.14, y0 - s * 0.08), s * 0.20, s * 0.20)
        caminho.addEllipse(QPointF(cx + s * 0.14, y0 - s * 0.12), s * 0.25, s * 0.25)
        g = QLinearGradient(0, y0 - s * 0.35, 0, y0 + s * 0.25)
        cinza = codigo >= 3
        g.setColorAt(0, QColor(200, 208, 224) if cinza else QColor(235, 240, 250))
        g.setColorAt(1, QColor(130, 142, 168) if cinza else QColor(170, 182, 206))
        p.setBrush(QBrush(g))
        p.drawPath(caminho.simplified())
        if chuva:
            p.setPen(QPen(QColor(110, 180, 255), s * 0.05, Qt.SolidLine, Qt.RoundCap))
            for i in (-1, 0, 1):
                p.drawLine(QPointF(cx + i * s * 0.22 - s * 0.03, y0 + s * 0.32), QPointF(cx + i * s * 0.22 - s * 0.10, y0 + s * 0.46))
            p.setPen(Qt.NoPen)
        if raio:
            p.setBrush(QColor(255, 214, 80))
            p.drawPolygon(QPolygonF([QPointF(cx + s * 0.04, y0 + s * 0.14), QPointF(cx - s * 0.10, y0 + s * 0.38),
                                     QPointF(cx - s * 0.01, y0 + s * 0.38), QPointF(cx - s * 0.07, y0 + s * 0.56),
                                     QPointF(cx + s * 0.14, y0 + s * 0.30), QPointF(cx + s * 0.04, y0 + s * 0.30)]))
    p.restore()


# --------------------------------------------------------------------- ponte
class Ponte(QObject):
    estado = Signal(str, str)
    dados = Signal(dict)
    chat = Signal()       # o historico do chat mudou
    abrir = Signal()      # abrir a janela do chat
    captura = Signal()    # Ctrl+Alt+S: selecionar trecho (copiar/transcrever/traduzir)
    tradutor = Signal(str)  # Ctrl+Alt+T: caixa de traducao lado a lado ("" = so abrir/fechar)


def _excluir_da_captura(win_id, excluir: bool = True) -> bool:
    """excluir=True: prints, gravacoes e lives ignoram a ilha (o vidro desfoca o que esta ATRAS dela). Windows 10 2004+.
    excluir=False: a ilha aparece normalmente em prints e lives (padrao)."""
    try:
        import ctypes
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(int(win_id), 0x11 if excluir else 0)) and excluir
    except Exception:  # noqa: BLE001
        return False


PAGINAS = [("inicio", "Início"), ("letra", "Letra"), ("copiados", "Copiados"), ("shelf", "Shelf"),
           ("notas", "Notas"), ("trello", "Trello"), ("audio", "Saída de áudio"), ("foco", "Foco"), ("habitos", "Hábitos"), ("lembretes", "Lembretes"),
           ("ajustes", "Ajustes"), ("robo", "Robô"), ("chat", "Conversa"), ("rotinas", "Rotinas"), ("memoria", "Memória"), ("timers", "Timers"), ("dispositivos", "Dispositivos"), ("sistema", "Sistema"), ("atalhos", "Atalhos"), ("todoist", "Todoist"), ("reuniao", "Reunião")]


# ------------------------------------------------------------------- a ilha
def _log_musica(msg: str) -> None:
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_log.txt"), "a", encoding="utf-8") as f:
            f.write(f"[musica] {msg}\n")
    except Exception:  # noqa: BLE001
        pass


def _zapmod():
    import jarvis_whatsapp
    return jarvis_whatsapp


_PIX_CACHE = {}       # url -> "carregando" | "falhou" | QImage (o QPixmap so e criado na thread da tela)
_PIX_PRONTO = {}


def _pixmap_url(url):
    """Miniatura da pesquisa rapida: baixa em segundo plano; devolve QPixmap quando pronta, None enquanto carrega,
    "falhou" se nao deu (o cartao entao fica sem miniatura, so com o texto)."""
    if not url:
        return "falhou"
    if url in _PIX_PRONTO:
        return _PIX_PRONTO[url]
    v = _PIX_CACHE.get(url)
    if v is None:
        _PIX_CACHE[url] = "carregando"

        def _baixar():
            try:
                import urllib.request
                req = urllib.request.Request(url, headers={"User-Agent": "Jarvis/1.0 (assistente de desktop)"})
                dados = urllib.request.urlopen(req, timeout=8).read()
                img = QImage()
                _PIX_CACHE[url] = img if img.loadFromData(dados) and not img.isNull() else "falhou"
            except Exception:  # noqa: BLE001
                _PIX_CACHE[url] = "falhou"
        threading.Thread(target=_baixar, daemon=True).start()
        return None
    if isinstance(v, QImage):
        _PIX_PRONTO[url] = QPixmap.fromImage(v)
        return _PIX_PRONTO[url]
    return None if v == "carregando" else "falhou"


_LIMA_MARCA = QColor("#C6FA33")


def desenhar_robo_marca(p, rect: QRectF, t: float) -> None:
    """Robo grande da marca (o mesmo da Central e do primeiro uso: antena, orelhas, visor lima com onda).
    Regra do dono: espaco grande = este robo; espaco pequeno (ilha recolhida, avatar) = o quadradinho.
    Desenho original em 268 x 220; aqui ele e encaixado no centro de rect."""
    esc = min(rect.width() / 268.0, rect.height() / 220.0)
    p.save()
    p.translate(rect.center().x() - 134 * esc, rect.center().y() - 110 * esc + math.sin(t * 1.3) * 2.0 * esc)
    p.scale(esc, esc)
    preto = QColor("#0D100A")
    p.setPen(Qt.NoPen)
    p.setBrush(preto)
    p.drawRoundedRect(QRectF(128, 19, 12, 70), 6, 6)
    p.drawEllipse(QPointF(134, 20), 20, 20)
    p.drawRoundedRect(QRectF(0, 120, 40, 68), 15, 15)
    p.drawRoundedRect(QRectF(228, 120, 40, 68), 15, 15)
    p.drawRoundedRect(QRectF(26, 70, 216, 150), 53, 53)
    p.setBrush(_LIMA_MARCA)
    p.drawRoundedRect(QRectF(50, 95, 168, 100), 32, 32)
    p.setBrush(preto)
    for i, (x, h) in enumerate(((16, 17), (29, 35), (42, 26), (55, 13), (85, 13), (98, 26), (111, 35), (124, 18))):
        hh = max(8.0, h * (0.55 + 0.45 * abs(math.sin(t * 3.1 + i * 0.85))))
        p.drawRoundedRect(QRectF(60 + x, 142 - hh / 2, 8, hh), 4, 4)
    p.restore()


def _layout_resposta(av: dict, com_img: bool = True) -> dict:
    """Medidas do cartao da pesquisa rapida (layout B aprovado): faixa de imagem no topo, pergunta em caixa alta,
    descricao e a fonte embaixo. O texto define a altura do cartao: nada espremido nem por cima da fonte."""
    larg = av["w"]
    pad = 12.0
    w = larg - 2 * pad
    pesquisa = str(av.get("origem") or "").lower().startswith("fonte")
    faixa = 120.0 if pesquisa else 0.0
    f_tit, f_txt = fonte(8.5, QFont.Bold), fonte(10.5)
    fm_t, fm = QFontMetrics(f_tit), QFontMetrics(f_txt)
    titulo = (av.get("titulo") or "Pesquisa").strip().upper() if pesquisa else (av.get("titulo") or "").strip()
    h_tit = min(fm_t.lineSpacing() * 2, fm_t.boundingRect(0, 0, int(w - 8), 2000, Qt.TextWordWrap, titulo).height())
    texto = (av.get("texto") or "").strip()
    h_lim = fm.lineSpacing() * 6
    if fm.boundingRect(0, 0, int(w - 8), 4000, Qt.TextWordWrap, texto).height() > h_lim:
        corte = len(texto)
        while corte > 20 and fm.boundingRect(0, 0, int(w - 8), 4000, Qt.TextWordWrap, texto[:corte].rstrip() + "…").height() > h_lim:
            corte = texto.rfind(" ", 0, corte - 1)
            if corte <= 0:
                break
        texto = texto[:max(20, corte)].rstrip(" ,.;:—-") + "…"
    h_txt = fm.boundingRect(0, 0, int(w - 8), 4000, Qt.TextWordWrap, texto).height()
    alt = pad + (faixa + 12 if faixa else 2) + h_tit + 6 + h_txt + (14 + 20 if pesquisa else 4) + pad
    return {"pad": pad, "w": w, "faixa": faixa, "titulo": titulo, "h_tit": h_tit, "texto": texto, "h_txt": h_txt,
            "alt": alt, "pesquisa": pesquisa, "com_img": com_img}


class Ilha(QWidget):
    def __init__(self, ponte: Ponte):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        cfg = _config()
        self.estilo = cfg.get("estilo_ilha", "notch")
        self.topo = self._topo_padrao() if cfg.get("ilha_topo") is None else float(cfg.get("ilha_topo"))
        self.marg_int = float(cfg.get("ilha_margem", 14) or 14)           # margem interna do painel (px)
        self.brilho = float(cfg.get("ilha_brilho", 0) or 0)               # 0 a 100: clareia o fundo da ilha
        self.sliders_aj, self._arr_aj, self._pend_aj = [], None, {}
        self.esc = float(cfg.get("escala", 1.0))
        self.minimo = bool(cfg.get("notch_minimo", False))
        self.sutil = bool(cfg.get("ilha_sutil", True))
        self._modo_sutil = False
        self._cache_sombra = (None, None)
        self._t_lemb = 0.0
        self._t_mem = time.time()
        self.letra_notch = bool(cfg.get("letra_no_notch", True))
        self.vidro_on = bool(cfg.get("vidro", True))
        self.humor, self.humor_ate = None, 0.0
        self.check_txt, self.check_ate = "", 0.0
        self.ultima_atividade = time.time()
        self.alvos = []
        self.mudo = False
        self.alvo_mudo = None
        self.tiles_shelf = []
        self.press = None
        self.arrastando = False
        self.drop_t = 0.0
        self.pagina_antes = 0
        self.shelf = _carregar_shelf()
        self.icones_cache = {}
        self.saidas = []
        self.letra = None
        self.cor_capa = QColor(40, 60, 120)
        self.vol_local, self.vol_t, self.vol_envio = None, 0.0, 0.0
        self.vol_arrasto = False
        self.vol_rect = None
        self.setAcceptDrops(True)
        self.olhar_teste = None
        self.timers_teste = None
        self.pagina = 0
        self.abas = []
        self.copiados = []
        self.ultima_musica = None
        self.estado = "ocioso"
        self.estado_desde = time.time()
        self.texto = ""
        self.dados = {"musica": None, "clima": None, "noticia": "", "agenda": None, "historico": []}
        self.capa = None
        self.fixa = False
        self.sobre = False
        self.menu_aberto = False
        self.cc = {"sessoes": {}, "permissoes": []}
        self.alvos_aviso = []
        self.ultimo_dentro = time.time()
        self.avisos = []
        self.aviso = None
        self.alertados = set()
        self.t0 = time.time()
        self.larg, self.alt = 190.0, float(COMPACTO_H)
        self.captura_ok = False
        self.fundo = None
        self.fundo_origem = (0, 0)
        self.fundo_teste = None
        self.ultima_captura = 0.0
        ponte.estado.connect(self.mudar_estado)
        ponte.dados.connect(self.atualizar_dados)
        QApplication.clipboard().dataChanged.connect(self._copiou)
        self._criar_chat_campo()
        self._criar_rapida()
        ponte.chat.connect(lambda: setattr(self, "chat_scroll", 0))
        ponte.abrir.connect(lambda: getattr(self, "chat_win", None) and self.chat_win.mostrar())
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self.timer.start(22)
        self._ajustar(forcar=True)

    def showEvent(self, e):
        super().showEvent(e)
        self._aplicar_prints()

    def _aplicar_prints(self, esconder=None) -> None:
        """Por padrao a ilha aparece em prints e lives. "Esconder dos prints" volta ao modo antigo (vidro desfocado)."""
        if esconder is None:
            esconder = bool(_config().get("esconder_dos_prints", False))
        self.captura_ok = _excluir_da_captura(int(self.winId()), esconder and self.vidro_on)
        if not self.captura_ok:
            self.fundo = None                       # sem fotografar a tela: o vidro vira o fundo escuro liso

    # ------------------------------------------------------------ eventos de fora
    def mudar_estado(self, estado: str, texto: str = "") -> None:
        self.ultima_atividade = time.time()
        if estado == "mudo":
            self.mudo = (texto == "1")
            self.estado, self.estado_desde = "ocioso", time.time()
            self.check_txt, self.check_ate = ("Microfone mudo" if self.mudo else "Ouvindo de novo"), time.time() + 1.9
            return
        if self.mudo and estado in ("ouvindo", "pensando"):
            return
        if estado == "resposta":
            titulo, _, resto = texto.partition("|||")
            corpo, _, resto2 = resto.partition("|||")
            origem, _, resto3 = resto2.partition("|||")
            img, _, url = resto3.partition("|||")
            palavras = len(corpo.split())
            self.empurrar_aviso({"app": "Pesquisa", "titulo": titulo or "Resposta", "texto": corpo,
                                 "origem": origem, "img": img.strip(), "url": url.strip(), "tipo": "resposta", "dur": min(22.0, 6 + palavras * 0.4)})
            return
        if estado == "clima":                       # widget de clima (pedido de voz ou "bom dia")
            try:
                c = json.loads(texto)
            except Exception:  # noqa: BLE001
                return
            self.avisos = [a for a in self.avisos if a.get("tipo") != "clima"]
            if self.aviso and self.aviso.get("tipo") == "clima":
                self.aviso = None
            self.avisos.insert(0, {"app": "Clima", "titulo": c.get("cidade", ""), "texto": "", "tipo": "clima", "c": c,
                                   "w": 340.0, "h": 116.0, "dur": 16.0})
            return
        if estado == "noticias":                    # card de noticias (estado fica em jarvis_voz.NOTICIAS)
            self.avisos = [a for a in self.avisos if a.get("tipo") != "noticias"]
            if self.aviso and self.aviso.get("tipo") == "noticias":
                self.aviso = None
            av = {"app": "Notícias", "titulo": "Notícias", "texto": "", "tipo": "noticias", "w": 452.0, "h": 214.0,
                  "dur": 1e9, "imgs": {}}
            self.avisos.insert(0, av)
            threading.Thread(target=self._baixar_capas_noticias, args=(av,), daemon=True).start()
            return
        if estado == "zap":                         # card "posso mandar?" do WhatsApp (estado em jarvis_whatsapp.ESTADO)
            self.avisos = [a for a in self.avisos if a.get("tipo") != "zap"]
            if self.aviso and self.aviso.get("tipo") == "zap":
                self.aviso = None
            self.avisos.insert(0, {"app": "WhatsApp", "titulo": "WhatsApp", "texto": "", "tipo": "zap", "w": 440.0 if _zapmod().ESTADO.get("arquivo") else 400.0,
                                   "h": self._altura_zap(), "dur": 1e9})
            return
        if estado == "boleto":                      # boleto: qual deles? / qual o numero? / nao achei (estado em jarvis_boleto.ESTADO)
            import jarvis_boleto as _bol
            n = len(_bol.ESTADO["itens"]) if _bol.ESTADO["etapa"] == "qual" else 0
            self.avisos = [a for a in self.avisos if a.get("tipo") != "boleto"]
            if self.aviso and self.aviso.get("tipo") == "boleto":
                self.aviso = None
            self.avisos.insert(0, {"app": "Boleto", "titulo": "", "texto": "", "tipo": "boleto", "w": 440.0,
                                   "h": 54.0 + 46.0 * n if n else 124.0, "dur": 1e9})
            self.update()
            return
        if estado == "humor":                       # reacao do robozinho (apaixonado, piscadinha, bocejo, tonto, comemorando)
            self.humor, self.humor_ate = texto, time.time() + 2.6
            _TOQUE_T[0] = time.time()
            return
        if estado == "ok":                          # comando executado: check verde + palavrinha
            self.check_txt, self.check_ate = texto or "Feito", time.time() + 1.9
            return
        if estado == "alarme_max":
            try:
                d = json.loads(texto)
                for w in list(AlarmeMax.ABERTOS):
                    if str(w.d.get("id")) == str(d.get("id")):
                        w.fechar()
                w = AlarmeMax(d)
                w.show()
                w.raise_()
                w.activateWindow()
            except Exception as ex:  # noqa: BLE001
                print("alarme_max:", str(ex)[:120])
            return
        if estado == "alarme_fechar":
            for w in list(AlarmeMax.ABERTOS):
                if not texto or str(w.d.get("id")) == texto:
                    w.fechar()
            return
        if estado == "alarme":
            self.empurrar_aviso({"app": "Timer", "titulo": "Timer", "texto": texto, "tipo": "notif", "dur": 12.0})
            return
        if estado == "agenda_aviso":               # compromisso da agenda comecando em poucos minutos
            try:
                d = json.loads(texto)
            except ValueError:
                d = {"titulo": "Agenda", "texto": texto}
            self.empurrar_aviso({"app": "Agenda", "titulo": d.get("titulo", "Agenda"), "texto": d.get("texto", ""),
                                 "tipo": "notif", "dur": 15.0})
            return
        if estado == "att_info":                   # resultado do "Procurar atualizacao"
            titulo, _, corpo = texto.partition("|||")
            self.avisos = [a for a in self.avisos if a.get("app") != "Atualização"]
            if self.aviso and self.aviso.get("app") == "Atualização":
                self.aviso = None
            self.empurrar_aviso({"app": "Atualização", "titulo": titulo, "texto": corpo, "tipo": "notif", "dur": 12.0})
            return
        if estado == "saude_card":                  # "faz um diagnostico do PC": resumo + Otimizar / Ver sistema
            try:
                d = json.loads(texto)
            except ValueError:
                return
            vr = d.get("vram")
            linha = f"RAM {d.get('ram', 0):.0f}% · CPU {d.get('cpu', 0):.0f}% · disco {d.get('livre', 0):.0f} GB livres"
            if vr and vr[1]:
                linha += f" · vídeo {vr[0]:.1f}/{vr[1]:.0f} GB"

            def otimizar():
                self.aviso = None

                def fim(mb):
                    import jarvis_paineis as _JP
                    self.empurrar_aviso({"app": "Sistema", "titulo": "Memória otimizada",
                                         "texto": f"Liberei {mb} MB · agora em {_JP.amostra().get('ram_pct', 0):.0f}%",
                                         "tipo": "notif", "dur": 5.0})
                import jarvis_paineis as _JP
                _JP.liberar_memoria(fim, descarregar_ia=False)

            def ver():
                self.aviso = None
                self.pagina, self.fixa, self.ultimo_dentro = 17, True, time.time()
                self.update()
            self.avisos = [a for a in self.avisos if a.get("app") != "Diagnóstico"]
            self.empurrar_aviso({"app": "Diagnóstico", "titulo": "Tudo certo com o PC" if d.get("ok") else "O PC precisa de atenção",
                                 "texto": linha + (f"\nMais usam: {d['quem']}" if d.get("quem") else ""), "tipo": "saude",
                                 "dur": 14.0, "botoes": [("Ver sistema", False, ver), ("Otimizar", True, otimizar)]})
            return
        if estado == "calc_vivo":                   # calculadora ao vivo: a conta vai aparecendo enquanto voce fala
            try:
                self.calc = json.loads(texto)
            except Exception:  # noqa: BLE001
                return
            # vazio ("Jarvis, calcule") espera voce comecar a falar; durante a fala cada pedaco renova
            dur = 10.0 if self.calc.get("final") else (20.0 if not self.calc.get("expr") else 8.0)
            if self.aviso and self.aviso.get("tipo") == "calc":
                self.aviso["t_ini"], self.aviso["dur"] = time.time(), dur
            else:                                   # aparece na hora, na frente de qualquer outro cartao
                self.avisos = [a for a in self.avisos if a.get("tipo") != "calc"]
                if self.aviso:
                    self.avisos.insert(0, self.aviso)
                self.aviso = {"app": "Calculadora", "titulo": "", "texto": "", "tipo": "calc", "w": 360.0, "h": 104.0,
                              "dur": dur, "t_ini": time.time()}
            self.update()
            return
        if estado == "video":                       # link de video colado: cartao Baixar video / So o audio (rascunho de 22/12)
            try:
                self.video = json.loads(texto)
            except Exception:  # noqa: BLE001
                return
            fase = self.video.get("fase")
            dur = 1e9 if fase in ("escolher", "baixando") else 14.0
            if self.aviso and self.aviso.get("tipo") == "video":
                self.aviso["dur"], self.aviso["t_ini"] = dur, time.time()
            else:
                self.avisos = [a for a in self.avisos if a.get("tipo") != "video"]
                if self.aviso:
                    self.avisos.insert(0, self.aviso)
                self.aviso = {"app": "Vídeo", "titulo": "", "texto": "", "tipo": "video", "w": 400.0, "h": 138.0,
                              "dur": dur, "t_ini": time.time()}
            if self.video.get("img"):
                _pixmap_url(self.video["img"])
            self.update()
            return
        if estado == "hora_card":                   # "que horas sao?": cartao do relogio (modelo do Kobi)
            self._cartao_unico({"app": "Relógio", "titulo": "", "texto": "", "tipo": "hora", "w": 330.0, "h": 96.0, "dur": 6.0})
            return
        if estado == "musica_card":                 # comando de musica: cartao com capa, titulo e progresso por ~4 s
            self._cartao_unico({"app": "Música", "titulo": "", "texto": "", "tipo": "musica", "w": 372.0, "h": 88.0, "dur": 4.5})
            return
        if estado in ("pensando", "falando") and self.estado == "ouvindo" and not self._ditando():
            self._t_cmd = time.time()               # comando entendido: brilho atravessa a ilha e ela estica um pouco
        if self.estado == "falando" and estado == "ocioso":
            self.humor, self.humor_ate = "feliz", time.time() + 2.4
        if estado != self.estado:
            self.estado_desde = time.time()
        self.estado = estado
        if estado in ("falando", "ouvindo", "pensando") and texto:
            self.texto = texto

    def atualizar_dados(self, d: dict) -> None:
        d = dict(d)
        if d.pop("rapida", False):
            if _config().get("rapida_ilha", False):
                self.abrir_rapida()
            else:
                fn = (getattr(_jv(), "ABRIR_CHAT", [None])[0])
                if fn:
                    fn()
        if d.pop("alternar", False):
            self.fixa = not self.fixa
            self.ultimo_dentro = time.time()
        if "claude" in d:
            novo = d.pop("claude")
            if novo.get("permissoes") and not (self.cc.get("permissoes") or []):
                self.fixa = False   # pedido de permissao novo: mostra o cartao, nao o painel
            self.cc = novo
        if "notifs_novas" in d:
            for n in d.pop("notifs_novas"):
                self.dados["historico"] = (self.dados["historico"] + [n])[-8:]
                if n.get("app") == "WhatsApp" and n.get("titulo") and not _jv().MUDO[0] and _config().get("zap_previa", True):
                    self._zap_msg(n)
                    continue
                if self._na_tirinha():
                    continue                    # recolhida: fica so no historico
                self.empurrar_aviso({**n, "tipo": "notif", "dur": 6.5})
        if "capa" in d:
            pm = QPixmap()
            self.capa = pm if (d["capa"] and pm.loadFromData(d["capa"])) else None
            d.pop("capa")
            self.cor_capa = _cor_dominante(self.capa)
        if "letra" in d:
            L = d.pop("letra")
            if L:
                L["tempos"] = [t for t, _ in L.get("linhas", [])]
            self.letra = L
        if "saidas" in d:
            self.saidas = d.pop("saidas")
        for ev, dev in (d.pop("bt_eventos", None) or []):
            self._bt_aviso(ev, dev)
        m = d.get("musica")
        if m and m.get("titulo") != self.ultima_musica:
            if self.ultima_musica is not None and m.get("tocando") and not self._na_tirinha():   # musica nova: cartao com capa (modelo do Kobi)
                self._cartao_unico({"app": "Música", "titulo": "", "texto": "", "tipo": "musica", "w": 372.0, "h": 88.0, "dur": 4.0})
            self.ultima_musica = m.get("titulo")
        self.dados.update(d)

    def _humor(self):
        agora = time.time()
        if self.arrastando:
            return "surpreso"          # olhos arregalados esperando o arquivo
        if self.humor and agora < self.humor_ate:
            return self.humor
        if (self.estado == "ocioso" and not self.expandida and not self.aviso and not self._timers()):
            ocioso = agora - self.ultima_atividade
            if ocioso > 120:
                return "dormindo"
            if ocioso > 114:
                return "bocejo"             # boceja antes de pegar no sono
            pr = getattr(self, "presenca", None)   # rede neural de presenca: humor vindo do jeito que voce usa o PC
            if pr is not None:
                try:
                    return pr.humor()
                except Exception:  # noqa: BLE001
                    pass
        return None

    def _pos_ms(self) -> float:
        m = self.dados.get("musica")
        if not m or "pos_ms" not in m:
            return 0.0
        pos = float(m["pos_ms"])
        if m.get("tocando"):
            pos += (time.time() - m.get("quando", time.time())) * 1000.0
        return min(pos, float(m.get("duracao", pos) or pos))

    def _indice_letra(self):
        L, m = self.letra, self.dados.get("musica")
        if not L or not m or L.get("id") != m.get("id") or not L.get("linhas"):
            return None
        return bisect.bisect_right(L["tempos"], self._pos_ms() / 1000.0 + 0.2) - 1

    def _texto_letra(self):
        if not self.letra_notch or self.estado != "ocioso" or self.expandida:
            return None
        if self._timers() or self._foco_ativo():
            return None                     # foco/timer rodando tem prioridade sobre a letra da musica
        m = self.dados.get("musica")
        if not m or not m.get("tocando"):
            return None
        i = self._indice_letra()
        if i is None or i < 0:
            return None
        txt = self.letra["linhas"][i][1].strip()
        return txt or None

    def _hab(self):
        """Foto dos habitos (agua/foco/lembretes), atualizada no maximo 3x por segundo."""
        agora = time.time()
        if agora - getattr(self, "_hab_t", 0) > 0.33:
            self._hab_t = agora
            jv = sys.modules.get("jarvis_voz")
            H = getattr(jv, "HAB", None)
            try:
                self._hab_d = H.snapshot() if H else None
            except Exception:  # noqa: BLE001
                self._hab_d = None
        return getattr(self, "_hab_d", None)

    def _foco_ativo(self):
        d = self._hab()
        return d["foco"] if d and d["foco"]["fase"] else None

    def _timers(self):
        if self.timers_teste is not None:
            return self.timers_teste
        jv = sys.modules.get("jarvis_voz")
        return list(getattr(jv, "TIMERS", []) or [])

    def _copiou(self) -> None:
        try:
            cb = QApplication.clipboard()
            mime = cb.mimeData()
            if mime is None or not mime.hasText():
                return
            formatos = [f.lower() for f in mime.formats()]
            if any("excludeclipboardcontentfrommonitorprocessing" in f for f in formatos):
                return  # gerenciadores de senha marcam assim
            if "canincludeinclipboardhistory" in formatos or any("canincludeinclipboardhistory" in f for f in formatos):
                bruto = bytes(mime.data(next(f for f in mime.formats() if "canincludeinclipboardhistory" in f.lower())))
                if bruto and not any(bruto):
                    return
            texto = mime.text().strip()
            if not texto or len(texto) > 3000:
                return
            if texto in self.copiados:
                self.copiados.remove(texto)
            self.copiados.insert(0, texto)
            del self.copiados[40:]
        except Exception:  # noqa: BLE001
            pass

    def _bt_aviso(self, ev: str, dev: dict) -> None:
        if self._na_tirinha():
            return
        bat = dev.get("bateria")
        texto = {"conectou": "Conectado", "desconectou": "Desconectado", "baixa": "Bateria baixa"}.get(ev, "")
        self.empurrar_aviso({"app": "Bluetooth", "titulo": dev.get("nome", "Dispositivo"), "texto": texto, "tipo": "bt",
                             "evento": ev, "icone": dev.get("tipo", "bluetooth"), "bat": bat, "bat_txt": dev.get("bat_txt", ""), "dur": 5.5 if ev != "desconectou" else 3.5})

    def _baixar_capas_noticias(self, av: dict) -> None:
        """Baixa as fotos das materias (so o que o proprio feed traz) para o card."""
        import urllib.request
        n = _jv().NOTICIAS
        for i, it in enumerate(list(n.get("itens", []))):
            url = it.get("img") or ""
            if not url:
                continue
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 Jarvis/1.0"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    dados = r.read(2_500_000)
                im = QImage()
                if im.loadFromData(dados) and not im.isNull():
                    av["imgs"][i] = im.scaled(240, 240, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            except Exception:  # noqa: BLE001
                continue

    def _zap_msg(self, n: dict) -> None:
        """Previa de mensagem do WhatsApp: contato, texto (ou audio) e botoes Responder / Abrir conversa."""
        info = _zapmod().registrar_msg(n)
        if self._na_tirinha():
            return                          # recolhida: a mensagem espera no Inicio, sem cartao na frente da janela
        self.avisos = [a for a in self.avisos if not (a.get("tipo") == "zapmsg" and a["m"]["contato"] == info["contato"])]
        if self.aviso and self.aviso.get("tipo") == "zapmsg" and self.aviso["m"]["contato"] == info["contato"]:
            self.aviso = None
        self.avisos.append({"app": "WhatsApp", "titulo": info["contato"], "texto": info["texto"], "tipo": "zapmsg",
                            "w": 410.0, "h": 128.0, "dur": 20.0, "m": info})

    def _zap_responder(self, contato: str) -> None:
        """Abre a caixinha para digitar a resposta (Enter envia)."""
        if getattr(self, "_zap_jan", None) is None:
            self._zap_jan = RespostaZap()
        self._zap_jan.abrir(contato, self.geometry())
        self.aviso = None                      # fecha a previa enquanto escreve

    def _cartao_unico(self, av: dict) -> None:
        """Mostra um cartao que so existe um por vez (relogio, musica): se ja esta na tela, so renova o tempo."""
        if self.aviso and self.aviso.get("tipo") == av["tipo"]:
            self.aviso["t_ini"] = time.time()
            self.aviso["dur"] = av["dur"]
            return
        self.avisos = [a for a in self.avisos if a.get("tipo") != av["tipo"]]
        self.avisos.insert(0, av)

    def empurrar_aviso(self, av: dict) -> None:
        fm = QFontMetrics(fonte(8.5))
        larg = 440.0 if av["tipo"] == "resposta" else 372.0
        larg_txt = larg - 50 - 20
        alt_txt = fm.boundingRect(0, 0, int(larg_txt), 2000, Qt.TextWordWrap, av.get("texto", "") or " ").height()
        linhas = max(1, min(3 if av["tipo"] == "resposta" else 2, math.ceil(alt_txt / fm.lineSpacing())))
        av["w"] = larg
        av["h"] = float(max(44, 10 + 16 + linhas * fm.lineSpacing() + 10))
        if av["tipo"] == "resposta":       # pesquisa rapida: miniatura a esquerda e o texto define a altura
            av["w"] = 440.0
            if av.get("img"):
                _pixmap_url(av["img"])         # ja comeca a baixar a imagem
            av["lay"] = _layout_resposta(av)
            av["h"] = av["lay"]["alt"]
        av["linhas"] = linhas
        if av.get("botoes"):
            av["h"] += 30.0
        self.avisos.append(av)

    # ------------------------------------------------------------------ geometria
    @property
    def expandida(self) -> bool:
        if getattr(self, "rapida", False):
            return False                    # caixa de pergunta rapida aberta: a ilha fica so com a caixa
        return self.fixa or self.arrastando or (self.sobre and not self._cc_interativo() and not self._previa_ok()
                                                and not self._na_tirinha())

    def _na_tirinha(self) -> bool:
        """Janela maximizada na frente: a ilha vira uma tirinha e so aparece quando o Jarvis e chamado (voz, atalho ou
        clique nela). Passar o mouse nao abre. O que a pessoa pediu para ser lembrada (timer, agenda...) ainda aparece."""
        if not getattr(self, "_janela_max", False) or self.estilo == "linha":
            return False
        if self.fixa or self.arrastando or self.estado != "ocioso" or self.aviso or self.avisos or getattr(self, "rapida", False):
            return False
        if self.cc.get("permissoes") or self._aviso_cc() or time.time() < self.check_ate:
            return False
        return True

    def _previa_ok(self) -> bool:
        """Modelo do Kobi: passar o mouse na ilha recolhida mostra so um cartao (musica ou relogio), nao o painel.
        O painel inteiro abre no clique ou no botao de expandir. Config "ilha_previa": false volta ao jeito antigo."""
        if not (self.sobre and not self.fixa and not self.arrastando and self.sutil and self.estilo == "notch"):
            return False
        if self.minimo or self.estado != "ocioso" or self.aviso is not None or self.avisos or self._na_tirinha():
            return False
        return bool(_config().get("ilha_previa", True))

    def _previa(self) -> dict:
        mus = self.dados.get("musica")
        if mus and mus.get("titulo"):
            return {"app": "Música", "titulo": "", "texto": "", "tipo": "musica", "w": 400.0, "h": 152.0, "dur": 1e9,
                    "t_ini": time.time(), "_previa": True}
        return {"app": "Relógio", "titulo": "", "texto": "", "tipo": "hora", "w": 330.0, "h": 96.0, "dur": 1e9,
                "t_ini": time.time(), "_previa": True}

    def _abrir_painel(self, pagina=None) -> None:
        if pagina is not None:
            self.pagina = pagina
        self.fixa, self.ultimo_dentro = True, time.time()
        self.update()

    def _cc_interativo(self) -> bool:
        """Cartao do Claude Code com botoes na tela (nao abre o painel ao passar o mouse)."""
        if self.cc.get("permissoes"):
            return True
        if self.aviso and (self.aviso.get("tipo") in ("noticias", "zap", "zapmsg", "video", "calc", "resposta", "boleto")
                           or self.aviso.get("botoes")) and self.estado != "ouvindo":
            return True          # cartao com botoes (noticias, video, pesquisa...): passar o mouse nao expande a ilha
        if self.estado == "ouvindo" and not self._ditando():
            return True          # barra de escuta tem X/expandir/fechar: passar o mouse nao pode abrir o painel
        agora = time.time()
        return any(x["estado"] == "terminou" and not x.get("visto") and agora - x.get("fim", 0) < 15
                   for x in self.cc.get("sessoes", {}).values())

    def _aviso_cc(self):
        perm = self.cc.get("permissoes") or []
        if perm:
            return {"tipo": "claude_perm", "app": "Claude", "w": 490.0, "h": 98.0, "p": perm[0], "dur": 1e9}
        sess = list(self.cc.get("sessoes", {}).values())
        agora = time.time()
        fim = [x for x in sess if x["estado"] == "terminou" and not x.get("visto") and agora - x.get("fim", 0) < 15]
        if fim:
            return {"tipo": "claude_fim", "app": "Claude", "w": 440.0, "h": 86.0, "s": max(fim, key=lambda x: x["fim"]), "dur": 1e9}
        trab = [x for x in sess if x["estado"] == "trabalhando"]
        if trab and self.estado not in ("ouvindo", "pensando", "falando"):
            return {"tipo": "claude_trab", "app": "Claude", "w": 440.0, "h": 74.0, "s": max(trab, key=lambda x: x["t"]), "dur": 1e9}
        return None

    def _aviso_ativo(self):
        cav = self._aviso_cc()
        if cav:
            return cav
        agora = time.time()
        if self.aviso and agora - self.aviso["t_ini"] > self.aviso["dur"]:
            self.aviso = None
        if self.aviso and self.aviso.get("tipo") == "noticias" and not _jv().NOTICIAS.get("ativo"):
            self.aviso = None
        if self.aviso and self.aviso.get("tipo") == "zap" and not _zapmod().ESTADO.get("ativo"):
            self.aviso = None
        if self.aviso and self.aviso.get("tipo") == "boleto":
            import jarvis_boleto as _bol
            if not _bol.aguardando():
                self.aviso = None
        if self.aviso is None and self.avisos:
            self.aviso = self.avisos.pop(0)
            self.aviso["t_ini"] = agora
        av = self.aviso
        if not av and self._previa_ok():
            return self._previa()
        if av and av.get("tipo") in ("calc", "video"):
            return av                               # a calculadora e o download aparecem tambem enquanto ele ouve/fala
        if not av or self.estado == "ouvindo" or (self.estado == "pensando" and av["tipo"] not in ("noticias", "zap", "zapmsg", "musica", "hora", "boleto")):
            return None
        if self.estado == "falando" and av["tipo"] not in ("resposta", "clima", "noticias", "zap", "zapmsg", "musica", "hora", "boleto"):
            return None
        return av

    @staticmethod
    def _ditando() -> bool:
        try:
            return bool(_jv().DITANDO[0])
        except Exception:  # noqa: BLE001
            return False

    @property
    def esc(self) -> float:
        """Escala usada agora. Recolhida e a escolhida em Tamanho (esc_base); o painel aberto nao passa de PAINEL_ESC_MIN
        para baixo, senao as letras ficam pequenas demais. Entre os dois acompanha a altura, sem dar salto ao abrir."""
        base = self.esc_base
        if base >= PAINEL_ESC_MIN:
            return base
        k = max(0.0, min(1.0, (getattr(self, "alt", 0.0) - 160.0) / 110.0))
        return base + (PAINEL_ESC_MIN - base) * k

    @esc.setter
    def esc(self, v: float) -> None:
        self.esc_base = max(0.8, min(1.6, float(v)))
        escala_texto(self.esc_base)

    @property
    def esc_painel(self) -> float:
        """Escala do painel ja aberto."""
        return max(PAINEL_ESC_MIN, self.esc_base)

    def _largura_sutil(self) -> float:
        """Largura da ilha em repouso (visual sutil): mascote + ponto de status + relogio, ou o chip que estiver ativo."""
        fm = QFontMetrics(fonte(9.5, QFont.DemiBold))
        if self.mudo:
            return 72.0 + 40.0 * _ESC_TXT[0]
        tm = self._timers()
        if tm:
            falta = max(0, min(x["fim"] for x in tm) - time.time())
            h, resto = divmod(int(falta), 3600)
            m, s_ = divmod(resto, 60)
            return float(max(124, 85 + fm.horizontalAdvance(f"{h}:{m:02d}:{s_:02d}" if h else f"{m:02d}:{s_:02d}")))
        f = self._foco_ativo()
        if f:
            rot = "Foco" if f["fase"] == "foco" else "Pausa"
            return float(SUTIL_X + QFontMetrics(fonte(9, QFont.DemiBold)).horizontalAdvance(rot) + 10 + 4 * 8 + 6 + 18 + 8
                         + fm.horizontalAdvance("00:00") + SUTIL_FIM)
        mus = self.dados.get("musica")
        if mus and mus.get("tocando") and mus.get("titulo"):
            tit, art = self._musica_linha(mus)
            x_tit = self._x_titulo_musica()
            w = QFontMetrics(fonte(9.5, QFont.Bold)).horizontalAdvance(tit)
            if art:
                w += 8 + QFontMetrics(fonte(9)).horizontalAdvance(art)
            return float(max(170, min(470 * _ESC_TXT[0], x_tit + w + SUTIL_FIM)))
        chips = self._bt_chips()
        if chips:
            fm2 = QFontMetrics(fonte(8.5, QFont.DemiBold))
            return float(max(132, 62 + sum(28 + fm2.horizontalAdvance(d.get("bat_txt") or f"{d['bateria']}%") for d in chips)))
        return float(max(132, SUTIL_X + SUTIL_FIM + self._repouso_larg()))

    @staticmethod
    def _musica_linha(mus):
        """Titulo (negrito) e artista (cinza) da linha recolhida, ja cortados com reticencias."""
        tit = QFontMetrics(fonte(9.5, QFont.Bold)).elidedText(str(mus.get("titulo", "")), Qt.ElideRight, int(190 * _ESC_TXT[0]))
        art = QFontMetrics(fonte(9)).elidedText(str(mus.get("artista", "") or ""), Qt.ElideRight, int(130 * _ESC_TXT[0]))
        return tit, art

    def _x_titulo_musica(self) -> float:
        """Onde o titulo comeca: ponto | mini capa (se houver) | equalizador | titulo."""
        x = SUTIL_X
        if self.capa is not None and not self.capa.isNull():
            x += 22 + 8
        return float(x + 3 * 5 + 8)

    _DIAS_PT = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
    _MESES_PT = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")

    def _repouso_itens(self):
        """O que vai ao lado da hora na ilha em repouso: data (ter, 15 dez) e copos de agua (3/8). Configuravel."""
        cfg = _config()
        agora = time.localtime()
        data = f"{self._DIAS_PT[agora.tm_wday]}, {agora.tm_mday} {self._MESES_PT[agora.tm_mon - 1]}" if cfg.get("ilha_data", True) else ""
        agua = ""
        if cfg.get("ilha_agua", True):
            d = self._hab()
            a = (d or {}).get("agua")
            if a and a.get("copo"):
                agua = f"{int(a['ml'] // a['copo'])}/{max(1, int(round(a['meta'] / a['copo'])))}"
        return time.strftime("%H:%M"), data, agua

    def _repouso_larg(self) -> float:
        hora, data, agua = self._repouso_itens()
        w = 4 + QFontMetrics(fonte(_HORA_PT, QFont.Normal)).horizontalAdvance(hora)
        fm = QFontMetrics(fonte(_DATA_PT))
        if data:
            partes = [q.strip() for q in data.replace(",", " ").split() if q.strip()]
            w += 20 + max(fm.horizontalAdvance(partes[0]) if partes else 0,
                          fm.horizontalAdvance(" ".join(partes[1:])))
        if agua:
            w += 14 + 12 + fm.horizontalAdvance(agua)
        return float(w)

    def _alvo(self):
        """Tamanho para onde a ilha vai. As larguras sao medidas com a mesma letra que o paintEvent usa."""
        try:
            escala_texto(self.esc_base, inteira=self.sutil and self.estilo == "notch")
            return self._alvo_calc()
        finally:
            escala_texto(self.esc_base)

    def _alvo_calc(self):
        self._modo_sutil = False
        if getattr(self, "rapida", False):
            return 470.0, 40.0                       # pergunta rapida (Ctrl+Alt+J): mascote + caixa de texto
        if self.expandida:       # todas as paginas no tamanho do Inicio (painel + barra flutuante)
            return self._tamanho_inicio()
        if self._na_tirinha():
            self._modo_sutil = True
            return TIRINHA_W, TIRINHA_H
        av = self._aviso_ativo()
        if av:
            return av["w"], av["h"]
        if self.estado == "ouvindo" and not self._ditando():
            return 404.0, 36.0                       # barra de escuta (modelo do Kobi): mascote, "Fale...", pontinhos, 3 botoes
        if self.estilo == "linha" and self.estado == "ocioso":
            return 130.0, 6.0
        if self.sutil and self.estilo == "notch" and not self.minimo:
            fm = QFontMetrics(fonte(9.5, QFont.DemiBold))
            # comando entendido: a ilha estica um pouco enquanto o brilho passa (como o Kobi), depois volta
            estica = 44.0 if time.time() - getattr(self, "_t_cmd", 0.0) < 0.55 else 0.0
            if self.estado == "falando" and self.texto:
                self._modo_sutil = True
                return float(min(480 * _ESC_TXT[0], 112 + fm.horizontalAdvance(self.texto)) + estica), float(SUTIL_H)
            if self.estado in ("ouvindo", "pensando"):
                self._modo_sutil = True
                return 100.0 + (114.0 if self._ditando() else 90.0) * _ESC_TXT[0] + estica, float(SUTIL_H)
            letra = self._texto_letra()
            if letra:
                self._modo_sutil = True
                return float(max(160, min(480 * _ESC_TXT[0], 112 + fm.horizontalAdvance(letra)))), float(SUTIL_H)
        if self.estado == "falando" and self.texto:
            tw = min(300, QFontMetrics(fonte(10)).horizontalAdvance(self.texto) + 6)
            return float(min(500, 112 + tw + 56)), float(COMPACTO_H)
        if self.estado in ("ouvindo", "pensando"):
            return 236.0, float(COMPACTO_H)
        letra = self._texto_letra()
        if letra:
            tw = min(380, QFontMetrics(fonte(10)).horizontalAdvance(letra) + 6)
            return float(max(190, min(520, 112 + tw + 22))), float(COMPACTO_H)
        if self.minimo and not self._timers() and not self._foco_ativo() and self.estilo != "linha":
            return 104.0, float(MINI_H)
        if self.sutil and self.estilo == "notch":
            self._modo_sutil = True
            return self._largura_sutil(), float(SUTIL_H)
        if not (self._timers() or self._foco_ativo()) and not self.mudo:
            fm = QFontMetrics(fonte(8.5, QFont.DemiBold))
            larg_bt = sum(28 + fm.horizontalAdvance(d.get("bat_txt") or f"{d['bateria']}%") for d in self._bt_chips())
            if larg_bt:
                return float(max(190, 124 + larg_bt)), float(COMPACTO_H)
        return (236.0 if (self._timers() or self._foco_ativo()) else 190.0), float(COMPACTO_H)

    def _tamanho_inicio(self):
        """Inicio compacto proprio (940x312), sem passar da tela; as outras paginas seguem 860x480."""
        w, h = float(INICIO_W), float(INICIO_H)
        try:
            tela = QGuiApplication.primaryScreen().geometry()
            esc = self.esc_painel
            w = min(w, max(720.0, tela.width() / esc - 2 * MARGEM - 16))
            h = min(h, max(280.0, tela.height() / esc - 2 * MARGEM - 16))
        except Exception:  # noqa: BLE001
            pass
        return w, h

    def _inicio_painel_h(self, r) -> float:
        """Altura do painel do Inicio dentro da janela (o resto e respiro + barra flutuante).
        Durante a animacao acompanha a altura atual, sem sobrar fundo no respiro."""
        return max(60.0, min(float(INICIO_PAINEL_H), r.height() - INICIO_GAP - INICIO_BARRA_H))

    def _ajustar(self, forcar=False) -> None:
        aw, ah = self._alvo()
        agora = time.perf_counter()
        dt = min(0.05, max(0.001, agora - getattr(self, "_t_mola", agora - 0.016)))
        self._t_mola = agora
        if self.expandida != getattr(self, "_exp_antes", False):
            self._exp_antes = self.expandida
            self._t_exp = time.time()          # o conteudo do painel entra com fade depois que a ilha cresce
        if forcar:
            self.larg, self.alt = aw, ah
            self._v_larg = self._v_alt = 0.0
        else:
            # motion v2 ("ilha_mola": "suave", padrao): ao crescer a mola passa um pouco do ponto e volta, como o
            # cubic-bezier(.22,1.4,.36,1) do prototipo; ao encolher e na volta do quique ela e firme (sem quicar
            # para baixo). "firme" = mola antiga, criticamente amortecida (~250 ms). Igual em qualquer taxa de quadros.
            suave = str(_config().get("ilha_mola", "suave")).lower() != "firme"
            for _ in range(max(1, int(dt / 0.004))):
                h = dt / max(1, int(dt / 0.004))
                for nome, alvo in (("larg", aw), ("alt", ah)):
                    x, v = getattr(self, nome), getattr(self, "_v_" + nome, 0.0)
                    if suave and (alvo - x > 0.5 or v > 0):
                        w0, zeta = 17.0, 0.58      # ~10% de passagem, assenta em ~0,45 s
                    else:
                        w0, zeta = 21.0, 1.0
                    v += (w0 * w0 * (alvo - x) - 2 * zeta * w0 * v) * h
                    setattr(self, nome, x + v * h)
                    setattr(self, "_v_" + nome, v)
            for nome, alvo in (("larg", aw), ("alt", ah)):
                if abs(alvo - getattr(self, nome)) < 0.25 and abs(getattr(self, "_v_" + nome, 0.0)) < 3.0:
                    setattr(self, nome, alvo)
                    setattr(self, "_v_" + nome, 0.0)
        tela = QGuiApplication.primaryScreen().geometry()
        w, h = int((self.larg + 2 * MARGEM) * self.esc), int((self.alt + 2 * MARGEM) * self.esc)
        x = tela.x() + (tela.width() - w) // 2
        y = tela.y() + int((self.topo - MARGEM) * self.esc)
        if (self.width(), self.height()) != (w, h) or (self.x(), self.y()) != (x, y):
            self.setGeometry(x, y, w, h)

    def _clique_fora(self, dentro: bool) -> None:
        """Clicou fora da ilha aberta (em outro app ou na area de trabalho): recolhe na hora.
        O Qt nao avisa cliques em outras janelas, entao olha o botao do mouse direto no Windows."""
        try:
            u = ctypes.windll.user32
            apertado = bool((u.GetAsyncKeyState(0x01) | u.GetAsyncKeyState(0x02)) & 0x8000)
        except Exception:  # noqa: BLE001 - fora do Windows nao faz nada
            return
        antes = getattr(self, "_btn_antes", False)
        self._btn_antes = apertado
        if not apertado or antes or dentro or not self.fixa:
            return
        if self.menu_aberto or self.arrastando or self.vol_arrasto:
            return
        # digitando numa caixa da ilha (pergunta rapida etc.): nao perde o que foi escrito
        if any(c.isVisible() and (getattr(c, "text", lambda: "")() or "").strip() for c, _ in self._campos):
            return
        self.fixa = False
        self.sobre = False
        self.update()

    def _sanear(self) -> None:
        """Evita a ilha ficar presa aberta: o Qt as vezes perde o leaveEvent (menu, arrastar, resize)."""
        pos = QCursor.pos()
        e = self.esc
        dentro = QRectF(self.x() + MARGEM * e, self.y() + MARGEM * e, self.larg * e, self.alt * e).adjusted(-6, -6, 6, 6).contains(
            QPointF(pos))
        self._clique_fora(dentro)
        if self.menu_aberto or QGuiApplication.mouseButtons() != Qt.NoButton:
            return
        if dentro:
            self.ultimo_dentro = time.time()
        elif self.fixa and time.time() - self.ultimo_dentro > 6.0 and not any(c.hasFocus() for c, _ in self._campos):
            self.fixa = False   # painel fixado e mouse longe ha 6 s: recolhe sozinho
        if self.sobre and not dentro:
            self.sobre = False
        if self.arrastando and not dentro:
            self.arrastando = False
            if self.pagina == 3 and not self.fixa:
                self.pagina = self.pagina_antes
        if self.vol_arrasto:
            self.vol_arrasto = False
        self.press = None

    def _tick(self) -> None:
        # trava de seguranca: "Ouvindo..." nunca fica aceso por mais de 40 s (nem "Pensando..." por mais de 2 min)
        _t = time.time() - getattr(self, "estado_desde", time.time())
        if (self.estado == "ouvindo" and _t > 40) or (self.estado == "pensando" and _t > 120):
            self.estado, self.estado_desde = "ocioso", time.time()
        self._sanear()
        for c, pg in self._campos:
            if not (self.expandida and pg()) and c.isVisible():
                c.hide()
        self.letra_notch = bool(_config().get("letra_no_notch", True))   # vale tambem quando mudado por voz
        self._ajustar()
        agora = time.time()
        if agora - self._t_lemb > 5.0:
            self._t_lemb = agora
            self._lembretes()
            self._lembretes_trello()
        if agora - self._t_mem > 150.0 and agora - self.ultima_atividade > 40.0 and self.estado == "ocioso":
            self._t_mem = agora      # ocioso: devolve a memoria que o Jarvis e o Ollama nao estao usando
            try:
                import jarvis_paineis
                threading.Thread(target=jarvis_paineis.aparar_memoria, daemon=True).start()
            except Exception:  # noqa: BLE001
                pass
        if agora - getattr(self, "_t_tc", 0.0) > 0.6:
            self._t_tc = agora       # jogo/video em tela cheia: a ilha some (config "ilha_esconder_tela_cheia": false desliga)
            try:
                import jarvis_barra
                tc = bool(_config().get("ilha_esconder_tela_cheia", True)) and jarvis_barra._tela_cheia_na_frente(
                    self.screen() or QGuiApplication.primaryScreen())
                if tc != getattr(self, "_em_tela_cheia", False):
                    self._em_tela_cheia = tc
                    self.setVisible(not tc)
            except Exception:  # noqa: BLE001
                pass
        if agora - getattr(self, "_t_max", 0.0) > 0.3:
            self._t_max = agora      # janela maximizada na frente: a ilha vira tirinha. Config "ilha_tirinha": false desliga, "sempre" = tambem na area de trabalho
            if _config().get("ilha_tirinha", True) == "sempre":
                self._janela_max = True
            elif _config().get("ilha_tirinha", True):
                import jarvis_barra
                m = jarvis_barra.janela_maximizada_na_frente()
                if m is not None:
                    self._janela_max = m
            else:
                self._janela_max = False
        if agora - getattr(self, "_t_saude", 0.0) > 30.0:
            self._t_saude = agora      # alerta de RAM alta e aviso de limpeza (temporarios, lixeira, cache)
            try:
                import jarvis_paineis
                jarvis_paineis.checar_saude(self, _config())
            except Exception:  # noqa: BLE001
                pass
        if agora - getattr(self, "_t_pesado", 0.0) > 30.0:
            self._t_pesado = agora   # Photoshop/After/Premiere/Blender na frente: libera o Gemma da memoria
            if _config().get("gemma_liberar_apps_pesados", True):
                try:
                    import jarvis_paineis
                    threading.Thread(target=jarvis_paineis.liberar_gemma_se_app_pesado, daemon=True).start()
                except Exception:  # noqa: BLE001
                    pass
        self._capturar_fundo()
        self.update()
        # taxa de quadros adaptativa: fluida so quando ha movimento; em repouso economiza CPU
        aw, ah = self._alvo()
        movendo = (self.expandida or abs(self.larg - aw) > 0.4 or abs(self.alt - ah) > 0.4 or self.aviso or self.avisos
                   or self.estado != "ocioso" or agora < self.check_ate or agora < getattr(self, "humor_ate", 0.0) + 0.5)
        ms = 16 if movendo else 100
        if self.timer.interval() != ms:
            self.timer.setInterval(ms)

    # ------------------------------------------------------------ vidro e agenda
    def _capturar_fundo(self) -> None:
        if self.fundo_teste is not None:
            self.fundo = self.fundo_teste
            return
        if not self.captura_ok or not self.vidro_on or time.time() - self.ultima_captura < 8.0:
            return
        # a captura da tela trava ~30 ms: so em repouso (nunca durante a animacao nem com o painel aberto,
        # que e opaco e nao usa o vidro)
        aw, ah = self._alvo()
        if self.expandida or self.aviso or self.avisos or abs(self.alt - ah) > 0.5 or abs(self.larg - aw) > 0.5:
            return
        self.ultima_captura = time.time()
        tela = QGuiApplication.primaryScreen()
        geo = tela.geometry()
        larg = int((max(EXP_W, INICIO_W) + 60) * self.esc_painel)
        alt = int((TOPO + max(EXP_H, INICIO_H) + 12) * self.esc_painel)
        rx = geo.x() + (geo.width() - larg) // 2
        ry = geo.y()
        pm = tela.grabWindow(0, rx, ry, larg, alt)
        if pm.isNull():
            return
        img = pm.toImage().scaled(larg, alt, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.fundo = QPixmap.fromImage(desfocar(img, 10))
        self.fundo_origem = (rx, ry)

    def _lembretes(self) -> None:
        for ev in (self.dados.get("agenda") or []):
            if ev.get("dia_inteiro"):
                continue
            try:
                ini = dt.datetime.fromisoformat(ev["inicio"])
            except (ValueError, KeyError):
                continue
            falta = (ini - dt.datetime.now(ini.tzinfo)).total_seconds() / 60
            chave = (ev.get("titulo"), ev.get("inicio"))
            if 0 < falta <= 10 and chave not in self.alertados:
                self.alertados.add(chave)
                self.empurrar_aviso({"app": "Agenda", "titulo": ev.get("titulo", "Compromisso"),
                                     "texto": f"Começa em {max(1, round(falta))} min", "tipo": "agenda", "dur": 9.0})

    def _lembretes_trello(self) -> None:
        T = self.dados.get("trello") or {}
        for c in T.get("cartoes", []):
            if c.get("concluido"):
                continue                  # cartao ja marcado como feito no Trello: nao avisa "vence em"
            try:
                d = dt.datetime.fromisoformat(c["due"]).astimezone()
            except (ValueError, KeyError):
                continue
            falta = (d - dt.datetime.now().astimezone()).total_seconds() / 60
            chave = ("trello", c.get("id"), c.get("due"))
            if 0 < falta <= 30 and chave not in self.alertados:
                self.alertados.add(chave)
                self.empurrar_aviso({"app": "Trello", "titulo": c.get("nome", "Cartão"),
                                     "texto": f"Vence em {max(1, round(falta))} min", "tipo": "notif", "dur": 9.0})

    # ---------------------------------------------------------------------- mouse
    def enterEvent(self, e):
        if self._humor() == "dormindo":
            self.humor, self.humor_ate = "surpreso", time.time() + 1.0
            _TOQUE_T[0] = time.time()
        self.sobre = True
        self.ultima_atividade = time.time()

    def leaveEvent(self, e):
        self.sobre = False

    # --- arrastar arquivos para a Shelf
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            if not self.arrastando:
                self.arrastando = True
                self.pagina_antes = self.pagina
                self.pagina = 3
            self.ultima_atividade = time.time()

    def dragLeaveEvent(self, e):
        if self.arrastando:
            self.arrastando = False
            if self.pagina == 3 and not self.fixa:
                self.pagina = self.pagina_antes

    def dropEvent(self, e):
        try:
            self._drop(e)
        except Exception as ex:  # noqa: BLE001 - drop nunca derruba o Jarvis
            print("[drop] erro:", ex)
            try:
                _jv().registrar_chat("jarvis", f"Erro ao receber o arquivo: {str(ex)[:120]}", "arquivo")
            except Exception:  # noqa: BLE001
                pass

    def _drop(self, e):
        novos = []
        for u in e.mimeData().urls():
            if u.isLocalFile():
                c = u.toLocalFile()
                novos.append(c)
                if c not in self.shelf:
                    self.shelf.append(c)
        _salvar_shelf(self.shelf)
        if novos:
            try:
                _jv().ARQUIVO_ATUAL[0] = novos[-1]       # o Jarvis agora conversa sobre este arquivo
                nome = os.path.basename(novos[-1])
                self.empurrar_aviso({"app": "Arquivo", "titulo": nome[:40],
                                     "texto": 'Fala: "converte pra PDF", "converte pra PNG", "comprime esse arquivo" ou "resume esse arquivo".',
                                     "tipo": "resposta", "dur": 7.0})
            except Exception:  # noqa: BLE001
                pass
        self.arrastando = False
        self.pagina = 3
        self.sobre = True
        self.drop_t = time.time()
        self.humor, self.humor_ate = "feliz", self.drop_t + 2.2
        _TOQUE_T[0] = self.drop_t
        e.acceptProposedAction()

    def _arrastar_para_fora(self, caminho: str) -> None:
        drag = QDrag(self)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(caminho)])
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction | Qt.MoveAction)
        self.press = None
        self.sobre = self.rect().contains(self.mapFromGlobal(QCursor.pos()))

    # --- musica e volume
    def _musica_acao(self, nome: str) -> None:
        """Play/pausa/proxima/anterior. No PC usa as teclas de midia do Windows (funcionam com o Spotify do
        computador sem depender da API); se o Spotify do PC nao estiver aberto, cai na API web."""
        m = self.dados.get("musica")

        def tecla_midia() -> bool:
            if sys.platform != "win32":
                return False
            try:
                import jarvis_midia
                if jarvis_midia.atual() is not None:      # qualquer app tocando (YouTube, Spotify, VLC...)
                    return jarvis_midia.tecla(nome)
            except Exception:  # noqa: BLE001
                pass
            try:
                import subprocess
                out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Spotify.exe", "/NH"], capture_output=True,
                                     text=True, creationflags=0x08000000, timeout=4).stdout
                if "spotify.exe" not in out.lower():
                    return False
                vk = {"toggle": 0xB3, "next": 0xB0, "prev": 0xB1}[nome]
                u = ctypes.windll.user32
                u.keybd_event(vk, 0, 1, 0)
                u.keybd_event(vk, 0, 1 | 2, 0)
                return True
            except Exception as e:  # noqa: BLE001
                _log_musica(f"tecla de midia falhou: {e}")
                return False

        def rodar():
            if tecla_midia():
                return
            try:
                sp = _jv()._spotify_cliente()
                if sp is None:
                    _log_musica("spotify sem login (API)")
                    return
                if nome == "next":
                    sp.next_track()
                elif nome == "prev":
                    sp.previous_track()
                elif nome == "toggle":
                    sp.pause_playback() if (m and m.get("tocando")) else sp.start_playback()
            except Exception as e:  # noqa: BLE001
                _log_musica(f"API do Spotify recusou {nome}: {str(e)[:160]}")
        if nome == "toggle" and m:
            m["pos_ms"], m["quando"] = self._pos_ms(), time.time()
            m["tocando"] = not m.get("tocando", True)
        threading.Thread(target=rodar, daemon=True).start()

    def _enviar_volume(self, pct: int) -> None:
        def rodar():
            try:
                sp = _jv()._spotify_cliente()
                if sp is not None:
                    sp.volume(int(pct))
            except Exception:  # noqa: BLE001
                pass
        self.vol_envio = time.time()
        threading.Thread(target=rodar, daemon=True).start()

    def _volume_x(self, x: float, final: bool = False) -> None:
        r = self.vol_rect
        if r is None:
            return
        pct = max(0.0, min(100.0, (x - r.left()) / max(1.0, r.width()) * 100.0))
        self.vol_local, self.vol_t = pct, time.time()
        if final or time.time() - self.vol_envio > 0.3:
            self._enviar_volume(round(pct))

    # --- ajustes
    def _set_escala(self, v):
        self.esc = float(v)
        _salvar_config("escala", float(v))

    def abrir_central(self, pagina: str = "inicio") -> None:
        """Abre a Central do Jarvis (janela propria de configuracoes, no estilo da ilha)."""
        try:
            import jarvis_central
            if getattr(self, "_central", None) is None:
                self._central = jarvis_central.Central(self)
            self._central.mostrar(pagina)
        except Exception as e:  # noqa: BLE001
            print("Central:", e)
            self.pagina = 10

    def _topo_padrao(self) -> float:
        return 0.0 if getattr(self, "estilo", "notch") == "notch" else float(TOPO)

    def _set_estilo(self, v):
        self.estilo = v
        self.topo = self._topo_padrao() if _config().get("ilha_topo") is None else float(_config().get("ilha_topo"))
        _salvar_config("estilo_ilha", v)

    def _cor_fundo(self) -> QColor:
        """Fundo do painel/avisos: quase preto; config tema_claro troca para claro. Padrao escuro."""
        if _config().get("tema_claro"):
            return QColor(242, 244, 248, 252)
        b = int(max(0.0, min(100.0, self.brilho)) * 0.55)
        return QColor(8 + b, 8 + b, 10 + b, 252)

    def _set_mascote(self, v):
        _salvar_config("mascote", {**(_config().get("mascote") or {}), "estilo": v, "v2": True})

    def _set_cor_robo(self, hexa):
        m = dict(_config().get("mascote") or {})
        if hexa:
            m["cor"] = hexa
        else:
            m.pop("cor", None)
        _salvar_config("mascote", m)
        self._refazer_icone()
        self._repintar_barra()

    def _repintar_barra(self) -> None:
        """A barra de tarefas pega a cor do robo na hora (sem esperar o proximo ciclo de desenho)."""
        b = getattr(self, "barra", None)
        if b is not None:
            try:
                b.update()
                for nome in ("_pop_menu", "_pop_bandeja", "_pop_sis", "_pop_ctl", "_pop_vol"):
                    w = getattr(b, nome, None)
                    if w is not None:
                        w.update()
            except Exception:  # noqa: BLE001
                pass

    def _set_acessorio(self, v):
        _salvar_config("mascote", {**(_config().get("mascote") or {}), "acessorio": v})

    def _reacao(self, nome):
        self.humor, self.humor_ate = nome, time.time() + 2.6
        _TOQUE_T[0] = time.time()

    def _set_minimo(self, v):
        self.minimo = bool(v)
        _salvar_config("notch_minimo", bool(v))

    def _set_letra(self, v):
        self.letra_notch = bool(v)
        _salvar_config("letra_no_notch", bool(v))

    def _set_sutil(self, v):
        self.sutil = bool(v)
        _salvar_config("ilha_sutil", bool(v))

    def _set_tom(self, v):
        try:
            _jv().definir_tom(v)
        except Exception:  # noqa: BLE001
            _salvar_config("tom", v)

    def _set_sarcasmo(self, v):
        try:
            _jv().definir_sarcasmo(v)
        except Exception:  # noqa: BLE001
            _salvar_config("sarcasmo", v)

    def _set_ditado(self, v):
        _salvar_config("ditado", bool(v))

    def _set_atualizar(self, v):
        _salvar_config("atualizar_sozinho", bool(v))

    def _set_barra(self, v):
        """Liga/desliga a barra de baixo na hora."""
        _salvar_config("barra_tarefas", bool(v))
        try:
            import jarvis_barra
            b = getattr(self, "barra", None)
            if v and b is None:
                self.barra = jarvis_barra.iniciar(self, _config, lambda: cor_estado(getattr(self, "estado", "ocioso")), desenhar_mascote)
            elif v and b is not None:
                b.show()
            elif b is not None:
                b.hide()
                jarvis_barra.esconder_barra_windows(False)
                _salvar_config("barra_esconder_windows", False)
        except Exception:  # noqa: BLE001
            pass

    def _set_esconder_windows(self, v):
        _salvar_config("barra_esconder_windows", bool(v))
        try:
            import jarvis_barra
            jarvis_barra.esconder_barra_windows(bool(v) and getattr(self, "barra", None) is not None)
        except Exception:  # noqa: BLE001
            pass

    def _set_vidro(self, v):
        self.vidro_on = bool(v)
        _salvar_config("vidro", bool(v))
        _CFG["t"] = 0.0
        self._aplicar_prints()

    def _set_prints(self, v):
        _salvar_config("esconder_dos_prints", bool(v))
        _CFG["t"] = 0.0
        self._aplicar_prints(bool(v))

    def _trocar_saida(self, id_dispositivo: str) -> None:
        for sd in self.saidas:
            sd["padrao"] = sd["id"] == id_dispositivo
        threading.Thread(target=lambda: _jv().trocar_audio_id(id_dispositivo), daemon=True).start()

    # --- mouse
    def mousePressEvent(self, e):
        self.ultima_atividade = time.time()
        pos = e.position() / self.esc
        if e.button() == Qt.LeftButton and self._na_tirinha():
            self.fixa, self.ultimo_dentro = True, time.time()      # clique na tirinha: abre o painel
            return
        if e.button() == Qt.LeftButton and self.alvo_mudo is not None and self.alvo_mudo.adjusted(-4, -4, 4, 4).contains(pos):
            self._alternar_mudo()
            return
        if e.button() == Qt.LeftButton and self.cc.get("permissoes"):
            print(f"clique {pos.x():.0f},{pos.y():.0f} expandida={self.expandida} botoes="
                  f"{[(round(r.left()), round(r.top()), round(r.width()), round(r.height())) for r, _ in self.alvos_aviso]}", flush=True)
        if e.button() == Qt.LeftButton and not self.expandida:
            for rect, fn in list(self.alvos_aviso):
                if rect.adjusted(-3, -3, 3, 3).contains(pos):
                    fn()
                    return
        if e.button() == Qt.LeftButton and self.expandida:
            for rect, idx in self.abas:
                if rect.contains(pos):
                    self._aba_press = (idx, QPointF(pos))      # clique troca de pagina ao soltar; arrastar reordena
                    self._aba_arr = None
                    return
            for sl in self.sliders_aj:
                if sl[0].adjusted(-8, -10, 8, 10).contains(pos):
                    self._arr_aj = sl
                    self._arrastar_slider_aj(pos.x())
                    return
            vsr = getattr(self, "vol_sis_rect", None)
            if vsr is not None and vsr.adjusted(-8, -10, 8, 10).contains(pos):
                try:
                    import jarvis_paineis
                    jarvis_paineis.definir_volume_sistema((pos.x() - vsr.left()) / max(1.0, vsr.width()) * 100.0)
                except Exception:  # noqa: BLE001
                    pass
                self.update()
                return
            if self.pagina == 0 and self.vol_rect is not None and self.vol_rect.adjusted(-8, -9, 8, 9).contains(pos):
                self.vol_arrasto = True
                self._volume_x(pos.x())
                return
            for rect, fn in self.alvos:
                if rect.contains(pos):
                    fn()
                    return
            for rect, caminho in self.tiles_shelf:
                if rect.contains(pos):
                    self.press = (caminho, e.position())
                    return
        if e.button() == Qt.LeftButton:
            agora = time.time()
            if self.humor == "irritado" and agora < self.humor_ate:
                return                     # esta de mau humor: ignora os toques
            self.toques = [x for x in getattr(self, "toques", []) if agora - x < 3.0] + [agora]
            _TOQUE_T[0] = agora
            if len(self.toques) >= 5:
                self.toques = []
                self.humor, self.humor_ate = "irritado", agora + 3.2
                self.empurrar_aviso({"app": "Jarvis", "titulo": "Muitos toques de uma vez", "texto": "Da um tempo... volto em 3 segundos.",
                                     "tipo": "resposta", "dur": 3.2})
                return
            try:
                if getattr(self, "presenca", None) is not None:
                    self.presenca.carinho(0.8)          # toque no robo = carinho: a rede aprende
            except Exception:  # noqa: BLE001
                pass
            if not self.humor or agora >= self.humor_ate:
                self.humor, self.humor_ate = "surpreso", agora + 0.7
        if e.button() == Qt.LeftButton:
            if self.aviso and not self.expandida:
                if self.aviso.get("tipo") == "notif":
                    _abrir_app(self.aviso)
                self.aviso = None
            elif self.fixa and self.pagina not in (2, 7, 12, 14) and not any(c.hasFocus() for c, _ in self._campos):
                self.fixa = False          # clicar com o painel fixado solta ele
            elif not self.sobre:
                self.fixa = True
                self.ultimo_dentro = time.time()
        elif e.button() == Qt.RightButton and self.expandida and any(r.contains(pos) for r, _ in self.abas):
            idx = next(i for r, i in self.abas if r.contains(pos))
            self._menu_aba(idx, e.globalPosition().toPoint())
        elif e.button() == Qt.RightButton:
            m = QMenu(self)
            v = QAction(f"Jarvis {_versao()}", self)
            v.setEnabled(False)
            m.addAction(v)
            m.addSeparator()
            a = QAction("Desafixar painel" if self.fixa else "Fixar painel aberto", self)
            a.triggered.connect(lambda: (setattr(self, "fixa", not self.fixa), setattr(self, "ultimo_dentro", time.time())))
            m.addAction(a)
            att = QAction("Procurar atualização", self)
            att.triggered.connect(procurar_atualizacao)
            m.addAction(att)
            aj = QAction("Abrir ajustes", self)
            aj.triggered.connect(lambda: (setattr(self, "pagina", 7), setattr(self, "fixa", True), setattr(self, "ultimo_dentro", time.time())))
            m.addAction(aj)
            b = QAction("Sair do Jarvis", self)
            b.triggered.connect(lambda: _sair_limpo())
            m.addAction(b)
            self.menu_aberto = True
            try:
                m.exec(e.globalPosition().toPoint())
            finally:
                self.menu_aberto = False
                self.sobre = self.rect().contains(self.mapFromGlobal(QCursor.pos()))

    def mouseMoveEvent(self, e):
        ap = getattr(self, "_aba_press", None)
        if ap is not None and (e.buttons() & Qt.LeftButton):
            pos = e.position() / self.esc
            if self._aba_arr is None and ap[0] > 0 and (pos - ap[1]).manhattanLength() > 8:
                self._aba_arr = {"idx": ap[0], "pos": QPointF(pos), "alvo": ap[0]}
            if self._aba_arr is not None:
                self._aba_arr["pos"] = QPointF(pos)
                self.ultimo_dentro = time.time()
                self.update()
            return
        if self._arr_aj is not None:
            self._arrastar_slider_aj((e.position() / self.esc).x())
        elif self.vol_arrasto:
            self._volume_x((e.position() / self.esc).x())
        elif self.press and (e.buttons() & Qt.LeftButton):
            if (e.position() - self.press[1]).manhattanLength() > 14:
                caminho = self.press[0]
                self.press = None
                self._arrastar_para_fora(caminho)

    def mouseReleaseEvent(self, e):
        ap = getattr(self, "_aba_press", None)
        if ap is not None:
            self._aba_press = None
            arr, self._aba_arr = getattr(self, "_aba_arr", None), None
            if arr is not None:
                self._soltar_aba(arr)
            elif ap[0] < 0:
                fn = (getattr(_jv(), "ABRIR_CHAT", [None])[0])
                if fn:
                    fn()
            else:
                self.pagina = ap[0]
            self.update()
            return
        if self._arr_aj is not None:
            self._arrastar_slider_aj((e.position() / self.esc).x(), final=True)
        elif self.vol_arrasto:
            self.vol_arrasto = False
            self._volume_x((e.position() / self.esc).x(), final=True)
        elif self.press:
            caminho = self.press[0]
            self.press = None
            try:
                os.startfile(caminho)  # noqa: S606 - abre o arquivo da Shelf (so Windows)
            except Exception:  # noqa: BLE001
                pass

    # --------------------------------------------------------------------- desenho
    def paintEvent(self, ev) -> None:
        try:
            recolhida = self._modo_sutil and not self.expandida and not self._aviso_ativo()
            escala_texto(self.esc_base if recolhida else self.esc, inteira=recolhida)
            self._pintar(ev)
        finally:
            escala_texto(self.esc_base)      # as outras janelas (conversa, alarme) usam a mesma fonte()

    def _pintar(self, ev) -> None:
        t = time.time() - self.t0
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        p.scale(self.esc, self.esc)
        cor = cor_estado(self.estado)
        humor = self._humor()
        if self.mudo:
            cor, humor = QColor(255, 96, 112), "dormindo"
        self.alvo_mudo = None
        letra = self._texto_letra()
        r = QRectF(MARGEM, MARGEM, self.larg, self.alt)
        raio = r.height() / 2 if r.height() < 70 else 30.0
        self.alvos_aviso = []
        av = None if self.expandida else self._aviso_ativo()
        if av:
            raio = min(raio, 28.0)
        sutil = self._modo_sutil and not av and not self.expandida
        rapida = getattr(self, "rapida", False)
        if rapida:
            av = None
            sutil = False
        escuta = rapida or (self.estado == "ouvindo" and not self._ditando() and not self.expandida and not av)
        if escuta:
            sutil = False
        # Inicio: painel compacto em cima e barra flutuante separada embaixo (respiro transparente)
        inicio = self.expandida and self.alt > COMPACTO_H + 20 and not rapida and not escuta   # todas as paginas: barra flutuante separada
        painel_r = QRectF(r.left(), r.top(), r.width(), self._inicio_painel_h(r)) if inicio else r
        if inicio:
            raio = 30.0
        if not sutil and not escuta:
            self._sombra(p, painel_r, raio)
        caminho = self._forma(painel_r, raio)
        R = caminho.boundingRect()
        p.save()
        p.setClipPath(caminho)
        if sutil or av or self.expandida or escuta:
            p.fillRect(R, self._cor_fundo())      # painel quase preto, cartoes chapados por cima
        else:
            self._vidro(p, R)
        if letra:
            p.fillRect(R, com_alfa(self.cor_capa, 0.42))
        if av and av.get("tipo") == "claude_perm":
            p.fillRect(R, QColor(255, 176, 64, 56))
        elif av and av.get("tipo") == "claude_fim":
            p.fillRect(R, QColor(61, 220, 151, 46))
        p.restore()
        p.save()
        if self.estilo == "notch":
            p.setClipRect(QRectF(r.left() - 30, r.top() + 1.0, r.width() + 60, r.height() + 40))
        if escuta:
            p.setBrush(Qt.NoBrush)                  # contorno fino lilas com brilho suave (modelo do Kobi)
            for larg, alfa in ((5.0, 0.10), (2.4, 0.22), (1.1, 0.75)):
                p.setPen(QPen(com_alfa(LAVANDA, alfa), larg))
                p.drawPath(caminho)
        elif sutil or av or self.expandida:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(_clinha(34 if _claro() else 22), 1.0))
            p.drawPath(caminho)
        else:
            self._borda(p, caminho, r, raio)
        p.restore()
        dt_cmd = time.time() - getattr(self, "_t_cmd", 0.0)
        if 0.0 <= dt_cmd < 0.9 and not self.expandida:
            self._brilho_comando(p, caminho, R, dt_cmd)

        if rapida:
            self._desenhar_rapida(p, r, t, humor)
            p.end()
            return
        if escuta:
            self._desenhar_escuta(p, r, cor, t, humor)
            p.end()
            return
        if sutil and r.height() < SUTIL_H - 1:      # virando (ou saindo da) tirinha: o conteudo some junto com a altura
            f = (r.height() - 16.0) / (SUTIL_H - 16.0)
            if f > 0:
                p.setClipPath(caminho)
                p.setOpacity(f)
                self._desenhar_sutil(p, r, cor, t, humor)
            p.end()
            return
        if sutil:
            self._desenhar_sutil(p, r, cor, t, humor)
            p.end()
            return
        if self.estilo == "linha" and r.height() < 12:
            p.setPen(Qt.NoPen)
            p.setBrush(com_alfa(cor, 0.9))
            p.drawRoundedRect(QRectF(r.center().x() - 24, r.center().y() - 1.5, 48, 3), 1.5, 1.5)
            p.end()
            return
        if r.height() < 34:
            desenhar_olhos_mini(p, r.center().x(), r.center().y(), r.height(), self.estado, t, cor,
                                self._olhar(r.center().x(), r.center().y()), humor)
            p.end()
            return
        if av:
            self._aviso(p, r, av, cor, t, humor)
        elif self.expandida and self.alt > COMPACTO_H + 20:
            pass                                   # painel aberto: o cabecalho e desenhado dentro do proprio painel
        else:
            cy = r.top() + COMPACTO_H / 2
            desenhar_mascote(p, r.left() + 28, cy + 1, 34, self.estado, t, cor,
                             self._olhar(MARGEM + 28, MARGEM + COMPACTO_H / 2), humor)
            texto = letra or (self.texto if self.estado == "falando" else ROTULOS.get(self.estado, ""))
            if self.mudo and not letra:
                texto = "Mudo"
            x_txt = 66 if letra else 54
            if time.time() < self.check_ate and not letra:
                f = min(1.0, (self.check_ate - time.time()) / 0.25)
                p.setOpacity(f)
                verde = QColor(96, 220, 140)
                p.setPen(Qt.NoPen)
                p.setBrush(com_alfa(verde, 0.22))
                p.drawEllipse(QPointF(r.left() + 62, cy), 9.5, 9.5)
                p.setPen(QPen(verde, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawLine(QPointF(r.left() + 57.5, cy + 0.5), QPointF(r.left() + 60.8, cy + 3.6))
                p.drawLine(QPointF(r.left() + 60.8, cy + 3.6), QPointF(r.left() + 66.5, cy - 3.4))
                p.setOpacity(1.0)
                texto, x_txt = self.check_txt, 78
            if letra:
                desenhar_icone(p, "letra", r.left() + 60, cy, 5.5, _ctxt())
            p.setPen(_ctxt())
            p.setFont(fonte(10, QFont.DemiBold if self.estado == "ocioso" and not letra else QFont.Normal))
            larg_txt = r.width() - x_txt - (22 if letra else 70)
            p.drawText(QRectF(r.left() + x_txt, r.top(), larg_txt, COMPACTO_H), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(texto, Qt.ElideRight, int(larg_txt)))
            if self.expandida:
                p.setPen(_ctxt3())
                p.setFont(fonte(8.5, QFont.DemiBold))
                p.drawText(QRectF(r.right() - 236, r.top(), 180, COMPACTO_H), Qt.AlignVCenter | Qt.AlignRight, PAGINAS[self.pagina][1])
                if self.estado == "ocioso" and not letra and r.width() > 500 and time.time() >= self.check_ate and not self.mudo:
                    nv = self._nivel()
                    bx = QRectF(r.left() + x_txt + 62, cy - 7, 74, 14)
                    p.setPen(Qt.NoPen)
                    p.setBrush(_clinha(22))
                    p.drawRoundedRect(bx, 7, 7)
                    p.setBrush(_ac(150))
                    p.drawRoundedRect(QRectF(bx.left(), bx.top(), max(14.0, bx.width() * max(0.0, min(1.0, nv["frac"]))), bx.height()), 7, 7)
                    p.setPen(_ctxt())
                    p.setFont(fonte(7.5, QFont.DemiBold))
                    p.drawText(bx, Qt.AlignCenter, f"Nv {nv['nivel']}")
            elif self.estado == "ocioso" and self._timers():
                self._chip_timer(p, r, cy)
            elif self.estado == "ocioso" and self._foco_ativo():
                self._chip_foco(p, r, cy, direita=True)
            elif not letra and not self.mudo and self.estado == "ocioso" and self._bt_chips():
                self._chips_bt(p, r, cy)
            elif not letra and not self.mudo:
                self._ondas(p, r.right() - 46, cy, cor, t)
            if self.expandida or self.mudo:
                self._botao_mudo(p, r.right() - 26, cy)
        if self.expandida and self.alt > COMPACTO_H + 20:
            f_alt = max(0.0, min(1.0, (self.alt - COMPACTO_H - 20) / 60))
            # motion v2: o conteudo entra com fade 0,18 s depois de a ilha comecar a crescer e sobe 8 px (0,35 s)
            f_t = max(0.0, min(1.0, (time.time() - getattr(self, "_t_exp", 0.0) - 0.18) / 0.35))
            e = 1.0 - (1.0 - f_t) ** 3
            p.save()
            p.setOpacity(min(f_alt, e))
            if e < 1.0:
                p.translate(0, 8.0 * (1.0 - e))
            self._painel(p, r, t)
            p.restore()
        p.end()

    def _desenhar_escuta(self, p, r, cor, t, humor) -> None:
        """Barra de escuta (modelo do Kobi): mascote | ponto vermelho + "Fale..." | 5 pontinhos lilas | X, expandir, fechar."""
        cy = r.top() + r.height() / 2
        desenhar_robo_jarvis(p, r.left() + 24, cy, 26, t, self._olhar(MARGEM + 24, MARGEM + r.height() / 2), "ouvindo", humor,
                                 cor_estado("ocioso"))
        pulso = 0.7 + 0.3 * math.sin(t * 6)
        vermelho = QColor(255, 72, 88)
        p.setPen(Qt.NoPen)
        p.setBrush(com_alfa(vermelho, 0.28 * pulso))
        p.drawEllipse(QPointF(r.left() + 46, cy), 5.6, 5.6)
        p.setBrush(vermelho)
        p.drawEllipse(QPointF(r.left() + 46, cy), 3.2, 3.2)
        p.setPen(_ctxt3())
        p.setFont(fonte(9, QFont.DemiBold))
        p.drawText(QRectF(r.left() + 58, r.top(), 90, r.height()), Qt.AlignVCenter | Qt.AlignLeft, "Fale...")
        try:
            alvo = float(_jv().NIVEL_MIC[0])
        except Exception:  # noqa: BLE001
            alvo = 0.0
        self._nv_mic = getattr(self, "_nv_mic", 0.0) + (alvo - getattr(self, "_nv_mic", 0.0)) * 0.4
        nv = max(0.0, min(1.0, self._nv_mic))
        # 5 pontinhos lilas: parados sao bolinhas; com a sua voz viram barrinhas que pulam
        x0 = r.right() - 122
        p.setPen(Qt.NoPen)
        _lav = QColor(118, 86, 224) if _claro() else LAVANDA
        p.setBrush(_lav if nv > 0.04 else com_alfa(_lav, 0.75))
        for i in range(5):
            vari = 0.5 + 0.5 * abs(math.sin(t * 9 + i * 1.3))
            hh = 3.2 + 12 * nv * vari
            p.drawRoundedRect(QRectF(x0 + i * 5.6, cy - hh / 2, 3.2, hh), 1.6, 1.6)
        # X (cancelar), expandir (abre a conversa) e fechar
        botoes = ((r.right() - 70, "x", self._cancelar_escuta), (r.right() - 46, "exp", self._expandir_escuta),
                  (r.right() - 22, "fechar", self._cancelar_escuta))
        for cx, nome, fn in botoes:
            rb = QRectF(cx - 9.5, cy - 9.5, 19, 19)
            p.setPen(Qt.NoPen)
            p.setBrush(_clinha(24))
            p.drawEllipse(rb)
            c = rb.center()
            if nome == "x":
                p.setPen(QPen(_ctxt2(), 1.6, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(c.x() - 3.3, c.y() - 3.3), QPointF(c.x() + 3.3, c.y() + 3.3))
                p.drawLine(QPointF(c.x() - 3.3, c.y() + 3.3), QPointF(c.x() + 3.3, c.y() - 3.3))
            elif nome == "fechar":
                p.setPen(QPen(_ctxt2(), 1.2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(c.x() - 2.3, c.y() - 2.3), QPointF(c.x() + 2.3, c.y() + 2.3))
                p.drawLine(QPointF(c.x() - 2.3, c.y() + 2.3), QPointF(c.x() + 2.3, c.y() - 2.3))
            else:
                p.setPen(QPen(_ctxt2(), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawLine(QPointF(c.x() - 3.0, c.y() + 3.0), QPointF(c.x() + 3.0, c.y() - 3.0))
                p.drawPolyline([QPointF(c.x() + 0.6, c.y() - 3.0), QPointF(c.x() + 3.0, c.y() - 3.0), QPointF(c.x() + 3.0, c.y() - 0.6)])
                p.drawPolyline([QPointF(c.x() - 0.6, c.y() + 3.0), QPointF(c.x() - 3.0, c.y() + 3.0), QPointF(c.x() - 3.0, c.y() + 0.6)])
            self.alvos_aviso.append((rb, fn))

    def _cancelar_escuta(self) -> None:
        try:
            _jv().cancelar_escuta()
        except Exception:  # noqa: BLE001
            pass
        self.mudar_estado("ocioso", "")

    def _expandir_escuta(self) -> None:
        self.pagina = 12                       # Conversa
        self.fixa = True
        self.ultimo_dentro = time.time()
        self.update()

    def _capa_mini(self, lado: int) -> QPixmap:
        """Capa recortada no centro e reduzida uma vez so, com suavizacao e na densidade da tela (fica nitida)."""
        dpr = max(1.0, float(self.devicePixelRatioF()))
        chave = (id(self.capa), lado, dpr)
        c = getattr(self, "_capa_mini_cache", None)
        if c and c[0] == chave:
            return c[1]
        px = max(1, int(round(lado * dpr)))
        quad = self.capa.copy(_recorte_quadrado(self.capa).toRect())
        pm = quad.scaled(px, px, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        self._capa_mini_cache = (chave, pm)
        return pm

    def _desenhar_sutil(self, p, r, cor, t, humor) -> None:
        cy = r.top() + SUTIL_H / 2 - 0.5
        desenhar_robo_jarvis(p, r.left() + 21, cy, 22, t, self._olhar(MARGEM + 21, MARGEM + SUTIL_H / 2),
                                 self.estado, humor)
        letra = self._texto_letra()
        if self.estado != "ocioso" or letra:
            ativo = self.estado != "ocioso"
            c = cor if ativo else _caviso(QColor(61, 220, 151))
            pulso = 0.75 + 0.25 * math.sin(t * 6)
            p.setPen(Qt.NoPen)
            p.setBrush(com_alfa(c, 0.28 * pulso))
            p.drawEllipse(QPointF(r.left() + 40, cy), 5.6, 5.6)
            p.setBrush(c)
            p.drawEllipse(QPointF(r.left() + 40, cy), 2.8, 2.8)
            for i in range(4):   # ondas na cor do estado
                if self.estado == "ouvindo":
                    a = 0.3 + 0.7 * abs(math.sin(t * 6 + i * 1.7) * math.sin(t * 2.3 + i))
                elif self.estado == "falando":
                    a = 0.25 + 0.75 * abs(math.sin(t * 9 + i * 0.9))
                elif self.estado == "pensando":
                    a = 0.2 + 0.6 * max(0, math.sin(t * 5 - i * 0.8))
                else:
                    a = 0.4 + 0.6 * abs(math.sin(t * 5.5 + i * 1.5))
                hh = 3 + 12 * a
                p.setBrush(c)
                p.drawRoundedRect(QRectF(r.left() + SUTIL_X + i * 5, cy - hh / 2, 3, hh), 1.5, 1.5)
            rot = {"ouvindo": "Ditando", "pensando": "Transcrevendo"} if self._ditando() else {"ouvindo": "Ouvindo", "pensando": "Pensando"}
            txt = rot.get(self.estado) or (self.texto if self.estado == "falando" else letra) or ""
            p.setPen(_ctxt() if ativo else _ctxt2())
            p.setFont(fonte(9.5, QFont.DemiBold))
            fm = QFontMetrics(p.font())
            x_txt = SUTIL_X + 4 * 5 + 8
            larg = r.width() - x_txt - SUTIL_FIM
            p.drawText(QRectF(r.left() + x_txt, r.top(), larg, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(str(txt), Qt.ElideRight, int(larg)))
            return
        if self.mudo:
            self._icone_mic(p, r.left() + 50, cy, 10.0, _ctxt(), True)
            p.setPen(_ctxt2())
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(r.left() + 60, r.top(), 46 * _ESC_TXT[0], r.height()), Qt.AlignVCenter | Qt.AlignLeft, "Mudo")
            return
        if self._timers():
            self._chip_timer(p, r, cy)
            return
        if self._foco_ativo():
            self._chip_foco(p, r, cy)
            return
        mus = self.dados.get("musica")
        if mus and mus.get("tocando") and mus.get("titulo"):
            # modelo do Kobi: ponto | mini capa | equalizador | Titulo (negrito)  artista (cinza)
            verde = _caviso(QColor(61, 220, 151))
            p.setPen(Qt.NoPen)
            p.setBrush(com_alfa(CIANO, 0.20))
            p.drawEllipse(QPointF(r.left() + 40, cy), 5.0, 5.0)
            p.setBrush(CIANO)
            p.drawEllipse(QPointF(r.left() + 40, cy), 2.6, 2.6)
            x_eq = r.left() + SUTIL_X
            if self.capa is not None and not self.capa.isNull():      # mini capa do album
                lado = 22.0
                ret = QRectF(x_eq, cy - lado / 2, lado, lado)
                caminho = QPainterPath()
                caminho.addRoundedRect(ret, 5, 5)
                p.save()
                p.setClipPath(caminho)
                p.drawPixmap(ret, self._capa_mini(int(lado)), QRectF())
                p.restore()
                p.setPen(QPen(_clinha(28), 1))          # filete claro: a capa nao some no preto
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(ret.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
                p.setPen(Qt.NoPen)
                x_eq = ret.right() + 8
            p.setBrush(verde)
            for i, base in enumerate((0.5, 1.0, 0.7)):   # barrinhas de equalizador
                a = base * (0.55 + 0.45 * abs(math.sin(t * 5.5 + i * 1.6)))
                hh = 3 + 12 * a
                p.drawRoundedRect(QRectF(x_eq + i * 5, cy - hh / 2, 3, hh), 1.5, 1.5)
            x_txt = r.left() + self._x_titulo_musica()
            larg = r.right() - SUTIL_FIM - x_txt
            tit, art = self._musica_linha(mus)
            p.setFont(fonte(9.5, QFont.Bold))
            fm = QFontMetrics(p.font())
            tit = fm.elidedText(tit, Qt.ElideRight, int(larg))
            p.setPen(_ctxt())
            p.drawText(QRectF(x_txt, r.top(), larg, r.height()), Qt.AlignVCenter | Qt.AlignLeft, tit)
            sobra = larg - fm.horizontalAdvance(tit) - 8
            if art and sobra > 24:
                p.setFont(fonte(9))
                p.setPen(_ctxt3())
                p.drawText(QRectF(x_txt + larg - sobra, r.top(), sobra, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                           QFontMetrics(p.font()).elidedText(art, Qt.ElideRight, int(sobra)))
            return
        if self._bt_chips():
            self._chips_bt(p, r, cy)
            return
        p.setPen(Qt.NoPen)
        p.setBrush(com_alfa(CIANO, 0.20))
        p.drawEllipse(QPointF(r.left() + 33, cy), 4.0, 4.0)
        p.setBrush(CIANO)
        p.drawEllipse(QPointF(r.left() + 33, cy), 2.1, 2.1)
        hora, data, agua = self._repouso_itens()
        p.setPen(_ctxt())
        p.setFont(fonte(_HORA_PT, QFont.Normal))
        x = r.left() + SUTIL_X + 4
        p.drawText(QRectF(x, r.top(), 80, r.height()), Qt.AlignVCenter | Qt.AlignLeft, hora)
        x += QFontMetrics(p.font()).horizontalAdvance(hora)
        p.setFont(fonte(9))
        fm = QFontMetrics(p.font())
        if data:
            x += 10
            p.setPen(QPen(_clinha(60), 1))
            p.drawLine(QPointF(x, cy - 8), QPointF(x, cy + 8))
            x += 10
            partes = [q.strip() for q in data.replace(",", " ").split() if q.strip()]
            linha1 = partes[0] if partes else ""
            linha2 = " ".join(partes[1:])
            p.setPen(_ctxt2())
            p.setFont(fonte(_DATA_PT))
            fm = QFontMetrics(p.font())
            larg_d = max(fm.horizontalAdvance(linha1), fm.horizontalAdvance(linha2)) + 4
            alt_l = 11.0 * _ESC_TXT[0]                  # a entrelinha cresce junto com a letra
            p.drawText(QRectF(x, cy - alt_l, larg_d, alt_l), Qt.AlignVCenter | Qt.AlignLeft, linha1)
            p.drawText(QRectF(x, cy, larg_d, alt_l), Qt.AlignVCenter | Qt.AlignLeft, linha2)
            x += larg_d
        if agua:
            x += 14
            azul = QColor(88, 190, 255)
            gota = QPainterPath()                       # gotinha d'agua
            gota.moveTo(x + 4, cy - 6)
            gota.cubicTo(x + 9, cy - 1, x + 8.5, cy + 5, x + 4, cy + 5)
            gota.cubicTo(x - 0.5, cy + 5, x - 1, cy - 1, x + 4, cy - 6)
            p.setPen(Qt.NoPen)
            p.setBrush(azul)
            p.drawPath(gota)
            x += 12
            p.setPen(_caviso(QColor(88, 160, 230)))
            p.drawText(QRectF(x, r.top(), fm.horizontalAdvance(agua) + 4, r.height()), Qt.AlignVCenter | Qt.AlignLeft, agua)

    def _forma(self, r, raio):
        c = QPainterPath()
        if self.estilo == "notch":
            rb = min(raio, r.height() / 2, 26.0)
            e = min(11.0, r.height() * 0.32)   # as "orelhas": curva que liga o notch a borda da tela
            c.moveTo(r.left() - e, r.top() - 1)
            c.lineTo(r.right() + e, r.top() - 1)
            c.lineTo(r.right() + e, r.top())
            c.arcTo(QRectF(r.right(), r.top(), 2 * e, 2 * e), 90, 90)
            c.lineTo(r.right(), r.bottom() - rb)
            c.arcTo(QRectF(r.right() - 2 * rb, r.bottom() - 2 * rb, 2 * rb, 2 * rb), 0, -90)
            c.lineTo(r.left() + rb, r.bottom())
            c.arcTo(QRectF(r.left(), r.bottom() - 2 * rb, 2 * rb, 2 * rb), 270, -90)
            c.lineTo(r.left(), r.top() + e)
            c.arcTo(QRectF(r.left() - 2 * e, r.top(), 2 * e, 2 * e), 0, 90)
            c.closeSubpath()
        else:
            c.addRoundedRect(r, raio, raio)
        return c

    def _olhar(self, cx_local, cy_local):
        if self.olhar_teste is not None:
            return self.olhar_teste
        pos = QCursor.pos()
        dx = (pos.x() - (self.x() + cx_local * self.esc)) / 500.0
        dy = (pos.y() - (self.y() + cy_local * self.esc)) / 300.0
        return (max(-1.0, min(1.0, dx)), max(-1.0, min(1.0, dy)))

    def _sombra(self, p, r, raio):
        w, h = int(r.width() + 2 * MARGEM), int(r.height() + 2 * MARGEM)
        # tamanho arredondado em degraus de 24 px: durante a animacao a sombra e esticada em vez de refeita a cada quadro
        qw, qh = ((w + 23) // 24) * 24, ((h + 23) // 24) * 24
        chave = (qw, qh, int(raio) // 4)
        if self._cache_sombra[0] == chave and self._cache_sombra[1] is not None:
            p.drawImage(QRectF(0, 0, w, h), self._cache_sombra[1])
            return
        rq = QRectF(r.left(), r.top(), qw - 2 * MARGEM, qh - 2 * MARGEM)
        r, w, h = rq, qw, qh
        peq = QImage(max(1, w // 4), max(1, h // 4), QImage.Format_ARGB32_Premultiplied)
        peq.fill(Qt.transparent)
        q = QPainter(peq)
        q.setRenderHint(QPainter.Antialiasing)
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(0, 0, 0, 150))
        q.drawRoundedRect(QRectF(MARGEM / 4, (MARGEM + 7) / 4, r.width() / 4, r.height() / 4), raio / 4, raio / 4)
        q.end()
        grande = peq.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self._cache_sombra = (chave, grande)
        p.drawImage(QRectF(0, 0, int(rq.width() + 2 * MARGEM), int(rq.height() + 2 * MARGEM)), grande)

    def _vidro(self, p, R):
        if self.vidro_on and self.fundo is not None and (self.captura_ok or self.fundo_teste is not None):
            if self.fundo_teste is None:
                ox = self.x() + R.left() * self.esc - self.fundo_origem[0]
                oy = self.y() + R.top() * self.esc - self.fundo_origem[1]
            else:
                ox = (self.fundo.width() - R.width() * self.esc) / 2
                oy = (self.topo + R.top() - MARGEM) * self.esc
            p.drawPixmap(R, self.fundo, QRectF(ox, oy, R.width() * self.esc, R.height() * self.esc))
            p.fillRect(R, QColor(242, 244, 248, 225) if _claro() else QColor(8, 9, 14, 215 if self.estilo == "notch" else 120))
        else:
            g = QLinearGradient(0, R.top(), 0, R.bottom())
            if _claro():
                g.setColorAt(0, QColor(252, 253, 255, 252))
                g.setColorAt(1, QColor(236, 239, 245, 252))
            else:
                g.setColorAt(0, QColor(34, 38, 56, 238))
                g.setColorAt(1, QColor(14, 16, 26, 242))
            p.fillRect(R, QBrush(g))
        if self.brilho > 0:
            p.fillRect(R, QColor(255, 255, 255, int(self.brilho * 0.5)))
        brilho = QLinearGradient(0, R.top(), 0, R.bottom())
        brilho.setColorAt(0, QColor(255, 255, 255, 18 if self.estilo == "notch" else 46))
        brilho.setColorAt(0.5, QColor(255, 255, 255, 10))
        brilho.setColorAt(1, QColor(255, 255, 255, 18))
        p.fillRect(R, QBrush(brilho))

    def _borda(self, p, caminho, r, raio):
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        if _claro():
            g.setColorAt(0, QColor(12, 16, 24, 70))
            g.setColorAt(0.5, QColor(12, 16, 24, 26))
        else:
            g.setColorAt(0, QColor(255, 255, 255, 120))
            g.setColorAt(0.5, QColor(255, 255, 255, 28))
        g.setColorAt(1, QColor(255, 255, 255, 70))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QBrush(g), 1.1))
        p.drawPath(caminho)
        if self.estilo != "notch":
            p.setPen(QPen(QColor(255, 255, 255, 55), 1))
            p.drawLine(QPointF(r.left() + raio * 0.9, r.top() + 1.6), QPointF(r.right() - raio * 0.9, r.top() + 1.6))

    def _bt_chips(self):
        """Dispositivos Bluetooth conectados que informam bateria (mostrados na ilha fechada)."""
        try:
            lista = [d for d in (self.dados.get("bluetooth") or []) if d.get("conectado") and d.get("bateria") is not None]
        except Exception:  # noqa: BLE001
            return []
        return sorted(lista, key=lambda d: (d.get("tipo") != "controle", d["nome"]))[:3]

    def _chips_bt(self, p, r, cy):
        itens = self._bt_chips()
        fm = QFontMetrics(fonte(8.5, QFont.DemiBold))
        x = r.right() - 16
        for d in reversed(itens):
            bat = d["bateria"]
            txt = d.get("bat_txt") or f"{bat}%"
            w = 14 + fm.horizontalAdvance(txt) + 14
            x -= w
            baixa = bat <= 20
            cor = _caviso(QColor(255, 180, 84)) if baixa else _ctxt()
            desenhar_icone_bt(p, d.get("tipo", "bluetooth"), x + 7, cy, 5.2, _caviso(QColor(255, 180, 84)) if baixa else QColor(190, 198, 218))
            p.setPen(cor)
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(x + 16, r.top(), w - 14, r.height()), Qt.AlignVCenter | Qt.AlignLeft, txt)

    def _chip_timer(self, p, r, cy):
        tm = min(self._timers(), key=lambda x: x["fim"])
        falta = max(0, tm["fim"] - time.time())
        h, resto = divmod(int(falta), 3600)
        m, s_ = divmod(resto, 60)
        txt = f"{h}:{m:02d}:{s_:02d}" if h else f"{m:02d}:{s_:02d}"
        cor = _caviso(QColor(255, 196, 92))
        cx = r.right() - 20 - QFontMetrics(fonte(9.5, QFont.DemiBold)).horizontalAdvance(txt) - 16
        # anel de progresso
        frac = max(0.0, min(1.0, falta / max(1, tm["dur"])))
        anel = QRectF(cx - 9, cy - 9, 18, 18)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(_clinha(40), 2))
        p.drawEllipse(anel)
        p.setPen(QPen(cor, 2, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(anel, 90 * 16, int(-360 * 16 * frac))
        p.setPen(cor)
        p.setFont(fonte(9.5, QFont.DemiBold))
        p.drawText(QRectF(cx + 14, r.top(), 80, r.height()), Qt.AlignVCenter | Qt.AlignLeft, txt)

    def _chip_foco(self, p, r, cy, direita=False):
        """Pomodoro recolhido: Foco/Pausa | 4 bolinhas do ciclo (o bloco atual pulsa) | anel do tempo | 12:34."""
        f = self._foco_ativo()
        falta = f["restante"]
        m, s_ = divmod(int(falta), 60)
        txt = f"{m:02d}:{s_:02d}"
        em_foco = f["fase"] == "foco"
        cor = _ac() if em_foco else _caviso(QColor(61, 220, 151))
        t = time.time()
        x = r.left() + SUTIL_X
        rot = "Foco" if em_foco else "Pausa"
        p.setPen(cor)
        p.setFont(fonte(9, QFont.DemiBold))
        w_rot = QFontMetrics(p.font()).horizontalAdvance(rot)
        if direita:                                      # ilha compacta: o chip fica encostado na direita
            x = r.right() - 20 - (w_rot + 10 + 4 * 8 + 6 + 16 + 8 + QFontMetrics(fonte(9.5, QFont.DemiBold)).horizontalAdvance(txt))
        p.drawText(QRectF(x, r.top(), w_rot + 4, r.height()), Qt.AlignVCenter | Qt.AlignLeft, rot)
        x += w_rot + 10
        feitos = int(f.get("blocos", 0) or 0) % 4        # blocos ja concluidos neste ciclo de 4
        atual = feitos if em_foco else (feitos - 1) % 4  # na pausa, o ultimo bloco feito
        if not em_foco and feitos == 0:
            feitos = 4                                   # pausa longa: o ciclo inteiro esta cheio
        p.setPen(Qt.NoPen)
        for k in range(4):
            cx_ = x + 3 + k * 8
            if em_foco and k == atual:
                pul = 0.55 + 0.45 * math.sin(t * 4)
                p.setBrush(com_alfa(cor, 0.35 + 0.5 * pul))
                p.drawEllipse(QPointF(cx_, cy), 3.0, 3.0)
            elif k < feitos:
                p.setBrush(cor)
                p.drawEllipse(QPointF(cx_, cy), 2.8, 2.8)
            else:
                p.setBrush(_clinha(46))
                p.drawEllipse(QPointF(cx_, cy), 2.4, 2.4)
        x += 4 * 8 + 6
        frac = max(0.0, min(1.0, falta / max(1, f["dur"])))
        anel = QRectF(x, cy - 8, 16, 16)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(_clinha(40), 2))
        p.drawEllipse(anel)
        p.setPen(QPen(cor, 2, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(anel, 90 * 16, int(-360 * 16 * frac))
        p.setPen(QColor(240, 242, 250, 245))
        p.setFont(fonte(9.5, QFont.DemiBold))
        p.drawText(QRectF(anel.right() + 8, r.top(), 80, r.height()), Qt.AlignVCenter | Qt.AlignLeft, txt)

    def _alternar_mudo(self):
        try:
            _jv().alternar_mudo()
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _icone_mic(p, cx, cy, s, cor, cortado=False):
        """Microfone (e, se cortado, com a barra de 'mudo')."""
        p.save()
        p.setPen(QPen(cor, s * 0.14, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(cx - s * 0.2, cy - s * 0.55, s * 0.4, s * 0.7), s * 0.2, s * 0.2)
        p.drawArc(QRectF(cx - s * 0.42, cy - s * 0.34, s * 0.84, s * 0.78), 200 * 16, 140 * 16)
        p.drawLine(QPointF(cx, cy + s * 0.44), QPointF(cx, cy + s * 0.64))
        if cortado:
            p.setPen(QPen(cor, s * 0.15, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx - s * 0.5, cy - s * 0.54), QPointF(cx + s * 0.5, cy + s * 0.58))
        p.restore()

    def _botao_mudo(self, p, cx, cy):
        r = QRectF(cx - 12, cy - 12, 24, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(r)
        self._icone_mic(p, cx, cy, 11.0, _ctxt() if self.mudo else QColor(170, 178, 200, 200), self.mudo)
        self.alvo_mudo = r

    def _ondas(self, p, x, cy, cor, t):
        p.setPen(Qt.NoPen)
        ativo = self.estado != "ocioso"
        for i in range(5):
            if self.estado == "falando":
                a = 0.25 + 0.75 * abs(math.sin(t * 9 + i * 0.9))
            elif self.estado == "ouvindo":
                a = 0.3 + 0.7 * abs(math.sin(t * 6 + i * 1.7) * math.sin(t * 2.3 + i))
            elif self.estado == "pensando":
                a = 0.2 + 0.5 * max(0, math.sin(t * 5 - i * 0.8))
            else:
                a = 0.18 + 0.06 * math.sin(t * 1.5 + i)
            hh = 4 + 18 * a
            p.setBrush(com_alfa(cor, 1.0 if ativo else 0.45))
            p.drawRoundedRect(QRectF(x + i * 8, cy - hh / 2, 4, hh), 2, 2)

    def _aviso_clima(self, p, r, av):
        """Widget de clima: icone, temperatura grande, descricao, min/max, sensacao e chance de chuva."""
        c = av.get("c") or {}
        hoje = c.get("quando") != "amanha"
        esq = r.left() + 18
        icone_clima(p, esq + 28, r.top() + 44, 46, int(c.get("codigo", 0)))
        grande = c.get("temp") if (hoje and c.get("temp") is not None) else c.get("max", "")
        p.setPen(_ctxt())
        p.setFont(fonte(30, QFont.Light))
        p.drawText(QRectF(esq + 66, r.top() + 22, 96, 44), Qt.AlignLeft | Qt.AlignVCenter, f"{grande}°")
        p.setPen(_caviso(QColor(255, 196, 92)))
        p.setFont(fonte(7.5, QFont.DemiBold))
        topo = ("HOJE" if hoje else "AMANHÃ") + "  ·  " + str(c.get("cidade", "")).upper()
        p.drawText(QRectF(esq, r.top() + 9, r.width() - 36, 12), Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(topo, Qt.ElideRight, int(r.width() - 36)))
        p.setPen(_ctxt2())
        p.setFont(fonte(9, QFont.DemiBold))
        p.drawText(QRectF(esq, r.top() + 78, r.width() - 36, 15), Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(str(c.get("desc", "")).capitalize(), Qt.ElideRight, int(r.width() - 36)))
        p.setPen(_ctxt2())
        p.setFont(fonte(8))
        detalhe = f"mín {c.get('min', '')}°  ·  máx {c.get('max', '')}°"
        if hoje and c.get("sens") is not None:
            detalhe += f"  ·  sensação {c['sens']}°"
        p.drawText(QRectF(esq, r.top() + 95, r.width() - 36, 14), Qt.AlignLeft, detalhe)
        chuva = c.get("chuva")
        if chuva is not None:
            bx, by, bw = r.right() - 92, r.top() + 34, 66
            p.setPen(_ctxt2())
            p.setFont(fonte(7.5, QFont.DemiBold))
            p.drawText(QRectF(bx, by - 15, bw + 10, 12), Qt.AlignLeft,
                       f"CHUVA {c['chuva_hora']}H" if c.get("chuva_hora") is not None and chuva >= 30 else "CHUVA")
            p.setPen(_ctxt())
            p.setFont(fonte(13, QFont.DemiBold))
            p.drawText(QRectF(bx, by - 2, bw, 22), Qt.AlignLeft | Qt.AlignVCenter, f"{int(chuva)}%")
            p.setPen(Qt.NoPen)
            p.setBrush(_clinha(30))
            p.drawRoundedRect(QRectF(bx, by + 24, bw, 4), 2, 2)
            p.setBrush(QColor(110, 190, 255))
            p.drawRoundedRect(QRectF(bx, by + 24, max(4.0, bw * min(100, int(chuva)) / 100.0), 4), 2, 2)

    def _aviso_musica(self, p, r, t):
        """Cartao de musica (modelo do Kobi): capa grande, titulo, artista, barra de progresso e equalizador."""
        m = self.dados.get("musica") or {}
        lado = r.height() - 28
        capa = QRectF(r.left() + 16, r.top() + 14, lado, lado)
        if self.capa is not None and not self.capa.isNull():
            caminho = QPainterPath()
            caminho.addRoundedRect(capa, 10, 10)
            p.save()
            p.setClipPath(caminho)
            p.drawPixmap(capa, self._capa_mini(int(lado)), QRectF())
            p.restore()
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(_clinha(22))
            p.drawRoundedRect(capa, 10, 10)
            desenhar_icone(p, "letra", capa.center().x(), capa.center().y(), 9.0, _ctxt2())
        x = capa.right() + 14
        larg = r.right() - 52 - x
        p.setPen(_ctxt())
        p.setFont(fonte(11, QFont.Bold))
        p.drawText(QRectF(x, r.top() + 16, larg, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(str(m.get("titulo", "")), Qt.ElideRight, int(larg)))
        p.setPen(_ctxt3())
        p.setFont(fonte(9))
        p.drawText(QRectF(x, r.top() + 36, larg, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(str(m.get("artista", "") or ""), Qt.ElideRight, int(larg)))
        dur = float(m.get("duracao") or 0)
        frac = max(0.0, min(1.0, self._pos_ms() / dur)) if dur > 0 else 0.0
        barra = QRectF(x, r.bottom() - 22, r.right() - 20 - x, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(_clinha(34))
        p.drawRoundedRect(barra, 2, 2)
        p.setBrush(_ac())
        p.drawRoundedRect(QRectF(barra.left(), barra.top(), max(4.0, barra.width() * frac), barra.height()), 2, 2)
        verde = _caviso(QColor(61, 220, 151))                  # equalizador no canto, como no Kobi
        p.setBrush(verde)
        tocando = bool(m.get("tocando"))
        for i, base in enumerate((0.5, 1.0, 0.7)):
            a = base * ((0.55 + 0.45 * abs(math.sin(t * 5.5 + i * 1.6))) if tocando else 0.35)
            hh = 3 + 12 * a
            p.drawRoundedRect(QRectF(r.right() - 36 + i * 5, r.top() + 34 - hh, 3, hh), 1.5, 1.5)

    @staticmethod
    def _mmss(ms: float) -> str:
        s_ = max(0, int(ms / 1000))
        return f"{s_ // 60}:{s_ % 60:02d}"

    def _aviso_musica_controles(self, p, r, t):
        """Cartao de musica ao passar o mouse (rascunho aprovado em 21/12): capa, titulo e artista, barra com os
        tempos, Letra a esquerda, anterior / tocar-pausar (circulo verde-limao) / proxima no meio e volume a direita."""
        m = self.dados.get("musica") or {}
        lado = 58.0
        capa = QRectF(r.left() + 18, r.top() + 16, lado, lado)
        if self.capa is not None and not self.capa.isNull():
            caminho = QPainterPath()
            caminho.addRoundedRect(capa, 12, 12)
            p.save()
            p.setClipPath(caminho)
            p.drawPixmap(capa, self._capa_mini(int(lado)), QRectF())
            p.restore()
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(43, 45, 48))
            p.drawRoundedRect(capa, 12, 12)
            desenhar_icone(p, "letra", capa.center().x(), capa.center().y(), 7.5, QColor(136, 136, 136))
        x = capa.right() + 14
        larg = r.right() - 50 - x
        p.setPen(_ctxt())
        p.setFont(fonte(11, QFont.DemiBold))
        p.drawText(QRectF(x, capa.top() + 8, larg, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(str(m.get("titulo", "")), Qt.ElideRight, int(larg)))
        p.setPen(_ctxt3())
        p.setFont(fonte(9))
        p.drawText(QRectF(x, capa.top() + 31, larg, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(str(m.get("artista", "") or ""), Qt.ElideRight, int(larg)))
        tocando = bool(m.get("tocando", True))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(74, 222, 128))
        for i, base in enumerate((0.55, 1.0, 0.7)):
            a = base * ((0.55 + 0.45 * abs(math.sin(t * 5.5 + i * 1.6))) if tocando else 0.35)
            hh = 3 + 11 * a
            p.drawRoundedRect(QRectF(r.right() - 34 + i * 5, capa.center().y() + 7 - hh, 3, hh), 1.5, 1.5)
        # barra de progresso com os tempos
        dur = float(m.get("duracao") or 0)
        pos = self._pos_ms() if dur > 0 else 0.0
        frac = max(0.0, min(1.0, pos / dur)) if dur > 0 else float(m.get("progresso", 0) or 0)
        yb = capa.bottom() + 20
        p.setFont(fonte(7.5))
        fm = QFontMetrics(p.font())
        t_ini, t_fim = (self._mmss(pos), self._mmss(dur)) if dur > 0 else ("", "")
        w_t = max(fm.horizontalAdvance("00:00"), fm.horizontalAdvance(t_fim)) + 2
        p.setPen(_ctxt3())
        p.drawText(QRectF(r.left() + 18, yb - 8, w_t, 16), Qt.AlignLeft | Qt.AlignVCenter, t_ini)
        p.drawText(QRectF(r.right() - 18 - w_t, yb - 8, w_t, 16), Qt.AlignRight | Qt.AlignVCenter, t_fim)
        barra = QRectF(r.left() + 18 + w_t + 6, yb - 2, r.width() - 2 * (18 + w_t + 6), 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(42, 44, 46))
        p.drawRoundedRect(barra, 2, 2)
        p.setBrush(QColor(198, 250, 51))
        p.drawRoundedRect(QRectF(barra.left(), barra.top(), max(4.0, barra.width() * frac), 4), 2, 2)
        # controles
        yc = r.bottom() - 32
        cx = r.center().x()
        branco = _ctxt()
        for nome, dx, acao in (("prev", -48, "prev"), ("next", 48, "next")):
            desenhar_icone(p, nome, cx + dx, yc, 5.4, branco)
            self.alvos_aviso.append((QRectF(cx + dx - 16, yc - 16, 32, 32), lambda a=acao: self._musica_acao(a)))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(198, 250, 51))
        p.drawEllipse(QPointF(cx, yc), 20, 20)
        desenhar_icone(p, "pause" if tocando else "play", cx, yc, 6.0, QColor(13, 16, 10))
        self.alvos_aviso.append((QRectF(cx - 22, yc - 22, 44, 44), lambda: self._musica_acao("toggle")))
        # Letra
        p.setFont(fonte(8.5))
        wl = QFontMetrics(p.font()).horizontalAdvance("Letra") + 36
        chip = QRectF(r.left() + 18, yc - 13, wl, 26)
        p.setPen(QPen(QColor(46, 50, 44), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(chip, 13, 13)
        desenhar_icone(p, "letra", chip.left() + 14, chip.center().y(), 3.6, _ctxt())
        p.setPen(_ctxt())
        p.drawText(chip.adjusted(24, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, "Letra")
        idx_letra = next((i for i, (k, _n) in enumerate(PAGINAS) if k == "letra"), 1)
        self.alvos_aviso.append((chip, lambda: self._abrir_painel(idx_letra)))
        # volume: icone + barrinha (clique define o volume)
        vr = QRectF(r.right() - 18 - 56, yc - 2, 56, 4)
        desenhar_icone(p, "audio", vr.left() - 14, yc, 4.4, _ctxt3())
        vol = self.vol_local if (self.vol_local is not None and time.time() - self.vol_t < 3.0) else m.get("volume")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(42, 44, 46))
        p.drawRoundedRect(vr, 2, 2)
        if vol is not None:
            f = max(0.0, min(1.0, float(vol) / 100.0))
            p.setBrush(_ctxt())
            p.drawRoundedRect(QRectF(vr.left(), vr.top(), max(3.0, vr.width() * f), 4), 2, 2)
            p.drawEllipse(QPointF(vr.left() + vr.width() * f, vr.center().y()), 4.0, 4.0)

        def volume_clique(vr=vr):
            from PySide6.QtGui import QCursor
            px = self.mapFromGlobal(QCursor.pos()).x()
            ant, self.vol_rect = self.vol_rect, vr
            self._volume_x(px, final=True)
            self.vol_rect = ant
            self.update()
        self.alvos_aviso.append((vr.adjusted(-6, -12, 6, 12), volume_clique))

    _DIAS_LONGOS = ("SEGUNDA-FEIRA", "TERÇA-FEIRA", "QUARTA-FEIRA", "QUINTA-FEIRA", "SEXTA-FEIRA", "SÁBADO", "DOMINGO")
    _MESES_LONGOS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
                     "outubro", "novembro", "dezembro")

    def _aviso_video(self, p, r):
        """Link de video: miniatura, titulo, plataforma e duracao; Baixar video / So o audio; barra de progresso;
        no fim, Abrir e Mostrar na pasta. O arquivo vai para Downloads."""
        d = getattr(self, "video", None) or {}
        ac = _ac2()
        x, larg = r.left() + 16, r.width() - 32
        th = QRectF(x, r.top() + 16, 72, 46)
        p.save()
        cam = QPainterPath()
        cam.addRoundedRect(th, 8, 8)
        p.setClipPath(cam)
        p.fillRect(th, QColor(44, 44, 46))
        pix = _pixmap_url(d.get("img", "")) if d.get("img") else None
        if isinstance(pix, QPixmap) and not pix.isNull():
            dpr = self.devicePixelRatioF()
            esc = pix.scaled(int(th.width() * dpr), int(th.height() * dpr), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            esc.setDevicePixelRatio(dpr)
            p.drawPixmap(QPointF(th.left() + (th.width() - esc.width() / dpr) / 2, th.top() + (th.height() - esc.height() / dpr) / 2), esc)
        else:                                           # triangulo de play no lugar da miniatura
            c = th.center()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(150, 150, 150))
            p.drawPolygon(QPolygonF([QPointF(c.x() - 6, c.y() - 8), QPointF(c.x() + 9, c.y()), QPointF(c.x() - 6, c.y() + 8)]))
        p.restore()
        tx = th.right() + 12
        tw = r.right() - 16 - tx
        p.setPen(_ctxt())
        ft = fonte(10, QFont.DemiBold)
        p.setFont(ft)
        p.drawText(QRectF(tx, th.top() - 1, tw, 34), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                   QFontMetrics(ft).elidedText(str(d.get("titulo") or "Vídeo"), Qt.ElideRight, int(tw * 2 - 20)))
        sub = " · ".join(v for v in (d.get("plataforma"), d.get("duracao")) if v)
        p.setPen(QColor(138, 138, 138))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(tx, th.bottom() - 14, tw, 16), Qt.AlignLeft | Qt.AlignVCenter, sub)
        fase = d.get("fase")
        y = th.bottom() + 14
        fb = fonte(9, QFont.Bold)

        def botao(x0, rot, forte, fn):
            w = QFontMetrics(fb).horizontalAdvance(rot) + 26
            b = QRectF(x0, y, w, 28)
            p.setPen(Qt.NoPen)
            p.setBrush(ac if forte else _clinha(30))
            p.drawRoundedRect(b, 9, 9)
            p.setPen(QColor(12, 15, 8) if forte else _ctxt())
            p.setFont(fb)
            p.drawText(b, Qt.AlignCenter, rot)
            self.alvos_aviso.append((b, fn))
            return b.right() + 8
        if fase == "escolher":
            xb = botao(x, "Baixar vídeo", True, lambda: _jv().video_baixar(False))
            botao(xb, "Só o áudio", False, lambda: _jv().video_baixar(True))
        elif fase == "baixando":
            pct = max(0.0, min(100.0, float(d.get("pct") or 0)))
            barra = QRectF(x, y + 4, larg, 5)
            p.setPen(Qt.NoPen)
            p.setBrush(_clinha(30))
            p.drawRoundedRect(barra, 2.5, 2.5)
            p.setBrush(ac)
            p.drawRoundedRect(QRectF(barra.left(), barra.top(), max(5.0, barra.width() * pct / 100), barra.height()), 2.5, 2.5)
            p.setPen(QColor(138, 138, 138))
            p.setFont(fonte(8.5))
            oq = "o áudio" if d.get("audio") else "o vídeo"
            p.drawText(QRectF(x, y + 12, larg, 16), Qt.AlignLeft | Qt.AlignVCenter,
                       f"Baixando {oq}… {pct:.0f}% · vai para Downloads" if pct else f"Preparando {oq}…")
        elif fase == "pronto":
            arq = str(d.get("arquivo") or "")
            xb = botao(x, "Abrir", True, lambda a=arq: _abrir_link(a))
            botao(xb, "Mostrar na pasta", False, lambda a=arq: subprocess.Popen(f'explorer /select,"{os.path.normpath(a)}"'))
            p.setPen(_caviso(QColor(154, 222, 92)))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(r.right() - 16 - 110, y, 110, 28), Qt.AlignRight | Qt.AlignVCenter, "✓ Em Downloads")
        elif fase == "erro":
            p.setPen(_caviso(QColor(255, 120, 120)))
            p.setFont(fonte(8.5))
            p.drawText(QRectF(x, y, larg - 110, 28), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, str(d.get("erro") or "Não consegui baixar."))
            wt = QFontMetrics(fb).horizontalAdvance("Tentar de novo") + 26
            botao(r.right() - 16 - wt, "Tentar de novo", False, lambda: _jv().video_baixar(bool(d.get("audio"))))

    def _aviso_calc(self, p, r):
        """Calculadora ao vivo (rascunho aprovado em 22/12): a conta enquanto voce fala; no fim, o resultado em verde."""
        d = getattr(self, "calc", None) or {}
        final = bool(d.get("final"))
        x, larg = r.left() + 18, r.width() - 36
        p.setPen(Qt.NoPen)
        if not final:                                 # ponto verde de "ouvindo" piscando de leve
            a = 140 + int(115 * (0.5 + 0.5 * math.sin(time.time() * 6)))
            p.setBrush(QColor(198, 250, 51, a))
            p.drawEllipse(QPointF(x + 4, r.top() + 19), 4, 4)
        p.setPen(QColor(138, 138, 138))
        p.setFont(fonte(7.5))
        rot = "Calculadora · clique para copiar" if final else "Ouvindo · calculadora"
        p.drawText(QRectF(x + (0 if final else 14), r.top() + 11, larg, 16), Qt.AlignLeft | Qt.AlignVCenter, rot)
        expr = str(d.get("expr", ""))
        valor = str(d.get("valor", ""))
        if final and valor:
            p.setPen(QColor(154, 154, 154))
            p.setFont(fonte(10))
            p.drawText(QRectF(x, r.top() + 32, larg, 20), Qt.AlignRight | Qt.AlignVCenter,
                       QFontMetrics(p.font()).elidedText(expr, Qt.ElideLeft, int(larg)))
            p.setPen(QColor("#C6FA33"))
            p.setFont(fonte(20, QFont.Bold))
            p.drawText(QRectF(x, r.top() + 52, larg, 40), Qt.AlignRight | Qt.AlignVCenter, valor)

            def copiar(v=valor):
                QGuiApplication.clipboard().setText(v.replace(".", ""))
                self.empurrar_aviso({"app": "Calculadora", "titulo": "Copiado", "texto": v, "tipo": "notif", "dur": 2.5})
            self.alvos_aviso.append((QRectF(r), copiar))
            return
        p.setPen(_ctxt())
        p.setFont(fonte(16, QFont.DemiBold))
        fm = QFontMetrics(p.font())
        cursor = "|" if int(time.time() * 2) % 2 == 0 else " "
        caixa = QRectF(x, r.top() + 34, larg, 36)
        if not expr:                                  # "Jarvis, calcule": cartao vazio esperando a conta
            p.setPen(QColor(110, 110, 110))
            expr_vazia = "Fale a conta"
            p.drawText(caixa.adjusted(0, 0, -fm.horizontalAdvance("|") - 4, 0), Qt.AlignRight | Qt.AlignVCenter, expr_vazia)
            p.setPen(_ctxt())
        texto_vis = fm.elidedText(expr, Qt.ElideLeft, int(larg - fm.horizontalAdvance("|") - 2))
        p.drawText(caixa.adjusted(0, 0, -fm.horizontalAdvance("|") - 2, 0), Qt.AlignRight | Qt.AlignVCenter, texto_vis)
        p.setPen(QColor("#C6FA33"))
        p.drawText(caixa, Qt.AlignRight | Qt.AlignVCenter, cursor)
        p.setPen(QColor(138, 138, 138))
        p.setFont(fonte(9))
        p.drawText(QRectF(x, r.top() + 72, larg, 18), Qt.AlignRight | Qt.AlignVCenter, f"= {valor}" if valor else "…")

    def _aviso_hora(self, p, r):
        """Cartao do relogio (modelo do Kobi): mostrador, dia da semana, hora grande e data por extenso."""
        agora = time.localtime()
        cx, cy, raio = r.left() + 44, r.top() + r.height() / 2, 22.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(196, 204, 218) if _claro() else QColor(226, 229, 238))
        p.drawEllipse(QPointF(cx, cy), raio, raio)
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QPointF(cx, cy), raio - 3, raio - 3)
        p.setPen(QPen(QColor(150, 156, 172), 1.2))
        for i in range(12):                           # marquinhas das horas
            a = math.radians(i * 30)
            p.drawLine(QPointF(cx + math.sin(a) * (raio - 6), cy - math.cos(a) * (raio - 6)),
                       QPointF(cx + math.sin(a) * (raio - 4), cy - math.cos(a) * (raio - 4)))
        ang_h = math.radians((agora.tm_hour % 12 + agora.tm_min / 60.0) * 30)
        ang_m = math.radians((agora.tm_min + agora.tm_sec / 60.0) * 6)
        p.setPen(QPen(QColor(40, 44, 58), 2.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx, cy), QPointF(cx + math.sin(ang_h) * 9, cy - math.cos(ang_h) * 9))
        p.setPen(QPen(QColor(40, 44, 58), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx, cy), QPointF(cx + math.sin(ang_m) * 13.5, cy - math.cos(ang_m) * 13.5))
        p.setPen(QPen(QColor(235, 70, 80), 1.0, Qt.SolidLine, Qt.RoundCap))   # ponteiro dos segundos
        ang_s = math.radians(agora.tm_sec * 6)
        p.drawLine(QPointF(cx, cy), QPointF(cx + math.sin(ang_s) * 15, cy - math.cos(ang_s) * 15))
        x = r.left() + 82
        larg = r.width() - 82 - 16
        p.setPen(_ac())
        p.setFont(fonte(7.5, QFont.Bold))
        p.drawText(QRectF(x, r.top() + 16, larg, 13), Qt.AlignLeft | Qt.AlignVCenter, self._DIAS_LONGOS[agora.tm_wday])
        p.setPen(_ctxt())
        p.setFont(fonte(24, QFont.Bold))
        p.drawText(QRectF(x, r.top() + 28, larg, 38), Qt.AlignLeft | Qt.AlignVCenter, time.strftime("%H:%M"))
        p.setPen(_ctxt3())
        p.setFont(fonte(8.5))
        p.drawText(QRectF(x, r.top() + 66, larg, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{agora.tm_mday} de {self._MESES_LONGOS[agora.tm_mon - 1]} de {agora.tm_year}")

    def _botoes_previa(self, p, r) -> None:
        """Os dois botoezinhos do canto do cartao do relogio (Kobi): fixar aberta (quadradinho ciano) e expandir."""
        y = r.top() + 16
        fixar = QRectF(r.right() - 56, y - 2, 18, 18)
        exp = QRectF(r.right() - 32, y - 2, 18, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(com_alfa(CIANO, 0.22))
        p.drawRoundedRect(fixar.adjusted(2, 2, -2, -2), 4, 4)
        p.setBrush(CIANO)
        p.drawRoundedRect(fixar.adjusted(5.5, 5.5, -5.5, -5.5), 2, 2)
        p.setPen(QPen(_ctxt3(), 1.4, Qt.SolidLine, Qt.RoundCap))
        c = exp.center()
        for sx, sy in ((1, -1), (-1, 1)):                       # setinhas na diagonal
            a = QPointF(c.x() + sx * 1.5, c.y() + sy * 1.5)
            b = QPointF(c.x() + sx * 5.5, c.y() + sy * 5.5)
            p.drawLine(a, b)
            p.drawLine(b, QPointF(b.x() - sx * 3.2, b.y()))
            p.drawLine(b, QPointF(b.x(), b.y() - sy * 3.2))
        p.setPen(Qt.NoPen)
        self.alvos_aviso.append((fixar.adjusted(-4, -4, 4, 4), lambda: self._abrir_painel()))
        self.alvos_aviso.append((exp.adjusted(-4, -4, 4, 4), lambda: self._abrir_painel(0)))
        self.alvos_aviso.append((QRectF(r), lambda: self._abrir_painel(0)))

    def _brilho_comando(self, p, caminho, R, dt) -> None:
        """Comando entendido: uma faixa de luz na cor de destaque atravessa a ilha (0,9 s), como no Kobi."""
        e = 1.0 - (1.0 - min(1.0, dt / 0.75)) ** 3
        some = 1.0 if dt < 0.6 else max(0.0, 1.0 - (dt - 0.6) / 0.3)
        c = LAVANDA
        meio = R.left() - 90 + (R.width() + 180) * e
        g = QLinearGradient(meio - 110, 0, meio + 110, 0)
        g.setColorAt(0.0, com_alfa(c, 0.0))
        g.setColorAt(0.5, com_alfa(c, 0.62 * some))
        g.setColorAt(1.0, com_alfa(c, 0.0))
        p.save()
        p.setClipPath(caminho)
        p.fillRect(R, g)
        p.restore()
        p.save()
        p.setBrush(Qt.NoBrush)
        for larg, alfa in ((5.0, 0.18), (1.6, 0.85)):  # contorno acende junto e apaga
            p.setPen(QPen(com_alfa(c, alfa * some), larg))
            p.drawPath(caminho)
        p.restore()

    @staticmethod
    def _capa(p, rect, im, raio=8.0):
        """Foto recortada (cover) com cantos arredondados; sem foto, um bloco discreto."""
        caminho = QPainterPath()
        caminho.addRoundedRect(rect, raio, raio)
        p.save()
        p.setClipPath(caminho)
        if im is not None:
            w, h = im.width(), im.height()
            esc = max(rect.width() / w, rect.height() / h)
            sw, sh = rect.width() / esc, rect.height() / esc
            p.drawImage(rect, im, QRectF((w - sw) / 2, (h - sh) / 2, sw, sh))
        else:
            p.fillRect(rect, _clinha(18))
            p.setPen(_clinha(60))
            p.setFont(fonte(max(8.0, rect.height() * 0.28), QFont.DemiBold))
            p.drawText(rect, Qt.AlignCenter, "N")
        p.restore()

    def _aviso_noticias(self, p, r, av):
        """Card de noticias: foto, fonte, manchete, resumo, botoes e carrossel das materias."""
        n = _jv().NOTICIAS
        itens = n.get("itens") or []
        if not itens:
            return
        i = max(0, min(len(itens) - 1, int(n.get("idx", 0))))
        it, imgs, lidas = itens[i], av.get("imgs", {}), n.get("lidas", set())
        ac = _ac()
        esq, topo = r.left() + 14, r.top() + 14
        self._capa(p, QRectF(esq, topo, 84, 84), imgs.get(i), 10)
        x0, larg = esq + 84 + 12, r.width() - 14 - 84 - 12 - 14
        p.setPen(ac)
        p.setFont(fonte(7.5, QFont.Bold))
        p.drawText(QRectF(x0, topo - 1, larg, 12), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(f"{str(n.get('fonte', '')).upper()}  ·  {i + 1} DE {len(itens)}", Qt.ElideRight, int(larg)))
        p.setPen(_ctxt())
        p.setFont(fonte(10.5, QFont.Bold))
        fm = QFontMetrics(p.font())
        tit = it.get("t", "")
        if fm.boundingRect(0, 0, int(larg), 2000, Qt.TextWordWrap, tit).height() > fm.lineSpacing() * 2 + 2:
            while len(tit) > 10 and fm.boundingRect(0, 0, int(larg), 2000, Qt.TextWordWrap, tit + "...").height() > fm.lineSpacing() * 2 + 2:
                tit = tit[:-4].rstrip()
            tit += "..."
        p.drawText(QRectF(x0, topo + 13, larg, fm.lineSpacing() * 2 + 2), Qt.AlignLeft | Qt.TextWordWrap, tit)
        p.setPen(_ctxt2())
        p.setFont(fonte(8))
        fm2 = QFontMetrics(p.font())
        res = it.get("r", "")
        ry = topo + 13 + fm.lineSpacing() * 2 + 6
        alt_res = fm2.lineSpacing() * 2 + 2
        if res and fm2.boundingRect(0, 0, int(larg), 2000, Qt.TextWordWrap, res).height() > alt_res:
            while len(res) > 10 and fm2.boundingRect(0, 0, int(larg), 2000, Qt.TextWordWrap, res + "...").height() > alt_res:
                res = res[:-4].rstrip()
            res += "..."
        p.drawText(QRectF(x0, ry, larg, alt_res), Qt.AlignLeft | Qt.TextWordWrap, res)
        # botoes
        by = r.top() + 108
        wp, wf = 118.0, 108.0
        self._botao(p, QRectF(esq, by, wp, 22), "Próxima notícia  ▶", True, _jv().noticias_proxima)
        self._botao(p, QRectF(esq + wp + 8, by, wf, 22), "Pular notícias", False, _jv().noticias_fechar)
        # carrossel
        cy = r.top() + 142
        gap = 6.0
        k = len(itens)
        cw = (r.width() - 28 - gap * (k - 1)) / k
        for j, jt in enumerate(itens):
            cr = QRectF(esq + j * (cw + gap), cy, cw, 60)
            atual = (j == i)
            p.setPen(QPen(ac, 1.6) if atual else QPen(_clinha(26), 1.0))
            p.setBrush(QColor(255, 255, 255, 14 if atual else 8))
            p.drawRoundedRect(cr, 8, 8)
            self._capa(p, QRectF(cr.left() + 4, cr.top() + 4, cr.width() - 8, 24), imgs.get(j), 5)
            p.setPen(ac if j in lidas else (_ctxt() if atual else _ctxt3()))
            p.setFont(fonte(6.5, QFont.DemiBold))
            tj = ("✓ " if j in lidas else "") + jt.get("t", "")
            fmj = QFontMetrics(p.font())
            while len(tj) > 6 and fmj.boundingRect(0, 0, int(cw - 8), 2000, Qt.TextWordWrap, tj).height() > fmj.lineSpacing() * 2 + 1:
                tj = tj[:-4].rstrip() + "..."
            p.drawText(QRectF(cr.left() + 4, cr.top() + 31, cr.width() - 8, fmj.lineSpacing() * 2 + 2), Qt.AlignLeft | Qt.TextWordWrap, tj)
            self.alvos_aviso.append((cr, (lambda jj=j: _jv().noticias_ir(jj))))

    def _foto_zap(self, dados):
        """bytes da foto -> QPixmap quadrado de 36 px (na densidade da tela), guardado ate a foto mudar."""
        if not dados:
            return None
        c = getattr(self, "_foto_zap_cache", None)
        if c and c[0] is dados:
            return c[1]
        pm = QPixmap()
        if not pm.loadFromData(dados):
            self._foto_zap_cache = (dados, None)
            return None
        dpr = max(1.0, float(self.devicePixelRatioF()))
        px = max(1, int(round(36 * dpr)))
        pm = pm.copy(_recorte_quadrado(pm).toRect()).scaled(px, px, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        self._foto_zap_cache = (dados, pm)
        return pm

    @staticmethod
    def _altura_zap() -> float:
        z = _zapmod().ESTADO
        return (246.0 if z.get("aviso") else 224.0) if z.get("arquivo") else 150.0

    def _aviso_zap_arquivo(self, p, r, av, t):
        """Boleto pelo WhatsApp: para quem, numero, arquivo, valor, vencimento e mensagem, tudo antes do ok."""
        import jarvis_boleto as bol
        z = _zapmod().ESTADO
        nome, etapa = z.get("contato", ""), z.get("etapa", "")
        verde, ambar = _caviso(QColor(37, 211, 102)), _caviso(QColor(255, 190, 84))
        x, larg, y = r.left() + 18, r.width() - 36, r.top() + 14

        def linha(ret, tx, tam, cor, peso=QFont.Normal):
            p.setPen(cor)
            p.setFont(fonte(tam, peso))
            p.drawText(ret, Qt.AlignLeft | Qt.AlignVCenter, QFontMetrics(p.font()).elidedText(tx, Qt.ElideRight, int(ret.width())))
        p.setPen(Qt.NoPen)
        p.setBrush(_clinha(30))
        p.drawEllipse(QRectF(x, y, 36, 36))
        p.setPen(_ctxt())
        p.setFont(fonte(13, QFont.DemiBold))
        p.drawText(QRectF(x, y, 36, 36), Qt.AlignCenter, (nome[:1] or "?").upper())
        linha(QRectF(x + 46, y, larg - 46, 18), nome, 10.5, _ctxt(), QFont.Bold)
        fim = {"confirmando": "posso mandar?", "enviando": "enviando" + "." * (int(t * 3) % 4), "enviado": "enviado  ✓", "erro": "não enviei"}.get(etapa, "")
        linha(QRectF(x + 46, y + 19, larg - 46, 15), f"WhatsApp  ·  {bol.fone_bonito(z.get('fone', ''))}  ·  {fim}", 8.5,
              _caviso(QColor(255, 120, 110)) if etapa == "erro" else verde, QFont.DemiBold)
        y += 46
        cx = QRectF(x, y, larg, 48)                     # o arquivo, clicavel para conferir
        p.setPen(Qt.NoPen)
        p.setBrush(_clinha(18))
        p.drawRoundedRect(cx, 12, 12)
        ic = QRectF(cx.left() + 10, cx.top() + 9, 30, 30)
        p.setBrush(QColor(226, 74, 66))
        p.drawRoundedRect(ic, 7, 7)
        p.setPen(QColor(255, 255, 255))
        p.setFont(fonte(7, QFont.Bold))
        p.drawText(ic, Qt.AlignCenter, os.path.splitext(z["arquivo"])[1][1:].upper()[:4])
        linha(QRectF(ic.right() + 11, cx.top() + 7, cx.right() - ic.right() - 22, 17), z.get("detalhe", ""), 9.5, _ctxt(), QFont.DemiBold)
        linha(QRectF(ic.right() + 11, cx.top() + 25, cx.right() - ic.right() - 22, 15),
              os.path.basename(z["arquivo"]) + "  ·  " + z.get("origem", ""), 8, _ctxt2())
        self.alvos_aviso.append((cx, lambda a=z["arquivo"]: _abrir_link(a)))
        y += 56
        if z.get("aviso"):
            linha(QRectF(x, y - 2, larg, 18), "⚠  " + z["aviso"], 8.5, ambar, QFont.DemiBold)
            y += 22
        bh = r.bottom() - 46 - y
        tx = z.get("texto", "") if etapa != "erro" else z.get("erro", "")[:1].upper() + z.get("erro", "")[1:] + "."
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(37, 211, 102, 235) if etapa != "erro" else _clinha(18))
        p.drawRoundedRect(QRectF(x, y, larg, bh), 12, 12)
        p.setFont(fonte(8.8))
        fm = QFontMetrics(p.font())
        while len(tx) > 8 and fm.boundingRect(0, 0, int(larg - 24), 2000, Qt.TextWordWrap, tx).height() > bh - 10:
            tx = tx[:-4].rstrip() + "..."
        p.setPen(QColor(8, 40, 22) if etapa != "erro" else _ctxt())
        p.drawText(QRectF(x + 12, y, larg - 24, bh), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, tx)
        yb = r.bottom() - 36
        if etapa == "confirmando":
            self._botao(p, QRectF(x, yb, 76, 25), "Enviar", True, _zapmod().confirmar)
            self._botao(p, QRectF(x + 84, yb, 92, 25), "Não enviar", False, _zapmod().cancelar)
        self._botao(p, QRectF(x + larg - 86, yb, 86, 25), "Ver boleto", False, lambda a=z["arquivo"]: _abrir_link(a))

    def _aviso_boleto(self, p, r):
        """Boleto: qual deles, qual o numero do cliente, ou nao achei (com "Escolher pasta")."""
        import jarvis_boleto as bol
        e = bol.ESTADO
        x, larg = r.left() + 18, r.width() - 36

        def linha(ret, tx, tam, cor, peso=QFont.Normal):
            p.setPen(cor)
            p.setFont(fonte(tam, peso))
            p.drawText(ret, Qt.AlignLeft | Qt.AlignVCenter, QFontMetrics(p.font()).elidedText(tx, Qt.ElideRight, int(ret.width())))
        quem = e["quem"]
        tit = {"qual": f"Qual boleto de {quem}?", "fone": f"Qual é o WhatsApp de {e['para'] or quem}?"}.get(e["etapa"], f"Não achei boleto de {quem}")
        linha(QRectF(x, r.top() + 12, larg - 30, 20), tit, 10.5, _ctxt(), QFont.Bold)
        rx = QRectF(r.right() - 36, r.top() + 11, 20, 20)
        p.setPen(QPen(_ctxt3(), 1.6, Qt.SolidLine, Qt.RoundCap))
        c = rx.center()
        p.drawLine(QPointF(c.x() - 4, c.y() - 4), QPointF(c.x() + 4, c.y() + 4))
        p.drawLine(QPointF(c.x() - 4, c.y() + 4), QPointF(c.x() + 4, c.y() - 4))
        self.alvos_aviso.append((rx, bol.fechar))
        if e["etapa"] == "qual":
            y = r.top() + 40
            for i, it in enumerate(e["itens"]):
                q = QRectF(x, y, larg, 41)
                p.setPen(Qt.NoPen)
                p.setBrush(_clinha(18))
                p.drawRoundedRect(q, 11, 11)
                linha(QRectF(q.left() + 12, y, 14, 41), str(i + 1), 9.5, _ctxt2(), QFont.DemiBold)
                venc = it["vence"] and it["vence"] < dt.date.today()
                linha(QRectF(q.left() + 32, y + 4, larg - 118, 17), bol.resumo(it), 9.5, _caviso(QColor(255, 190, 84)) if venc else _ctxt(), QFont.DemiBold)
                linha(QRectF(q.left() + 32, y + 21, larg - 118, 15), it["nome"] + "  ·  " + ("do e-mail" if it["origem"] == "email" else "da pasta"), 8, _ctxt2())
                self.alvos_aviso.append((QRectF(q.left(), y, larg - 78, 41), lambda a=it["arq"]: _abrir_link(a)))
                self._botao(p, QRectF(q.right() - 68, y + 8.5, 58, 24), "Este", False, lambda i=i: self._boleto_escolher(i))
                y += 46
            return
        yb = r.bottom() - 38
        if e["etapa"] == "fone":
            it = e["item"] or {}
            linha(QRectF(x, r.top() + 34, larg, 18), "Fale o número com DDD ou digite na conversa.", 9, _ctxt2())
            linha(QRectF(x, r.top() + 53, larg, 18), "Só pergunto na primeira vez deste cliente.", 8.5, _ctxt3())
            self._botao(p, QRectF(x, yb, 124, 25), "Digitar o número", True, lambda: _jv().ABRIR_CHAT[0]())
            self._botao(p, QRectF(x + 132, yb, 86, 25), "Ver boleto", False, lambda a=it.get("arq", ""): _abrir_link(a))
        else:
            linha(QRectF(x, r.top() + 34, larg, 18), "Procurei nas suas pastas" + (" e no e-mail." if bol.LIG["gmail"] else ". O e-mail não está conectado."), 9, _ctxt2())
            linha(QRectF(x, r.top() + 53, larg, 18), "Me mostre a pasta dos boletos e eu procuro de novo.", 8.5, _ctxt3())
            self._botao(p, QRectF(x, yb, 118, 25), "Escolher pasta", True, self._boleto_pasta)

    def _boleto_falar(self, fn):
        def run():
            jv = _jv()
            _ok, msg = fn()
            jv.falar(jv.acentuar(msg))
        threading.Thread(target=run, daemon=True).start()

    def _boleto_escolher(self, i):
        import jarvis_boleto as bol
        self._boleto_falar(lambda: bol.escolher(i))

    def _boleto_pasta(self):
        import jarvis_boleto as bol
        ped = bol.ESTADO.get("pedido")
        bol.fechar()
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(None, "Em qual pasta ficam os boletos?", os.path.expanduser("~"))
        if d:
            _salvar_config("boletos_pasta", d)
            if ped:
                self._boleto_falar(lambda: bol.comecar(ped))

    def _aviso_zap(self, p, r, av, t):
        """Card do WhatsApp: contato, rascunho em balao e botoes Nao / Sim, manda (depois: enviando... / enviado)."""
        z = _zapmod().ESTADO
        verde = QColor(37, 211, 102)
        nome, texto, etapa = z.get("contato", ""), z.get("texto", ""), z.get("etapa", "")
        esq, topo = r.left() + 16, r.top() + 14
        p.setPen(Qt.NoPen)
        foto = self._foto_zap(z.get("foto"))
        if foto is not None:                       # foto de perfil do contato (WAHA)
            circulo = QPainterPath()
            circulo.addEllipse(QRectF(esq, topo, 36, 36))
            p.save()
            p.setClipPath(circulo)
            p.drawPixmap(QRectF(esq, topo, 36, 36), foto, QRectF())
            p.restore()
        else:
            p.setBrush(_clinha(30))
            p.drawEllipse(QRectF(esq, topo, 36, 36))
            p.setPen(_ctxt())
            p.setFont(fonte(13, QFont.DemiBold))
            p.drawText(QRectF(esq, topo, 36, 36), Qt.AlignCenter, (nome[:1] or "?").upper())
        x0 = esq + 46
        p.setPen(_ctxt())
        p.setFont(fonte(10.5, QFont.Bold))
        p.drawText(QRectF(x0, topo, r.width() - 80, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(nome, Qt.ElideRight, int(r.width() - 80)))
        p.setPen(verde)
        p.setFont(fonte(8, QFont.DemiBold))
        sub = {"confirmando": "WhatsApp  ·  posso mandar?", "enviando": "WhatsApp  ·  enviando...",
               "enviado": "WhatsApp  ·  enviado", "erro": "WhatsApp  ·  não consegui enviar"}.get(etapa, "WhatsApp")
        if etapa == "erro":
            p.setPen(_caviso(QColor(255, 120, 110)))
        p.drawText(QRectF(x0, topo + 19, r.width() - 80, 14), Qt.AlignLeft | Qt.AlignVCenter, sub)
        # balao com o rascunho
        bx, by, bw = x0, topo + 42, r.width() - 46 - 32
        fm = QFontMetrics(fonte(9.5))
        tx = texto
        while len(tx) > 8 and fm.boundingRect(0, 0, int(bw - 20), 2000, Qt.TextWordWrap, tx).height() > fm.lineSpacing() * 2 + 1:
            tx = tx[:-4].rstrip() + "..."
        bh = fm.boundingRect(0, 0, int(bw - 20), 2000, Qt.TextWordWrap, tx).height() + 14
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(37, 211, 102, 235))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 12, 12)
        p.setPen(QColor(8, 40, 22))
        p.setFont(fonte(9.5))
        p.drawText(QRectF(bx + 10, by + 7, bw - 20, bh - 10), Qt.AlignLeft | Qt.TextWordWrap, tx)
        yb = r.bottom() - 32
        if etapa == "confirmando":
            wsim = 96.0
            self._botao(p, QRectF(r.right() - 16 - wsim, yb, wsim, 24), "Sim, manda", True, _zapmod().confirmar)
            self._botao(p, QRectF(r.right() - 16 - wsim - 8 - 60, yb, 60, 24), "Não", False, _zapmod().cancelar)
        elif etapa == "enviando":
            n = int(t * 3) % 4
            p.setPen(verde)
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(r.right() - 16 - 120, yb, 120, 24), Qt.AlignRight | Qt.AlignVCenter, "enviando" + "." * n)
        elif etapa == "enviado":
            p.setPen(verde)
            p.setFont(fonte(9.5, QFont.Bold))
            p.drawText(QRectF(r.right() - 16 - 120, yb, 120, 24), Qt.AlignRight | Qt.AlignVCenter, "enviado  ✓")
        elif etapa == "erro":
            p.setPen(_caviso(QColor(255, 150, 140)))
            p.setFont(fonte(8))
            p.drawText(QRectF(x0, yb, r.width() - 80, 24), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(p.font()).elidedText(z.get("erro", ""), Qt.ElideRight, int(r.width() - 80)))

    def _aviso_resposta(self, p, r, av, t):
        """Pesquisa rapida (layout B aprovado): imagem do assunto no topo, pergunta em caixa alta na cor de destaque,
        descricao e, embaixo, a fonte e "Abrir fonte". Sem imagem, a faixa fica verde-escura com o mascote."""
        lay = av.get("lay") or _layout_resposta(av)
        pad, w = lay["pad"], lay["w"]
        x0 = r.left() + pad
        y = r.top() + pad
        ac = _ac2()
        if lay["faixa"]:
            q = QRectF(x0, y, w, lay["faixa"])
            pix = _pixmap_url(av.get("img", ""))
            p.save()
            cam = QPainterPath()
            cam.addRoundedRect(q, 16, 16)
            p.setClipPath(cam)
            g = QLinearGradient(q.topLeft(), q.bottomRight())
            g.setColorAt(0, QColor(54, 72, 14))
            g.setColorAt(1, QColor(26, 34, 8))
            p.fillRect(q, g)
            if isinstance(pix, QPixmap) and not pix.isNull():
                dpr = self.devicePixelRatioF()
                esc = pix.scaled(int(q.width() * dpr), int(q.height() * dpr), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                esc.setDevicePixelRatio(dpr)
                lw, lh = esc.width() / dpr, esc.height() / dpr
                p.drawPixmap(QPointF(q.left() + (q.width() - lw) / 2, q.top() + (q.height() - lh) / 3), esc)
            else:
                p.setPen(Qt.NoPen)                                   # textura de pontinhos, como na referencia
                p.setBrush(_clinha(10))
                yy = q.top() + 6
                while yy < q.bottom():
                    xx = q.left() + 6
                    while xx < q.right():
                        p.drawEllipse(QPointF(xx, yy), 0.9, 0.9)
                        xx += 9
                    yy += 9
                if pix is None:                                      # carregando: brilho passando
                    bx = q.left() + ((t * 220) % (q.width() * 1.6)) - q.width() * 0.3
                    gb = QLinearGradient(bx - 60, 0, bx + 60, 0)
                    gb.setColorAt(0, _clinha(0))
                    gb.setColorAt(0.5, _clinha(18))
                    gb.setColorAt(1, _clinha(0))
                    p.fillRect(q, gb)
                else:     # assunto sem imagem: o robo grande da marca no fundo lima (como na Central)
                    p.fillRect(q, _LIMA_MARCA)
                    desenhar_robo_marca(p, QRectF(q.center().x() - 70, q.top() + 14, 140, q.height() - 28), t)
            p.restore()
            y = q.bottom() + 12
        p.setPen(ac if lay["pesquisa"] else _ctxt())
        f = fonte(8.5, QFont.Bold)
        if lay["pesquisa"]:
            f.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
        p.setFont(f)
        p.drawText(QRectF(x0 + 4, y, w - 8, lay["h_tit"]), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, lay["titulo"])
        y += lay["h_tit"] + 6
        p.setPen(_ctxt())
        p.setFont(fonte(10.5))
        p.drawText(QRectF(x0 + 4, y, w - 8, lay["h_txt"] + 2), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, lay["texto"])
        y += lay["h_txt"] + 14
        if lay["pesquisa"]:
            nome = str(av.get("origem") or "").split(":", 1)[-1].strip() or "Web"
            cy = y + 10
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(224, 229, 238) if _claro() else QColor(245, 245, 245))
            p.drawEllipse(QPointF(x0 + 13, cy), 8, 8)
            p.setPen(QColor(10, 10, 10))
            p.setFont(fonte(7.5, QFont.Black))
            p.drawText(QRectF(x0 + 5, cy - 8, 16, 16), Qt.AlignCenter, "W" if "wiki" in nome.lower() else nome[:1].upper())
            p.setPen(_ctxt2())
            p.setFont(fonte(9))
            p.drawText(QRectF(x0 + 28, cy - 9, w / 2, 18), Qt.AlignLeft | Qt.AlignVCenter, nome if "." in nome else nome[:1].upper() + nome[1:])
            if av.get("url"):
                rot = "Abrir fonte ↗"
                fb = fonte(9, QFont.DemiBold)
                bw = QFontMetrics(fb).horizontalAdvance(rot) + 6
                br = QRectF(r.right() - pad - 4 - bw, cy - 10, bw, 20)
                p.setPen(ac)
                p.setFont(fb)
                p.drawText(br, Qt.AlignRight | Qt.AlignVCenter, rot)
                url = av["url"]
                self.alvos_aviso.append((br.adjusted(-10, -8, 8, 8), lambda u=url: _abrir_link(u)))
        if av.get("url"):
            # o cartao inteiro tambem abre a fonte (o botao pequeno era dificil de acertar)
            self.alvos_aviso.append((QRectF(r), lambda u=av["url"]: _abrir_link(u)))
        return None

    def _aviso_zapmsg(self, p, r, av):
        """Previa de mensagem do WhatsApp (texto ou audio) com Responder / Abrir conversa."""
        m = av["m"]
        verde = QColor(37, 211, 102)
        nome = m["contato"]
        esq, topo = r.left() + 16, r.top() + 14
        p.setPen(Qt.NoPen)
        p.setBrush(_clinha(30))
        p.drawEllipse(QRectF(esq, topo, 36, 36))
        p.setPen(_ctxt())
        p.setFont(fonte(13, QFont.DemiBold))
        p.drawText(QRectF(esq, topo, 36, 36), Qt.AlignCenter, (nome[:1] or "?").upper())
        x0, larg = esq + 46, r.width() - 16 - 46 - 16
        p.setPen(_ctxt())
        p.setFont(fonte(10.5, QFont.Bold))
        p.drawText(QRectF(x0, topo - 1, larg, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(nome, Qt.ElideRight, int(larg)))
        p.setPen(verde)
        p.setFont(fonte(8, QFont.DemiBold))
        p.drawText(QRectF(x0, topo + 17, larg, 14), Qt.AlignLeft | Qt.AlignVCenter,
                   "WhatsApp  ·  áudio" + (f"  {m['dur']}" if m.get("dur") else "") if m.get("audio") else "WhatsApp  ·  nova mensagem")
        p.setPen(_ctxt2())
        p.setFont(fonte(9))
        fm = QFontMetrics(p.font())
        tx = ("🎤 Mensagem de voz" + (f" ({m['dur']})" if m.get("dur") else "")) if m.get("audio") else m.get("texto", "")
        while len(tx) > 8 and fm.boundingRect(0, 0, int(larg), 2000, Qt.TextWordWrap, tx).height() > fm.lineSpacing() * 2 + 1:
            tx = tx[:-4].rstrip() + "..."
        p.drawText(QRectF(x0, topo + 36, larg, fm.lineSpacing() * 2 + 2), Qt.AlignLeft | Qt.TextWordWrap, tx)
        yb = r.bottom() - 34
        wr, wa = 88.0, 118.0
        self._botao(p, QRectF(r.right() - 16 - wr, yb, wr, 24), "Responder", True, lambda c=nome: self._zap_responder(c))
        self._botao(p, QRectF(r.right() - 16 - wr - 8 - wa, yb, wa, 24), "Abrir conversa", False,
                    lambda c=nome: (_zapmod().abrir_conversa_async(c), setattr(self, "aviso", None)))

    def _aviso_bt(self, p, r, av):
        ev, bat = av.get("evento"), av.get("bat")
        cx, cy = r.left() + 32, r.top() + r.height() / 2
        agora = time.time() - av.get("t_ini", time.time())
        ativo = ev != "desconectou"
        cor = _caviso(QColor(255, 180, 84)) if ev == "baixa" else (_ac() if ativo else _ctxt3())
        if ev == "conectou":      # pulsinho de "conectando": aneis que abrem em volta do icone
            for k in range(2):
                f = ((agora * 0.9) + k * 0.5) % 1.0
                p.setPen(QPen(com_alfa(cor, 0.5 * (1 - f)), 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), 17 + f * 12, 17 + f * 12)
        p.setPen(Qt.NoPen)
        p.setBrush(com_alfa(cor, 0.18))
        p.drawEllipse(QPointF(cx, cy), 18, 18)
        desenhar_icone_bt(p, av.get("icone", "bluetooth"), cx, cy, 9.5, cor if ativo else _ctxt2())
        larg = r.width() - 58 - (96 if bat is not None else 20)
        p.setPen(_ctxt())
        p.setFont(fonte(10, QFont.DemiBold))
        p.drawText(QRectF(r.left() + 62, r.top() + 12, larg, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(av["titulo"], Qt.ElideRight, int(larg)))
        p.setPen(_ctxt2())
        p.setFont(fonte(8.5))
        p.drawText(QRectF(r.left() + 62, r.top() + 31, larg, 14), Qt.AlignLeft | Qt.AlignVCenter, av.get("texto", ""))
        if bat is not None and ativo:
            bx = r.right() - 78
            desenhar_bateria(p, bx, cy - 6, 30, 12, bat / 100.0, _caviso(QColor(255, 180, 84)) if bat <= 20 else _caviso(QColor(120, 224, 150)))
            p.setPen(_ctxt())
            p.setFont(fonte(9, QFont.DemiBold))
            p.drawText(QRectF(bx + 38, cy - 9, 44, 18), Qt.AlignLeft | Qt.AlignVCenter, av.get("bat_txt") or f"{bat}%")

    def _aviso(self, p, r, av, cor, t, humor=None):
        if av["tipo"].startswith("claude"):
            return self._aviso_claude(p, r, av, t)
        if av["tipo"] == "bt":
            return self._aviso_bt(p, r, av)
        if av["tipo"] == "clima":
            return self._aviso_clima(p, r, av)
        if av["tipo"] == "musica":
            if av.get("_previa"):
                self._aviso_musica_controles(p, r, t)
            else:
                self._aviso_musica(p, r, t)
            if av.get("_previa"):
                self.alvos_aviso.append((QRectF(r), lambda: self._abrir_painel(0)))       # clique: abre o painel no Inicio
            return None
        if av["tipo"] == "calc":
            self._aviso_calc(p, r)
            return None
        if av["tipo"] == "video":
            self._aviso_video(p, r)
            return None
        if av["tipo"] == "hora":
            self._aviso_hora(p, r)
            if av.get("_previa"):
                self._botoes_previa(p, r)
            return None
        if av["tipo"] == "noticias":
            return self._aviso_noticias(p, r, av)
        if av["tipo"] == "zap":
            return (self._aviso_zap_arquivo if _zapmod().ESTADO.get("arquivo") else self._aviso_zap)(p, r, av, t)
        if av["tipo"] == "boleto":
            return self._aviso_boleto(p, r)
        if av["tipo"] == "zapmsg":
            return self._aviso_zapmsg(p, r, av)

        if av["tipo"] == "resposta":
            return self._aviso_resposta(p, r, av, t)
        base = QColor(CORES_APP.get(av["app"], _acento_base().name()))
        logo_app(p, "?" if av["tipo"] == "resposta" else av["app"], r.left() + 27, r.top() + r.height() / 2, 24, base)
        x0 = r.left() + 50
        larg_txt = r.width() - 50 - 20
        app = "" if av["tipo"] == "resposta" else str(av.get("app", ""))
        p.setFont(fonte(8))
        fm_app = QFontMetrics(p.font())
        w_app = fm_app.horizontalAdvance(app) + 4 if app else 0
        p.setPen(_ctxt3())
        if app:
            p.drawText(QRectF(r.right() - 16 - w_app, r.top() + 8, w_app, 16), Qt.AlignRight | Qt.AlignVCenter, app)
        p.setPen(_ctxt())
        p.setFont(fonte(9.5, QFont.DemiBold))
        w_tit = larg_txt - w_app - 8
        p.drawText(QRectF(x0, r.top() + 8, w_tit, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(av["titulo"], Qt.ElideRight, int(w_tit)))
        p.setPen(_ctxt2())
        p.setFont(fonte(8.5))
        fm = QFontMetrics(p.font())
        area = QRectF(x0, r.top() + 25, larg_txt, fm.lineSpacing() * av["linhas"] + 2)
        texto = av.get("texto", "")
        alt_real = fm.boundingRect(0, 0, int(larg_txt), 2000, Qt.TextWordWrap, texto).height()
        if alt_real > area.height() + 2:
            texto = texto[: max(10, int(len(texto) * area.height() / alt_real) - 3)].rstrip() + "..."
        p.drawText(area, Qt.AlignLeft | Qt.TextWordWrap, texto)
        x = r.right() - 16
        for rot, forte, fn in reversed(av.get("botoes") or []):
            w = QFontMetrics(fonte(8.5, QFont.DemiBold)).horizontalAdvance(rot) + 24
            self._botao(p, QRectF(x - w, r.bottom() - 30, w, 22), rot, forte, fn)
            x -= w + 8

    # --- Claude Code: cartoes de trabalho, permissao e fim
    def _botao(self, p, rect, texto, forte, fn):
        p.setPen(Qt.NoPen)
        if forte:   # escuro: pilula branca; claro: pilula escura (branco sobre branco sumia)
            p.setBrush(QColor(24, 28, 38) if _claro() else QColor(255, 255, 255, 235))
        else:
            p.setBrush(_clinha(30))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.setPen(QColor(245, 247, 252) if (forte and _claro()) else (QColor(24, 26, 36) if forte else _ctxt2()))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(rect, Qt.AlignCenter, texto)
        self.alvos_aviso.append((rect, fn))

    def _aviso_claude(self, p, r, av, t):
        ambar, verde = _caviso(QColor(255, 180, 84)), _caviso(QColor(61, 220, 151))
        tipo = av["tipo"]
        cx, cy = r.left() + 32, r.top() + r.height() / 2
        if tipo == "claude_perm":
            pm = av["p"]
            desenhar_mascote(p, cx, cy - 6, 34, "ocioso", t, ambar, (0.0, 0.0), None)
            p.setPen(_ctxt())
            p.setFont(fonte(9.5, QFont.DemiBold))
            p.drawText(QRectF(r.left() + 60, r.top() + 10, r.width() - 76, 18), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(f"{pm['projeto']} pede permissão", Qt.ElideRight, int(r.width() - 76)))
            caixa = QRectF(r.left() + 60, r.top() + 31, r.width() - 76, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 26) if _claro() else QColor(0, 0, 0, 90))
            p.drawRoundedRect(caixa, 8, 8)
            f = QFont("Consolas")
            f.setPointSizeF(9)
            p.setFont(f)
            p.setPen(QColor(146, 92, 16) if _claro() else QColor(255, 226, 180))
            p.drawText(caixa.adjusted(10, 0, -10, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(f).elidedText(pm["rotulo"], Qt.ElideRight, int(caixa.width() - 20)))
            y = r.bottom() - 30
            pid = pm["id"]
            self._botao(p, QRectF(r.right() - 16 - 92, y, 92, 22), "Permitir", True, lambda: self._cc_responder("allow", pid))
            self._botao(p, QRectF(r.right() - 16 - 92 - 8 - 76, y, 76, 22), "Negar", False, lambda: self._cc_responder("deny", pid))
            p.setPen(_ctxt3())
            p.setFont(fonte(8))
            fila = max(0, len(self.cc.get("permissoes") or []) - 1)
            try:   # tempo restante antes de o Claude Code perguntar no terminal
                espera = float(getattr(CC, "ESPERA_PADRAO", 25.0)) if CC is not None else 25.0
                resta = max(0, int(espera - (time.time() - float(pm.get("t", time.time())))))
            except Exception:  # noqa: BLE001
                resta = None
            partes = ([f"+{fila} na fila"] if fila else []) + ([f"{resta}s para responder"] if resta is not None else []) + ["Ctrl+Alt+Y"]
            p.drawText(QRectF(r.left() + 60, y, 170, 22), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText("  ·  ".join(partes), Qt.ElideRight, 170))
        elif tipo == "claude_fim":
            s = av["s"]
            desenhar_mascote(p, cx, cy - 4, 34, "ocioso", t, verde, (0.0, 0.0), "feliz")
            p.setPen(_ctxt())
            p.setFont(fonte(9.5, QFont.DemiBold))
            p.drawText(QRectF(r.left() + 60, r.top() + 10, r.width() - 76, 18), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(f"{s['projeto']} · Claude Code terminou", Qt.ElideRight, int(r.width() - 76)))
            p.setPen(_ctxt2())
            p.setFont(fonte(8.5))
            ult = (s.get("passos") or ["Tudo certo"])[-1]
            p.drawText(QRectF(r.left() + 60, r.top() + 29, r.width() - 76, 16), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(f"{s.get('n', 0)} passos · {ult}", Qt.ElideRight, int(r.width() - 76)))
            y = r.bottom() - 30
            sid = s.get("sid", "")
            self._botao(p, QRectF(r.right() - 16 - 44, y, 44, 22), "OK", False, lambda: self._cc_visto(sid))
            self._botao(p, QRectF(r.right() - 16 - 44 - 8 - 112, y, 112, 22), "Abrir terminal", True,
                        lambda: (_focar_terminal(), self._cc_visto(sid)))
        else:
            s = av["s"]
            desenhar_mascote(p, cx, cy, 32, "pensando", t, _ac(), (0.0, 0.0), None)
            p.setPen(_ctxt())
            p.setFont(fonte(9.5, QFont.DemiBold))
            p.drawText(QRectF(r.left() + 58, r.top() + 10, r.width() - 110, 18), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(f"{s['projeto']} · Claude Code", Qt.ElideRight, int(r.width() - 110)))
            p.setPen(_ctxt3())
            p.setFont(fonte(8))
            p.drawText(QRectF(r.right() - 90, r.top() + 10, 52, 18), Qt.AlignVCenter | Qt.AlignRight, f"passo {s.get('n', 0)}")
            passos = s.get("passos") or ["Começando..."]
            p.setPen(_ctxt2())
            p.setFont(fonte(9))
            pontos = "." * (1 + int(t * 2) % 3)
            p.drawText(QRectF(r.left() + 58, r.top() + 32, r.width() - 110, 18), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(passos[-1] + pontos, Qt.ElideRight, int(r.width() - 110)))
            if len(passos) > 1:
                p.setPen(_ctxt3())
                p.setFont(fonte(8))
                p.drawText(QRectF(r.left() + 58, r.top() + 50, r.width() - 110, 14), Qt.AlignVCenter | Qt.AlignLeft,
                           QFontMetrics(p.font()).elidedText(passos[-2], Qt.ElideRight, int(r.width() - 110)))
            # anel girando
            ang = int(-t * 300) % 360
            p.setPen(QPen(_ac(), 2.2, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(r.right() - 34, cy - 9, 18, 18), ang * 16, 100 * 16)

    def _cc_responder(self, decisao, pid):
        if CC is not None:
            CC.responder(decisao, pid)
        # o robo reage: aprovar anima, negar da um susto leve (a ilha so devolve a decisao; quem executa e o Claude Code)
        self.humor, self.humor_ate = ("feliz" if decisao == "allow" else "surpreso"), time.time() + 1.8
        try:   # aprovar reforca a rede de presenca; negar da um susto leve
            if getattr(self, "presenca", None) is not None:
                self.presenca.carinho(1.0 if decisao == "allow" else -0.3)
        except Exception:  # noqa: BLE001
            pass
        self.cc["permissoes"] = [x for x in self.cc.get("permissoes", []) if x["id"] != pid]

    def _cc_visto(self, sid):
        if CC is not None:
            CC.marcar_visto(sid)
        s = self.cc.get("sessoes", {}).get(sid)
        if s:
            s["visto"] = True

    # --------------------------------------------------------------------- painel
    def _painel(self, p, r, t):
        self.alvos, self.tiles_shelf, self.vol_rect, self.abas = [], [], None, []
        self.vol_sis_rect = None
        m = self.marg_int
        self.sliders_aj = []
        # todas as paginas no quadro do Inicio; troca de pagina (e de "tela" numa pagina comprida) desliza na horizontal
        painel_h = self._inicio_painel_h(r)
        quadro = QRectF(r.left() + m, r.top() + m - 4, r.width() - 2 * m, painel_h - (m - 4) - 12)
        import jarvis_paineis as _jp
        _jp.topo_inicio(self, p, quadro)          # faixa de cima parada (hora, Wi-Fi, volume, lua, sino, engrenagem)
        vis = quadro.adjusted(0, _jp.TOPO_FIXO_H, 0, 0)
        self._pg_vis = vis
        self._abas_rect = None
        if getattr(self, "_pg_ant", None) != self.pagina:        # trocou por fora (voz, clique): comeca na 1a tela
            self._pg_ant = self.pagina
            self._tela = getattr(self, "_tela_inicial", 0)
            self._tela_inicial = 0
        self._tela = max(0, min(self._n_telas(self.pagina) - 1, getattr(self, "_tela", 0)))
        tr = getattr(self, "_troca", None)
        agora = time.perf_counter()
        n_alvos = len(self.alvos)
        if tr and agora - tr["t0"] < self._DUR_TROCA:
            k = (agora - tr["t0"]) / self._DUR_TROCA
            e = 1 - (1 - k) ** 3                                  # sai rapido e assenta devagar
            larg = vis.width() + 48
            p.save()
            p.setOpacity(1.0 - 0.55 * e)
            self._desenhar_tela(p, vis, tr["de"][0], tr["de"][1], -tr["dir"] * e * larg, t)
            p.restore()
            del self.alvos[n_alvos:]                              # a que esta saindo nao recebe clique
            p.save()
            p.setOpacity(0.45 + 0.55 * e)
            self._desenhar_tela(p, vis, self.pagina, self._tela, tr["dir"] * (1 - e) * larg, t)
            p.restore()
            self.update()
        else:
            self._troca = None
            self._desenhar_tela(p, vis, self.pagina, self._tela, 0.0, t)
        self.alvos[n_alvos:] = [(a.intersected(vis), f) for a, f in self.alvos[n_alvos:] if a.intersects(vis)]
        n = self._n_telas(self.pagina)
        if n > 1:                     # pontinhos: em qual parte da pagina voce esta
            cx = vis.center().x() - (n - 1) * 7
            for i in range(n):
                p.setPen(Qt.NoPen)
                p.setBrush(_ac() if i == self._tela else _clinha(70))
                p.drawRoundedRect(QRectF(cx + i * 14 - (6 if i == self._tela else 3), vis.bottom() + 2, 12 if i == self._tela else 6, 6), 3, 3)
        self._barra_flutuante(p, r, painel_h)

    _DUR_TROCA = 0.42

    def _n_telas(self, pg) -> int:
        """Paginas compridas viram 2 ou 3 telas lado a lado (sem rolagem para baixo)."""
        if pg == 0:
            return 1
        vis_h = getattr(self, "_pg_vis", QRectF(0, 0, 0, 244)).height() or 244
        cont_h = float(self._ALTURA_PAGINA.get(pg, 0))
        return max(1, math.ceil((cont_h - 24) / vis_h))

    def _desenhar_tela(self, p, vis, pg, tela, dx, t) -> None:
        cont_h = max(vis.height(), float(self._ALTURA_PAGINA.get(pg, 0)))
        desloc = min(tela * vis.height(), cont_h - vis.height())
        p.save()
        p.setClipRect(vis)
        if pg == 0:
            self._pagina_inicio(p, vis.translated(dx, 0), t, com_topo=False)
        else:
            if _claro() and pg not in (1,):
                p = _PintorClaro(p)
            area = QRectF(vis.left() + dx, vis.top() - desloc, vis.width(), cont_h)
            if pg == 1:
                self._pagina_letra(p, area)
            else:
                self._cartao(p, area)
                [None, None, self._pagina_copiados, self._pagina_shelf, self._pagina_notas, self._pagina_trello,
                 self._pagina_audio, self._pagina_foco, self._pagina_habitos, self._pagina_lembretes, self._pagina_ajustes, self._pagina_robo, self._pagina_chat, self._pagina_rotinas, self._pagina_memoria, self._pagina_timers, self._pagina_dispositivos,
                 self._pagina_sistema, self._pagina_atalhos, self._pagina_todoist, self._pagina_reuniao][pg](p, area)
        p.restore()

    def _ir_para(self, pg, tela=0, direcao=None) -> None:
        """Vai para uma pagina (e tela) deslizando: para a direita se ela vem depois na ordem, para a esquerda se antes."""
        if (pg, tela) == (self.pagina, getattr(self, "_tela", 0)):
            return
        if direcao is None:
            menu = [i for i, _ in self._menu()]
            a = menu.index(self.pagina) if self.pagina in menu else 0
            b2 = menu.index(pg) if pg in menu else 0
            direcao = 1 if (b2, tela) > (a, getattr(self, "_tela", 0)) else -1
        self._troca = {"de": (self.pagina, getattr(self, "_tela", 0)), "t0": time.perf_counter(), "dir": direcao}
        self.pagina, self._pg_ant, self._tela = pg, pg, tela
        self.ultimo_dentro = time.time()
        self.update()

    # altura que cada pagina precisa (as antigas foram feitas para o painel alto de 404 px); as curtas nao rolam
    _ALTURA_PAGINA = {}   # toda pagina cabe numa tela so (sem telas extras)

    def _barra_flutuante(self, p, r, painel_h):
        """Coisinhas flutuantes do Inicio (modelo Kobi): pilula busca+microfone a esquerda e
        pilula de abas a direita, separadas do painel por um respiro transparente."""
        y = r.top() + painel_h + INICIO_GAP
        h = float(INICIO_BARRA_H)
        if y + h > r.bottom() + 2:
            return
        claro = bool(_config().get("tema_claro"))
        fundo = QColor(242, 244, 248, 252) if claro else QColor(16, 18, 24, 248)
        icone = QColor(42, 50, 66) if claro else QColor(205, 212, 230)
        acento = cor_estado("ocioso")

        def pilula(rect):
            for dy, alfa in ((5, 42), (3, 66), (1, 90)):      # sombra leve em camadas
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, alfa))
                p.drawRoundedRect(rect.adjusted(1, dy, -1, dy), h / 2, h / 2)
            p.setPen(QPen(QColor(0, 0, 0, 26) if claro else QColor(255, 255, 255, 26), 1))
            p.setBrush(fundo)
            p.drawRoundedRect(rect, h / 2, h / 2)

        # direita: Inicio (destacado, com rotulo) + musica, agenda, WhatsApp, tarefas, arquivos (ordem do Kobi)
        # todas as paginas do menu, a atual em destaque; a roda do mouse no painel passa de uma para outra
        menu = [i for i, _ in self._menu()]
        nomes = dict(self._menu())
        svg_de = {0: "inicio", 1: "musica", 9: "calendario", 19: "tarefas", 3: "pasta"}
        atual = self.pagina if self.pagina in menu else 0
        cabem = 7
        k = menu.index(atual)
        ini_j = max(0, min(len(menu) - cabem, k - 2))
        janela = [i for i in menu[ini_j:ini_j + cabem] if i != atual]
        abas = [(i, svg_de.get(i, "")) for i in janela] + [(12, "whatsapp")]
        fm_n = QFontMetrics(fonte(9.5, QFont.DemiBold))
        larg_atual = 44 + fm_n.horizontalAdvance(nomes.get(atual, "Início")) + 14
        larg_dir = larg_atual + 6 + len(abas) * 48 + 10
        larg_esq = 116.0
        total = larg_esq + 10 + larg_dir
        x = r.center().x() - total / 2
        esq = QRectF(x, y, larg_esq, h)
        dir_ = QRectF(x + larg_esq + 10, y, larg_dir, h)
        pilula(esq)
        pilula(dir_)
        # esquerda: lupa (pergunta rapida) + microfone (escuta)
        busca = QRectF(esq.left() + 6, y + 4, 50, h - 8)
        desenhar_icone_svg(p, "busca", busca.center().x(), busca.center().y(), 23, icone)
        self.alvos.append((busca, self.abrir_rapida))
        mic = QRectF(esq.left() + 60, y + 4, 50, h - 8)
        desenhar_icone_svg(p, "mic", mic.center().x(), mic.center().y(), 23,
                           acento if self.estado == "ouvindo" else icone)
        if self.mudo:
            p.setPen(QPen(icone, 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(mic.center().x() - 9, mic.center().y() - 10),
                       QPointF(mic.center().x() + 9, mic.center().y() + 10))
        self.alvos.append((mic, self._flutuante_mic))
        # direita: abas clicaveis (alvos, nao self.abas: sem arrastar/reordenar aqui)
        ini = QRectF(dir_.left() + 5, y + 4, larg_atual, h - 8)
        p.setPen(Qt.NoPen)
        p.setBrush(com_alfa(acento, 0.92))
        p.drawRoundedRect(ini, ini.height() / 2, ini.height() / 2)
        if atual in svg_de:
            desenhar_icone_svg(p, svg_de[atual], ini.left() + 22, ini.center().y(), 22, QColor(10, 14, 8))
        else:
            desenhar_icone(p, PAGINAS[atual][0], ini.left() + 22, ini.center().y(), 6.8, QColor(10, 14, 8))
        p.setPen(QColor(10, 14, 8))
        p.setFont(fonte(9.5, QFont.DemiBold))
        p.drawText(QRectF(ini.left() + 38, ini.top(), ini.width() - 42, ini.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, nomes.get(atual, "Início"))
        self.alvos.append((ini, lambda: self._ir_para(0)))
        x = ini.right() + 2
        for idx, nome_ic in abas:
            item = QRectF(x, y + 4, 46, h - 8)
            if nome_ic:
                desenhar_icone_svg(p, nome_ic, item.center().x(), item.center().y(), 24, icone)
            else:
                desenhar_icone(p, PAGINAS[idx][0], item.center().x(), item.center().y(), 7.0, icone)
            selo = self._selo_menu(idx)
            if idx == 12:
                try:
                    import jarvis_whatsapp as _zap
                    selo = str(len(_zap.CAIXA)) if _zap.CAIXA else ""
                except Exception:  # noqa: BLE001
                    selo = ""
            if selo and selo != "0%":
                fm = QFontMetrics(fonte(7, QFont.DemiBold))
                w = max(13.0, fm.horizontalAdvance(selo) + 7)
                bx = QRectF(item.right() - w + 1, item.top() - 1, w, 13)
                p.setPen(Qt.NoPen)
                p.setBrush(com_alfa(acento, 0.92))
                p.drawRoundedRect(bx, 6.5, 6.5)
                p.setPen(QColor(10, 14, 8))
                p.setFont(fonte(7, QFont.DemiBold))
                p.drawText(bx, Qt.AlignCenter, selo)
            if idx == 12:   # WhatsApp nao e o chat do Jarvis: responde a ultima ou abre o WhatsApp
                self.alvos.append((item, self._flutuante_zap))
            else:
                self.alvos.append((item, lambda idx=idx: self._ir_para(idx)))
            x += 48

    def _flutuante_zap(self):
        """Botao WhatsApp da barra flutuante: com mensagem recente, abre a resposta a ultima;
        sem nenhuma, abre o WhatsApp Desktop (whatsapp:). Nunca a pagina Conversa/chat."""
        caixa = []
        try:
            import jarvis_whatsapp as zap
            caixa = list(getattr(zap, "CAIXA", []) or [])
        except Exception:  # noqa: BLE001
            zap = None
        if caixa and caixa[-1].get("contato"):
            self._zap_responder(caixa[-1]["contato"])
            return
        def abrir():
            # WhatsApp Desktop (whatsapp:); se nao abrir, cai para o WhatsApp Web
            try:
                if zap is None or zap.abrir_conversa(""):
                    webbrowser.open("https://web.whatsapp.com")
            except Exception:  # noqa: BLE001
                webbrowser.open("https://web.whatsapp.com")
        threading.Thread(target=abrir, daemon=True).start()

    def _flutuante_mic(self):
        """Microfone da barra flutuante: desmuta se estiver mudo; senao chama a escuta (mesma acao do chat)."""
        try:
            if self.mudo:
                _jv().alternar_mudo()
                return
            self.fixa = False
            self.sobre = False
            _jv()._ui("ouvindo", "")
        except Exception:  # noqa: BLE001
            pass

    def _cabecalho_painel(self, p, r, t, topo):
        """Topo do painel: abas so com icones a esquerda; a direita o robozinho com a bateria, mic, pin, ajustes e sair."""
        b, gap = 38.0, 6.0
        h = 40.0
        acento = _ac()
        x = r.right() - self.marg_int
        cor_ic = QColor(52, 60, 76) if _claro() else QColor(190, 197, 216)

        def botao(rect, desenho, fn, ativo=False, perigo=False):
            p.setPen(QPen(_clinha(36 if _claro() else 22), 1))
            p.setBrush(QColor(255, 96, 112, 60) if perigo else _clinha(40 if ativo else 14))
            p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
            desenho(rect.center())
            self.alvos.append((rect, fn))

        # sair (precisa de um segundo clique)
        r_sair = QRectF(x - b, topo + (h - b) / 2, b, b)
        armado = time.time() < getattr(self, "_sair_ate", 0.0)

        def d_sair(c):
            if armado:
                p.setPen(QColor(178, 30, 46) if _claro() else QColor(255, 190, 196))
                p.setFont(fonte(7.5, QFont.DemiBold))
                p.drawText(r_sair, Qt.AlignCenter, "Sair?")
                return
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(cor_ic, 1.7, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(c.x() - 6.5, c.y() - 6, 13, 13), 130 * 16, 280 * 16)
            p.drawLine(QPointF(c.x(), c.y() - 8), QPointF(c.x(), c.y() - 1.5))

        def clicou_sair():
            if time.time() < getattr(self, "_sair_ate", 0.0):
                _sair_limpo()
            self._sair_ate = time.time() + 3.0
        botao(r_sair, d_sair, clicou_sair, perigo=armado)
        x -= b + gap
        # ajustes
        r_aj = QRectF(x - b, topo + (h - b) / 2, b, b)
        botao(r_aj, lambda c: desenhar_icone(p, "ajustes", c.x(), c.y(), 6.4, _ctxt() if self.pagina == 10 else cor_ic),
              lambda: self.abrir_central("inicio"), ativo=self.pagina == 10)
        x -= b + gap
        # pin (fixa o painel aberto)

        def d_pin(c):
            p.save()
            p.translate(c.x(), c.y())
            p.rotate(40)
            p.setPen(QPen(_ctxt() if self.fixa else cor_ic, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(_clinha(200) if self.fixa else Qt.NoBrush)
            p.drawRoundedRect(QRectF(-3.5, -8, 7, 9), 1.6, 1.6)
            p.drawLine(QPointF(-6, 1), QPointF(6, 1))
            p.drawLine(QPointF(0, 1), QPointF(0, 8))
            p.restore()
        r_pin = QRectF(x - b, topo + (h - b) / 2, b, b)
        botao(r_pin, d_pin, lambda: (setattr(self, "fixa", not self.fixa), setattr(self, "ultimo_dentro", time.time())), ativo=self.fixa)
        x -= b + gap
        # mic (mudo)
        r_mic = QRectF(x - b, topo + (h - b) / 2, b, b)
        botao(r_mic, lambda c: self._botao_mudo(p, c.x(), c.y()), lambda: None, ativo=self.mudo)
        self.alvo_mudo = r_mic
        x -= b + gap + 4
        # robozinho + bateria (de um aparelho Bluetooth conectado, ou a do PC)
        bat, carregando, origem = None, False, ""
        bt = self._bt_chips()
        if bt:
            bat, origem = bt[0]["bateria"], bt[0].get("nome", "")
        else:
            try:
                import jarvis_paineis
                am = jarvis_paineis.amostra()
                bat, carregando, origem = am.get("bat"), bool(am.get("carregando")), "PC"
            except Exception:  # noqa: BLE001
                pass
        fm = QFontMetrics(fonte(9.5, QFont.DemiBold))
        txt = f"{int(bat)}%" if bat is not None else ""
        w_bat = (fm.horizontalAdvance(txt) + 8 + 24 + 6) if txt else 0.0
        w_chip = 48.0 + w_bat
        chip = QRectF(x - w_chip, topo + (h - 38) / 2, w_chip, 38)
        p.setPen(QPen(_clinha(36 if _claro() else 22), 1))
        p.setBrush(_clinha(14))
        p.drawRoundedRect(chip, 19, 19)
        desenhar_mascote(p, chip.left() + 24, chip.center().y() + 1, 30, self.estado, t, cor_estado(self.estado),
                         self._olhar(chip.left() + 24, chip.center().y()), self._humor())
        if txt:
            p.setPen(_ctxt())
            p.setFont(fonte(9.5, QFont.DemiBold))
            p.drawText(QRectF(chip.left() + 46, chip.top(), fm.horizontalAdvance(txt) + 4, chip.height()), Qt.AlignVCenter | Qt.AlignLeft, txt)
            cx_a, cy_a = chip.right() - 6 - 12, chip.center().y()
            verde = QColor(61, 220, 151) if bat > 20 else QColor(255, 180, 84)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(_clinha(52), 2.4))
            p.drawEllipse(QPointF(cx_a, cy_a), 9, 9)
            p.setPen(QPen(verde, 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(cx_a - 9, cy_a - 9, 18, 18), 90 * 16, int(-max(0.04, min(1.0, bat / 100.0)) * 360 * 16))
            if carregando:
                raio = QPainterPath()
                raio.moveTo(cx_a + 1.5, cy_a - 5)
                raio.lineTo(cx_a - 3, cy_a + 0.8)
                raio.lineTo(cx_a, cy_a + 0.8)
                raio.lineTo(cx_a - 1.5, cy_a + 5)
                raio.lineTo(cx_a + 3, cy_a - 0.8)
                raio.lineTo(cx_a, cy_a - 0.8)
                raio.closeSubpath()
                p.setPen(Qt.NoPen)
                p.setBrush(verde)
                p.drawPath(raio)
        self.alvos.append((chip, lambda: (setattr(self, "pagina", 0), setattr(self, "ultimo_dentro", time.time()))))
        x = chip.left() - gap - 4
        self._abas_topo(p, QRectF(r.left() + 14, topo, x - (r.left() + 14), h))

    # ordem e nomes do menu lateral (o indice e o da lista PAGINAS; -1 = abrir a janela de conversa)
    _MENU = [(0, "Início"), (20, "Reunião"), (17, "Sistema"), (14, "Memória"), (5, "Tarefas"), (19, "Todoist"), (13, "Rotinas"), (8, "Hábitos"), (7, "Foco"), (15, "Timers"),
             (1, "Letra"), (2, "Copiados"), (3, "Shelf"), (4, "Notas"), (6, "Áudio"), (16, "Bluetooth"), (18, "Atalhos"), (11, "Robô")]

    def _menu(self, todas=False):
        """Paginas do painel na ordem escolhida em Ajustes > Paginas da ilha (config "menu_ordem"), sem as ocultas
        ("menu_ocultas"). Inicio nunca some. todas=True devolve tambem as ocultas (para a tela de ajuste)."""
        cfg = _config()
        rotulos = dict(self._MENU)
        chave_idx = {PAGINAS[i][0]: i for i, _ in self._MENU}
        seq = []
        for k in (cfg.get("menu_ordem") or []):
            i = chave_idx.get(str(k))
            if i is not None and i not in seq:
                seq.append(i)
        seq += [i for i, _ in self._MENU if i not in seq]
        ocultas = set(cfg.get("menu_ocultas") or [])
        fora = ("chat", "atalhos")   # conversa so no pop-up livre; atalhos se configuram na Central (Central > Atalhos)
        return [(i, rotulos[i]) for i in seq if PAGINAS[i][0] not in fora and (todas or i == 0 or PAGINAS[i][0] not in ocultas)]

    def _menu_mover(self, idx, passo):
        seq = [i for i, _ in self._menu(todas=True)]
        k = seq.index(idx)
        j = max(0, min(len(seq) - 1, k + passo))
        seq[k], seq[j] = seq[j], seq[k]
        _salvar_config("menu_ordem", [PAGINAS[i][0] for i in seq])
        _CFG["t"] = 0.0
        self.update()

    def _menu_alternar(self, idx):
        if idx == 0:
            return
        ocultas = list(_config().get("menu_ocultas") or [])
        k = PAGINAS[idx][0]
        if k in ocultas:
            ocultas.remove(k)
        else:
            ocultas.append(k)
        _salvar_config("menu_ocultas", ocultas)
        _CFG["t"] = 0.0
        self.update()

    def _menu_padrao(self):
        _salvar_config("menu_ordem", [])
        _salvar_config("menu_ocultas", [])
        _CFG["t"] = 0.0
        self.update()

    def _menu_exibido(self, arr=None):
        """Ordem das abas na tela; enquanto arrasta uma aba, ela ja aparece no lugar onde vai cair."""
        itens = self._menu()
        arr = arr or getattr(self, "_aba_arr", None)
        if not arr:
            return itens
        centros = getattr(self, "_centros_abas", {})
        if not centros:
            return itens
        x = arr["pos"].x()
        movel = next((it for it in itens if it[0] == arr["idx"]), None)
        if movel is None:
            return itens
        resto = [it for it in itens if it[0] != arr["idx"]]
        pos = sum(1 for i, _ in resto if centros.get(i, -1e9) < x)
        pos = max(1, pos)                          # Inicio fica sempre em primeiro
        arr["alvo_pos"] = pos
        return resto[:pos] + [movel] + resto[pos:]

    def _soltar_aba(self, arr) -> None:
        """Grava a nova ordem: a aba arrastada vai para antes da aba visivel que ficou depois dela."""
        visiveis = self._menu_exibido(arr)
        todas = [i for i, _ in self._menu(todas=True)]
        k = [i for i, _ in visiveis].index(arr["idx"])
        todas.remove(arr["idx"])
        if k + 1 < len(visiveis):
            todas.insert(todas.index(visiveis[k + 1][0]), arr["idx"])
        else:
            todas.append(arr["idx"])
        _salvar_config("menu_ordem", [PAGINAS[i][0] for i in todas])
        _CFG["t"] = 0.0

    def _menu_aba(self, idx, ponto) -> None:
        """Botao direito numa aba: ocultar, mostrar as ocultas, organizar e restaurar."""
        m = QMenu(self)
        rot = dict(self._MENU).get(idx, "")
        if idx > 0:
            a = QAction(f"Ocultar \"{rot}\"", self)
            a.triggered.connect(lambda: self._menu_alternar(idx))
            m.addAction(a)
        ocultas = [(i, r) for i, r in self._menu(todas=True) if i != 0 and PAGINAS[i][0] in set(_config().get("menu_ocultas") or [])]
        if ocultas:
            sub = m.addMenu("Mostrar página oculta")
            for i, r in ocultas:
                b = QAction(r, self)
                b.triggered.connect(lambda _=False, i=i: self._menu_alternar(i))
                sub.addAction(b)
        m.addSeparator()
        org = QAction("Organizar páginas…", self)
        org.triggered.connect(lambda: (setattr(self, "pagina", 10), setattr(self, "aj_secao", "paginas"),
                                       setattr(self, "fixa", True), setattr(self, "ultimo_dentro", time.time())))
        m.addAction(org)
        pad = QAction("Restaurar ordem padrão", self)
        pad.triggered.connect(self._menu_padrao)
        m.addAction(pad)
        dica = QAction("Dica: arraste um ícone para mudar a ordem", self)
        dica.setEnabled(False)
        m.addAction(dica)
        self.menu_aberto = True
        try:
            m.exec(ponto)
        finally:
            self.menu_aberto = False
            self.sobre = self.rect().contains(self.mapFromGlobal(QCursor.pos()))

    def _abas_topo(self, p, rect):
        """Barra de abas so com icones, no topo do painel (o nome da aba atual aparece no cabecalho).
        Arraste um icone para mudar a ordem; botao direito oculta."""
        p.setPen(QPen(_clinha(36 if _claro() else 22), 1))
        p.setBrush(_clinha(12))
        p.drawRoundedRect(rect, 19, 19)
        itens = self._menu_exibido()
        arr = getattr(self, "_aba_arr", None)
        n = len(itens)
        lado, gap = 34.0, 5.0
        total = n * lado + (n - 1) * gap
        rolagem_max = max(0.0, total - (rect.width() - 12))
        self._abas_rect = rect
        self._abas_rolagem_max = rolagem_max
        rolagem = max(0.0, min(rolagem_max, getattr(self, "_abas_rolagem", 0.0)))
        self._abas_rolagem = rolagem
        x = rect.left() + 6 - rolagem if rolagem_max > 0 else rect.left() + (rect.width() - total) / 2
        p.save()
        caminho = QPainterPath(); caminho.addRoundedRect(rect, 19, 19)
        p.setClipPath(caminho)
        acento = _ac()
        centros = {}
        for idx, rotulo in itens:
            item = QRectF(x, rect.top() + 2, lado, rect.height() - 4)
            ativa = idx == self.pagina
            if not arr:
                centros[idx] = item.center().x()
            if arr and idx == arr["idx"]:                     # aba sendo arrastada: pilula na cor de destaque
                p.setPen(QPen(com_alfa(_ac(), 0.9), 1.2))
                p.setBrush(com_alfa(_ac(), 0.28))
                p.drawRoundedRect(item, 15, 15)
            elif ativa:
                p.setPen(Qt.NoPen)
                p.setBrush(com_alfa(cor_estado("ocioso"), 0.85))   # aba ativa na cor do usuario
                p.drawRoundedRect(item, 15, 15)
            nome_ic = "chat" if idx < 0 else PAGINAS[idx][0]
            desenhar_icone(p, nome_ic, item.center().x(), item.center().y(), 6.4, QColor(10, 14, 8) if ativa else _ctxt2())
            selo = self._selo_menu(idx)
            if selo and selo != "0%":
                fm = QFontMetrics(fonte(7, QFont.DemiBold))
                w = max(13.0, fm.horizontalAdvance(selo) + 7)
                bx = QRectF(item.right() - w + 1, item.top() - 1, w, 13)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 160, 60))
                p.drawRoundedRect(bx, 6.5, 6.5)
                p.setPen(QColor(30, 18, 6))
                p.setFont(fonte(7, QFont.DemiBold))
                p.drawText(bx, Qt.AlignCenter, selo)
            self.abas.append((item, idx))
            x += lado + gap
        if not arr:
            self._centros_abas = centros
        p.restore()


    def _lateral(self, p, r, rect):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 9))
        p.drawRoundedRect(rect, 18, 18)
        alt, gap = 21.6, 1.0
        y = rect.top() + 8
        acento = _ac()
        for idx, rotulo in self._menu():
            item = QRectF(rect.left() + 8, y, rect.width() - 16, alt)
            ativa = idx == self.pagina
            if ativa:
                p.setPen(Qt.NoPen)
                p.setBrush(com_alfa(acento, 0.30))
                p.drawRoundedRect(item, 11, 11)
                p.setBrush(acento)
                p.drawRoundedRect(QRectF(item.left() + 2, item.center().y() - 7, 3, 14), 1.5, 1.5)
            nome_ic = "chat" if idx < 0 else PAGINAS[idx][0]
            desenhar_icone(p, nome_ic, item.left() + 20, item.center().y(), 6.0, QColor(255, 255, 255) if ativa else QColor(160, 167, 188))
            p.setPen(QColor(255, 255, 255) if ativa else QColor(185, 191, 210))
            p.setFont(fonte(9.5, QFont.DemiBold if ativa else QFont.Normal))
            p.drawText(QRectF(item.left() + 40, y, item.width() - 44, alt), Qt.AlignVCenter | Qt.AlignLeft, rotulo)
            selo = self._selo_menu(idx)
            if selo:
                fm = QFontMetrics(fonte(7.5, QFont.DemiBold))
                wsel = max(18.0, fm.horizontalAdvance(selo) + 12)
                bx = QRectF(item.right() - wsel - 6, item.center().y() - 8, wsel, 16)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 30))
                p.drawRoundedRect(bx, 8, 8)
                p.setPen(QColor(215, 220, 236))
                p.setFont(fonte(7.5, QFont.DemiBold))
                p.drawText(bx, Qt.AlignCenter, selo)
            self.abas.append((item, idx))
            y += alt + gap

    def _selo_menu(self, idx):
        """Contadorzinho ao lado do item do menu (tarefas pendentes, lembretes, agua)."""
        try:
            if idx == 19:
                T = self.dados.get("todoist") or {}
                hj = T.get("hoje")
                n = sum(1 for t in (T.get("tarefas") or []) if hj and t.get("dia", "9") <= hj) if T.get("conectado") else 0
                return str(n) if n else ""
            if idx == 5:
                T = self.dados.get("trello") or {}
                n = len(T.get("cartoes") or []) if T.get("conectado") else 0
                return str(n) if n else ""
            d = self._hab() or {}
            if idx == 15:
                n = len(self._timers())
                return str(n) if n else ""
            if idx == 16:
                n = sum(1 for d in (self.dados.get("bluetooth") or []) if d.get("conectado"))
                return str(n) if n else ""
            if idx == 13:
                n = len(self._rotinas())
                return str(n) if n else ""
            if idx == 9:
                n = len(d.get("lembretes") or [])
                return str(n) if n else ""
            if idx == 8:
                a = d.get("agua") or {}
                return f"{int(100 * a.get('ml', 0) / max(1, a.get('meta', 2000)))}%"
        except Exception:  # noqa: BLE001
            return ""
        return ""

    def _pagina_inicio(self, p, area, t, com_topo=True):
        try:
            import jarvis_paineis
            return jarvis_paineis.pagina_inicio(self, p, area, t, com_topo)
        except Exception as e:  # noqa: BLE001
            if not getattr(self, "_err_ini", False):
                self._err_ini = True
                print("inicio novo indisponivel, usando o antigo:", str(e)[:100], flush=True)
        return self._pagina_inicio_antigo(p, area, t)

    def _pagina_inicio_antigo(self, p, area, t):
        jv = sys.modules.get("jarvis_voz")
        nome = getattr(jv, "NOME", "amigo")
        acento = _ac()
        # --- nivel 1: saudacao + clima discreto
        p.setPen(QColor(250, 251, 255))
        p.setFont(fonte(21, QFont.Bold))
        p.drawText(QRectF(area.left(), area.top(), area.width() - 190, 32), Qt.AlignVCenter | Qt.AlignLeft, f"Olá, {nome}!")
        p.setPen(QColor(140, 148, 172))
        p.setFont(fonte(9))
        p.drawText(QRectF(area.left(), area.top() + 33, area.width() - 170, 16), Qt.AlignVCenter | Qt.AlignLeft,
                   'Escreva, fale ou diga "Jarvis, ..."')
        c = self.dados.get("clima")
        if c:
            icone_clima(p, area.right() - 152, area.top() + 24, 30, int(c.get("codigo", 0)))
            p.setPen(QColor(240, 243, 252))
            p.setFont(fonte(15, QFont.DemiBold))
            p.drawText(QRectF(area.right() - 132, area.top() + 4, 132, 24), Qt.AlignVCenter | Qt.AlignLeft, f"{int(round(c.get('temp', 0)))}°")
            p.setPen(QColor(140, 148, 172))
            p.setFont(fonte(8))
            p.drawText(QRectF(area.right() - 132, area.top() + 28, 132, 14), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(fonte(8)).elidedText(str(c.get("cidade", "")), Qt.ElideRight, 130))
        y = area.top() + 62
        # --- campo de conversa
        campo = QRectF(area.left(), y, area.width(), 38)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawRoundedRect(campo, 19, 19)
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(9.5))
        p.drawText(campo.adjusted(18, 0, -56, 0), Qt.AlignVCenter | Qt.AlignLeft, "Escreva ou fale com o Jarvis...")
        mic = QRectF(campo.right() - 33, campo.top() + 5, 28, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 26) if self.mudo else acento)
        p.drawEllipse(mic)
        self._icone_mic(p, mic.center().x(), mic.center().y() + 0.5, 13.0,
                        QColor(245, 247, 252) if self.mudo else QColor(18, 22, 40), self.mudo)
        if self.mudo:
            p.setPen(QColor(150, 158, 182))
            p.setFont(fonte(7.5))
            p.drawText(campo.adjusted(0, 0, -42, 0), Qt.AlignVCenter | Qt.AlignRight, "mudo")
        self.alvos.append((mic.adjusted(-5, -5, 5, 5), self._alternar_mudo))
        self.alvos.append((campo, self.abrir_chat))
        y += 38 + 16
        # --- nivel 2: bloco principal (conversa + musica)
        gap = 14.0
        h2 = 150.0
        w_m = 214.0
        chat = QRectF(area.left(), y, area.width() - w_m - gap, h2)
        self._cartao(p, chat)
        self._chat_resumo(p, chat, acento)
        musica = QRectF(chat.right() + gap, y, w_m, h2)
        self._cartao(p, musica)
        self._cartao_musica(p, musica, t)
        y += h2 + gap
        # --- nivel 3: resumos pequenos
        h3 = max(70.0, area.bottom() - y)
        w3 = (area.width() - 2 * gap) / 3
        xs = [area.left() + i * (w3 + gap) for i in range(3)]
        for x in xs:
            self._tile(p, QRectF(x, y, w3, h3))
        self._tile_agenda(p, QRectF(xs[0], y, w3, h3))
        self._tile_lembretes(p, QRectF(xs[1], y, w3, h3))
        self._tile_agua(p, QRectF(xs[2], y, w3, h3))

    def _tile(self, p, rect):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 11))
        p.drawRoundedRect(rect, 16, 16)

    def _tile_agenda(self, p, rect):
        self._rotulo(p, rect, "Agenda", _ac())
        ag = self.dados.get("agenda")
        agora = dt.datetime.now().astimezone()
        prox = None
        for ev in (ag or []):
            try:
                ini = dt.datetime.fromisoformat(ev["inicio"])
                fim = dt.datetime.fromisoformat(ev["fim"]) if ev.get("fim") else ini
            except (ValueError, KeyError):
                continue
            if (ev.get("dia_inteiro") or fim > agora) and (prox is None or ini < prox[0]):
                prox = (ini, ev.get("titulo") or ev.get("nome") or ev.get("resumo") or "Compromisso")
        if ag is None:
            txt1, txt2 = "Agenda desconectada", "jarvis --conectar-agenda"
        elif prox is None:
            txt1, txt2 = "Livre", "nenhum compromisso"
        else:
            d = prox[0].date()
            quando = "Hoje" if d == agora.date() else "Amanhã" if d == agora.date() + dt.timedelta(days=1) else prox[0].strftime("%d/%m")
            txt1, txt2 = f"{quando} {prox[0].strftime('%H:%M')}", prox[1]
        p.setPen(QColor(245, 247, 255))
        p.setFont(fonte(13, QFont.DemiBold))
        p.drawText(QRectF(rect.left() + 16, rect.top() + 30, rect.width() - 28, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(txt1, Qt.ElideRight, int(rect.width() - 32)))
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(rect.left() + 16, rect.top() + 53, rect.width() - 28, 16), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(txt2, Qt.ElideRight, int(rect.width() - 32)))

    def _hab_lembretes(self):
        d = self._hab()
        return (d or {}).get("lembretes") or []

    def _tile_lembretes(self, p, rect):
        self._rotulo(p, rect, "Lembretes", QColor(255, 120, 150))
        lem = self._hab_lembretes()
        p.setPen(QColor(245, 247, 255))
        p.setFont(fonte(20, QFont.Bold))
        p.drawText(QRectF(rect.left() + 16, rect.top() + 26, 60, 30), Qt.AlignVCenter | Qt.AlignLeft, str(len(lem)))
        prox = ""
        agora = dt.datetime.now()
        melhor = None
        for l in lem:
            if l.get("em"):
                cand = dt.datetime.fromtimestamp(l["em"])
            else:
                cand = None
                for h in l["horas"]:
                    try:
                        dia = dt.date.fromisoformat(l["data"]) if l.get("data") and not l.get("recorrente") else agora.date()
                        c = dt.datetime.combine(dia, dt.time(*map(int, h.split(":"))))
                        if c < agora and l.get("recorrente"):
                            c += dt.timedelta(days=1)
                        if c >= agora and (cand is None or c < cand):
                            cand = c
                    except Exception:  # noqa: BLE001
                        continue
            if cand and (melhor is None or cand < melhor[0]):
                melhor = (cand, l["texto"])
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(8.5))
        if melhor:
            prox = f"próximo {melhor[0].strftime('%H:%M')} · {melhor[1]}"
        else:
            prox = "nenhum agendado" if not lem else "ativos"
        p.drawText(QRectF(rect.left() + 16, rect.top() + 56, rect.width() - 28, 16), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(prox, Qt.ElideRight, int(rect.width() - 32)))

    def _tile_agua(self, p, rect):
        azul = QColor(88, 190, 255)
        self._rotulo(p, rect, "Água hoje", azul)
        d = self._hab()
        a = (d or {}).get("agua") or {"ml": 0, "meta": 2000}
        p.setPen(QColor(245, 247, 255))
        p.setFont(fonte(20, QFont.Bold))
        p.drawText(QRectF(rect.left() + 16, rect.top() + 26, 110, 30), Qt.AlignVCenter | Qt.AlignLeft,
                   f"{a['ml'] / 1000:.2f}".replace(".", ",") + " L")
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(rect.left() + 100, rect.top() + 30, rect.width() - 112, 24), Qt.AlignVCenter | Qt.AlignRight,
                   f"de {a['meta'] / 1000:.1f} L".replace(".", ","))
        barra = QRectF(rect.left() + 16, rect.bottom() - 18, rect.width() - 32, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawRoundedRect(barra, 3, 3)
        p.setBrush(azul)
        p.drawRoundedRect(QRectF(barra.left(), barra.top(), barra.width() * min(1.0, a["ml"] / max(1, a["meta"])), 6), 3, 3)
        self.alvos.append((rect, lambda: setattr(self, "pagina", 8)))

    def _chat_resumo(self, p, rect, acento):
        self._rotulo(p, rect, "Conversa", acento)
        jv = sys.modules.get("jarvis_voz")
        msgs = list(getattr(jv, "_CHAT", []) or [])[-3:]
        if not msgs:
            return self._vazio(p, rect, 'Sem conversas ainda. Fale com o Jarvis ou clique no campo acima para escrever.')
        fm = QFontMetrics(fonte(8.5))
        y = rect.bottom() - 14
        for m in reversed(msgs):
            voce = m.get("papel") == "voce"
            txt = " ".join(str(m.get("texto", "")).split())
            largura = min(rect.width() - 36, fm.horizontalAdvance(txt) + 22)
            txt = fm.elidedText(txt, Qt.ElideRight, int(rect.width() - 58))
            largura = min(rect.width() - 36, fm.horizontalAdvance(txt) + 22)
            alt = 26.0
            y -= alt
            if y < rect.top() + 30:
                break
            x = rect.right() - 12 - largura if voce else rect.left() + 12
            b = QRectF(x, y, largura, alt)
            p.setPen(Qt.NoPen)
            p.setBrush(com_alfa(acento, 0.38) if voce else QColor(255, 255, 255, 22))
            p.drawRoundedRect(b, 11, 11)
            p.setPen(QColor(240, 243, 252))
            p.setFont(fonte(8.5))
            p.drawText(b, Qt.AlignCenter, txt)
            y -= 7

    def _linhas(self, p, area, itens, clicavel, vazio, rodape):
        if not itens:
            return self._vazio(p, area, vazio)
        alt = 31
        y = area.top() + 8
        fm = QFontMetrics(fonte(9))
        for item in itens[:5]:
            rect = QRectF(area.left() + 8, y, area.width() - 16, alt - 4)
            if clicavel:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 14))
                p.drawRoundedRect(rect, 10, 10)
                self.alvos.append((rect, lambda t=item: QApplication.clipboard().setText(t)))
            p.setPen(QColor(235, 238, 247))
            p.setFont(fonte(9))
            p.drawText(rect.adjusted(12, 0, -12, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(" ".join(item.split()), Qt.ElideRight, int(rect.width() - 24)))
            y += alt
        p.setPen(QColor(150, 158, 178))
        p.setFont(fonte(7.5))
        p.drawText(QRectF(area.left() + 14, area.bottom() - 18, area.width() - 28, 12), Qt.AlignLeft, rodape)
        if len(itens) > 5:
            p.drawText(QRectF(area.left() + 14, area.bottom() - 18, area.width() - 28, 12), Qt.AlignRight, f"+{len(itens) - 5} mais")

    def _pagina_sistema(self, p, area):
        import jarvis_paineis
        jarvis_paineis.pagina_sistema(self, p, area)

    def _pagina_atalhos(self, p, area):
        import jarvis_paineis
        jarvis_paineis.pagina_atalhos(self, p, area)

    def _foco_enviar(self):
        import jarvis_paineis
        jarvis_paineis.tarefa_add(self.foco_campo.text())
        self.foco_campo.clear()

    def _pagina_copiados(self, p, area):
        try:
            import jarvis_paineis
            return jarvis_paineis.pagina_copiados(self, p, area)
        except Exception as e:  # noqa: BLE001
            print("copiados novo indisponivel:", str(e)[:100], flush=True)
        self._linhas(p, area, self.copiados, True, "Nada copiado ainda. Copie um texto e ele aparece aqui.",
                     "Clique em um item para copiar de novo. Fica só na memória; senhas de gerenciadores são ignoradas.")

    def _pagina_notas(self, p, area):
        self._linhas(p, area, self.dados.get("notas") or [], False, "Sem anotações. Diga: \"Jarvis, anota ligar para o cliente\".",
                     "Diga: \"Jarvis, anota ...\"  ·  \"Jarvis, leia minhas anotações\"")

    # --- letra sincronizada (fundo nas cores do album)
    def _pagina_letra(self, p, area):
        g = QLinearGradient(0, area.top(), 0, area.bottom())
        if _claro():   # fundo claro derivado da capa; letra escura (branca sumia)
            g.setColorAt(0, com_alfa(self.cor_capa.lighter(205), 0.92))
            g.setColorAt(1, com_alfa(self.cor_capa.lighter(238), 0.96))
        else:
            g.setColorAt(0, com_alfa(self.cor_capa.lighter(125), 0.80))
            g.setColorAt(1, com_alfa(self.cor_capa.darker(170), 0.85))
        p.setBrush(QBrush(g))
        p.setPen(QPen(_clinha(40), 1))
        p.drawRoundedRect(area, 18, 18)
        m = self.dados.get("musica")
        L = self.letra
        if not m:
            return self._vazio(p, area, "Nada tocando.")
        if L is None or L.get("id") != m.get("id"):
            return self._vazio(p, area, "Buscando a letra...")
        linhas = L.get("linhas") or []
        if not linhas:
            return self._vazio(p, area, "Sem letra sincronizada para esta música.")
        pos = self._pos_ms() / 1000.0 + 0.2
        tempos = L["tempos"]
        i = bisect.bisect_right(tempos, pos) - 1
        cur = -1.0
        if i >= 0:
            prog = max(0.0, min(1.0, (pos - tempos[i]) / 0.45))
            cur = (i - 1) + prog * prog * (3 - 2 * prog)   # ao trocar de linha, rola suave da anterior para a nova
        centro = area.center().y()
        alt_l = 36
        p.save()
        p.setClipRect(area.adjusted(0, 6, 0, -6))
        for k in range(max(0, i - 4), min(len(linhas), i + 5)):
            dist = k - cur
            y = centro + dist * alt_l
            alfa = max(0.0, 1.0 - abs(dist) * 0.38)
            tam = 13.0 - min(abs(dist), 2.0) * 1.3
            p.setPen(com_alfa(QColor(16, 20, 28) if _claro() else QColor(255, 255, 255), alfa))
            p.setFont(fonte(tam, QFont.Bold if abs(dist) < 0.5 else QFont.DemiBold))
            txt = linhas[k][1].strip() or "♪"
            p.drawText(QRectF(area.left() + 28, y - alt_l / 2, area.width() - 56, alt_l), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(txt, Qt.ElideRight, int(area.width() - 56)))
        p.restore()

    # --- shelf de arquivos
    def _icone_arquivo(self, caminho):
        pm = self.icones_cache.get(caminho)
        if pm is None:
            try:
                pm = QFileIconProvider().icon(QFileInfo(caminho)).pixmap(36, 36)
            except Exception:  # noqa: BLE001
                pm = QPixmap()
            self.icones_cache[caminho] = pm
        return pm

    def _limpar_shelf(self):
        self.shelf.clear()
        _salvar_shelf(self.shelf)

    def _remover_shelf(self, caminho):
        if caminho in self.shelf:
            self.shelf.remove(caminho)
            _salvar_shelf(self.shelf)


    def _shelf_acao(self, caminho, formato):
        _jv().ARQUIVO_ATUAL[0] = caminho
        if formato == "ocr":
            threading.Thread(target=lambda: _jv().ocr_acao({"op": "arquivo"}), daemon=True).start()
        else:
            threading.Thread(target=lambda: _jv().shelf_acao({"formato": formato}), daemon=True).start()

    def _pagina_shelf(self, p, area):
        agora = time.time()
        if self.arrastando:
            azul = QColor(CORES["falando"])
            pulso = 0.5 + 0.5 * math.sin(agora * 5)
            zona = area.adjusted(4, 4, -4, -4)
            for k, (gr, al) in enumerate(((7, 0.07), (4, 0.12), (2, 0.2))):
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(com_alfa(azul, al * (0.6 + 0.8 * pulso)), gr))
                p.drawRoundedRect(zona, 16, 16)
            p.setBrush(com_alfa(azul, 0.07 + 0.08 * pulso))
            pen = QPen(azul, 1.8, Qt.CustomDashLine)
            pen.setDashPattern([4, 4])
            pen.setDashOffset(-agora * 14)           # tracejado "andando"
            p.setPen(pen)
            p.drawRoundedRect(zona, 16, 16)
            # seta pulando para baixo
            ax, ay = area.center().x(), area.bottom() - 20 + math.sin(agora * 6) * 3
            p.setPen(QPen(com_alfa(azul, 0.9), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(QPointF(ax, ay - 9), QPointF(ax, ay))
            p.drawLine(QPointF(ax - 5, ay - 5), QPointF(ax, ay))
            p.drawLine(QPointF(ax + 5, ay - 5), QPointF(ax, ay))
        elif agora - self.drop_t < 0.9:
            # onda de confirmacao ao soltar
            f = (agora - self.drop_t) / 0.9
            verde = QColor(120, 230, 160)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(com_alfa(verde, 1.0 - f), 3.0 * (1.0 - f) + 0.5))
            cx, cy = area.center().x(), area.center().y()
            rr = 10 + f * max(area.width(), area.height()) * 0.55
            p.drawEllipse(QPointF(cx, cy), rr, rr * 0.7)
            p.setPen(Qt.NoPen)
            for k in range(8):
                ang = k * math.pi / 4 + f
                d = rr * (0.6 + 0.4 * f)
                p.setBrush(com_alfa(verde, 1.0 - f))
                p.drawEllipse(QPointF(cx + math.cos(ang) * d, cy + math.sin(ang) * d * 0.7), 2.6 * (1 - f) + 0.8, 2.6 * (1 - f) + 0.8)
        if not self.shelf:
            desenhar_icone(p, "shelf", area.center().x(), area.center().y() - 30, 14, QColor(200, 206, 224))
            p.setPen(QColor(215, 220, 234))
            p.setFont(fonte(9.5, QFont.DemiBold))
            p.drawText(QRectF(area.left() + 20, area.center().y() - 6, area.width() - 40, 70), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                       "Solte aqui para guardar" if self.arrastando else
                       "Arraste arquivos para cá e eles ficam guardados.\nDepois é só arrastar de volta para onde quiser.")
            return
        botao = QRectF(area.right() - 100, area.top() + 8, 90, 22)
        p.setPen(QPen(QColor(255, 120, 120, 120), 1))
        p.setBrush(QColor(255, 90, 90, 30))
        p.drawRoundedRect(botao, 11, 11)
        p.setPen(QColor(255, 150, 150))
        p.setFont(fonte(8, QFont.DemiBold))
        p.drawText(botao, Qt.AlignCenter, "Limpar tudo")
        self.alvos.append((botao, self._limpar_shelf))
        p.setPen(QColor(160, 168, 190))
        p.drawText(QRectF(area.left() + 16, area.top() + 8, 200, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{len(self.shelf)} {'ITEM' if len(self.shelf) == 1 else 'ITENS'}")
        tw, th = 96, 76
        cols = max(1, int((area.width() - 16) // tw))
        x0 = area.left() + 8 + ((area.width() - 16) - cols * tw) / 2
        y0 = area.top() + 36
        for i, c in enumerate(self.shelf[:cols * 2]):
            col, lin = i % cols, i // cols
            rect = QRectF(x0 + col * tw, y0 + lin * th, tw - 6, th - 4)
            p.setPen(QPen(QColor(255, 255, 255, 24), 1))
            p.setBrush(QColor(255, 255, 255, 14))
            p.drawRoundedRect(rect, 12, 12)
            pm = self._icone_arquivo(c)
            if not pm.isNull():
                p.drawPixmap(QPointF(rect.center().x() - 18, rect.top() + 8), pm)
            p.setPen(QColor(235, 238, 247))
            p.setFont(fonte(8))
            p.drawText(QRectF(rect.left() + 4, rect.top() + 48, rect.width() - 8, 16), Qt.AlignHCenter | Qt.AlignVCenter,
                       QFontMetrics(p.font()).elidedText(os.path.basename(c), Qt.ElideMiddle, int(rect.width() - 8)))
            x_ = QRectF(rect.right() - 17, rect.top() + 3, 14, 14)
            p.setPen(QColor(170, 176, 196))
            p.setFont(fonte(9, QFont.Bold))
            p.drawText(x_, Qt.AlignCenter, "×")
            self.alvos.append((x_, lambda c=c: self._remover_shelf(c)))
            self.tiles_shelf.append((rect, c))

        # acoes do ultimo arquivo: converter sem precisar falar
        ultimo = self.shelf[-1]
        rotulos = [("PDF", "pdf"), ("PNG", "png"), ("JPG", "jpg"), ("ZIP", "zip"), ("Ler texto", "ocr")]
        cw2 = 62
        x = area.center().x() - (len(rotulos) * (cw2 + 8) - 8) / 2
        for rotulo, formato in rotulos:
            r = QRectF(x, area.bottom() - 34, cw2, 26)
            p.setBrush(QColor(182, 230, 30, 28)); p.setPen(QPen(QColor(182, 230, 30, 160), 1))
            p.drawRoundedRect(r, 13, 13)
            p.setPen(QColor(230, 245, 200)); p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(r, Qt.AlignCenter, rotulo)
            self.alvos.append((r, lambda f=formato, c=ultimo: self._shelf_acao(c, f)))
            x += cw2 + 8
        extra = len(self.shelf) - cols * 2
        if extra > 0:
            p.setPen(QColor(160, 168, 190))
            p.setFont(fonte(8))
            p.drawText(QRectF(area.right() - 80, area.bottom() - 20, 70, 14), Qt.AlignRight, f"+{extra} itens")

    # --- trello
    def _prazo_curto(self, iso: str):
        try:
            d = dt.datetime.fromisoformat(iso).astimezone()
        except ValueError:
            return ""
        hoje = dt.datetime.now().astimezone().date()
        if d.date() == hoje:
            return f"Hoje {d:%H:%M}"
        if d.date() == hoje + dt.timedelta(days=1):
            return f"Amanhã {d:%H:%M}"
        if d.date() < hoje:
            return f"Venceu {d:%d/%m}"
        return ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"][d.weekday()] + f" {d:%d/%m}"

    def _pagina_trello(self, p, area):
        T = self.dados.get("trello")
        if not T:
            return self._vazio(p, area, "Buscando seus cartões...")
        if not T.get("conectado"):
            return self._vazio(p, area, "Conecte o Trello:\njarvis --conectar-trello")
        cs = T.get("cartoes") or []
        if not cs:
            return self._vazio(p, area, "Nenhum cartão atrasado ou com prazo nos próximos 7 dias.")
        y = area.top() + 8
        hoje = dt.datetime.now().astimezone().date()
        n_tr = max(1, int((area.height() - 28) // 33))
        for c in cs[:n_tr]:
            rect = QRectF(area.left() + 8, y, area.width() - 16, 29)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 14))
            p.drawRoundedRect(rect, 10, 10)
            try:
                d = dt.datetime.fromisoformat(c["due"]).astimezone()
            except ValueError:
                d = None
            cor = QColor(255, 107, 107) if c.get("atrasado") else (QColor(255, 196, 92) if d and d.date() == hoje else _ac())
            p.setBrush(cor)
            p.drawRoundedRect(QRectF(rect.left() + 8, rect.top() + 7, 3.5, rect.height() - 14), 1.7, 1.7)
            rotulo = self._prazo_curto(c["due"])
            larg_rot = QFontMetrics(fonte(8, QFont.DemiBold)).horizontalAdvance(rotulo) + 6
            p.setPen(QColor(240, 243, 250))
            p.setFont(fonte(9))
            texto = f"{c['nome']}   ·   {c.get('lista', '')}"
            p.drawText(QRectF(rect.left() + 20, rect.top(), rect.width() - 28 - larg_rot, rect.height()), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(texto, Qt.ElideRight, int(rect.width() - 28 - larg_rot)))
            p.setPen(cor)
            p.setFont(fonte(8, QFont.DemiBold))
            p.drawText(QRectF(rect.right() - larg_rot - 10, rect.top(), larg_rot, rect.height()), Qt.AlignVCenter | Qt.AlignRight, rotulo)
            self.alvos.append((rect, lambda u=c.get("url", ""): webbrowser.open(u) if u else None))
            y += 33
        if len(cs) > n_tr:
            p.setPen(QColor(150, 158, 178))
            p.setFont(fonte(7.5))
            p.drawText(QRectF(area.left() + 14, area.bottom() - 16, area.width() - 28, 12), Qt.AlignRight, f"+{len(cs) - n_tr} cartões")

    # --- todoist
    def _todoist_concluir(self, t) -> None:
        T = self.dados.get("todoist") or {}
        T["tarefas"] = [x for x in (T.get("tarefas") or []) if x.get("id") != t.get("id")]      # some na hora

        def rodar():
            jv = _jv()
            if not jv.todoist_concluir_id(t.get("id")):
                _log_musica("todoist: nao consegui concluir")
        threading.Thread(target=rodar, daemon=True).start()

    def _pagina_todoist(self, p, area):
        T = self.dados.get("todoist")
        if not T:
            return self._vazio(p, area, "Buscando suas tarefas...")
        if not T.get("conectado"):
            return self._vazio(p, area, "Conecte o Todoist:\njarvis --conectar-todoist")
        ts = T.get("tarefas") or []
        if not ts:
            return self._vazio(p, area, "Nada atrasado nem marcado para os próximos 7 dias. 🎉")
        hoje = T.get("hoje") or dt.date.today().isoformat()
        amanha = (dt.date.fromisoformat(hoje) + dt.timedelta(days=1)).isoformat()
        leitura = bool(T.get("somente_leitura"))
        y = area.top() + 6
        grupo_ant = None
        linhas = 0
        for t in ts:
            if y > area.bottom() - 34:
                break
            dia = t.get("dia", hoje)
            if dia < hoje:
                grupo, cor = "ATRASADAS", QColor(255, 107, 107)
            elif dia == hoje:
                grupo, cor = "HOJE", QColor(255, 196, 92)
            elif dia == amanha:
                grupo, cor = "AMANHÃ", _ac()
            else:
                grupo, cor = "PRÓXIMOS DIAS", QColor(150, 158, 178)
            if grupo != grupo_ant:
                p.setPen(cor)
                p.setFont(fonte(7.5, QFont.DemiBold))
                p.drawText(QRectF(area.left() + 14, y, 200, 12), Qt.AlignLeft | Qt.AlignVCenter, grupo)
                y += 14
                grupo_ant = grupo
            rect = QRectF(area.left() + 8, y, area.width() - 16, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 14))
            p.drawRoundedRect(rect, 9, 9)
            bola = QRectF(rect.left() + 8, rect.center().y() - 7, 14, 14)
            p.setPen(QPen(cor, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(bola)
            rot = ("↻ " if t.get("rec") else "") + (t.get("hora") or (dt.date.fromisoformat(dia).strftime("%d/%m") if grupo in ("ATRASADAS", "PRÓXIMOS DIAS") else ""))
            larg_rot = QFontMetrics(fonte(8, QFont.DemiBold)).horizontalAdvance(rot) + 6 if rot else 0
            p.setPen(QColor(240, 243, 250))
            p.setFont(fonte(9))
            p.drawText(QRectF(rect.left() + 30, rect.top(), rect.width() - 40 - larg_rot, rect.height()), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(t.get("nome", ""), Qt.ElideRight, int(rect.width() - 40 - larg_rot)))
            if rot:
                p.setPen(cor)
                p.setFont(fonte(8, QFont.DemiBold))
                p.drawText(QRectF(rect.right() - larg_rot - 10, rect.top(), larg_rot, rect.height()), Qt.AlignVCenter | Qt.AlignRight, rot)
            if not leitura and t.get("id"):
                self.alvos.append((bola.adjusted(-5, -5, 5, 5), lambda t=t: self._todoist_concluir(t)))
            y += 27
            linhas += 1
        p.setPen(QColor(150, 158, 178))
        p.setFont(fonte(7.5))
        dica = "Só leitura (link do calendário)" if leitura else "Clique na bolinha para concluir  ·  ou diga: \"Jarvis, cria uma tarefa no Todoist...\""
        p.drawText(QRectF(area.left() + 14, area.bottom() - 16, area.width() - 28, 12), Qt.AlignLeft, dica)
        if linhas < len(ts):
            p.drawText(QRectF(area.left() + 14, area.bottom() - 16, area.width() - 28, 12), Qt.AlignRight, f"+{len(ts) - linhas} tarefas")

    # --- troca de saida de audio
    def _pagina_audio(self, p, area):
        p.setPen(QColor(160, 168, 190))
        p.setFont(fonte(7.5, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 16, area.top() + 8, 220, 14), Qt.AlignLeft, "ONDE O SOM SAI")
        if not self.saidas:
            return self._vazio(p, QRectF(area.left(), area.top() + 6, area.width(), area.height()),
                               "Procurando os dispositivos...\n(Na primeira vez o Jarvis instala um módulo de áudio do Windows.)")
        y = area.top() + 28
        lin_a = max(1, int((area.height() - 28 - 20) // 32))
        cols_a = 2 if len(self.saidas) > lin_a else 1      # duas colunas: cabe numa tela so
        col_w = (area.width() - 16 - 8 * (cols_a - 1)) / cols_a
        y0 = y
        for n_a, sd in enumerate(self.saidas[:lin_a * cols_a]):
            y = y0 + (n_a % lin_a) * 32
            rect = QRectF(area.left() + 8 + (n_a // lin_a) * (col_w + 8), y, col_w, 28)
            ativo = sd.get("padrao")
            p.setPen(QPen(_ac(150) if ativo else QColor(255, 255, 255, 20), 1))
            p.setBrush(_ac(46) if ativo else QColor(255, 255, 255, 12))
            p.drawRoundedRect(rect, 10, 10)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(61, 220, 151) if ativo else QColor(255, 255, 255, 50))
            p.drawEllipse(QPointF(rect.left() + 16, rect.center().y()), 4, 4)
            p.setPen(QColor(240, 243, 250) if ativo else QColor(205, 211, 226))
            p.setFont(fonte(9, QFont.DemiBold if ativo else QFont.Normal))
            p.drawText(rect.adjusted(30, 0, -12, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(sd["nome"], Qt.ElideRight, int(rect.width() - 44)))
            self.alvos.append((rect, lambda i=sd["id"]: self._trocar_saida(i)))
        p.setPen(QColor(150, 158, 178))
        p.setFont(fonte(7.5))
        p.drawText(QRectF(area.left() + 14, area.bottom() - 16, area.width() - 28, 12), Qt.AlignLeft,
                   "Clique para trocar  ·  ou diga: \"Jarvis, troca o áudio para o fone\"")

    # --- ajustes
    def _botao_painel(self, p, rect, texto, forte, fn):
        self._botao(p, rect, texto, forte, fn)
        self.alvos.append(self.alvos_aviso.pop())

    def _hab_acao(self, fn, *a):
        def run():
            jv = sys.modules.get("jarvis_voz")
            H = getattr(jv, "HAB", None)
            if H:
                ok, msg = getattr(H, fn)(*a)
                self._hab_t = 0
                self.update()
                if fn == "agua_add" and ok:
                    self.mudar_estado("ok", ("+%d ml" % (a[0] or H.D["agua"]["copo_ml"])) if a[0] >= 0 else "Tirei")
        threading.Thread(target=run, daemon=True).start()

    def _pagina_foco(self, p, area):
        try:
            import jarvis_paineis
            return jarvis_paineis.pagina_foco(self, p, area)
        except Exception as e:  # noqa: BLE001
            print("foco novo indisponivel:", str(e)[:100], flush=True)
        d = self._hab()
        if not d:
            return self._vazio(p, area, "Modo foco indisponível.")
        f = d["foco"]
        azul, verde = _ac(), QColor(61, 220, 151)
        ativo = bool(f["fase"])
        cor = verde if f["fase"] == "pausa" else azul
        # anel grande
        cx, cy, rad = area.left() + 105, area.center().y(), 62
        anel = QRectF(cx - rad, cy - rad, 2 * rad, 2 * rad)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 32), 7))
        p.drawEllipse(anel)
        frac = f["restante"] / max(1, f["dur"]) if ativo else 0.0
        if ativo:
            p.setPen(QPen(cor, 7, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(anel, 90 * 16, int(-360 * 16 * frac))
        m, s_ = divmod(int(f["restante"]) if ativo else 25 * 60, 60)
        p.setPen(QColor(245, 247, 255) if ativo else QColor(150, 158, 180))
        p.setFont(fonte(21, QFont.DemiBold))
        p.drawText(QRectF(cx - rad, cy - 20, 2 * rad, 34), Qt.AlignCenter, f"{m:02d}:{s_:02d}")
        p.setPen(QColor(160, 168, 190))
        p.setFont(fonte(8, QFont.DemiBold))
        p.drawText(QRectF(cx - rad, cy + 14, 2 * rad, 16), Qt.AlignCenter,
                   {"foco": "EM FOCO", "pausa": "PAUSA"}.get(f["fase"], "PRONTO"))
        # botoes
        x0 = area.left() + 190
        if ativo:
            self._botao_painel(p, QRectF(x0, area.top() + 18, 92, 26), "Parar", True, lambda: self._hab_acao("foco_parar"))
        else:
            self._botao_painel(p, QRectF(x0, area.top() + 18, 92, 26), "Iniciar 25 min", True, lambda: self._hab_acao("foco_iniciar", 25))
            self._botao_painel(p, QRectF(x0 + 100, area.top() + 18, 56, 26), "50 min", False, lambda: self._hab_acao("foco_iniciar", 50))
            self._botao_painel(p, QRectF(x0 + 162, area.top() + 18, 56, 26), "15 min", False, lambda: self._hab_acao("foco_iniciar", 15))
        # blocos de hoje
        p.setPen(QColor(200, 206, 224))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(QRectF(x0, area.top() + 54, 300, 16), Qt.AlignVCenter | Qt.AlignLeft,
                   f"Hoje: {f['blocos']} bloco{'s' if f['blocos'] != 1 else ''} · {f['min']} min")
        p.setPen(Qt.NoPen)
        for i in range(min(12, max(4, f["blocos"]))):
            p.setBrush(azul if i < f["blocos"] else QColor(255, 255, 255, 26))
            p.drawEllipse(QPointF(x0 + 7 + i * 17, area.top() + 84), 5.5, 5.5)
        # semana
        sem = f["semana"]
        topo = max([v for _, v in sem] + [60])
        bx, by, bh = x0, area.bottom() - 26, 110
        passo = min(56.0, (area.width() - 190 - 24) / 7)
        for i, (lab, v) in enumerate(sem):
            h = bh * v / topo
            p.setBrush(azul if i == len(sem) - 1 else _ac(110))
            p.drawRoundedRect(QRectF(bx + i * passo, by - max(3, h), 30, max(3, h)), 5, 5)
            p.setPen(QColor(150, 158, 180))
            p.setFont(fonte(7))
            p.drawText(QRectF(bx + i * passo - 8, by + 3, 46, 12), Qt.AlignCenter, lab)
            p.setPen(Qt.NoPen)

    def _pagina_habitos(self, p, area):
        d = self._hab()
        if not d:
            return self._vazio(p, area, "Hábitos indisponíveis.")
        a = d["agua"]
        azul = QColor(88, 190, 255)
        # copo
        gx, gy, gw, gh = area.left() + 34, area.top() + 24, 70, 120
        frac = min(1.0, a["ml"] / max(1, a["meta"]))
        nivel = gh * frac
        p.save()
        copo = QPainterPath()
        copo.moveTo(gx, gy)
        copo.lineTo(gx + gw, gy)
        copo.lineTo(gx + gw - 9, gy + gh)
        copo.lineTo(gx + 9, gy + gh)
        copo.closeSubpath()
        p.setClipPath(copo)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(88, 190, 255, 150))
        t = time.time()
        topo = gy + gh - nivel
        onda = QPainterPath()
        onda.moveTo(gx - 4, gy + gh + 2)
        onda.lineTo(gx - 4, topo)
        for i in range(0, int(gw) + 9, 6):
            onda.lineTo(gx - 4 + i, topo + math.sin(t * 2.4 + i / 9.0) * 2.2)
        onda.lineTo(gx + gw + 4, gy + gh + 2)
        onda.closeSubpath()
        p.drawPath(onda)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(235, 240, 255, 190), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(copo)
        # textos
        x0 = area.left() + 124
        p.setPen(QColor(245, 247, 255))
        p.setFont(fonte(19, QFont.DemiBold))
        lit = f"{a['ml'] / 1000:.2f}".replace(".", ",")
        p.drawText(QRectF(x0, area.top() + 12, 220, 30), Qt.AlignVCenter | Qt.AlignLeft, f"{lit} L")
        p.setPen(QColor(160, 168, 190))
        p.setFont(fonte(8.5))
        seq = f" · sequência {a['seq']} dia{'s' if a['seq'] != 1 else ''}" if a["seq"] else ""
        p.drawText(QRectF(x0, area.top() + 42, 260, 16), Qt.AlignVCenter | Qt.AlignLeft,
                   f"meta {a['meta'] / 1000:.1f} L".replace(".", ",") + seq)
        self._botao_painel(p, QRectF(x0, area.top() + 66, 84, 26), f"+{a['copo']} ml", True, lambda: self._hab_acao("agua_add", 0))
        self._botao_painel(p, QRectF(x0 + 92, area.top() + 66, 62, 26), "+500", False, lambda: self._hab_acao("agua_add", 500))
        self._botao_painel(p, QRectF(x0 + 156, area.top() + 66, 62, 26), "Desfazer", False, lambda: self._hab_acao("agua_add", -a["copo"]))
        # lembrete de agua: de quanto em quanto tempo (o mesmo ajuste da Central > Comportamento)
        cfg = _config()
        try:
            agua_min = int(float(cfg.get("agua_lembrete_min", 60) or 0))
        except (TypeError, ValueError):
            agua_min = 60
        ini, fim = cfg.get("agua_inicio", 8), cfg.get("agua_fim", 22)
        p.setPen(QColor(200, 206, 224))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(QRectF(x0, area.top() + 102, 220, 16), Qt.AlignVCenter | Qt.AlignLeft, "LEMBRAR DE BEBER ÁGUA")
        p.setPen(QColor(150, 158, 180))
        p.setFont(fonte(8))
        p.drawText(QRectF(x0, area.top() + 118, 220, 14), Qt.AlignVCenter | Qt.AlignLeft,
                   f"das {ini}h às {fim}h" if agua_min else "desligado")
        self._chips_robo(p, x0, area.top() + 138, [("Não", 0), ("30 min", 30), ("1 h", 60), ("2 h", 120)],
                         lambda v: agua_min == v, lambda v: self._hab_acao("agua_intervalo", v), 230)
        # lembretes
        lx = area.left() + 352
        p.setPen(QColor(200, 206, 224))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(QRectF(lx, area.top() + 12, 220, 16), Qt.AlignVCenter | Qt.AlignLeft, "LEMBRETES")
        lem = d["lembretes"]
        if not lem:
            p.setPen(QColor(150, 158, 180))
            p.setFont(fonte(8.5))
            p.drawText(QRectF(lx, area.top() + 32, 240, 60), Qt.AlignLeft | Qt.TextWordWrap,
                       'Diga: "me lembra de tomar remédio às 8 e às 20 todo dia".')
        fm = QFontMetrics(fonte(8.5))
        y = area.top() + 32
        for l in lem[:5]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 140, 160) if l["remedio"] else _ac())
            p.drawEllipse(QPointF(lx + 4, y + 9), 3.5, 3.5)
            horas = " · ".join(l["horas"])
            p.setPen(QColor(235, 238, 247))
            p.setFont(fonte(8.5))
            p.drawText(QRectF(lx + 14, y, 236, 18), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(f"{l['texto']}  {horas}", Qt.ElideRight, 232))
            y += 22
        if d["tomadas_hoje"]:
            p.setPen(QColor(61, 220, 151))
            p.setFont(fonte(8))
            p.drawText(QRectF(lx, area.bottom() - 24, 240, 14), Qt.AlignLeft, f"{d['tomadas_hoje']} remédio(s) confirmado(s) hoje")

    def _pagina_lembretes(self, p, area):
        d = self._hab()
        lem = d["lembretes"] if d else []
        p.setPen(QColor(200, 206, 224))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 18, area.top() + 8, 300, 18), Qt.AlignVCenter | Qt.AlignLeft,
                   f"MEUS LEMBRETES ({len(lem)})")
        if not lem:
            p.setPen(QColor(160, 168, 190))
            p.setFont(fonte(9))
            p.drawText(QRectF(area.left() + 18, area.top() + 36, area.width() - 36, 60), Qt.AlignLeft | Qt.TextWordWrap,
                       'Nenhum lembrete ainda. Diga: "me lembra de tomar remédio às 8 e às 20 todo dia" ou "me lembra às 15h de ligar pro cliente".')
            return
        nomes = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
        fm = QFontMetrics(fonte(9))
        colunas = 2 if len(lem) > 5 else 1
        larg = (area.width() - 36 - (colunas - 1) * 12) / colunas
        for i, l in enumerate(lem[:12]):
            col, lin = divmod(i, 5) if colunas == 2 else (0, i)
            if colunas == 2 and i >= 10:
                break
            x = area.left() + 18 + col * (larg + 12)
            y = area.top() + 32 + lin * 30
            rect = QRectF(x, y, larg, 26)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 14))
            p.drawRoundedRect(rect, 10, 10)
            p.setBrush(QColor(255, 140, 160) if l["remedio"] else _ac())
            p.drawEllipse(QPointF(x + 12, y + 13), 3.5, 3.5)
            if l.get("em"):
                mins = max(0, int((l["em"] - time.time()) / 60 + 0.5))
                quando = "agora" if mins <= 0 else f"em {mins} min" if mins < 60 else f"em {mins // 60}h{mins % 60:02d}"
            elif l["dias"]:
                quando = ", ".join(nomes[k] for k in l["dias"])
            elif l["recorrente"]:
                quando = "todo dia"
            else:
                delta = (dt.date.fromisoformat(l["data"]) - dt.date.today()).days if l.get("data") else 1
                quando = "hoje" if delta <= 0 else "amanhã" if delta == 1 else dt.date.fromisoformat(l["data"]).strftime("%d/%m")
            txt = f"{l['texto']}  ·  {' · '.join(l['horas'])}  ·  {quando}"
            p.setPen(QColor(235, 238, 247))
            p.setFont(fonte(9))
            p.drawText(QRectF(x + 24, y, larg - 56, 26), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(txt, Qt.ElideRight, int(larg - 58)))
            xr = QRectF(rect.right() - 26, y + 3, 20, 20)
            p.setPen(QColor(255, 150, 150))
            p.setFont(fonte(10, QFont.DemiBold))
            p.drawText(xr, Qt.AlignCenter, "×")
            self.alvos.append((xr.adjusted(-3, -3, 3, 3), lambda lid=l["id"]: self._hab_acao("lembrete_apagar_id", lid)))

    def _chips_robo(self, p, x, y, itens, ativo, fn, larg_max):
        fm = QFontMetrics(fonte(8.5, QFont.DemiBold))
        p.setFont(fonte(8.5, QFont.DemiBold))
        x0 = x
        for nome, v in itens:
            w = fm.horizontalAdvance(nome) + 20
            if x + w > x0 + larg_max:
                x, y = x0, y + 28
            rect = QRectF(x, y, w, 22)
            on = ativo(v)
            p.setPen(QPen(_ac2(170) if on else QColor(255, 255, 255, 28), 1))
            p.setBrush(_ac(120) if on else QColor(255, 255, 255, 12))
            p.drawRoundedRect(rect, 11, 11)
            p.setPen(QColor(255, 255, 255) if on else QColor(175, 182, 202))
            p.drawText(rect, Qt.AlignCenter, nome)
            self.alvos.append((rect, lambda f=fn, v=v: f(v)))
            x += w + 5
        return y + 28

    def _pagina_robo(self, p, area):
        sec = getattr(self, "robo_sec", "robo")
        # sub-abas: Robô | Aparência | Voz
        x = area.left() + 14
        for chave, nome in (("robo", "Robô"), ("aparencia", "Aparência"), ("ilha", "Ilha"), ("voz", "Voz")):
            w = QFontMetrics(fonte(8.5, QFont.DemiBold)).horizontalAdvance(nome) + 30
            r = QRectF(x, area.top() + 8, w, 26)
            on = chave == sec
            p.setPen(Qt.NoPen if on else QPen(QColor(255, 255, 255, 30), 1))
            p.setBrush(_ac(190) if on else QColor(255, 255, 255, 12))
            p.drawRoundedRect(r, 13, 13)
            p.setPen(QColor(16, 20, 12) if on else QColor(200, 206, 224))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(r, Qt.AlignCenter, nome)
            self.alvos.append((r, lambda c=chave: setattr(self, "robo_sec", c)))
            x += w + 8
        sub = QRectF(area.left(), area.top() + 36, area.width(), area.height() - 36)
        if sec == "aparencia":
            return self._aj_aparencia(p, QRectF(sub.left() + 16, sub.top() + 8, sub.width() - 32, sub.height() - 12))
        if sec == "ilha":
            return self._aj_ilha(p, QRectF(sub.left() + 16, sub.top() + 8, sub.width() - 32, sub.height() - 12))
        if sec == "voz":
            return self._aj_voz(p, QRectF(sub.left() + 16, sub.top() + 8, sub.width() - 32, sub.height() - 12))
        self._robo_mascote(p, sub)

    def _robo_mascote(self, p, area):
        masc = _config().get("mascote") or {}
        t = time.time() - self.t0
        # vitrine (compacta: tudo cabe numa tela so)
        vit = QRectF(area.left() + 14, area.top() + 6, 170, area.height() - 12)
        p.setPen(Qt.NoPen)
        g = QRadialGradient(vit.center().x(), vit.center().y() - 10, vit.width() * 0.7)
        cor_robo = cor_estado("ocioso")
        g.setColorAt(0, com_alfa(cor_robo, 0.22))
        g.setColorAt(1, QColor(255, 255, 255, 6))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(vit, 18, 18)
        desenhar_mascote(p, vit.center().x(), vit.top() + 52, 76, "ocioso", t, cor_robo, (0.0, 0.0),
                         self.humor if time.time() < self.humor_ate else None)
        d = self._nivel()
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(9.5, QFont.DemiBold))
        p.drawText(QRectF(vit.left(), vit.bottom() - 60, vit.width(), 18), Qt.AlignCenter, f"Nível {d['nivel']}")
        self._barra_nivel(p, QRectF(vit.left() + 20, vit.bottom() - 38, vit.width() - 40, 6), True)
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(7.5))
        p.drawText(QRectF(vit.left(), vit.bottom() - 28, vit.width(), 14), Qt.AlignCenter, f"{d['xp']} / {d['prox']} XP")
        # duas colunas: cor, acessorio e estilo | reacoes
        x0 = vit.right() + 20
        larg_tot = area.right() - x0 - 16
        larg = larg_tot * 0.56 - 10
        x1 = x0 + larg + 20
        larg1 = area.right() - x1 - 16

        def rotulo(x, y, txt):
            p.setPen(QColor(200, 206, 224))
            p.setFont(fonte(8, QFont.DemiBold))
            p.drawText(QRectF(x, y, 200, 14), Qt.AlignVCenter | Qt.AlignLeft, txt)
        y = area.top() + 8
        rotulo(x0, y, "COR")
        y += 18
        cores = ["", "#7C9CFF", "#92E32A", "#3DDC97", "#FFB454", "#FF6B8B", "#B48CFF", "#4FD1F5", "#F5E050", "#FF8A4C", "#E8ECF5"]
        atual = (masc.get("cor") or "").upper()
        passo_c = min(30.0, larg / len(cores))
        raio = min(11.0, passo_c / 2 - 2)
        for i, hx in enumerate(cores):
            cx = x0 + raio + 2 + i * passo_c
            p.setPen(QPen(QColor(255, 255, 255, 230), 2) if (atual == hx.upper()) else QPen(QColor(255, 255, 255, 40), 1))
            p.setBrush(QColor(hx) if hx else QColor(60, 66, 88))
            p.drawEllipse(QPointF(cx, y + 11), raio, raio)
            if not hx:
                p.setPen(QColor(210, 214, 228))
                p.setFont(fonte(6.5, QFont.DemiBold))
                p.drawText(QRectF(cx - raio, y, 2 * raio, 22), Qt.AlignCenter, "auto")
            self.alvos.append((QRectF(cx - raio - 1, y - 1, 2 * raio + 2, 24), lambda h=hx: self._set_cor_robo(h)))
        y += 32
        rotulo(x0, y, "ACESSÓRIO")
        y = self._chips_robo(p, x0, y + 18, [("Nenhum", ""), ("Gorro", "gorro"), ("Óculos", "oculos"), ("Coroa", "coroa"),
                                              ("Fone", "fone"), ("Laço", "laco")],
                             lambda v: (masc.get("acessorio") or "") == v, self._set_acessorio, larg) + 2
        rotulo(x0, y, "ESTILO")
        self._chips_robo(p, x0, y + 18, [("Quadrado", "quadrado"), ("Robô clássico", "robo"), ("Orbe", "orbe")],
                         lambda v: estilo_mascote() == v, self._set_mascote, larg)
        y = area.top() + 8
        rotulo(x1, y, "REAÇÕES")
        self._chips_robo(p, x1, y + 18, [("Feliz", "feliz"), ("Apaixonado", "apaixonado"), ("Piscadinha", "piscadinha"),
                                         ("Bocejo", "bocejo"), ("Tonto", "tonto"), ("Comemorando", "comemorando"),
                                         ("Surpreso", "surpreso"), ("Irritado", "irritado"), ("Dormindo", "dormindo"),
                                         ("Triste", "triste"), ("Desconfiado", "desconfiado"), ("Envergonhado", "envergonhado"),
                                         ("Pensativo", "pensativo")],
                         lambda v: False, self._reacao, larg1)

    # ---- Dispositivos Bluetooth
    _TIPO_ROTULO = {"controle": "Controle", "fone": "Fone / som", "teclado": "Teclado", "mouse": "Mouse", "bluetooth": "Dispositivo"}


    def _pagina_reuniao(self, p, area):
        jv = _jv()
        g = getattr(jv, "_REUNIAO_GRAVADOR", [None])[0]
        x = area.left() + 22
        larg = area.width() - 44
        lime = QColor(182, 230, 30)
        if g is not None:
            pausado = getattr(g, "pausado", False)
            seg = int(g.duracao()) if hasattr(g, "duracao") else int(time.time() - getattr(g, "inicio", time.time()))
            # topo: ponto + estado centrado, "mic + som do sistema" a direita
            rotulo = "PAUSADO" if pausado else "GRAVANDO REUNIÃO"
            p.setFont(fonte(10, QFont.DemiBold))
            tw = p.fontMetrics().horizontalAdvance(rotulo)
            cx = area.center().x() - tw / 2
            p.setBrush(QColor(245, 180, 20) if pausado else QColor(255, 59, 48)); p.setPen(Qt.NoPen)
            if pausado or int(time.time() * 2) % 2 == 0:
                p.drawEllipse(QPointF(cx - 14, area.top() + 16), 5, 5)
            p.setPen(lime)
            p.drawText(QRectF(cx, area.top() + 6, tw + 4, 20), Qt.AlignLeft | Qt.AlignVCenter, rotulo)
            p.setPen(QColor(150, 158, 182)); p.setFont(fonte(9))
            p.drawText(QRectF(area.right() - 202, area.top() + 6, 180, 20),
                       Qt.AlignRight | Qt.AlignVCenter, "mic + som do sistema")
            # tempo grande
            p.setPen(QColor(245, 247, 252)); p.setFont(fonte(34, QFont.DemiBold))
            p.drawText(QRectF(x, area.top() + 34, 340, 52), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{seg//3600:02d}:{seg//60%60:02d}:{seg%60:02d}")
            p.setPen(QColor(150, 158, 182)); p.setFont(fonte(9))
            p.drawText(QRectF(x, area.top() + 90, larg, 34), Qt.AlignLeft | Qt.TextWordWrap,
                       "Ata em PDF nos Downloads ao concluir · cards do Trello só com a ata enviada no chat")
            # onda
            import random as _rnd
            _rnd.seed(int(time.time()))
            p.setBrush(lime); p.setPen(Qt.NoPen)
            n = int(larg // 11)
            for k in range(n):
                alt = 6 + _rnd.random() * 30
                p.drawRoundedRect(QRectF(x + k * 11, area.top() + 150 - alt / 2, 6, alt), 3, 3)
            # pause/play circular a esquerda
            rp = QRectF(x, area.bottom() - 108, 54, 54)
            p.setBrush(QColor(255, 255, 255, 26)); p.setPen(Qt.NoPen)
            p.drawEllipse(rp)
            p.setBrush(QColor(245, 247, 252))
            if pausado:
                tri = QPainterPath()
                tri.moveTo(rp.center().x() - 5, rp.center().y() - 8)
                tri.lineTo(rp.center().x() + 8, rp.center().y())
                tri.lineTo(rp.center().x() - 5, rp.center().y() + 8)
                tri.closeSubpath(); p.drawPath(tri)
            else:
                p.drawRoundedRect(QRectF(rp.center().x() - 8, rp.center().y() - 8, 5, 16), 2, 2)
                p.drawRoundedRect(QRectF(rp.center().x() + 3, rp.center().y() - 8, 5, 16), 2, 2)
            self.alvos.append((rp, lambda: g.alternar_pausa()))
            # concluir a direita
            r = QRectF(area.right() - 262, area.bottom() - 108, 240, 54)
            self._botao_painel(p, r, "✓ Gravação concluída", True,
                        lambda: threading.Thread(target=jv.reuniao_alternar, daemon=True).start())
        else:
            p.setFont(fonte(11, QFont.DemiBold)); p.setPen(QColor(245, 247, 252))
            p.drawText(QRectF(x, area.top() + 6, 300, 22), Qt.AlignLeft | Qt.AlignVCenter, "Reunião")
            p.setPen(QColor(150, 158, 182)); p.setFont(fonte(9))
            p.drawText(QRectF(x, area.top() + 34, larg, 36), Qt.AlignLeft | Qt.TextWordWrap,
                       "Grava mic + som do sistema, gera a ata em PDF nos Downloads. Cards do Trello só com a ata enviada no chat.")
            r = QRectF(x, area.top() + 84, 220, 42)
            self._botao_painel(p, r, "● Iniciar gravação", True,
                        lambda: threading.Thread(target=jv.reuniao_alternar, daemon=True).start())
        # ultima ata
        ata = getattr(jv, "_REUNIAO_ATA", [None])[0]
        if ata:
            import os as _os
            nome = _os.path.basename(ata[1])
            p.setPen(QPen(QColor(255, 255, 255, 26), 1))
            p.drawLine(QPointF(x, area.bottom() - 42), QPointF(area.right() - 22, area.bottom() - 42))
            p.setPen(QColor(190, 197, 216)); p.setFont(fonte(9))
            p.drawText(QRectF(x, area.bottom() - 36, larg - 70, 20), Qt.AlignLeft | Qt.AlignVCenter,
                       f"Última ata: {nome}")
            ra = QRectF(area.right() - 82, area.bottom() - 36, 60, 20)
            p.setPen(lime); p.setFont(fonte(9, QFont.DemiBold))
            p.drawText(ra, Qt.AlignRight | Qt.AlignVCenter, "Abrir")
            self.alvos.append((ra, lambda: __import__("os").startfile(ata[1])))

    def _pagina_dispositivos(self, p, area):
        lista = self.dados.get("bluetooth")
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(12, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 16, area.top() + 8, 300, 22), Qt.AlignVCenter | Qt.AlignLeft, "Dispositivos Bluetooth")
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(8.5))
        erro = self.dados.get("bt_erro")
        sub = "Conectados agora, com a bateria quando o aparelho informa"
        p.drawText(QRectF(area.left() + 16, area.top() + 29, area.width() - 32, 14), Qt.AlignVCenter | Qt.AlignLeft, sub)
        y = area.top() + 54
        if lista is None:
            p.setFont(fonte(9))
            txt = ("Não consegui ler o Bluetooth: " + erro + "\nTeste no terminal: jarvis --testar-bluetooth") if erro else "Procurando dispositivos..."
            p.drawText(QRectF(area.left() + 16, y + 6, area.width() - 32, 60), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, txt)
            return
        con = [d for d in lista if d.get("conectado")]
        off = [d for d in lista if not d.get("conectado")]
        if not con:
            p.setFont(fonte(9))
            p.drawText(QRectF(area.left() + 16, y + 4, area.width() - 32, 20), Qt.AlignLeft | Qt.AlignVCenter, "Nenhum dispositivo conectado.")
            y += 34
        cols_d = 2 if len(con) > 1 else 1                 # duas colunas: cabe numa tela so
        col_w = (area.width() - 28 - 10 * (cols_d - 1)) / cols_d
        lin_d = max(1, int((area.bottom() - 6 - y + 6) // 52))
        y0 = y
        for n_d, d in enumerate(con[:cols_d * lin_d]):
            y = y0 + (n_d // cols_d) * 52
            cartao = QRectF(area.left() + 14 + (n_d % cols_d) * (col_w + 10), y, col_w, 46)
            p.setPen(QPen(QColor(255, 255, 255, 22), 1))
            p.setBrush(QColor(255, 255, 255, 14))
            p.drawRoundedRect(cartao, 14, 14)
            c = QPointF(cartao.left() + 28, cartao.center().y())
            p.setPen(Qt.NoPen)
            p.setBrush(_ac(46))
            p.drawEllipse(c, 16, 16)
            desenhar_icone_bt(p, d.get("tipo", "bluetooth"), c.x(), c.y(), 8.5, _ac())
            p.setPen(QColor(245, 247, 252))
            p.setFont(fonte(10, QFont.DemiBold))
            p.drawText(QRectF(cartao.left() + 54, cartao.top() + 6, cartao.width() - 190, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(p.font()).elidedText(d["nome"], Qt.ElideRight, int(cartao.width() - 190)))
            p.setPen(QColor(150, 158, 182))
            p.setFont(fonte(8))
            p.drawText(QRectF(cartao.left() + 54, cartao.top() + 25, 200, 14), Qt.AlignLeft | Qt.AlignVCenter,
                       self._TIPO_ROTULO.get(d.get("tipo"), "Dispositivo"))
            bat = d.get("bateria")
            if bat is not None:
                bx = cartao.right() - 112
                desenhar_bateria(p, bx, cartao.center().y() - 6, 34, 12, bat / 100.0,
                                 QColor(255, 180, 84) if bat <= 20 else QColor(120, 224, 150))
                p.setPen(QColor(235, 239, 248))
                p.setFont(fonte(9.5, QFont.DemiBold))
                p.drawText(QRectF(bx + 44, cartao.center().y() - 10, 60, 20), Qt.AlignLeft | Qt.AlignVCenter, d.get("bat_txt") or f"{bat}%")
            else:
                p.setPen(QColor(120, 128, 152))
                p.setFont(fonte(8))
                p.drawText(QRectF(cartao.right() - 130, cartao.center().y() - 10, 116, 20), Qt.AlignRight | Qt.AlignVCenter, "bateria: sem dados")
        if con:
            y = y0 + ((min(len(con), cols_d * lin_d) - 1) // cols_d + 1) * 52
        if off and y < area.bottom() - 40:
            p.setPen(QColor(120, 128, 152))
            p.setFont(fonte(7.5, QFont.DemiBold))
            p.drawText(QRectF(area.left() + 16, y + 4, 300, 14), Qt.AlignVCenter | Qt.AlignLeft, "PAREADOS, DESCONECTADOS")
            y += 22
            for d in off:
                if y > area.bottom() - 22:
                    break
                desenhar_icone_bt(p, d.get("tipo", "bluetooth"), area.left() + 30, y + 9, 6.0, QColor(120, 128, 152))
                p.setPen(QColor(150, 158, 182))
                p.setFont(fonte(8.5))
                p.drawText(QRectF(area.left() + 48, y, area.width() - 70, 18), Qt.AlignVCenter | Qt.AlignLeft,
                           QFontMetrics(p.font()).elidedText(d["nome"], Qt.ElideRight, int(area.width() - 70)))
                y += 21

    # ---- Timers
    def _timer_novo(self, minutos):
        try:
            _jv().criar_timer(int(minutos * 60), "")
        except Exception:  # noqa: BLE001
            return
        self.mudar_estado("ok", "Timer ligado")

    def _timer_cancelar(self, tid):
        try:
            jv = _jv()
            jv.TIMERS[:] = [x for x in jv.TIMERS if x.get("id") != tid]
        except Exception:  # noqa: BLE001
            pass

    def _timer_cancelar_todos(self):
        try:
            _jv().cancelar_timers()
        except Exception:  # noqa: BLE001
            pass

    def _pagina_timers(self, p, area):
        agora = time.time()
        ativos = sorted([x for x in self._timers() if x.get("fim", 0) > agora], key=lambda x: x["fim"])
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(12, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 16, area.top() + 8, 200, 22), Qt.AlignVCenter | Qt.AlignLeft, "Timers")
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(area.left() + 16, area.top() + 29, area.width() - 32, 14), Qt.AlignVCenter | Qt.AlignLeft,
                   "Por voz: \"me avisa em 10 minutos\" ou \"timer de 5 minutos para o ovo\"")
        if ativos:
            w = 104.0
            r = QRectF(area.right() - 16 - w, area.top() + 10, w, 24)
            p.setPen(QPen(QColor(255, 255, 255, 30), 1))
            p.setBrush(QColor(255, 255, 255, 12))
            p.drawRoundedRect(r, 12, 12)
            p.setPen(QColor(200, 206, 224))
            p.setFont(fonte(8, QFont.DemiBold))
            p.drawText(r, Qt.AlignCenter, "Cancelar todos")
            self.alvos.append((r, self._timer_cancelar_todos))
        y = area.top() + 54
        if not ativos:
            p.setPen(QColor(150, 158, 182))
            p.setFont(fonte(9))
            p.drawText(QRectF(area.left() + 16, y + 6, area.width() - 32, 20), Qt.AlignLeft | Qt.AlignVCenter, "Nenhum timer ativo.")
            y += 40
        yb = area.bottom() - 34                            # "novo timer" numa linha so, embaixo
        cols_t = 3
        col_w = (area.width() - 28 - 10 * (cols_t - 1)) / cols_t
        lin_t = max(1, int((yb - 8 - y + 8) // 56))
        maxn = cols_t * lin_t
        if len(ativos) > maxn:
            maxn -= 1
        y0 = y
        for n_t, x in enumerate(ativos[:maxn]):
            y = y0 + (n_t // cols_t) * 56
            cartao = QRectF(area.left() + 14 + (n_t % cols_t) * (col_w + 10), y, col_w, 48)
            p.setPen(QPen(QColor(255, 255, 255, 22), 1))
            p.setBrush(QColor(255, 255, 255, 14))
            p.drawRoundedRect(cartao, 14, 14)
            falta = max(0.0, x["fim"] - agora)
            frac = max(0.0, min(1.0, falta / max(1.0, float(x.get("dur", 1)))))
            c = QPointF(cartao.left() + 28, cartao.center().y())
            p.setPen(QPen(QColor(255, 255, 255, 36), 3.2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 14, 14)
            p.setPen(QPen(QColor(255, 196, 92) if falta < 30 else _ac(), 3.2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(c.x() - 14, c.y() - 14, 28, 28), 90 * 16, int(-360 * 16 * frac))
            m, sg = divmod(int(falta + 0.99), 60)
            h, m = divmod(m, 60)
            tempo = f"{h}:{m:02d}:{sg:02d}" if h else f"{m:02d}:{sg:02d}"
            p.setPen(QColor(245, 247, 252))
            p.setFont(fonte(13, QFont.DemiBold))
            p.drawText(QRectF(cartao.left() + 54, cartao.top() + 4, 110, 22), Qt.AlignVCenter | Qt.AlignLeft, tempo)
            p.setPen(QColor(170, 178, 200))
            p.setFont(fonte(8))
            rot = x.get("rotulo") or f"Timer de {_jv().duracao_falada(int(x.get('dur', 0)))}"
            p.drawText(QRectF(cartao.left() + 54, cartao.top() + 24, cartao.width() - 100, 18), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(rot, Qt.ElideRight, int(cartao.width() - 100)))
            xr = QRectF(cartao.right() - 38, cartao.center().y() - 13, 26, 26)
            p.setPen(QPen(QColor(255, 255, 255, 40), 1))
            p.setBrush(QColor(255, 255, 255, 12))
            p.drawEllipse(xr)
            p.setPen(QPen(QColor(200, 206, 224), 1.4, Qt.SolidLine, Qt.RoundCap))
            cc = xr.center()
            p.drawLine(QPointF(cc.x() - 3.5, cc.y() - 3.5), QPointF(cc.x() + 3.5, cc.y() + 3.5))
            p.drawLine(QPointF(cc.x() - 3.5, cc.y() + 3.5), QPointF(cc.x() + 3.5, cc.y() - 3.5))
            self.alvos.append((xr, lambda i=x.get("id"): self._timer_cancelar(i)))
        if len(ativos) > maxn:
            n_t = maxn
            mais = QRectF(area.left() + 14 + (n_t % cols_t) * (col_w + 10), y0 + (n_t // cols_t) * 56, col_w, 48)
            p.setPen(QPen(QColor(255, 255, 255, 22), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(mais, 14, 14)
            p.setPen(QColor(170, 178, 200))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(mais, Qt.AlignCenter, f"+{len(ativos) - maxn} timers")
        p.setPen(QColor(200, 206, 224))
        p.setFont(fonte(8, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 16, yb, 90, 22), Qt.AlignVCenter | Qt.AlignLeft, "NOVO TIMER")
        self._chips_robo(p, area.left() + 106, yb,
                         [("1 min", 1), ("5 min", 5), ("10 min", 10), ("15 min", 15), ("25 min", 25), ("30 min", 30), ("45 min", 45), ("1 h", 60)],
                         lambda v: False, self._timer_novo, area.width() - 122)

    # ---- Memoria: o cerebro (grafo) do cofre do Obsidian
    _MEM_CORES = {"00": QColor(160, 168, 190), "01": QColor(255, 180, 84), "02": QColor(180, 140, 255), "03": QColor(79, 209, 245),
                  "04": QColor(130, 136, 156), "05": QColor(61, 220, 151), "06": QColor(255, 107, 139), "07": QColor(245, 224, 80),
                  "99": QColor(130, 136, 156), "Cl": QColor(255, 138, 76)}

    def _mem_carregar(self):
        import re as _re
        raiz = _jv()._vault()
        notas, nomes = {}, {}
        try:
            for dp, dns, fns in os.walk(raiz):
                dns[:] = [d for d in dns if not d.startswith(".") and d != "_templates"]
                for fn in fns:
                    if fn.lower().endswith(".md"):
                        rel = os.path.relpath(os.path.join(dp, fn), raiz)
                        try:
                            with open(os.path.join(dp, fn), encoding="utf-8", errors="ignore") as f:
                                txt = f.read(200000)
                        except OSError:
                            txt = ""
                        nome = fn[:-3]
                        notas[rel] = (nome, txt)
                        nomes.setdefault(nome.lower(), rel)
        except OSError:
            pass
        ids = list(notas)[:300]
        idx = {r: i for i, r in enumerate(ids)}
        arestas, fantasmas = set(), {}
        for r in ids:
            for alvo in _re.findall(r"\[\[([^\]|#]+)", notas[r][1]):
                alvo = alvo.strip()
                d = nomes.get(alvo.lower().split("/")[-1])
                if d and d in idx and d != r:
                    arestas.add((idx[r], idx[d]))
                elif not d and len(fantasmas) < 40:
                    k = fantasmas.setdefault(alvo, len(ids) + len(fantasmas))
                    arestas.add((idx[r], k))
        nos = [{"rel": r, "nome": notas[r][0], "grupo": r.replace("\\", "/").split("/")[0][:2] if "/" in r.replace("\\", "/") else "ro",
                "fantasma": False} for r in ids]
        for nome in fantasmas:
            nos.append({"rel": "", "nome": nome, "grupo": "fa", "fantasma": True})
        n = len(nos)
        grau = [0] * n
        for a_, b_ in arestas:
            if a_ < n and b_ < n:
                grau[a_] += 1
                grau[b_] += 1
        for i, no in enumerate(nos):
            no["grau"] = grau[i]
        import random
        rnd = random.Random(7)
        pos = [[rnd.uniform(-1, 1), rnd.uniform(-1, 1)] for _ in range(n)]
        k = (4.0 / max(1, n)) ** 0.5
        temp = 0.4
        for it in range(180 if n < 150 else 60):
            desl = [[0.0, 0.0] for _ in range(n)]
            for i in range(n):
                for j in range(i + 1, n):
                    dx, dy = pos[i][0] - pos[j][0], pos[i][1] - pos[j][1]
                    d = max(0.01, (dx * dx + dy * dy) ** 0.5)
                    f = k * k / d
                    desl[i][0] += dx / d * f
                    desl[i][1] += dy / d * f
                    desl[j][0] -= dx / d * f
                    desl[j][1] -= dy / d * f
            for a_, b_ in arestas:
                if a_ < n and b_ < n:
                    dx, dy = pos[a_][0] - pos[b_][0], pos[a_][1] - pos[b_][1]
                    d = max(0.01, (dx * dx + dy * dy) ** 0.5)
                    f = d * d / k
                    desl[a_][0] -= dx / d * f
                    desl[a_][1] -= dy / d * f
                    desl[b_][0] += dx / d * f
                    desl[b_][1] += dy / d * f
            for i in range(n):
                desl[i][0] -= pos[i][0] * 0.35
                desl[i][1] -= pos[i][1] * 0.35
                d = max(0.001, (desl[i][0] ** 2 + desl[i][1] ** 2) ** 0.5)
                pos[i][0] += desl[i][0] / d * min(d, temp)
                pos[i][1] += desl[i][1] / d * min(d, temp)
            temp *= 0.97
        if n:
            mx = max(abs(p_[0]) for p_ in pos) or 1.0
            my = max(abs(p_[1]) for p_ in pos) or 1.0
            for i, no in enumerate(nos):
                no["x"], no["y"] = pos[i][0] / mx, pos[i][1] / my
        self._mg = {"t": time.time(), "nos": nos, "arestas": [(a_, b_) for a_, b_ in arestas if a_ < n and b_ < n], "carregando": False}

    def _mem_dados(self):
        mg = getattr(self, "_mg", None)
        if mg and mg.get("carregando"):
            return None
        if mg and time.time() - mg["t"] < 45:
            return mg
        self._mg = {"t": time.time(), "nos": [], "arestas": [], "carregando": True}
        old = mg

        def run():
            try:
                self._mem_carregar()
            except Exception:  # noqa: BLE001
                self._mg = {"t": time.time(), "nos": [], "arestas": [], "carregando": False}
        threading.Thread(target=run, daemon=True).start()
        return old if (old and old.get("nos")) else None

    def _mem_abrir(self, no):
        if no.get("fantasma") or not no.get("rel"):
            return
        import urllib.parse
        raiz = _jv()._vault()
        url = "obsidian://open?vault=" + urllib.parse.quote(os.path.basename(raiz)) + "&file=" + urllib.parse.quote(no["rel"][:-3].replace("\\", "/"))
        try:
            os.startfile(url)
        except Exception:  # noqa: BLE001
            pass

    def _pagina_memoria(self, p, area):
        t = time.time() - self.t0
        dados = self._mem_dados()
        e = self.esc
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(12, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 16, area.top() + 8, 100, 24), Qt.AlignVCenter | Qt.AlignLeft, "Memória")
        self._chat_estilo()
        self._campo_em(self.mem_busca, QRectF(area.left() + 108, area.top() + 8, 210, 26))
        n_notas = len([n for n in (dados or {}).get("nos", []) if not n["fantasma"]])
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(area.right() - 190, area.top() + 8, 176, 26), Qt.AlignVCenter | Qt.AlignRight,
                   f"{n_notas} notas · {len((dados or {}).get('arestas', []))} ligações" if dados else "Lendo o cofre...")
        # grafo
        alt_c = 34.0
        yc = area.bottom() - alt_c - 12
        g = QRectF(area.left() + 12, area.top() + 44, area.width() - 24, yc - 10 - (area.top() + 44))
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.setBrush(QColor(8, 10, 18, 120))
        p.drawRoundedRect(g, 16, 16)
        busca = self.mem_busca.text().strip().lower()
        if dados and dados["nos"]:
            nos, ar = dados["nos"], dados["arestas"]
            cur = self.mapFromGlobal(QCursor.pos())
            cx, cy = cur.x() / e, cur.y() / e
            ig = g.adjusted(34, 24, -34, -24)
            pts = []
            for i, no in enumerate(nos):
                pts.append(QPointF(ig.center().x() + no["x"] * ig.width() / 2 + math.sin(t * 0.7 + i * 1.7) * 1.6,
                                   ig.center().y() + no["y"] * ig.height() / 2 + math.cos(t * 0.6 + i * 1.3) * 1.6))
            hover = None
            for i, no in enumerate(nos):
                rad = 3.2 + min(9.0, no["grau"] ** 0.5 * 2.4)
                if g.contains(QPointF(cx, cy)) and (pts[i].x() - cx) ** 2 + (pts[i].y() - cy) ** 2 <= (rad + 5) ** 2:
                    hover = i
            vizinhos = set()
            if hover is not None:
                for a_, b_ in ar:
                    if a_ == hover:
                        vizinhos.add(b_)
                    elif b_ == hover:
                        vizinhos.add(a_)
            casa = (lambda no: busca in no["nome"].lower()) if busca else (lambda no: True)
            p.save()
            p.setClipRect(g)
            for a_, b_ in ar:
                lig = hover is not None and hover in (a_, b_)
                apagada = busca and not (casa(nos[a_]) or casa(nos[b_]))
                p.setPen(QPen(_ac2(150) if lig else QColor(255, 255, 255, 14 if apagada else 40), 1.3 if lig else 0.9))
                p.drawLine(pts[a_], pts[b_])
            for i, no in enumerate(nos):
                rad = 3.2 + min(9.0, no["grau"] ** 0.5 * 2.4)
                cor = QColor(90, 96, 118) if no["fantasma"] else self._MEM_CORES.get(no["grupo"], _ac())
                ok = casa(no)
                dim = (busca and not ok) or (hover is not None and i != hover and i not in vizinhos)
                p.setPen(Qt.NoPen)
                if (ok and busca) or i == hover:
                    p.setBrush(com_alfa(cor, 0.25))
                    p.drawEllipse(pts[i], rad + 6, rad + 6)
                p.setBrush(com_alfa(cor, 0.25 if dim else 1.0))
                p.drawEllipse(pts[i], rad, rad)
                if not no["fantasma"]:
                    self.alvos.append((QRectF(pts[i].x() - rad - 4, pts[i].y() - rad - 4, 2 * rad + 8, 2 * rad + 8), lambda n_=no: self._mem_abrir(n_)))
            p.setFont(fonte(7.5, QFont.DemiBold))
            fm = QFontMetrics(p.font())
            for i, no in enumerate(nos):
                mostrar = i == hover or i in vizinhos or (busca and casa(no)) or (hover is None and not busca and no["grau"] >= 4)
                if not mostrar:
                    continue
                txt = fm.elidedText(no["nome"], Qt.ElideRight, 150)
                rad = 3.2 + min(9.0, no["grau"] ** 0.5 * 2.4)
                p.setPen(QColor(235, 239, 250) if i == hover else QColor(190, 198, 220))
                p.drawText(QRectF(pts[i].x() - 80, pts[i].y() + rad + 2, 160, 14), Qt.AlignHCenter | Qt.AlignTop, txt)
            p.restore()
            if hover is not None:
                p.setPen(QColor(150, 158, 182))
                p.setFont(fonte(7.5))
                p.drawText(QRectF(g.left() + 14, g.bottom() - 20, g.width() - 28, 14), Qt.AlignLeft | Qt.AlignVCenter,
                           "Clique para abrir no Obsidian")
        else:
            p.setPen(QColor(150, 158, 182))
            p.setFont(fonte(9))
            p.drawText(g, Qt.AlignCenter | Qt.TextWordWrap, "Lendo o cofre..." if dados is None else "Nenhuma nota encontrada no cofre.\nConfira o caminho em jarvis_config.json (obsidian_vault).")
        # guardar
        campo = QRectF(area.left() + 12, yc, area.width() - 24 - 42, alt_c)
        self._campo_em(self.mem_guardar, campo)
        env = QRectF(campo.right() + 8, yc, alt_c, alt_c)
        p.setPen(Qt.NoPen)
        p.setBrush(_ac() if self.mem_guardar.text().strip() else _ac(110))
        p.drawEllipse(env)
        p.setPen(QPen(QColor(18, 22, 40), 2.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(env.center().x() - 6, env.center().y()), QPointF(env.center().x() + 6, env.center().y()))
        p.drawLine(QPointF(env.center().x(), env.center().y() - 6), QPointF(env.center().x(), env.center().y() + 6))
        self.alvos.append((env, self._mem_guardar))

    # ---- nivel do robo
    def _nivel(self):
        c = getattr(self, "_nv_cache", None)
        if not c or time.time() - c[0] > 2.0:
            try:
                d = _jv().xp_info()
            except Exception:  # noqa: BLE001
                d = {"xp": 0, "nivel": 1, "base": 0, "prox": 100, "frac": 0.0}
            self._nv_cache = c = (time.time(), d)
        return c[1]

    def _barra_nivel(self, p, rect, grande=False):
        d = self._nivel()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.setBrush(QColor(61, 220, 151) if grande else _ac())
        p.drawRoundedRect(QRectF(rect.left(), rect.top(), max(rect.height(), rect.width() * max(0.0, min(1.0, d["frac"]))), rect.height()),
                          rect.height() / 2, rect.height() / 2)
        return d

    # ---- Rotinas
    def _rotinas(self):
        c = getattr(self, "_rot_cache", None)
        if not c or time.time() - c[0] > 1.5:
            try:
                lista = _jv()._rot_carregar()
            except Exception:  # noqa: BLE001
                lista = []
            self._rot_cache = c = (time.time(), lista)
        return c[1]

    def _rot_rodar(self, nome):
        def run():
            try:
                _jv().rotina_executar(nome)
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=run, daemon=True).start()
        self.mudar_estado("ok", "Rotina ligada")

    def _rot_apagar(self, nome):
        try:
            _jv().rotina_apagar(nome)
        except Exception:  # noqa: BLE001
            pass
        self._rot_cache = None

    def _pagina_rotinas(self, p, area):
        lista = self._rotinas()
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(12, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 16, area.top() + 8, 200, 22), Qt.AlignVCenter | Qt.AlignLeft, "Rotinas")
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(area.left() + 16, area.top() + 29, area.width() - 32, 14), Qt.AlignVCenter | Qt.AlignLeft,
                   "Vários passos com um comando: \"Jarvis, ativa o modo trabalho\"")
        y = area.top() + 52
        col_w = (area.width() - 28 - 10) / 2               # duas colunas: cabe numa tela so
        lin_n = max(1, int((area.bottom() - 30 - y + 6) // 58))
        maxn = lin_n * 2
        if len(lista) > maxn:
            maxn -= 1
        if not lista:
            self._vazio(p, QRectF(area.left(), y - 30, area.width(), 80), "Nenhuma rotina ainda.")
        y0 = y
        for n_r, r in enumerate(lista[:maxn]):
            col, lin = n_r % 2, n_r // 2
            y = y0 + lin * 58
            cartao = QRectF(area.left() + 14 + col * (col_w + 10), y, col_w, 52)
            p.setPen(QPen(QColor(255, 255, 255, 22), 1))
            p.setBrush(QColor(255, 255, 255, 14))
            p.drawRoundedRect(cartao, 14, 14)
            p.setPen(QColor(245, 247, 252))
            p.setFont(fonte(10, QFont.DemiBold))
            p.drawText(QRectF(cartao.left() + 14, cartao.top() + 7, cartao.width() - 190, 18), Qt.AlignVCenter | Qt.AlignLeft, r["nome"])
            p.setPen(QColor(160, 168, 190))
            p.setFont(fonte(8))
            resumo = "  →  ".join(r["passos"])
            p.drawText(QRectF(cartao.left() + 14, cartao.top() + 27, cartao.width() - 190, 16), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(f"{len(r['passos'])} passos: " + resumo, Qt.ElideRight, int(cartao.width() - 190)))
            bx = QRectF(cartao.right() - 150, cartao.center().y() - 13, 84, 26)
            p.setPen(Qt.NoPen)
            p.setBrush(_ac(190))
            p.drawRoundedRect(bx, 13, 13)
            p.setPen(QColor(255, 255, 255))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(bx.adjusted(8, 0, 0, 0), Qt.AlignCenter, "Executar")
            tri = QPainterPath()
            tx, ty = bx.left() + 14, bx.center().y()
            tri.moveTo(tx - 3, ty - 4.5)
            tri.lineTo(tx - 3, ty + 4.5)
            tri.lineTo(tx + 4, ty)
            tri.closeSubpath()
            p.setBrush(QColor(255, 255, 255))
            p.drawPath(tri)
            self.alvos.append((bx, lambda n=r["nome"]: self._rot_rodar(n)))
            xr = QRectF(cartao.right() - 54, cartao.center().y() - 13, 26, 26)
            p.setPen(QPen(QColor(255, 255, 255, 40), 1))
            p.setBrush(QColor(255, 255, 255, 12))
            p.drawEllipse(xr)
            p.setPen(QPen(QColor(200, 206, 224), 1.4, Qt.SolidLine, Qt.RoundCap))
            c = xr.center()
            p.drawLine(QPointF(c.x() - 3.5, c.y() - 3.5), QPointF(c.x() + 3.5, c.y() + 3.5))
            p.drawLine(QPointF(c.x() - 3.5, c.y() + 3.5), QPointF(c.x() + 3.5, c.y() - 3.5))
            self.alvos.append((xr, lambda n=r["nome"]: self._rot_apagar(n)))
        if len(lista) > maxn:
            col, lin = maxn % 2, maxn // 2
            mais = QRectF(area.left() + 14 + col * (col_w + 10), y0 + lin * 58, col_w, 52)
            p.setPen(QPen(QColor(255, 255, 255, 22), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(mais, 14, 14)
            p.setPen(QColor(170, 178, 200))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(mais, Qt.AlignCenter, f"+{len(lista) - maxn} rotinas · todas na Central")
            self.alvos.append((mais, lambda: self.abrir_central("rotinas")))
        p.setPen(QColor(130, 138, 160))
        p.setFont(fonte(8))
        p.drawText(QRectF(area.left() + 16, area.bottom() - 22, area.width() - 32, 16), Qt.AlignVCenter | Qt.AlignLeft,
                   "Criar: \"cria a rotina modo estudo com abrir o Chrome, tocar lofi e iniciar um foco de 25 minutos\"")

    # ---- Conversa dentro da propria ilha
    def _criar_chat_campo(self):
        from PySide6.QtWidgets import QLineEdit
        self.chat_scroll = 0
        self._chat_esc = 0.0
        self.chat_campo = QLineEdit(self)
        self.chat_campo.setPlaceholderText("Escreva para o Jarvis...")
        self.chat_campo.returnPressed.connect(self._chat_enviar)
        self.mem_busca = QLineEdit(self)
        self.mem_busca.setPlaceholderText("Procurar...")
        self.mem_guardar = QLineEdit(self)
        self.mem_guardar.setPlaceholderText("Guardar algo importante (ex.: minha namorada se chama Ana)")
        self.mem_guardar.returnPressed.connect(self._mem_guardar)
        from PySide6.QtWidgets import QLineEdit as _LE
        self.gm_user = QLineEdit(self)
        self.gm_user.setPlaceholderText("Seu Gmail (voce@gmail.com)")
        self.gm_senha = QLineEdit(self)
        self.gm_senha.setPlaceholderText("Senha de app (16 letras)")
        self.gm_senha.setEchoMode(_LE.Password)
        self.gm_senha.returnPressed.connect(self._gmail_senha_ok)
        self.gm_user.returnPressed.connect(lambda: self.gm_senha.setFocus())
        gm_vis = lambda: self.pagina == 10 and getattr(self, "aj_secao", "") == "gmail" and not self._gmail_ligado()
        self.cb_sel = ""            # cerebro em configuracao (pedindo a chave)
        self.cop_busca = QLineEdit(self)
        self.cop_busca.setPlaceholderText("Buscar nos copiados...")
        self.foco_campo = QLineEdit(self)
        self.foco_campo.setPlaceholderText("Adicionar uma tarefa e apertar Enter")
        self.foco_campo.returnPressed.connect(lambda: self._foco_enviar())
        self.cb_chave = QLineEdit(self)
        self.cb_chave.setPlaceholderText("Cole aqui a chave")
        self.cb_chave.setEchoMode(_LE.Password)
        self.cb_chave.returnPressed.connect(self._cb_ok)
        cb_vis = lambda: self.pagina == 10 and getattr(self, "aj_secao", "") == "cerebro" and bool(self.cb_sel) and not self._cb_tem(self.cb_sel)
        self._campos = [(self.chat_campo, lambda: self.pagina == 12), (self.mem_busca, lambda: self.pagina == 14),
                        (self.mem_guardar, lambda: self.pagina == 14), (self.gm_user, gm_vis), (self.gm_senha, gm_vis),
                        (self.cb_chave, cb_vis), (self.cop_busca, lambda: self.pagina == 2), (self.foco_campo, lambda: self.pagina == 7)]
        for c, _ in self._campos:
            c.hide()

    def _chat_estilo(self):
        chave = (self.esc_painel, _claro())
        if getattr(self, "_chat_chave", None) == chave:
            return
        self._chat_chave = chave
        self._chat_esc = self.esc_painel
        px = max(9, int(round(12 * self.esc_painel)))
        if _claro():
            estilo = (f"QLineEdit {{ background: rgba(12,16,24,0.06); border: 1px solid rgba(12,16,24,0.20); "
                      f"border-radius: {int(16 * self.esc_painel)}px; padding: 0 {int(14 * self.esc_painel)}px; color: #10141c; "
                      f"font-family: 'Segoe UI'; font-size: {px}px; selection-background-color: #5b7fe0; }}"
                      f"QLineEdit:focus {{ border: 1px solid rgba(70,100,220,0.85); }}")
        else:
            estilo = (f"QLineEdit {{ background: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.14); "
                      f"border-radius: {int(16 * self.esc_painel)}px; padding: 0 {int(14 * self.esc_painel)}px; color: #ffffff; "
                      f"font-family: 'Segoe UI'; font-size: {px}px; selection-background-color: #5b7fe0; }}"
                      f"QLineEdit:focus {{ border: 1px solid rgba(150,175,255,0.75); }}")
        for c, _ in self._campos:
            c.setStyleSheet(estilo)

    def _campo_em(self, campo, rect):
        e = self.esc
        campo.setGeometry(int(rect.left() * e), int(rect.top() * e), int(rect.width() * e), int(rect.height() * e))
        if not campo.isVisible():
            campo.show()

    def _mem_guardar(self):
        txt = self.mem_guardar.text().strip()
        if not txt:
            return
        self.mem_guardar.clear()

        def run():
            try:
                msg = _jv().memoria_guardar(txt)
            except Exception as e:  # noqa: BLE001
                msg = f"Nao consegui guardar: {str(e)[:60]}"
            self._mg = None
            self.mudar_estado("ok", "Guardado" if msg.startswith("Guardado") else "Ops")
        threading.Thread(target=run, daemon=True).start()

    # ------------------------------------------------------------ pergunta rapida (Ctrl+Alt+J)
    def _criar_rapida(self):
        from PySide6.QtWidgets import QLineEdit
        ilha = self

        class _Campo(QLineEdit):
            def keyPressEvent(self, e):
                if e.key() == Qt.Key_Escape:
                    ilha.fechar_rapida()
                    return
                super().keyPressEvent(e)

            def focusOutEvent(self, e):
                super().focusOutEvent(e)
                QTimer.singleShot(250, lambda: ilha.fechar_rapida() if not self.hasFocus() and not self.text().strip() else None)
        self.rapida = False
        self.rapida_campo = _Campo(self)
        self.rapida_campo.setPlaceholderText("Pergunte qualquer coisa e aperte Enter")
        self.rapida_campo.returnPressed.connect(self._rapida_enviar)
        self.rapida_campo.hide()

    def abrir_rapida(self):
        if self.rapida:
            self.fechar_rapida()
            return
        self.rapida = True
        self.fixa = False
        self.ultima_atividade = time.time()
        self._ajustar(True)
        px = max(9, int(round(12 * self.esc)))
        _cor_campo = "#10141c" if _claro() else "#ffffff"
        self.rapida_campo.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; color: {_cor_campo}; font-family: 'Segoe UI'; "
            f"font-size: {px}px; selection-background-color: #5b7fe0; }}")
        self.update()

        def foco():
            try:
                self.activateWindow()
                self.raise_()
                self.rapida_campo.setFocus()
            except Exception:  # noqa: BLE001
                pass
        QTimer.singleShot(60, foco)

    def fechar_rapida(self):
        if not self.rapida:
            return
        self.rapida = False
        self.rapida_campo.clear()
        self.rapida_campo.hide()
        self.update()

    def _rapida_enviar(self):
        txt = self.rapida_campo.text().strip()
        self.fechar_rapida()
        if txt:
            threading.Thread(target=_jv().processar_texto, args=(txt,), kwargs={"rapido": True}, daemon=True).start()

    def _desenhar_rapida(self, p, r, t, humor) -> None:
        """Caixa de pergunta rapida no lugar da ilha: mascote | campo | 'Enter' e 'Esc' em cinza."""
        cy = r.top() + r.height() / 2
        desenhar_robo_jarvis(p, r.left() + 24, cy, 26, t, (0.0, 0.0), "ouvindo", humor, cor_estado("ocioso"))
        p.setFont(fonte(8, QFont.DemiBold))
        dica = "Enter  ·  Esc"
        w_d = QFontMetrics(p.font()).horizontalAdvance(dica)
        p.setPen(_ctxt3())
        p.drawText(QRectF(r.right() - 16 - w_d, r.top(), w_d + 2, r.height()), Qt.AlignVCenter | Qt.AlignRight, dica)
        self._campo_em(self.rapida_campo, QRectF(r.left() + 44, cy - 13, r.width() - 44 - w_d - 30, 26))

    def _chat_enviar(self):
        txt = self.chat_campo.text().strip()
        if not txt:
            return
        self.chat_campo.clear()
        self.chat_scroll = 0
        threading.Thread(target=_jv().processar_texto, args=(txt,), daemon=True).start()

    def abrir_chat(self):
        # conversa saiu da ilha: vive so no pop-up livre (Ctrl+Alt+J)
        if getattr(self, "chat_win", None):
            self.chat_win.mostrar()

    def _chat_foco(self):
        try:
            self.activateWindow()
            self.raise_()
            self.chat_campo.setFocus()
        except Exception:  # noqa: BLE001
            pass

    def wheelEvent(self, e):
        rect = getattr(self, "_abas_rect", None)
        pos = e.position() / self.esc
        vis = getattr(self, "_pg_vis", None)
        if (self.expandida and self.pagina == 12 and vis is not None and vis.contains(pos)
                and abs(e.angleDelta().y()) > abs(e.angleDelta().x())):
            # Conversa: a roda para cima/baixo rola as mensagens; deslize para o lado troca de pagina
            self.chat_scroll = max(0, self.chat_scroll + (1 if e.angleDelta().y() > 0 else -1) * 36)
            e.accept()
            return
        if self.expandida and (self.pagina == 0 or (vis is not None and vis.contains(pos))):
            self._roda_paginas(e.angleDelta().x(), e.angleDelta().y())
            e.accept()
            return
        if self.expandida and rect is not None and rect.contains(e.position()):
            passo = 39.0 if e.angleDelta().y() < 0 else -39.0
            self._abas_rolagem = max(0.0, min(getattr(self, "_abas_rolagem_max", 0.0),
                                              getattr(self, "_abas_rolagem", 0.0) + passo))
            e.accept()
        elif self.expandida and self.pagina == 12:
            self.chat_scroll = max(0, self.chat_scroll + (1 if e.angleDelta().y() > 0 else -1) * 36)
            e.accept()
        else:
            e.ignore()

    def _roda_paginas(self, dx: int, dy: int) -> None:
        """Roda (ou deslize de dois dedos) no painel: proxima/anterior tela, sempre deslizando na horizontal.
        Junta os pedacinhos do touchpad e faz uma troca por vez."""
        d = dx if abs(dx) > abs(dy) else dy
        agora = time.perf_counter()
        if agora - getattr(self, "_roda_t", 0.0) > 0.25:
            self._roda_acc = 0
        self._roda_t = agora
        tr = getattr(self, "_troca", None)
        if tr and agora - tr["t0"] < self._DUR_TROCA * 0.8:
            self._roda_acc = 0
            return
        self._roda_acc = getattr(self, "_roda_acc", 0) + d
        if abs(self._roda_acc) < 90:
            return
        passo = 1 if self._roda_acc < 0 else -1          # para baixo / para a esquerda = proxima
        self._roda_acc = 0
        seq = [(i, k) for i in [j for j, _ in self._menu()] for k in range(self._n_telas(i))]
        atual = (self.pagina, getattr(self, "_tela", 0))
        pos = seq.index(atual) if atual in seq else 0
        novo = (pos + passo) % len(seq)          # da a volta: depois da ultima vem o Inicio (e antes do Inicio, a ultima)
        if seq[novo] != atual:
            self._ir_para(seq[novo][0], seq[novo][1], passo)

    def _pagina_chat(self, p, area):
        jv = _jv()
        # cabecalho
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(12, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 16, area.top() + 8, 200, 22), Qt.AlignVCenter | Qt.AlignLeft, "Conversar")
        estado = {"ouvindo": "Ouvindo...", "pensando": "Pensando...", "falando": "Falando..."}.get(self.estado, "")
        p.setPen(_ac() if estado else QColor(150, 158, 182))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(area.left() + 16, area.top() + 29, 220, 14), Qt.AlignVCenter | Qt.AlignLeft,
                   estado or "Por texto aqui ou por voz")
        fm = QFontMetrics(fonte(8, QFont.DemiBold))
        x = area.right() - 14
        falar = bool(jv.FALAR_TEXTO[0])
        for nome, on, fn in (("Limpar", False, jv.limpar_chat), ("Fala respostas", falar, lambda: jv.FALAR_TEXTO.__setitem__(0, not jv.FALAR_TEXTO[0]))):
            w = fm.horizontalAdvance(nome) + 20
            r = QRectF(x - w, area.top() + 12, w, 22)
            p.setPen(QPen(_ac2(170) if on else QColor(255, 255, 255, 30), 1))
            p.setBrush(_ac(100) if on else QColor(255, 255, 255, 12))
            p.drawRoundedRect(r, 11, 11)
            p.setPen(QColor(255, 255, 255) if on else QColor(180, 187, 207))
            p.setFont(fonte(8, QFont.DemiBold))
            p.drawText(r, Qt.AlignCenter, nome)
            self.alvos.append((r, fn if nome != "Limpar" else (lambda: threading.Thread(target=jv.limpar_chat, daemon=True).start())))
            x -= w + 6
        # campo + enviar
        alt_c = 34.0
        yc = area.bottom() - alt_c - 12
        campo = QRectF(area.left() + 14, yc, area.width() - 14 - 14 - 42, alt_c)
        self._chat_estilo()
        self._campo_em(self.chat_campo, campo)
        env = QRectF(campo.right() + 8, yc, alt_c, alt_c)
        p.setPen(Qt.NoPen)
        p.setBrush(_ac() if self.chat_campo.text().strip() else _ac(110))
        p.drawEllipse(env)
        p.setPen(QPen(QColor(18, 22, 40), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        cx, cy = env.center().x(), env.center().y()
        p.drawLine(QPointF(cx - 5, cy + 5), QPointF(cx + 6, cy - 6))
        p.drawLine(QPointF(cx + 6, cy - 6), QPointF(cx + 6, cy + 1))
        p.drawLine(QPointF(cx + 6, cy - 6), QPointF(cx - 1, cy - 6))
        self.alvos.append((env, self._chat_enviar))
        # mensagens (de baixo para cima)
        reg = QRectF(area.left() + 10, area.top() + 50, area.width() - 20, yc - 8 - (area.top() + 50))
        msgs = list(getattr(jv, "_CHAT", []) or [])[-40:]
        p.save()
        p.setClipRect(reg)
        if not msgs:
            p.setPen(QColor(150, 158, 182))
            p.setFont(fonte(9))
            p.drawText(reg, Qt.AlignCenter | Qt.TextWordWrap, "Nada por aqui ainda.\nFale com o Jarvis ou escreva abaixo.")
        else:
            f = fonte(9)
            fmt = QFontMetrics(f)
            maxw = reg.width() * 0.72
            blocos, total = [], 0.0
            for m in reversed(msgs):
                txt = str(m.get("texto", ""))
                br = fmt.boundingRect(QRect(0, 0, int(maxw - 22), 10000), Qt.TextWordWrap | Qt.AlignLeft, txt)
                bh = br.height() + 14
                bw = min(maxw, br.width() + 22)
                blocos.append((m, txt, bw, bh))
                total += bh + 18
                if total > reg.height() + self.chat_scroll + 200:
                    break
            self.chat_scroll = min(self.chat_scroll, max(0, int(total - reg.height())))
            y = reg.bottom() + self.chat_scroll
            for m, txt, bw, bh in blocos:
                y -= bh + 18
                voce = m.get("papel") == "voce"
                bx = reg.right() - bw - 4 if voce else reg.left() + 4
                b = QRectF(bx, y, bw, bh)
                p.setPen(Qt.NoPen)
                p.setBrush(_ac(120) if voce else QColor(255, 255, 255, 24))
                p.drawRoundedRect(b, 12, 12)
                p.setPen(QColor(255, 255, 255) if voce else QColor(232, 236, 246))
                p.setFont(f)
                p.drawText(b.adjusted(11, 7, -11, -7), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, txt)
                p.setPen(QColor(120, 128, 152))
                p.setFont(fonte(7))
                hora = time.strftime("%H:%M", time.localtime(m.get("quando", 0)))
                rot = hora + (" · voz" if m.get("origem") == "voz" else "")
                p.drawText(QRectF(b.left(), b.bottom() + 1, bw, 12), (Qt.AlignRight if voce else Qt.AlignLeft) | Qt.AlignVCenter, rot)
        p.restore()

    # ---- Ajustes: menu proprio por secoes (Geral / Assistente / Conexoes) ----
    _AJ_MENU = [("ASSISTENTE", [("cerebro", "Cérebro (IA)"), ("personalidade", "Personalidade"), ("funcoes", "Funções"),
                                ("paginas", "Páginas da ilha")]),
                ("CONEXÕES", [("spotify", "Spotify"), ("agenda", "Agenda"), ("trello", "Trello"),
                              ("todoist", "Todoist"), ("gmail", "Gmail"), ("whatsapp", "WhatsApp"), ("celular", "Celular")]),
                ("", [("sobre", "Sobre")])]

    _AJ_ATALHOS = [("cerebro", "Cérebro", "✦", "Qual IA responde e o uso de hoje"),
                   ("comportamento", "Comportamento", "◉", "Personalidade, ditado, alarmes, água"),
                   ("voz", "Voz", "♪", "Estilo e velocidade da fala"),
                   ("conexoes", "Conexões", "⇄", "Google, Todoist, Trello, WhatsApp..."),
                   ("atalhos", "Atalhos", "⊞", "Programas e sites do Início"),
                   ("rotinas", "Rotinas", "↻", "Vários passos com um comando"),
                   ("paginas", "Páginas da ilha", "▤", "Ordem e quais aparecem"),
                   ("sobre", "Sobre", "ⓘ", "Versão e atualizações")]

    def _pagina_ajustes(self, p, area):
        """Ajustes cabem numa tela: atalhos grandes para cada parte da Central (onde tudo tem espaco)."""
        cols, lins, gap = 4, 2, 10.0
        x0, y0 = area.left() + 12, area.top() + 12
        cw = (area.width() - 24 - gap * (cols - 1)) / cols
        ch = (area.height() - 24 - gap * (lins - 1)) / lins
        for i, (chave, nome, simb, desc) in enumerate(self._AJ_ATALHOS):
            c, l_ = i % cols, i // cols
            r = QRectF(x0 + c * (cw + gap), y0 + l_ * (ch + gap), cw, ch)
            p.setPen(QPen(QColor(255, 255, 255, 22), 1))
            p.setBrush(QColor(255, 255, 255, 10))
            p.drawRoundedRect(r, 14, 14)
            ic = QRectF(r.left() + 14, r.top() + 14, 30, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(_ac(60))
            p.drawRoundedRect(ic, 9, 9)
            p.setPen(_ac2())
            p.setFont(fonte(11, QFont.DemiBold))
            p.drawText(ic, Qt.AlignCenter, simb)
            p.setPen(QColor(245, 247, 252))
            p.setFont(fonte(10, QFont.DemiBold))
            p.drawText(QRectF(ic.right() + 10, ic.top(), r.width() - 70, 30), Qt.AlignVCenter | Qt.AlignLeft, nome)
            p.setPen(QColor(150, 158, 182))
            p.setFont(fonte(8))
            p.drawText(QRectF(r.left() + 14, ic.bottom() + 6, r.width() - 28, r.bottom() - ic.bottom() - 12),
                       Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, desc)
            p.setPen(QColor(120, 128, 152))
            p.setFont(fonte(11))
            p.drawText(QRectF(r.right() - 30, r.top() + 14, 18, 30), Qt.AlignCenter, "›")
            self.alvos.append((r, lambda k=chave: self.abrir_central(k)))

    def _pagina_ajustes_antiga(self, p, area):
        sec = getattr(self, "aj_secao", "cerebro")
        if sec in ("aparencia", "voz"):      # essas duas agora ficam na aba Robo
            sec = self.aj_secao = "cerebro"
        mw = 132
        menu = QRectF(area.left(), area.top() + 2, mw, area.height() - 4)
        p.setPen(QPen(QColor(255, 255, 255, 16), 1))
        p.setBrush(QColor(255, 255, 255, 9))
        p.drawRoundedRect(menu, 14, 14)
        y = menu.top() + 8
        for grupo, itens in self._AJ_MENU:
            if grupo:
                p.setPen(QColor(120, 128, 152))
                p.setFont(fonte(7, QFont.DemiBold))
                p.drawText(QRectF(menu.left() + 12, y + 2, mw - 20, 12), Qt.AlignVCenter | Qt.AlignLeft, grupo)
                y += 15
            for chave, nome in itens:
                r = QRectF(menu.left() + 6, y, mw - 12, 22)
                on = chave == sec
                if on:
                    p.setPen(Qt.NoPen)
                    p.setBrush(_ac(70))
                    p.drawRoundedRect(r, 8, 8)
                p.setPen(QColor(255, 255, 255) if on else QColor(178, 185, 206))
                p.setFont(fonte(8.5, QFont.DemiBold if on else QFont.Normal))
                p.drawText(r.adjusted(10, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft, nome)
                self.alvos.append((r, lambda c=chave: setattr(self, "aj_secao", c)))
                y += 23
            y += 4
        c = QRectF(menu.right() + 16, area.top() + 2, area.right() - menu.right() - 16, area.height() - 4)
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(12, QFont.DemiBold))
        titulos = {n: t for _, it in self._AJ_MENU for n, t in it}
        p.drawText(QRectF(c.left() + 2, c.top() + 2, c.width(), 22), Qt.AlignVCenter | Qt.AlignLeft, titulos.get(sec, ""))
        c = QRectF(c.left(), c.top() + 30, c.width(), c.height() - 30)
        getattr(self, "_aj_" + sec, self._aj_cerebro)(p, c)

    def _aj_texto(self, p, c, y, txt, h=None, cor=QColor(170, 178, 200), tam=8.5):
        p.setPen(cor)
        p.setFont(fonte(tam))
        r = QRectF(c.left() + 2, y, c.width() - 8, h or 40)
        p.drawText(r, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, txt)
        return y + (h or 40)

    def _aj_rotulo(self, p, c, y, txt):
        p.setPen(QColor(200, 206, 224))
        p.setFont(fonte(8, QFont.DemiBold))
        p.drawText(QRectF(c.left() + 2, y, 260, 14), Qt.AlignVCenter | Qt.AlignLeft, txt)
        return y + 18

    def _aj_status(self, p, c, y, ok, titulo, detalhe, comando="", tipo=""):
        if tipo:
            comando = ""
        r = QRectF(c.left(), y, c.width() - 6, 64 if comando else 46)
        self._cartao(p, r)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(61, 220, 151) if ok else QColor(150, 156, 176))
        p.drawEllipse(QPointF(r.left() + 18, r.top() + 22), 4.5, 4.5)
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(9.5, QFont.DemiBold))
        p.drawText(QRectF(r.left() + 32, r.top() + 10, r.width() - 44, 18), Qt.AlignVCenter | Qt.AlignLeft,
                   titulo + ("  ·  conectado" if ok else "  ·  não conectado"))
        p.setPen(QColor(165, 173, 196))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(r.left() + 32, r.top() + 28, r.width() - 44, 16), Qt.AlignVCenter | Qt.AlignLeft, detalhe)
        if comando and not ok:
            p.setPen(_ac())
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(r.left() + 32, r.top() + 44, r.width() - 44, 16), Qt.AlignVCenter | Qt.AlignLeft, comando)
        if tipo:                                    # botao que abre a janela de conexao (sem terminal)
            rot = "Reconectar" if ok else "Conectar"
            w = QFontMetrics(fonte(8.5, QFont.DemiBold)).horizontalAdvance(rot) + 28
            br = QRectF(r.right() - w - 12, r.center().y() - 12, w, 24)
            p.setPen(Qt.NoPen if not ok else QPen(QColor(255, 255, 255, 40), 1))
            p.setBrush(_ac(200) if not ok else QColor(255, 255, 255, 12))
            p.drawRoundedRect(br, 12, 12)
            p.setPen(QColor(16, 20, 12) if not ok else QColor(200, 206, 224))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(br, Qt.AlignCenter, rot)
            self.alvos.append((br.adjusted(-4, -4, 4, 4), lambda t=tipo: QTimer.singleShot(0, lambda: self._abrir_conexao(t))))
        return r.bottom() + 10

    def _abrir_conexao(self, tipo):
        try:
            import jarvis_conexoes
            jarvis_conexoes.dialogo(tipo, None, escuro=True)
        except Exception as e:  # noqa: BLE001
            print("conexao falhou:", e)
        _CFG["t"] = 0.0
        self.update()

    _ACENTOS = [("Azul", "#7C9CFF"), ("Verde-limão", "#92E32A"), ("Menta", "#3DDC97"), ("Laranja", "#FFB454"),
                ("Rosa", "#FF6B8B"), ("Roxo", "#B48CFF"), ("Ciano", "#4FD1F5")]

    def _icone_previa(self, modelo):
        import jarvis_icone
        cor = cor_estado("ocioso")
        chave = (modelo, cor.name())
        cache = getattr(self, "_prev_icones", None)
        if cache is None:
            cache = self._prev_icones = {}
        if chave not in cache:
            cache[chave] = QPixmap.fromImage(jarvis_icone.renderizar(modelo, cor, 96))
        return cache[chave]

    def _refazer_icone(self):
        """Gera de novo o jarvis.ico/png (so se voce ja escolheu um modelo) e troca o icone da janela na hora."""
        modelo = str(_config().get("icone_modelo") or "")
        if not modelo:
            return
        try:
            import jarvis_icone
            cor = cor_estado("ocioso")
            if jarvis_icone.aplicar(modelo, cor):
                ic = QIcon(QPixmap.fromImage(jarvis_icone.renderizar(modelo, cor, 256)))
                QApplication.instance().setWindowIcon(ic)
                self.setWindowIcon(ic)
        except Exception as e:  # noqa: BLE001
            print("icone:", str(e)[:100])

    def _set_icone(self, modelo):
        _salvar_config("icone_modelo", modelo)
        self._refazer_icone()
        self.update()

    def _set_acento(self, hx):
        _salvar_config("acento", hx)
        try:   # o robo acompanha a cor de destaque (a menos que se escolha outra na aba Robo)
            m = dict(_config().get("mascote") or {})
            if m.get("cor"):
                m["cor"] = ""
                _salvar_config("mascote", m)
        except Exception:  # noqa: BLE001
            pass
        self._refazer_icone()
        self._repintar_barra()
        self.update()

    def _slider_aj(self, p, rect, valor, lo, hi, aplicar, chave):
        """Barra deslizante das configuracoes: arrasta com o mouse; aplica na hora e grava ao soltar."""
        trilho = QRectF(rect.left(), rect.center().y() - 3, rect.width(), 6)
        frac = 0.0 if hi == lo else max(0.0, min(1.0, (valor - lo) / (hi - lo)))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawRoundedRect(trilho, 3, 3)
        p.setBrush(_ac(200))
        p.drawRoundedRect(QRectF(trilho.left(), trilho.top(), max(6.0, trilho.width() * frac), 6), 3, 3)
        p.setBrush(QColor(245, 247, 252))
        p.drawEllipse(QPointF(trilho.left() + trilho.width() * frac, rect.center().y()), 7, 7)
        self.sliders_aj.append((rect, lo, hi, aplicar, chave))

    def _arrastar_slider_aj(self, x: float, final: bool = False) -> None:
        rect, lo, hi, aplicar, chave = self._arr_aj
        v = lo + max(0.0, min(1.0, (x - rect.left()) / max(1.0, rect.width()))) * (hi - lo)
        v = round(v, 2) if hi - lo <= 3 else float(round(v))
        if chave in ("escala", "ilha_margem") and not final:
            self._pend_aj[chave] = v           # tamanho e margem mexem na propria barra: so aplicam ao soltar
        else:
            aplicar(v)
        if final:
            self._pend_aj.pop(chave, None)
            _salvar_config(chave, v)
            self._arr_aj = None
        self.update()

    def _aj_ilha(self, p, area):
        """Tamanho, distancia do topo, margem interna e brilho da ilha, ao gosto de cada um."""
        def a_esc(v):
            self.esc = float(v)

        def a_topo(v):
            self.topo = float(v)

        def a_marg(v):
            self.marg_int = float(v)

        def a_bri(v):
            self.brilho = float(v)
        linhas = [
            ("Tamanho", self.esc_base, 0.8, 1.6, a_esc, "escala", lambda v: f"{v * 100:.0f}%"),
            ("Distância do topo", self.topo, 0, 60, a_topo, "ilha_topo", lambda v: f"{v:.0f} px"),
            ("Margem interna", self.marg_int, 6, 30, a_marg, "ilha_margem", lambda v: f"{v:.0f} px"),
            ("Brilho", self.brilho, 0, 100, a_bri, "ilha_brilho", lambda v: f"{v:.0f}%"),
        ]
        y = area.top() + 6
        for rotulo, val, lo, hi, ap, chave, fmt in linhas:
            val = self._pend_aj.get(chave, val)
            p.setPen(QColor(200, 206, 224))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(area.left() + 2, y, 130, 28), Qt.AlignVCenter | Qt.AlignLeft, rotulo)
            self._slider_aj(p, QRectF(area.left() + 140, y + 2, min(300.0, area.width() - 240), 24), val, lo, hi, ap, chave)
            p.setPen(QColor(235, 239, 248))
            p.drawText(QRectF(area.left() + 140 + min(300.0, area.width() - 240) + 12, y, 70, 28), Qt.AlignVCenter | Qt.AlignLeft, fmt(val))
            y += 34
        # restaurar o padrao (a direita dos controles: tudo numa tela so)
        fm = QFontMetrics(fonte(8.5, QFont.DemiBold))
        rot = "Restaurar padrão"
        xr = area.left() + 140 + min(300.0, area.width() - 240) + 100
        y = area.top() + 6
        r = QRectF(xr, y + 2, fm.horizontalAdvance(rot) + 28, 26)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawRoundedRect(r, 13, 13)
        p.setPen(QColor(220, 225, 240))
        p.drawText(r, Qt.AlignCenter, rot)
        self.alvos.append((r, self._restaurar_ilha))
        p.setPen(QColor(130, 138, 160))
        p.setFont(fonte(7.5))
        p.drawText(QRectF(xr, y + 40, area.right() - xr, 80), Qt.AlignTop | Qt.AlignLeft | Qt.TextWordWrap,
                   "Distância e brilho mudam na hora; tamanho e margem aplicam ao soltar. Margem interna: espaço entre a borda do painel e o conteúdo.")

    def _restaurar_ilha(self):
        self.esc, self.marg_int, self.brilho = 1.0, 14.0, 0.0
        self.topo = self._topo_padrao()
        _salvar_config("escala", 1.0)
        _salvar_config("ilha_margem", 14)
        _salvar_config("ilha_brilho", 0)
        try:
            c = _config()
            c.pop("ilha_topo", None)
            _jv()._salvar_config(c)
        except Exception:  # noqa: BLE001
            pass
        self.update()

    def _aj_aparencia(self, p, area):
        masc = estilo_mascote()
        linhas = [
            ("Formato", [("Notch", "notch"), ("Ilha", "ilha"), ("Linha", "linha")], self._set_estilo, lambda v: self.estilo == v),
            ("Mascote", [("Quadrado", "quadrado"), ("Robô clássico", "robo"), ("Orbe", "orbe")], self._set_mascote, lambda v: masc == v),
            ("Em repouso", [("Normal", False), ("Mínimo", True)], self._set_minimo, lambda v: self.minimo == v),
            ("Estilo do notch", [("Sutil", True), ("Clássico", False)], self._set_sutil, lambda v: self.sutil == v),
            ("Letra no notch", [("Ligada", True), ("Desligada", False)], self._set_letra, lambda v: self.letra_notch == v),
            ("Vidro", [("Ligado", True), ("Desligado", False)], self._set_vidro, lambda v: self.vidro_on == v),
            ("Em prints", [("Aparece", False), ("Esconde", True)], self._set_prints,
             lambda v: bool(_config().get("esconder_dos_prints", False)) == v),
        ]
        fm = QFontMetrics(fonte(8.5, QFont.DemiBold))
        y = area.top() + 4
        meio = area.left() + area.width() / 2 + 10          # duas colunas: tudo numa tela so
        for n_l, (rotulo, opcoes, fn, ativa) in enumerate(linhas):
            if n_l == 5:
                y = area.top() + 4
            bx = area.left() if n_l < 5 else meio
            p.setPen(QColor(200, 206, 224))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(bx + 2, y, 100, 24), Qt.AlignVCenter | Qt.AlignLeft, rotulo)
            x = bx + 106
            for nome, v in opcoes:
                w = fm.horizontalAdvance(nome) + 22
                rect = QRectF(x, y + 1, w, 22)
                on = ativa(v)
                p.setPen(QPen(_ac2(170) if on else QColor(255, 255, 255, 28), 1))
                p.setBrush(_ac(120) if on else QColor(255, 255, 255, 12))
                p.drawRoundedRect(rect, 11, 11)
                p.setPen(QColor(255, 255, 255) if on else QColor(175, 182, 202))
                p.drawText(rect, Qt.AlignCenter, nome)
                self.alvos.append((rect, lambda f=fn, v=v: f(v)))
                x += w + 5
            y += 28
        area = QRectF(meio, area.top(), area.right() - meio, area.height())
        p.setPen(QColor(200, 206, 224))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 2, y, 100, 24), Qt.AlignVCenter | Qt.AlignLeft, "Cor de destaque")
        atual_ac = str(_config().get("acento") or "#7C9CFF").upper()
        nome_ac = ""
        for i, (nm, hx) in enumerate(self._ACENTOS):
            cx = area.left() + 120 + i * 28
            sel = atual_ac == hx.upper()
            if sel:
                nome_ac = nm
            p.setPen(QPen(QColor(255, 255, 255, 235), 2) if sel else QPen(QColor(255, 255, 255, 40), 1))
            p.setBrush(QColor(hx))
            p.drawEllipse(QPointF(cx, y + 12), 10, 10)
            self.alvos.append((QRectF(cx - 12, y, 24, 24), lambda h=hx: self._set_acento(h)))
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(8))
        p.drawText(QRectF(area.left() + 120 + len(self._ACENTOS) * 28 + 4, y, 120, 24), Qt.AlignVCenter | Qt.AlignLeft, nome_ac)
        y += 30
        p.setPen(QColor(200, 206, 224))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(QRectF(area.left() + 2, y, 110, 40), Qt.AlignVCenter | Qt.AlignLeft, "Ícone do app")
        atual_ic = str(_config().get("icone_modelo") or "")
        try:
            import jarvis_icone
            for i, (mod, nome_m) in enumerate(jarvis_icone.MODELOS):
                rx = area.left() + 120 + i * 62
                rr = QRectF(rx, y, 44, 44)
                p.drawPixmap(rr, self._icone_previa(mod), QRectF(0, 0, 96, 96))
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(255, 255, 255, 235), 2) if atual_ic == mod else QPen(QColor(255, 255, 255, 40), 1))
                p.drawRoundedRect(rr.adjusted(-2, -2, 2, 2), 12, 12)
                p.setPen(QColor(150, 158, 182))
                p.setFont(fonte(7))
                p.drawText(QRectF(rx - 8, y + 46, 60, 14), Qt.AlignCenter, nome_m)
                self.alvos.append((rr.adjusted(-4, -4, 4, 14), lambda m=mod: self._set_icone(m)))
        except Exception:  # noqa: BLE001
            pass
        y += 62
        if y + 18 < area.bottom() + 12:
            p.setPen(QColor(130, 138, 160))
            p.setFont(fonte(7.5))
            p.drawText(QRectF(area.left() + 2, y, 420, 16), Qt.AlignVCenter | Qt.AlignLeft, "O ícone acompanha a cor do robô.")

    def _aj_voz(self, p, c):
        try:
            atual = _jv().voz_atual()
            vozes = [(d[0], k) for k, d in _jv().VOZES.items()]
        except Exception:
            return self._aj_texto(p, c, c.top() + 4, "Vozes indisponíveis.")
        y = self._aj_rotulo(p, c, c.top() + 2, "VOZ")
        y = self._chips_robo(p, c.left() + 2, y, vozes, lambda v: atual == v, self._set_voz, c.width() - 8) + 10
        y = self._aj_rotulo(p, c, y, "AJUSTE FINO")
        y = self._chips_robo(p, c.left() + 2, y,
                             [("Mais grave", "grave"), ("Mais aguda", "aguda"), ("Mais rápida", "rapida"),
                              ("Mais lenta", "lenta"), ("Efeito +", "efeito_mais"), ("Efeito −", "efeito_menos")],
                             lambda v: False, self._ajuste_voz, c.width() - 8) + 8
        self._aj_texto(p, c, y, "Por voz: \"Jarvis, troca a voz\" ou \"quais vozes você tem?\". Cada clique já fala uma frase de teste.", 36, tam=8)

    def _set_voz(self, chave):
        def run():
            try:
                _jv().aplicar_preset(chave)
            except Exception:
                pass
            try:
                _jv().falar("Assim estou soando agora.")
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    def _ajuste_voz(self, modo):
        def run():
            try:
                msg = _jv().ajustar_voz(modo)
                if msg:
                    _jv().falar(msg)
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    # ---- Cerebro: escolher qual IA o Jarvis usa ----
    def _cb_tem(self, prov):
        try:
            return prov == "local" or bool(_jv()._chave_prov(prov))
        except Exception:  # noqa: BLE001
            return False

    def _cb_escolher(self, prov):
        if self._cb_tem(prov):
            self.cb_sel = ""
            threading.Thread(target=lambda: _jv().cerebro_usar(prov), daemon=True).start()
        else:
            self.cb_sel = prov
            _jv().CEREBRO_ESTADO[:] = ["", ""]
            QTimer.singleShot(250, lambda: self.cb_chave.setFocus())

    def _cb_remover(self, prov):
        self.cb_sel = ""
        threading.Thread(target=lambda: _jv().cerebro_remover(prov), daemon=True).start()

    def _cb_abrir(self):
        try:
            os.startfile(_jv()._PROVS[self.cb_sel]["url"])
        except Exception:  # noqa: BLE001
            pass
        QTimer.singleShot(300, lambda: (self.activateWindow(), self.cb_chave.setFocus()))

    def _cb_ok(self):
        prov, chave = self.cb_sel, self.cb_chave.text()
        if not prov:
            return
        if not chave.strip():
            self.cb_chave.setFocus()
            return
        self.cb_chave.clear()

        def _fazer():
            _jv().cerebro_conectar(prov, chave)
            if _jv().cerebro_atual() == prov:
                self.cb_sel = ""
        threading.Thread(target=_fazer, daemon=True).start()

    def _aj_personalidade(self, p, c):
        jv = _jv()
        cfg = _config()
        nivel = str(cfg.get("sarcasmo", "leve")).lower()
        tom = str(cfg.get("tom", "amigo")).lower()
        tom = tom if tom in ("formal", "sarcastico") else "amigo"
        ditado = cfg.get("ditado", True) is not False
        atualizar = cfg.get("atualizar_sozinho", True) is not False
        al_rem = cfg.get("alarme_remedio_max", True) is not False
        al_cheia = bool(cfg.get("alarme_tela_cheia", False))
        linhas = [
            ("Jeito de falar", [("Amigo", "amigo"), ("Sarcástico", "sarcastico"), ("Formal", "formal")], self._set_tom, lambda v: tom == v),
            ("Sarcasmo", [("Nenhum", "nenhum"), ("Leve", "leve"), ("Médio", "medio")], self._set_sarcasmo, lambda v: nivel == v),
            ("Ditado", [("Ligado", True), ("Desligado", False)], self._set_ditado, lambda v: ditado == v),
            ("Atualizar sozinho", [("Ligado", True), ("Desligado", False), ("Procurar agora", "procurar")],
             lambda v: procurar_atualizacao() if v == "procurar" else self._set_atualizar(v), lambda v: atualizar is v),
            ("Alarme de remédio", [("Forte", True), ("Simples", False)], lambda v: _salvar_config("alarme_remedio_max", v), lambda v: al_rem == v),
            ("Alarme forte", [("Cartão", False), ("Tela toda", True)], lambda v: _salvar_config("alarme_tela_cheia", v), lambda v: al_cheia == v),
        ]
        fm = QFontMetrics(fonte(8.5, QFont.DemiBold))
        y = c.top() + 4
        for rotulo, opcoes, fn, ativa in linhas:
            p.setPen(QColor(200, 206, 224))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(c.left() + 2, y, 120, 24), Qt.AlignVCenter | Qt.AlignLeft, rotulo)
            x = c.left() + 126
            for nome, v in opcoes:
                w = fm.horizontalAdvance(nome) + 22
                rect = QRectF(x, y + 1, w, 22)
                on = ativa(v)
                p.setPen(QPen(_ac2(170) if on else QColor(255, 255, 255, 28), 1))
                p.setBrush(_ac(120) if on else QColor(255, 255, 255, 12))
                p.drawRoundedRect(rect, 11, 11)
                p.setPen(QColor(255, 255, 255) if on else QColor(175, 182, 202))
                p.drawText(rect, Qt.AlignCenter, nome)
                self.alvos.append((rect, lambda f=fn, v=v: f(v)))
                x += w + 5
            y += 30
        y += 4
        textos = [
            "Sarcasmo: o humor seco de mordomo britânico nas respostas. Vale na próxima fala.",
            "Ditado: segure Ctrl+Windows, fale e solte; o texto é digitado onde estiver o cursor. Shift junto = polir o texto.",
            "Atualizar sozinho: a cada 5 minutos o Jarvis olha o GitHub, baixa a versão nova e reinicia sozinho. \"Procurar agora\" olha na hora.",
            "Alarme forte: cartão vermelho que apita até você clicar em 'Ok' ou '+5 min'. Diga 'me lembra com prioridade máxima de...'.",
        ]
        for t in textos:
            y = self._aj_texto(p, c, y, t, h=34, tam=8)
        disp = getattr(jv, "DISPOSITIVO", ["cpu"])[0]
        self._aj_texto(p, c, y + 4, "Voz (Whisper): " + ("placa NVIDIA (GPU)" if disp == "cuda" else "processador (CPU)"), h=18,
                       cor=QColor(61, 220, 151) if disp == "cuda" else QColor(170, 178, 200))

    def _aj_cerebro(self, p, c):
        jv = _jv()
        atual = jv.cerebro_atual()
        fase, msg = jv.CEREBRO_ESTADO
        nomes = {"local": "Gemma 4 local", "gemini": "Gemini", "openai": "ChatGPT", "claude": "Claude", "groq": "Groq"}
        r = QRectF(c.left(), c.top() + 2, c.width() - 6, 44)
        self._cartao(p, r)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(61, 220, 151))
        p.drawEllipse(QPointF(r.left() + 18, r.center().y()), 4.5, 4.5)
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(9.5, QFont.DemiBold))
        p.drawText(QRectF(r.left() + 32, r.top() + 6, r.width() - 44, 18), Qt.AlignVCenter | Qt.AlignLeft, "Usando agora: " + nomes.get(atual, atual))
        p.setPen(QColor(165, 173, 196))
        p.setFont(fonte(8.5))
        det = f"Modelo {getattr(jv, 'MODELO_LLM', '?')} no seu PC, nada sai daqui" if atual == "local" else \
            "Na nuvem · se falhar, usa outra IA com chave salva ou o Gemma local"
        p.drawText(QRectF(r.left() + 32, r.top() + 24, r.width() - 44, 16), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(det, Qt.ElideRight, int(r.width() - 44)))
        y = r.bottom() + 10
        y = self._aj_rotulo(p, c, y, "ESCOLHA A IA")
        opcoes = [("local", "Gemma 4 (local)", "Grátis · privado"), ("gemini", "Gemini (Google)", "Grátis com limite diário"),
                  ("groq", "Groq (Llama)", "Grátis · muito rápido"),
                  ("openai", "ChatGPT (OpenAI)", "Pago por uso"), ("claude", "Claude (Anthropic)", "Pago por uso")]
        for prov, nome, tag in opcoes:
            rr = QRectF(c.left(), y, c.width() - 6, 28)
            sel = prov == atual
            p.setPen(QPen(_ac(150) if (sel or prov == self.cb_sel) else QColor(255, 255, 255, 18), 1))
            p.setBrush(_ac(46) if sel else QColor(255, 255, 255, 9))
            p.drawRoundedRect(rr, 10, 10)
            p.setPen(QPen(QColor(200, 206, 224), 1.4))
            p.setBrush(QColor(61, 220, 151) if sel else Qt.NoBrush)
            p.drawEllipse(QPointF(rr.left() + 16, rr.center().y()), 5.5, 5.5)
            p.setPen(QColor(245, 247, 252))
            p.setFont(fonte(9, QFont.DemiBold))
            p.drawText(QRectF(rr.left() + 32, rr.top(), 140, rr.height()), Qt.AlignVCenter | Qt.AlignLeft, nome)
            p.setPen(QColor(150, 158, 182))
            p.setFont(fonte(8))
            p.drawText(QRectF(rr.left() + 178, rr.top(), 150, rr.height()), Qt.AlignVCenter | Qt.AlignLeft, tag)
            tem = self._cb_tem(prov)
            if prov != "local":
                p.setFont(fonte(8, QFont.DemiBold))
                if tem:
                    p.setPen(QColor(61, 220, 151))
                    p.drawText(QRectF(rr.right() - 170, rr.top(), 100, rr.height()), Qt.AlignVCenter | Qt.AlignRight, "ativo" if sel else "chave salva")
                    br = QRectF(rr.right() - 66, rr.top() + 4, 58, rr.height() - 8)
                    p.setPen(QColor(255, 150, 130))
                    p.drawText(br, Qt.AlignCenter, "remover")
                    self.alvos.append((br, lambda pv=prov: self._cb_remover(pv)))
                else:
                    p.setPen(_ac())
                    p.drawText(QRectF(rr.right() - 120, rr.top(), 108, rr.height()), Qt.AlignVCenter | Qt.AlignRight, "adicionar chave")
            self.alvos.append((rr, lambda pv=prov: self._cb_escolher(pv)))
            y += 31
        y += 4
        prov = self.cb_sel
        if prov and not self._cb_tem(prov):
            info = jv._PROVS[prov]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 30))
            p.drawEllipse(QPointF(c.left() + 14, y + 13), 10, 10)
            p.setPen(QColor(220, 225, 240))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(c.left() + 4, y + 3, 20, 20), Qt.AlignCenter, "1")
            p.setPen(QColor(235, 239, 250))
            p.setFont(fonte(8.5))
            dica = {"gemini": "Entre com sua conta Google e clique em Criar chave (grátis)",
                    "openai": "Crie uma chave (precisa de saldo na conta OpenAI)",
                    "groq": "Entre na Groq (grátis) e clique em Create API Key",
                    "claude": "Crie uma chave (precisa de créditos na Anthropic)"}[prov]
            p.drawText(QRectF(c.left() + 32, y, c.width() - 190, 26), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap, dica)
            br = QRectF(c.right() - 148, y, 140, 26)
            p.setPen(QPen(_ac2(170), 1))
            p.setBrush(_ac(120))
            p.drawRoundedRect(br, 13, 13)
            p.setPen(QColor(255, 255, 255))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(br, Qt.AlignCenter, "Abrir no navegador")
            self.alvos.append((br, self._cb_abrir))
            y += 34
            self._chat_estilo()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 30))
            p.drawEllipse(QPointF(c.left() + 14, y + 15), 10, 10)
            p.setPen(QColor(220, 225, 240))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(c.left() + 4, y + 5, 20, 20), Qt.AlignCenter, "2")
            self._campo_em(self.cb_chave, QRectF(c.left() + 32, y, c.width() - 150, 30))
            bc = QRectF(c.right() - 106, y, 98, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(61, 220, 151) if self.cb_chave.text().strip() else QColor(61, 220, 151, 110))
            p.drawRoundedRect(bc, 15, 15)
            p.setPen(QColor(10, 30, 22))
            p.setFont(fonte(9, QFont.DemiBold))
            p.drawText(bc, Qt.AlignCenter, "Conectar")
            self.alvos.append((bc, self._cb_ok))
            y += 36
            if fase in ("conectando", "erro"):
                self._aj_texto(p, c, y, msg, 30, cor=QColor(255, 196, 92) if fase == "conectando" else QColor(255, 140, 120), tam=8.5)
            else:
                self._aj_texto(p, c, y, "Na nuvem, o que você pede (inclusive o texto dos e-mails que ele resume ou responde) vai para esse serviço. "
                                        "A chave fica só neste PC.", 30, cor=QColor(130, 138, 160), tam=8)
        else:
            self._aj_texto(p, c, y, "Toque numa IA para usar. A voz, o robô e os atalhos continuam iguais; muda só quem entende e responde.",
                           30, cor=QColor(130, 138, 160), tam=8)

    def _aj_paginas(self, p, c):
        """Ordem e visibilidade das paginas do painel: setas sobem/descem, o olho mostra ou esconde."""
        itens = self._menu(todas=True)
        ocultas = set(_config().get("menu_ocultas") or [])
        p.setPen(QColor(150, 158, 182))
        p.setFont(fonte(8))
        p.drawText(QRectF(c.left() + 2, c.top(), c.width() - 4, 16), Qt.AlignVCenter | Qt.AlignLeft,
                   "Use as setas para mudar a ordem e o olho para mostrar ou esconder. Vale na hora.")
        metade = (len(itens) + 1) // 2
        col_w = (c.width() - 12) / 2
        alt = min(25.0, (c.height() - 56) / max(1, metade))
        for n, (idx, rotulo) in enumerate(itens):
            col, lin = divmod(n, metade)
            r = QRectF(c.left() + col * (col_w + 12), c.top() + 22 + lin * alt, col_w, alt - 3)
            visivel = idx == 0 or PAGINAS[idx][0] not in ocultas
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 12 if visivel else 5))
            p.drawRoundedRect(r, 8, 8)
            cor_txt = QColor(235, 239, 248) if visivel else QColor(120, 128, 150)
            p.setPen(cor_txt)
            p.setFont(fonte(7.5, QFont.DemiBold))
            p.drawText(QRectF(r.left() + 6, r.top(), 16, r.height()), Qt.AlignCenter, str(n + 1))
            desenhar_icone(p, PAGINAS[idx][0], r.left() + 30, r.center().y(), 5.2, cor_txt)
            p.setPen(cor_txt)
            p.setFont(fonte(8.5))
            p.drawText(QRectF(r.left() + 42, r.top(), r.width() - 110, r.height()), Qt.AlignVCenter | Qt.AlignLeft, rotulo)
            # botoes: subir, descer, olho
            bts = [(QRectF(r.right() - 66, r.top() + 1, 20, r.height() - 2), "cima", lambda i=idx: self._menu_mover(i, -1)),
                   (QRectF(r.right() - 44, r.top() + 1, 20, r.height() - 2), "baixo", lambda i=idx: self._menu_mover(i, 1)),
                   (QRectF(r.right() - 22, r.top() + 1, 20, r.height() - 2), "olho", lambda i=idx: self._menu_alternar(i))]
            for br, tipo, fn in bts:
                if tipo == "olho" and idx == 0:
                    continue
                cx, cy = br.center().x(), br.center().y()
                p.setPen(QPen(QColor(190, 198, 220) if visivel or tipo == "olho" else QColor(110, 118, 140), 1.4,
                              Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                if tipo == "cima":
                    p.drawPolyline(QPolygonF([QPointF(cx - 4, cy + 2), QPointF(cx, cy - 2.5), QPointF(cx + 4, cy + 2)]))
                elif tipo == "baixo":
                    p.drawPolyline(QPolygonF([QPointF(cx - 4, cy - 2), QPointF(cx, cy + 2.5), QPointF(cx + 4, cy - 2)]))
                else:
                    if visivel:
                        p.setPen(QPen(_ac(), 1.4))
                    p.drawEllipse(QPointF(cx, cy), 5.5, 3.4)
                    p.setBrush(_ac() if visivel else QColor(110, 118, 140))
                    p.drawEllipse(QPointF(cx, cy), 1.6, 1.6)
                    if not visivel:
                        p.drawLine(QPointF(cx - 5.5, cy + 4), QPointF(cx + 5.5, cy - 4))
                self.alvos.append((br, fn))
        fm = QFontMetrics(fonte(8.5, QFont.DemiBold))
        rot = "Restaurar padrão"
        rb = QRectF(c.left() + 2, c.bottom() - 28, fm.horizontalAdvance(rot) + 28, 26)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawRoundedRect(rb, 13, 13)
        p.setPen(QColor(220, 225, 240))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(rb, Qt.AlignCenter, rot)
        self.alvos.append((rb, self._menu_padrao))

    def _aj_funcoes(self, p, c):
        y = c.top() + 2
        for tit, ex in [("Música", "toca minhas favoritas · pausa · volume 40"),
                        ("Tarefas", "cria um card no Trello · o que vence hoje"),
                        ("Lembretes", "me lembra daqui a 20 minutos de ligar pro João"),
                        ("Hábitos", "bebi 300 ml · iniciar foco de 25 minutos"),
                        ("Agenda e clima", "o que tenho amanhã · vai chover hoje?"),
                        ("Arquivos", "solte um PDF na ilha e peça para resumir"),
                        ("Claude Code", "pergunte e responda Permitir/Negar pela ilha")]:
            p.setPen(QColor(245, 247, 252))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(c.left() + 2, y, 100, 24), Qt.AlignVCenter | Qt.AlignLeft, tit)
            p.setPen(QColor(165, 173, 196))
            p.setFont(fonte(8.5))
            p.drawText(QRectF(c.left() + 104, y, c.width() - 112, 24), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(ex, Qt.ElideRight, int(c.width() - 112)))
            y += 27

    def _aj_spotify(self, p, c):
        ok = bool(str(_config().get("spotify_client_id", "")).strip())
        self._aj_status(p, c, c.top() + 2, ok, "Spotify", "Música, volume, capa e letra", tipo="spotify")

    def _aj_agenda(self, p, c):
        cfg = _config()
        ok = bool(cfg.get("agenda_ics")) or bool(cfg.get("google_refresh") and "calendar" in str(cfg.get("google_escopos", "")))
        self._aj_status(p, c, c.top() + 2, ok, "Google Agenda", "Compromissos de hoje e amanhã (Conectar com Google)", tipo="agenda")

    def _aj_trello(self, p, c):
        ok = bool(_config().get("trello_key") and _config().get("trello_token"))
        self._aj_status(p, c, c.top() + 2, ok, "Trello", "Tarefas = cartões, com prazo e anexos", tipo="trello")

    def _aj_todoist(self, p, c):
        cfg = _config()
        ok = bool(cfg.get("todoist_token") or cfg.get("todoist_ics"))
        self._aj_status(p, c, c.top() + 2, ok, "Todoist", "Ver, criar e concluir tarefas (token da API)", tipo="todoist")

    def _aj_whatsapp(self, p, c):
        cfg = _config()
        ok = bool(cfg.get("waha_ativo") and cfg.get("waha_chave"))
        y = self._aj_status(p, c, c.top() + 2, ok, "WhatsApp (WAHA)", "Enviar mensagens sem abrir o WhatsApp", tipo="whatsapp")
        self._aj_texto(p, c, y, "O WAHA roda neste PC, dentro do Docker. Sem ele, o Jarvis usa o WhatsApp Desktop. "
                                "Ele sempre pergunta antes de mandar.", 40, tam=8)

    def _interruptor(self, p, rect, ligado, ocupado=False):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(61, 220, 151) if ligado else QColor(255, 255, 255, 40))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        d = rect.height() - 6
        x = rect.right() - 3 - d if ligado else rect.left() + 3
        if ocupado:
            x = rect.center().x() - d / 2 + math.sin(time.time() * 6) * 6
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QRectF(x, rect.top() + 3, d, d))

    def _gmail_cli(self):
        c = getattr(self, "_gm_cli", None)
        if not c or time.time() - c[0] > 2.0:
            try:
                v = _jv().gmail_client()
            except Exception:  # noqa: BLE001
                v = None
            self._gm_cli = c = (time.time(), v)
        return c[1]

    def _gmail_ligado(self):
        try:
            return _jv().gmail_conectado()
        except Exception:  # noqa: BLE001
            return False

    def _gmail_abrir_senha(self):
        try:
            os.startfile("https://myaccount.google.com/apppasswords")
        except Exception:  # noqa: BLE001
            pass
        QTimer.singleShot(300, lambda: (self.activateWindow(), self.gm_user.setFocus()))

    def _gmail_senha_ok(self):
        u, s = self.gm_user.text(), self.gm_senha.text()
        if not s.strip():
            self.gm_senha.setFocus()
            return
        self.gm_senha.clear()
        threading.Thread(target=lambda: _jv().gmail_conectar_senha(u, s), daemon=True).start()

    def _gmail_alternar(self):
        jv = _jv()
        if jv.GMAIL_ESTADO[0] == "conectando":
            return
        if jv.gmail_conectado():
            threading.Thread(target=jv.gmail_desconectar, daemon=True).start()
            self.gm_user.clear()
        elif self._gmail_cli():
            threading.Thread(target=jv.gmail_conectar_navegador, daemon=True).start()
        else:
            self._gmail_abrir_senha()

    def _aj_gmail(self, p, c):
        jv = _jv()
        ok = jv.gmail_conectado()
        fase, msg = jv.GMAIL_ESTADO
        ocupado = fase == "conectando"
        r = QRectF(c.left(), c.top() + 2, c.width() - 6, 62)
        self._cartao(p, r)
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(10, QFont.DemiBold))
        p.drawText(QRectF(r.left() + 16, r.top() + 10, r.width() - 100, 20), Qt.AlignVCenter | Qt.AlignLeft, "Gmail")
        p.setFont(fonte(8.5))
        if ocupado:
            p.setPen(QColor(255, 196, 92))
            sub = msg
        elif fase == "erro":
            p.setPen(QColor(255, 140, 120))
            sub = msg
        elif ok:
            p.setPen(QColor(61, 220, 151))
            sub = "Conectado" + (f" como {_config().get('gmail_user')}" if _config().get("gmail_user") else "") + " · lê e responde com sua aprovação"
        else:
            p.setPen(QColor(165, 173, 196))
            sub = "Desligado · ligue para conectar"
        p.drawText(QRectF(r.left() + 16, r.top() + 33, r.width() - 100, 18), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(sub, Qt.ElideRight, int(r.width() - 100)))
        sw = QRectF(r.right() - 64, r.center().y() - 12, 48, 24)
        self._interruptor(p, sw, ok, ocupado)
        self.alvos.append((sw.adjusted(-6, -6, 6, 6), self._gmail_alternar))
        y = r.bottom() + 14
        if ok:
            self._aj_texto(p, c, y, "Diga: \"tenho e-mail novo?\", \"lê o último e-mail do Fulano\" ou \"responde o e-mail do Fulano dizendo que…\" (você aprova antes de enviar).", 36, tam=8.5)
            return
        if self._gmail_cli():
            self._aj_texto(p, c, y, "Ao ligar, o navegador abre o login do Google e você só autoriza.", 30, tam=8.5)
            return
        # conectar em 2 passos com senha de app
        self._chat_estilo()
        p.setPen(QColor(200, 206, 224))
        p.setFont(fonte(8, QFont.DemiBold))
        p.drawText(QRectF(c.left() + 2, y, 260, 14), Qt.AlignVCenter | Qt.AlignLeft, "CONECTAR EM 2 PASSOS")
        y += 22
        for n, txt in (("1", "Abra a página do Google, dê o nome \"Jarvis\" e copie as 16 letras"),):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 30))
            p.drawEllipse(QPointF(c.left() + 14, y + 13), 10, 10)
            p.setPen(QColor(220, 225, 240))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(c.left() + 4, y + 3, 20, 20), Qt.AlignCenter, n)
            p.setPen(QColor(235, 239, 250))
            p.setFont(fonte(8.5))
            p.drawText(QRectF(c.left() + 32, y, c.width() - 190, 26), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap, txt)
            br = QRectF(c.right() - 148, y, 140, 26)
            p.setPen(QPen(_ac2(170), 1))
            p.setBrush(_ac(120))
            p.drawRoundedRect(br, 13, 13)
            p.setPen(QColor(255, 255, 255))
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(br, Qt.AlignCenter, "Abrir no navegador")
            self.alvos.append((br, self._gmail_abrir_senha))
            y += 40
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawEllipse(QPointF(c.left() + 14, y + 13), 10, 10)
        p.setPen(QColor(220, 225, 240))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(QRectF(c.left() + 4, y + 3, 20, 20), Qt.AlignCenter, "2")
        p.setPen(QColor(235, 239, 250))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(c.left() + 32, y, c.width() - 40, 26), Qt.AlignVCenter | Qt.AlignLeft, "Cole aqui o seu Gmail e a senha de app")
        y += 32
        self._campo_em(self.gm_user, QRectF(c.left() + 2, y, 168, 30))
        self._campo_em(self.gm_senha, QRectF(c.left() + 176, y, 168, 30))
        bc = QRectF(c.left() + 350, y, 86, 30)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(61, 220, 151) if self.gm_senha.text().strip() else QColor(61, 220, 151, 110))
        p.drawRoundedRect(bc, 15, 15)
        p.setPen(QColor(10, 30, 22))
        p.setFont(fonte(9, QFont.DemiBold))
        p.drawText(bc, Qt.AlignCenter, "Conectar")
        self.alvos.append((bc, self._gmail_senha_ok))
        self._aj_texto(p, c, y + 42, "Precisa da verificação em duas etapas ligada na conta Google (a página avisa se faltar). "
                                     "O Jarvis lê a caixa de entrada e só envia respostas depois que você aprovar. A senha fica só neste PC.", 44, cor=QColor(130, 138, 160), tam=8)

    def _aj_celular(self, p, c):
        y = self._aj_status(p, c, c.top() + 2, False, "Telegram / WhatsApp", "Falar com o Jarvis pelo celular")
        self._aj_texto(p, c, y, "Ainda não implementado. A ideia é um bot do Telegram falando com este mesmo cérebro.", 40, tam=8)

    def _aj_sobre(self, p, c):
        y = self._aj_texto(p, c, c.top() + 2, f"Jarvis {_versao()}", 22, cor=QColor(245, 247, 252), tam=11)
        y = self._aj_texto(p, c, y, "Assistente de voz para Windows: Gemma (Ollama) ou nuvem, voz Kokoro/Edge, ilha em PySide6.", 40)
        cod = _texto_codigo(_info_codigo())          # so le o arquivo: o desenho nao espera a internet
        if cod:
            y = self._aj_texto(p, c, y, cod, 40)
        bt = QRectF(c.left() + 2, y + 6, 170, 30)
        p.setPen(Qt.NoPen)
        p.setBrush(_ac(200))
        p.drawRoundedRect(bt, 15, 15)
        p.setPen(QColor(255, 255, 255))
        p.setFont(fonte(9, QFont.DemiBold))
        p.drawText(bt, Qt.AlignCenter, "Procurar atualização")
        self.alvos.append((bt, procurar_atualizacao))

    def _cartao(self, p, rect):
        if _config().get("tema_claro"):
            p.setBrush(QColor(255, 255, 255, 190))
            p.setPen(QPen(QColor(0, 0, 0, 26), 1))
        else:
            p.setBrush(QColor(255, 255, 255, 9))             # cartao chapado: cinza quase preto com borda fina
            p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        p.drawRoundedRect(rect, 18, 18)

    def _rotulo(self, p, rect, txt, cor):
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        p.drawEllipse(QPointF(rect.left() + 16, rect.top() + 17), 3, 3)
        p.setPen(QColor(52, 60, 76) if _config().get("tema_claro") else QColor(160, 168, 190))
        p.setFont(fonte(7.5, QFont.DemiBold))
        p.drawText(QRectF(rect.left() + 26, rect.top() + 10, rect.width() - 40, 14), Qt.AlignLeft | Qt.AlignVCenter, txt.upper())

    def _vazio(self, p, rect, txt):
        p.setPen(QColor(52, 60, 76) if _config().get("tema_claro") else QColor(160, 168, 190))
        p.setFont(fonte(9))
        p.drawText(rect.adjusted(16, 34, -16, -10), Qt.AlignLeft | Qt.TextWordWrap, txt)

    def _cartao_musica(self, p, rect, t):
        self._rotulo(p, rect, "Tocando", QColor(61, 220, 151))
        m = self.dados.get("musica")
        if not m:
            return self._vazio(p, rect, "Nada tocando.\nPeça: \"Jarvis, toca minhas favoritas\"")
        capa = 46
        cx0, cy0 = rect.left() + 14, rect.top() + 30
        if self.capa:
            caminho = QPainterPath()
            caminho.addRoundedRect(QRectF(cx0, cy0, capa, capa), 9, 9)
            p.save()
            p.setClipPath(caminho)
            p.drawPixmap(QRectF(cx0, cy0, capa, capa), self.capa, _recorte_quadrado(self.capa))
            p.restore()
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(61, 220, 151, 60))
            p.drawRoundedRect(QRectF(cx0, cy0, capa, capa), 9, 9)
        tx = cx0 + capa + 10
        lt = rect.right() - tx - 12
        claro = bool(_config().get("tema_claro"))
        p.setPen(QColor(14, 18, 26) if claro else QColor(245, 247, 252))
        p.setFont(fonte(9.5, QFont.DemiBold))
        p.drawText(QRectF(tx, cy0 + 1, lt, 20), Qt.AlignLeft, QFontMetrics(p.font()).elidedText(m.get("titulo", ""), Qt.ElideRight, int(lt)))
        p.setPen(QColor(52, 60, 76) if claro else QColor(160, 168, 190))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(tx, cy0 + 22, lt, 18), Qt.AlignLeft, QFontMetrics(p.font()).elidedText(m.get("artista", ""), Qt.ElideRight, int(lt)))
        tocando = m.get("tocando", True)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(61, 220, 151))
        for i in range(3):
            a = (0.3 + 0.7 * abs(math.sin(t * 5 + i * 1.4))) if tocando else 0.15
            hh = 3 + 9 * a
            p.drawRoundedRect(QRectF(rect.right() - 30 + i * 6, rect.top() + 22 - hh, 3, hh), 1.5, 1.5)
        # controles
        yc = rect.top() + 91
        branco = QColor(14, 18, 26) if claro else QColor(245, 247, 252)
        for nome, dx, acao, tam in (("prev", 24, "prev", 5.2), ("pause" if tocando else "play", 50, "toggle", 6.2), ("next", 76, "next", 5.2)):
            cxb = rect.left() + dx
            desenhar_icone(p, nome, cxb, yc, tam, branco)
            self.alvos.append((QRectF(cxb - 12, yc - 12, 24, 24), lambda a=acao: self._musica_acao(a)))
        desenhar_icone(p, "audio", rect.left() + 104, yc, 4.8, QColor(52, 60, 76) if claro else QColor(180, 188, 208))
        vr = QRectF(rect.left() + 116, yc - 2, rect.width() - 116 - 16, 4)
        self.vol_rect = vr
        vol = self.vol_local if (self.vol_local is not None and time.time() - self.vol_t < 3.0) else m.get("volume")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 36) if claro else QColor(255, 255, 255, 40))
        p.drawRoundedRect(vr, 2, 2)
        if vol is not None:
            f = max(0.0, min(1.0, vol / 100.0))
            p.setBrush(QColor(14, 18, 26) if claro else QColor(255, 255, 255, 215))
            p.drawRoundedRect(QRectF(vr.left(), vr.top(), max(3.0, vr.width() * f), 4), 2, 2)
            p.drawEllipse(QPointF(vr.left() + vr.width() * f, vr.center().y()), 4.2, 4.2)
        # progresso
        dur = m.get("duracao") or 0
        frac = (self._pos_ms() / dur) if dur else float(m.get("progresso", 0))
        pb = QRectF(rect.left() + 14, rect.bottom() - 15, rect.width() - 28, 3.5)
        p.setBrush(QColor(0, 0, 0, 30) if claro else QColor(255, 255, 255, 34))
        p.drawRoundedRect(pb, 2, 2)
        p.setBrush(QColor(61, 220, 151))
        p.drawRoundedRect(QRectF(pb.left(), pb.top(), pb.width() * max(0.02, min(1.0, frac)), 3.5), 2, 2)

    def _cartao_agenda(self, p, rect):
        self._rotulo(p, rect, "Agenda", _ac())
        ag = self.dados.get("agenda")
        if ag is None:
            return self._vazio(p, rect, "Conecte o Google Agenda:\njarvis --conectar-agenda")
        agora = dt.datetime.now().astimezone()
        futuros = []
        for ev in ag:
            try:
                ini = dt.datetime.fromisoformat(ev["inicio"])
                fim = dt.datetime.fromisoformat(ev["fim"]) if ev.get("fim") else ini
            except (ValueError, KeyError):
                continue
            if ev.get("dia_inteiro") or fim > agora:
                futuros.append((ini, fim, ev))
        if not futuros:
            return self._vazio(p, rect, "Sem compromissos por enquanto.")
        y = rect.top() + 32
        for ini, fim, ev in futuros[:3]:
            dia = "" if ini.date() == agora.date() else ("Amanhã" if ini.date() == (agora + dt.timedelta(days=1)).date() else ini.strftime("%d/%m"))
            quando = "Dia todo" if ev.get("dia_inteiro") else ini.strftime("%H:%M")
            falta = (ini - agora).total_seconds() / 60
            destaque = (not ev.get("dia_inteiro")) and 0 < falta <= 60
            p.setPen(QColor(255, 196, 92) if destaque else _ac())
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(rect.left() + 16, y, rect.width() - 32, 14), Qt.AlignLeft,
                       (f"{dia} " if dia else "") + quando + (f"  ·  em {int(falta)} min" if destaque else ""))
            p.setPen(QColor(240, 243, 250))
            p.setFont(fonte(9))
            p.drawText(QRectF(rect.left() + 16, y + 14, rect.width() - 32, 16), Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(ev.get("titulo", ""), Qt.ElideRight, int(rect.width() - 32)))
            y += 30

    def _cartao_clima(self, p, rect):
        self._rotulo(p, rect, "Clima", QColor(255, 196, 92))
        c = self.dados.get("clima")
        if not c:
            return self._vazio(p, rect, "Buscando a previsão...")
        icone_clima(p, rect.right() - 40, rect.top() + 52, 54, int(c.get("codigo", 0)))
        p.setPen(QColor(245, 247, 252))
        p.setFont(fonte(26, QFont.Light))
        p.drawText(QRectF(rect.left() + 16, rect.top() + 28, 90, 40), Qt.AlignLeft | Qt.AlignVCenter, f"{c['temp']}°")
        p.setPen(QColor(215, 220, 234))
        p.setFont(fonte(8.5, QFont.DemiBold))
        p.drawText(QRectF(rect.left() + 16, rect.top() + 70, rect.width() - 32, 16), Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(c.get("desc", "").capitalize(), Qt.ElideRight, int(rect.width() - 32)))
        p.setPen(QColor(160, 168, 190))
        p.setFont(fonte(8))
        p.drawText(QRectF(rect.left() + 16, rect.top() + 87, rect.width() - 32, 14), Qt.AlignLeft,
                   f"min {c.get('min', '')}°  ·  max {c.get('max', '')}°")
        p.drawText(QRectF(rect.left() + 16, rect.top() + 101, rect.width() - 32, 14), Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(c.get("cidade", ""), Qt.ElideRight, int(rect.width() - 32)))

    def _faixa(self, p, rect):
        p.setBrush(QColor(255, 255, 255, 14))
        p.setPen(QPen(QColor(255, 255, 255, 24), 1))
        p.drawRoundedRect(rect, 16, 16)
        hist = self.dados.get("historico") or []
        if hist:
            linhas = hist[-2:][::-1]
            alt_l = rect.height() / max(1, len(linhas))
            for i, n in enumerate(linhas):
                y = rect.top() + i * alt_l
                self.alvos.append((QRectF(rect.left(), y, rect.width(), alt_l), lambda n=n: _abrir_app(n)))
                logo_app(p, n.get("app", "?"), rect.left() + 20, y + alt_l / 2, 16)
                p.setPen(QColor(235, 238, 247))
                p.setFont(fonte(8.5, QFont.DemiBold))
                larg = rect.width() - 44 - 14
                p.drawText(QRectF(rect.left() + 38, y, larg, alt_l), Qt.AlignLeft | Qt.AlignVCenter,
                           QFontMetrics(p.font()).elidedText(f"{n.get('app', '')} · {n.get('titulo', '')}  {n.get('texto', '')}",
                                                             Qt.ElideRight, int(larg)))
        else:
            n = self.dados.get("noticia")
            p.setPen(QColor(160, 168, 190))
            p.setFont(fonte(7.5, QFont.DemiBold))
            p.drawText(QRectF(rect.left() + 14, rect.top() + 8, 100, 12), Qt.AlignLeft, "NOTÍCIA")
            p.setPen(QColor(228, 232, 242) if n else QColor(160, 168, 190))
            p.setFont(fonte(8.5))
            p.drawText(QRectF(rect.left() + 14, rect.top() + 22, rect.width() - 28, rect.height() - 26), Qt.AlignLeft | Qt.TextWordWrap,
                       QFontMetrics(p.font()).elidedText(n or "Sem notificações novas. Buscando manchetes...", Qt.ElideRight,
                                                         int((rect.width() - 28) * 2)))


# --------------------------------------------------------- dados em segundo plano
_PROTOCOLOS = {"WhatsApp": "whatsapp:", "Spotify": "spotify:", "Telegram": "tg:", "Discord": "discord:",
               "Outlook": "outlookmail:", "Teams": "msteams:", "Slack": "slack:"}
_SITES = {"Trello": "https://trello.com", "Agenda": "https://calendar.google.com", "E-mail": "https://mail.google.com"}


def _abrir_app(n: dict) -> None:
    """Abre o aplicativo da notificacao (ao clicar nela)."""
    app = n.get("app", "")
    aumid = n.get("aumid", "") or ""
    try:
        if app in _SITES:
            webbrowser.open(_SITES[app])
            return
        if "!" in aumid:
            import subprocess
            subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + aumid])
            return
        if app in _PROTOCOLOS:
            os.startfile(_PROTOCOLOS[app])  # noqa: S606 - Windows
            return
        if aumid:
            import subprocess
            subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + aumid])
    except Exception:  # noqa: BLE001
        pass


def _focar_terminal() -> None:
    """Traz o terminal (PowerShell / Windows Terminal) para a frente."""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        achados = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _):
            if not u.IsWindowVisible(h):
                return True
            n = u.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, buf, n + 1)
            cls = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(h, cls, 256)
            tit = buf.value.lower()
            if cls.value in ("CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass") or "claude" in tit or "powershell" in tit:
                achados.append(h)
            return True

        u.EnumWindows(cb, 0)
        if achados:
            h = achados[0]
            u.keybd_event(0x12, 0, 0, 0)       # truque do Alt: libera o SetForegroundWindow
            u.ShowWindow(h, 9)
            u.SetForegroundWindow(h)
            u.keybd_event(0x12, 0, 2, 0)
    except Exception:  # noqa: BLE001
        pass


_PROCURAR_ATT = [None]   # "Procurar atualizacao agora" (menu, bandeja, ajustes, voz); definido no main()


def procurar_atualizacao() -> None:
    if _PROCURAR_ATT[0] is not None:
        _PROCURAR_ATT[0]()


def _versao():
    """Numero da versao do Jarvis (1.0.18): gravado pelo instalador e renovado a cada atualizacao."""
    for arq in (os.path.join(PASTA, ".jarvis_versao_instalador"), os.path.join(PASTA, "instalador", "VERSAO")):
        try:
            with open(arq, encoding="utf-8-sig") as f:
                v = f.read().strip()
            if v:
                return v
        except OSError:
            pass
    try:
        m = sys.modules.get("jarvis_voz")
        return getattr(m, "VERSAO", "") or "?"
    except Exception:
        return "?"


def _info_codigo(buscar: bool = False) -> dict:
    """Qual codigo do GitHub esta nesta pasta (o numero 1.0.x so muda com instalador novo, entao nao mostra
    as correcoes que chegam pelo atualizador). Devolve {"sha", "msg", "data"}; buscar=True pergunta ao GitHub
    a descricao do commit (uma vez por commit, guardada em .jarvis_versao_msg)."""
    info = {"sha": "", "msg": "", "data": ""}
    try:
        with open(os.path.join(PASTA, ".jarvis_versao"), encoding="utf-8-sig") as f:
            info["sha"] = f.read().strip()
    except OSError:
        return info
    arq = os.path.join(PASTA, ".jarvis_versao_msg")
    try:
        with open(arq, encoding="utf-8") as f:
            salvo = json.load(f)
        if salvo.get("sha") == info["sha"]:
            return {**info, "msg": salvo.get("msg", ""), "data": salvo.get("data", "")}
    except (OSError, ValueError):
        pass
    if not buscar or not info["sha"]:
        return info
    try:
        import urllib.request
        req = urllib.request.Request(f"https://api.github.com/repos/heitormota20-alt/Jarvis/commits/{info['sha']}",
                                     headers={"User-Agent": "jarvis-atualizador"})
        with urllib.request.urlopen(req, timeout=6) as r:
            c = json.loads(r.read()).get("commit", {})
        info["msg"] = (c.get("message", "") or "").strip().splitlines()[0][:140]
        quando = (c.get("committer") or {}).get("date", "")
        if quando:
            info["data"] = dt.datetime.fromisoformat(quando.replace("Z", "+00:00")).astimezone().strftime("%d/%m %H:%M")
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        pass
    return info


def _texto_codigo(info: dict) -> str:
    if not info.get("sha"):
        return ""
    t = f"Código {info['sha'][:7]}" + (f", de {info['data']}" if info.get("data") else "")
    return t + (f". Última mudança: {info['msg']}" if info.get("msg") else "")


def _abrir_link(url: str) -> None:
    """Abre no navegador padrao sem travar a ilha (os.startfile no Windows; webbrowser fora dele)."""
    print("[ilha] abrindo fonte:", url, flush=True)

    def abrir():
        try:
            os.startfile(url)  # noqa: S606
        except Exception:  # noqa: BLE001
            try:
                webbrowser.open(url)
            except Exception as e:  # noqa: BLE001
                print("[ilha] nao abriu o link:", e, flush=True)
    threading.Thread(target=abrir, daemon=True).start()


def _jv():
    import jarvis_voz as jv
    return jv


def _buscar_musica():
    jv = _jv()
    sp = jv._spotify_cliente()
    if sp is None:
        return None, ""
    pb = sp.current_playback()
    if not pb or not pb.get("item"):
        return None, ""
    item = pb["item"]
    dur = item.get("duration_ms") or 1
    imgs = (item.get("album") or {}).get("images") or []
    capa_url = imgs[-2]["url"] if len(imgs) > 1 else (imgs[-1]["url"] if imgs else "")
    return {"id": item.get("id") or item.get("name", ""), "titulo": item.get("name", ""),
            "artista": ", ".join(a["name"] for a in item.get("artists", [])),
            "progresso": (pb.get("progress_ms") or 0) / dur, "tocando": bool(pb.get("is_playing")),
            "duracao": dur, "pos_ms": pb.get("progress_ms") or 0, "quando": time.time(),
            "volume": (pb.get("device") or {}).get("volume_percent")}, capa_url


def _midia_windows():
    try:
        import jarvis_midia
        return jarvis_midia.atual()
    except Exception:  # noqa: BLE001
        return None


def _midia_ok() -> bool:
    try:
        import jarvis_midia
        return jarvis_midia.funcionando()
    except Exception:  # noqa: BLE001
        return False


def _converter_midia(sm: dict) -> dict:
    dur = sm.get("duracao") or 0
    return {"id": f"{sm['app']}|{sm['titulo']}|{sm['artista']}", "titulo": sm["titulo"],
            "artista": sm["artista"] or sm.get("fonte", ""), "fonte": sm.get("fonte", ""),
            "progresso": (sm["pos_ms"] / dur) if dur else 0.0, "tocando": sm["tocando"],
            "duracao": dur, "pos_ms": sm["pos_ms"], "quando": sm["quando"], "volume": None}


def _parse_lrc(txt):
    linhas = []
    for ln in (txt or "").splitlines():
        m = re.match(r"^\s*((?:\[\d+:\d+(?:[.:]\d+)?\])+)(.*)$", ln)
        if not m:
            continue
        texto = m.group(2).strip()
        for mm in re.finditer(r"\[(\d+):(\d+(?:[.:]\d+)?)\]", m.group(1)):
            linhas.append((int(mm.group(1)) * 60 + float(mm.group(2).replace(":", ".")), texto))
    linhas.sort(key=lambda x: x[0])
    return linhas


def _buscar_letra(artista: str, titulo: str, duracao_s: float):
    """Letra sincronizada (formato LRC) do LRCLIB, servico aberto e gratis. Devolve [(segundo, texto)] ou []."""
    import urllib.request

    def pegar(url):
        req = urllib.request.Request(url, headers={"User-Agent": "Jarvis/24 (assistente pessoal)"})
        return json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8"))

    primeiro = artista.split(",")[0].strip()
    limpo = re.sub(r"\s*[-\u2013(\[].*$", "", titulo).strip() or titulo
    try:
        d = pegar("https://lrclib.net/api/get?" + urllib.parse.urlencode(
            {"artist_name": primeiro, "track_name": titulo, "duration": int(duracao_s)}))
        if d.get("syncedLyrics"):
            return _parse_lrc(d["syncedLyrics"])
    except Exception:  # noqa: BLE001
        pass
    try:
        res = pegar("https://lrclib.net/api/search?" + urllib.parse.urlencode({"track_name": limpo, "artist_name": primeiro}))
        com_letra = [d for d in res if d.get("syncedLyrics")]
        for d in com_letra:
            if abs((d.get("duration") or 0) - duracao_s) <= 6:
                return _parse_lrc(d["syncedLyrics"])
        if com_letra:
            return _parse_lrc(com_letra[0]["syncedLyrics"])
    except Exception:  # noqa: BLE001
        pass
    return []


def _tarefa_letra(ponte, m: dict) -> None:
    linhas = _buscar_letra(m.get("artista", ""), m.get("titulo", ""), (m.get("duracao") or 0) / 1000.0)
    ponte.dados.emit({"letra": {"id": m.get("id"), "linhas": linhas}})


def _laco_audio(ponte) -> None:
    jv = _jv()
    time.sleep(4)
    while True:
        try:
            ponte.dados.emit({"saidas": jv.listar_audio("Playback", forcar=True)})
            espera = 30
        except Exception as e:  # noqa: BLE001
            print("Audio: nao consegui listar os dispositivos:", str(e)[:100])
            espera = 120
        time.sleep(espera)


def _buscar_clima():
    jv = _jv()
    a = jv.cidade_do_usuario()          # None = a pessoa ainda nao disse a cidade: nao mostra a de outra pessoa
    if not a:
        return None
    prev = json.loads(jv._baixar(
        "https://api.open-meteo.com/v1/forecast?timezone=auto&forecast_days=1"
        f"&latitude={a['latitude']}&longitude={a['longitude']}"
        "&current=temperature_2m,weather_code&daily=temperature_2m_max,temperature_2m_min"))
    cod = prev["current"]["weather_code"]
    return {"temp": round(prev["current"]["temperature_2m"]), "codigo": cod, "desc": jv.CODIGOS_CLIMA.get(cod, ""),
            "min": round(prev["daily"]["temperature_2m_min"][0]), "max": round(prev["daily"]["temperature_2m_max"][0]),
            "cidade": a.get("name", "")}


def _buscar_noticia():
    jv = _jv()
    for url in jv.FEEDS["geral"]:
        try:
            itens = jv.ler_manchetes(jv._baixar(url), 1)
        except Exception:  # noqa: BLE001
            continue
        if itens:
            return itens[0][0]
    return ""


def _buscar_agenda():
    jv = _jv()
    if not jv.agenda_conectada():
        return None
    ok, ev = jv.obter_eventos(2)
    if not ok:
        return None
    return [{"titulo": e["titulo"], "inicio": e["inicio"].isoformat(), "fim": e["fim"].isoformat(),
             "dia_inteiro": e["dia_inteiro"], "google": jv.AGENDA_GOOGLE[0]} for e in ev]


def _hotkey(ponte: Ponte) -> None:
    """Atalhos globais. Ctrl+Alt+J: pergunta rapida (o painel abre so com clique na ilha)."""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.RegisterHotKey(None, 1, 0x0002 | 0x0001 | 0x4000, ord("J"))   # Ctrl+Alt+J: pergunta rapida
        u.RegisterHotKey(None, 2, 0x0002 | 0x0001 | 0x4000, ord("Y"))   # Ctrl+Alt+Y: permitir (Claude Code)
        u.RegisterHotKey(None, 3, 0x0002 | 0x0001 | 0x4000, ord("N"))   # Ctrl+Alt+N: negar (Claude Code)
        u.RegisterHotKey(None, 4, 0x0002 | 0x0001 | 0x4000, ord("C"))   # Ctrl+Alt+C: abrir o chat
        u.RegisterHotKey(None, 5, 0x0002 | 0x0001 | 0x4000, ord("M"))   # Ctrl+Alt+M: mutar / desmutar o Jarvis
        u.RegisterHotKey(None, 6, 0x0002 | 0x0001 | 0x4000, ord("S"))   # Ctrl+Alt+S: selecionar trecho da tela
        u.RegisterHotKey(None, 7, 0x0002 | 0x0001 | 0x4000, ord("R"))   # Ctrl+Alt+R: gravar/encerrar reuniao
        u.RegisterHotKey(None, 8, 0x0002 | 0x0001 | 0x4000, ord("T"))   # Ctrl+Alt+T: traducao lado a lado
        if not u.RegisterHotKey(None, 9, 0x0002 | 0x0001 | 0x4000, ord("O")):   # Ctrl+Alt+O: falar sem dizer "Jarvis"
            print("Ctrl+Alt+O ja esta em uso por outro programa: o atalho de falar nao ligou", flush=True)
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:
                if msg.wParam == 9:
                    threading.Thread(target=_jv().ouvir_agora, daemon=True).start()
                elif msg.wParam == 1:
                    ponte.abrir.emit()
                elif msg.wParam == 4:
                    ponte.abrir.emit()
                elif msg.wParam == 5:
                    _jv().alternar_mudo()
                elif msg.wParam == 6:
                    ponte.captura.emit()
                elif msg.wParam == 7:
                    threading.Thread(target=_jv().reuniao_alternar, daemon=True).start()
                elif msg.wParam == 8:
                    ponte.tradutor.emit("")
                elif CC is not None:
                    ok = CC.responder("allow" if msg.wParam == 2 else "deny")
                    print("atalho de teclado:", "permitir" if msg.wParam == 2 else "negar", "->", ok, flush=True)
    except Exception:  # noqa: BLE001
        pass


def _laco_dados(ponte: Ponte) -> None:
    jv = _jv()
    prox = {"musica": 0.0, "clima": 0.0, "noticia": 0.0, "agenda": 0.0, "notif": 0.0, "gmail": 45.0,
            "bt": time.time() + 6}
    bt_ant = None          # leitura anterior do Bluetooth (None = ainda nao fez a primeira, que so serve de base)
    bt_baixa = set()
    usar_bt = _config().get("bluetooth", True)
    ultima_capa = ""
    ultima_letra = None
    ultima_capa_smtc = None
    avisou_erro = False
    try:
        import jarvis_midia
        jarvis_midia.iniciar()
        import atexit
        atexit.register(jarvis_midia.encerrar)
    except Exception:  # noqa: BLE001
        pass
    usar_notifs = _config().get("notificacoes", True)
    ultimo_id = jv.maior_id_notificacao() if usar_notifs else -1
    if ultimo_id < 0 and usar_notifs:
        print("Notificacoes do Windows indisponiveis:", getattr(jv, "_ERRO_NOTIF", [""])[0], "- rode: jarvis --testar-notificacoes")
        ultimo_id = 0  # tenta mesmo assim; se a leitura falhar de novo, so repete a tentativa
    while True:
        agora = time.time()
        if agora >= prox["musica"]:
            # 1) o que o Windows diz que esta tocando (YouTube, Spotify, VLC...); 2) Spotify pela API (capa, letra, volume)
            prox["musica"] = agora + 2
            try:
                sm = _midia_windows()
                so_api = (sm is None and not _midia_ok()) or (sm is not None and "spotify" in sm["app"].lower())
                m, capa_url = None, ""
                if so_api:
                    if agora >= prox.get("spotify", 0):
                        prox["spotify"] = agora + 8
                        m, capa_url = _buscar_musica()
                        if m is None and sm is not None:
                            m = _converter_midia(sm)
                            capa_url = ""
                    else:
                        m = False                       # ainda nao e hora de perguntar a API de novo
                else:
                    m = _converter_midia(sm) if sm is not None else None
                if m is not False:
                    ponte.dados.emit({"musica": m})
                    if m and m.get("fonte"):
                        if m.get("id") != ultima_capa_smtc:
                            ultima_capa_smtc = m.get("id")
                            ponte.dados.emit({"capa": sm.get("capa") or b""})
                            ponte.dados.emit({"letra": {"id": m.get("id"), "linhas": []}})
                    elif m and m.get("id") != ultima_letra:
                        ultima_letra = m.get("id")
                        threading.Thread(target=_tarefa_letra, args=(ponte, m), daemon=True).start()
                    if capa_url and capa_url != ultima_capa:
                        ponte.dados.emit({"capa": jv._baixar(capa_url)})
                        ultima_capa = capa_url
            except Exception:  # noqa: BLE001
                pass
        if agora >= prox["clima"] or jv.CIDADE_MUDOU.is_set():
            jv.CIDADE_MUDOU.clear()
            prox["clima"] = agora + 900
            try:
                c = _buscar_clima()
                if c:
                    ponte.dados.emit({"clima": c})
            except Exception:  # noqa: BLE001
                prox["clima"] = agora + 60
        if agora >= prox["noticia"]:
            prox["noticia"] = agora + 1200
            try:
                n = _buscar_noticia()
                if n:
                    ponte.dados.emit({"noticia": n})
            except Exception:  # noqa: BLE001
                prox["noticia"] = agora + 60
        if agora >= prox.get("trello", 0):
            prox["trello"] = agora + 150
            try:
                ponte.dados.emit({"trello": jv.trello_painel()})
            except Exception as e:  # noqa: BLE001
                prox["trello"] = agora + 90
                print("Trello: nao consegui atualizar:", str(e)[:80])
        if agora >= prox.get("todoist", 0):
            prox["todoist"] = agora + 60
            try:
                ponte.dados.emit({"todoist": jv.todoist_painel()})
            except Exception as e:  # noqa: BLE001
                prox["todoist"] = agora + 90
                print("Todoist: nao consegui atualizar:", str(e)[:80])
        if agora >= prox["agenda"]:
            prox["agenda"] = agora + 600
            try:
                ponte.dados.emit({"agenda": _buscar_agenda()})
            except Exception:  # noqa: BLE001
                prox["agenda"] = agora + 60
        if agora >= prox.get("notas", 0):
            prox["notas"] = agora + 20
            try:
                ponte.dados.emit({"notas": jv.ultimas_notas(5)})
            except Exception:  # noqa: BLE001
                pass
        if usar_notifs and agora >= prox["notif"]:
            prox["notif"] = agora + 3
            try:
                r = jv.ler_notificacoes(ultimo_id) if jv.notificacoes_mudaram() else (ultimo_id, [])
                if r is None and not avisou_erro:
                    avisou_erro = True
                    print("Notificacoes: leitura falhou:", getattr(jv, "_ERRO_NOTIF", [""])[0])
                if r:
                    ultimo_id, novas = r
                    if novas:
                        jv.NOTIFS_RECENTES.extend(novas)
                        del jv.NOTIFS_RECENTES[:-10]
                        ponte.dados.emit({"notifs_novas": novas[-3:]})
            except Exception:  # noqa: BLE001
                pass
        if usar_bt and time.time() >= prox["bt"]:
            prox["bt"] = time.time() + 30
            try:
                lista = jv.bluetooth_estado()
                if lista is None:
                    ponte.dados.emit({"bt_erro": getattr(jv, "_ERRO_BT", [""])[0] or "erro desconhecido"})
                else:
                    jv.BT_ULTIMO[:] = lista
                    eventos = []
                    if bt_ant is not None:
                        for d in lista:
                            a = bt_ant.get(d["id"])
                            if d["conectado"] and not (a and a["conectado"]):
                                eventos.append(("conectou", d))
                            elif a and a["conectado"] and not d["conectado"]:
                                eventos.append(("desconectou", d))
                            elif d["conectado"] and d["bateria"] is not None and d["bateria"] <= 20 and d["id"] not in bt_baixa:
                                bt_baixa.add(d["id"])
                                eventos.append(("baixa", d))
                            if (not d["conectado"]) or d["bateria"] is None or d["bateria"] > 25:
                                bt_baixa.discard(d["id"])
                    bt_ant = {d["id"]: d for d in lista}
                    ponte.dados.emit({"bluetooth": lista, "bt_erro": "", "bt_eventos": eventos})
            except Exception as e:  # noqa: BLE001
                print("Bluetooth: erro na leitura:", e, flush=True)
        if agora >= prox["gmail"]:
            prox["gmail"] = agora + 90
            try:
                novos = jv.gmail_novos()
                if novos:
                    jv.NOTIFS_RECENTES.extend(novos)
                    del jv.NOTIFS_RECENTES[:-10]
                    ponte.dados.emit({"notifs_novas": novos[-3:]})
                elif novos is None:
                    prox["gmail"] = agora + 45       # ainda nao conectado: olha de novo logo (o interruptor pode ligar a qualquer hora)
            except Exception:  # noqa: BLE001
                prox["gmail"] = agora + 300
        time.sleep(1)


# ------------------------------------------------------------------ mini chat
class RespostaZap(QWidget):
    """Caixinha para digitar a resposta de uma mensagem do WhatsApp (Enter envia, Esc fecha)."""

    def __init__(self):
        super().__init__(None, Qt.Window | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool)
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout
        self.contato = ""
        self.setFixedWidth(420)
        self.setStyleSheet("""
            QWidget { background: #101208; color: #f2f2ea; font-family: 'Segoe UI'; font-size: 10pt; }
            QLineEdit { background: #171b0f; border: 1px solid #2c331f; border-radius: 999px; padding: 8px 12px; color: #fff; }
            QLineEdit:focus { border: 1px solid #25d366; }
            QPushButton { background: #25d366; border: none; border-radius: 10px; padding: 8px 14px; color: #08280f; font-weight: 700; }
            QPushButton#fraco { background: #232838; color: #aab1c8; font-weight: 400; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        self.titulo = QLabel("")
        self.titulo.setStyleSheet("color:#25d366; font-weight:700;")
        lay.addWidget(self.titulo)
        linha = QHBoxLayout()
        self.campo = QLineEdit()
        self.campo.setPlaceholderText("Escreva a resposta e aperte Enter")
        self.campo.returnPressed.connect(self._enviar)
        enviar = QPushButton("Enviar")
        enviar.clicked.connect(self._enviar)
        cancelar = QPushButton("✕")
        cancelar.setObjectName("fraco")
        cancelar.clicked.connect(self.hide)
        linha.addWidget(self.campo, 1)
        linha.addWidget(enviar)
        linha.addWidget(cancelar)
        lay.addLayout(linha)

    def abrir(self, contato: str, geo_ilha=None):
        self.contato = contato
        self.titulo.setText(f"Responder {contato} no WhatsApp")
        self.campo.clear()
        try:
            tela = QGuiApplication.primaryScreen().availableGeometry()
            self.adjustSize()
            self.move(tela.center().x() - self.width() // 2, tela.top() + 150)
        except Exception:  # noqa: BLE001
            pass
        self.show()
        self.raise_()
        self.activateWindow()
        self.campo.setFocus()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(e)

    def _enviar(self):
        txt = self.campo.text().strip()
        if not txt or not self.contato:
            return
        self.hide()
        _zapmod().enviar_agora(self.contato, txt)


class AlarmeMax(QWidget):
    """Alarme de prioridade maxima: cartao vermelho que apita ate a pessoa clicar em 'Ok' ou '+5 min'.
    Com tela_cheia, cobre a tela inteira (escurece tudo e o cartao fica no meio)."""

    ABERTOS: list = []

    def __init__(self, dados: dict):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.d = dados
        self.confirmar = dados.get("modo") == "confirmar"     # "Voce ja realizou a tarefa?" (5 min depois do lembrete)
        self.cheia = bool(dados.get("tela_cheia"))
        self.t0 = time.time()
        self.botoes: list = []
        tela = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        g = tela.geometry()
        if self.cheia:
            self.setGeometry(g)
        else:
            if self.confirmar:
                self.setGeometry(int(g.center().x() - 230), int(g.top() + 70), 460, 246)
            else:                                   # modelo do cartao da pesquisa (aprovado em 22/12)
                self.setGeometry(int(g.center().x() - 225), int(g.top() + 64), 450, 290)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(33)
        AlarmeMax.ABERTOS.append(self)

    def _cartao(self) -> QRectF:
        if self.cheia:
            c = QPointF(self.width() / 2, self.height() / 2)
            if self.confirmar:
                return QRectF(c.x() - 260, c.y() - 130, 520, 260)
            return QRectF(c.x() - 270, c.y() - 170, 540, 340)
        return QRectF(10, 10, self.width() - 20, self.height() - 20)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pulso = 0.5 + 0.5 * math.sin((time.time() - self.t0) * 6.0)
        if self.cheia:
            p.fillRect(self.rect(), QColor(40, 0, 4, 215))
        r = self._cartao()
        if self.confirmar:                                     # confirmacao: fundo da ilha (quase preto), so a sirene em vermelho
            p.setPen(QPen(QColor(255, 255, 255, 30), 1.0))
            p.setBrush(QColor(8, 8, 10, 250))
            p.drawRoundedRect(r, 22, 22)
            self._pintar_confirmar(p, r, pulso)
            p.end()
            return
        self._pintar_cartao_ilha(p, r, pulso)
        p.end()

    def _pintar_cartao_ilha(self, p, r, pulso):
        """Alarme no modelo do cartao da pesquisa: fundo da ilha, faixa vermelha com a sirene no topo,
        "PRIORIDADE MAXIMA · hora" em caixa alta, a tarefa em destaque e, embaixo, "+5 min" e "Ok"."""
        t = time.time() - self.t0
        esc = r.width() / 430.0
        pad = 12 * esc
        p.setPen(QPen(QColor(255, 72, 84, int(60 + 120 * pulso)), 1.6))      # borda acende e apaga devagar
        p.setBrush(QColor(10, 10, 11, 250))
        p.drawRoundedRect(r, 22 * esc, 22 * esc)
        q = QRectF(r.left() + pad, r.top() + pad, r.width() - 2 * pad, 118 * esc)
        p.save()
        cam = QPainterPath()
        cam.addRoundedRect(q, 16 * esc, 16 * esc)
        p.setClipPath(cam)
        g = QLinearGradient(q.topLeft(), q.bottomRight())
        g.setColorAt(0, QColor(150, 16, 28))
        g.setColorAt(1, QColor(58, 6, 12))
        p.fillRect(q, g)
        p.setPen(Qt.NoPen)                                   # textura de pontinhos, como a faixa da pesquisa
        p.setBrush(QColor(255, 255, 255, 12))
        yy = q.top() + 6
        while yy < q.bottom():
            xx = q.left() + 6
            while xx < q.right():
                p.drawEllipse(QPointF(xx, yy), 0.9, 0.9)
                xx += 9
            yy += 9
        p.setBrush(QColor(255, 60, 70, int(30 + 50 * pulso)))                 # halo atras da sirene
        p.drawEllipse(q.center(), 46 * esc, 46 * esc)
        p.restore()
        self._sirene(p, q.center().x(), q.center().y() + 4 * esc, 34 * esc, t)
        x0 = r.left() + pad + 4 * esc
        w = r.width() - 2 * pad - 8 * esc
        y = q.bottom() + 14 * esc
        f = fonte(8.5 * esc, QFont.Bold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
        p.setFont(f)
        p.setPen(QColor(255, 92, 100))
        p.drawText(QRectF(x0, y, w, 16 * esc), Qt.AlignLeft | Qt.AlignVCenter,
                   f"PRIORIDADE MÁXIMA · {self.d.get('hora', '')}".strip(" ·"))
        y += 22 * esc
        ft = fonte(14.5 * esc, QFont.Bold)
        p.setFont(ft)
        p.setPen(QColor(246, 248, 242))
        texto = str(self.d.get("texto") or "Lembrete")
        texto = QFontMetrics(ft).elidedText(texto, Qt.ElideRight, int(w * 2 - 30 * esc))
        p.drawText(QRectF(x0, y, w, 48 * esc), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, texto)
        # rodape: bolinha pulsando + "apitando ate voce clicar" | "+5 min" e "Ok"
        cy = r.bottom() - pad - 16 * esc
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 72, 84, int(120 + 135 * pulso)))
        p.drawEllipse(QPointF(x0 + 6 * esc, cy), 4.5 * esc, 4.5 * esc)
        p.setPen(QColor(200, 204, 196))
        p.setFont(fonte(9 * esc))
        p.drawText(QRectF(x0 + 18 * esc, cy - 10 * esc, w / 2, 20 * esc), Qt.AlignLeft | Qt.AlignVCenter, "apitando até você clicar")
        self.botoes = []
        ac = _ac2()
        rot_ok = "Ok, tomei" if self.d.get("remedio") else "Ok"
        fb = fonte(9.5 * esc, QFont.Bold)
        wok = QFontMetrics(fb).horizontalAdvance(rot_ok) + 34 * esc
        bok = QRectF(r.right() - pad - 4 * esc - wok, cy - 15 * esc, wok, 30 * esc)
        p.setPen(Qt.NoPen)
        p.setBrush(ac)
        p.drawRoundedRect(bok, 15 * esc, 15 * esc)
        p.setPen(QColor(12, 15, 8))
        p.setFont(fb)
        p.drawText(bok, Qt.AlignCenter, rot_ok)
        rot2 = "+5 min"
        w2 = QFontMetrics(fb).horizontalAdvance(rot2) + 24 * esc
        b2 = QRectF(bok.left() - 8 * esc - w2, bok.top(), w2, bok.height())
        p.setPen(QColor(200, 204, 196))
        p.drawText(b2, Qt.AlignCenter, rot2)
        self.botoes = [(bok.adjusted(-6, -8, 6, 8), "ok"), (b2.adjusted(-6, -8, 2, 8), "adiar")]

    @staticmethod
    def _sirene(p, cx, cy, s, t):
        """Sirene: cupula vermelha acesa sobre a base, com raios de luz piscando."""
        p.save()
        p.translate(cx, cy)
        luz = 0.5 + 0.5 * math.sin(t * 9.0)
        p.setPen(QPen(QColor(255, 236, 160, int(90 + 165 * luz)), s * 0.08, Qt.SolidLine, Qt.RoundCap))
        for ang in (-150, -115, -65, -30):                    # raios em volta da cupula
            a = math.radians(ang)
            p.drawLine(QPointF(math.cos(a) * s * 0.78, math.sin(a) * s * 0.78 - s * 0.05),
                       QPointF(math.cos(a) * s * 1.02, math.sin(a) * s * 1.02 - s * 0.05))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, int(40 + 50 * luz)))
        p.drawEllipse(QPointF(0, -s * 0.05), s * 0.72, s * 0.72)
        cup = QPainterPath()
        cup.moveTo(-s * 0.46, s * 0.30)
        cup.lineTo(-s * 0.46, -s * 0.05)
        cup.arcTo(QRectF(-s * 0.46, -s * 0.51, s * 0.92, s * 0.92), 180, -180)
        cup.lineTo(s * 0.46, s * 0.30)
        cup.closeSubpath()
        g = QLinearGradient(0, -s * 0.5, 0, s * 0.3)
        g.setColorAt(0, QColor(255, 190, 120) if luz > 0.5 else QColor(255, 120, 110))
        g.setColorAt(1, QColor(235, 40, 40))
        p.setBrush(g)
        p.drawPath(cup)
        p.setBrush(QColor(255, 255, 255, 200))                 # reflexo
        p.drawRoundedRect(QRectF(-s * 0.26, -s * 0.30, s * 0.12, s * 0.38), s * 0.06, s * 0.06)
        p.setBrush(QColor(88, 90, 102))                        # base
        p.drawRoundedRect(QRectF(-s * 0.62, s * 0.30, s * 1.24, s * 0.24), s * 0.08, s * 0.08)
        p.restore()

    def _pintar_confirmar(self, p, r, pulso):
        """Cartao de confirmacao: sirene | "Voce ja realizou a tarefa?" | tarefa e horario | Sim / Adiar 5 min."""
        t = time.time() - self.t0
        self._sirene(p, r.left() + 50, r.top() + 58, 30, t)
        x = r.left() + 96
        larg = r.right() - 22 - x
        p.setPen(QColor(255, 96, 104))
        p.setFont(fonte(8, QFont.Bold))
        p.drawText(QRectF(x, r.top() + 20, larg, 16), Qt.AlignLeft | Qt.AlignVCenter, "LEMBRETE · CONFIRMAÇÃO")
        p.setPen(QColor(255, 255, 255))
        p.setFont(fonte(16, QFont.Bold))
        p.drawText(QRectF(x, r.top() + 38, larg, 28), Qt.AlignLeft | Qt.AlignVCenter, "Você já realizou a tarefa?")
        p.setPen(QColor(220, 222, 230))
        p.setFont(fonte(11, QFont.DemiBold))
        p.drawText(QRectF(x, r.top() + 68, larg, 40), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                   QFontMetrics(fonte(11, QFont.DemiBold)).elidedText(str(self.d.get("texto") or "Lembrete"), Qt.ElideRight, int(larg * 2 - 20)))
        p.setPen(QColor(140, 144, 156))
        p.setFont(fonte(8.5))
        p.drawText(QRectF(x, r.top() + 110, larg, 16), Qt.AlignLeft | Qt.AlignVCenter, f"Lembrete das {self.d.get('hora', '')}")
        self.botoes = []
        bh = 38
        y = r.bottom() - bh - 18
        x0 = r.left() + 22
        b1 = QRectF(x0, y, (r.width() - 44) * 0.56, bh)
        b2 = QRectF(b1.right() + 10, y, r.right() - 22 - b1.right() - 10, bh)
        for rect, rot, forte, acao in ((b1, "Sim, realizei a tarefa", True, "ok"), (b2, "Adiar alarme 5 min", False, "adiar")):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255) if forte else QColor(255, 255, 255, 26))
            p.drawRoundedRect(rect, bh / 2, bh / 2)
            p.setPen(QColor(14, 14, 18) if forte else QColor(235, 236, 242))
            p.setFont(fonte(10, QFont.Bold))
            p.drawText(rect, Qt.AlignCenter, rot)
            self.botoes.append((rect, acao))

    def mousePressEvent(self, e):
        for rect, acao in self.botoes:
            if rect.contains(e.position()):
                self._responder(acao)
                return

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._responder("ok")

    def _responder(self, acao: str) -> None:
        chave = str(self.d.get("id"))

        def tarefa():
            try:
                hab = _jv().HAB
                ok, msg = hab.alarme_ok(chave) if acao == "ok" else hab.alarme_adiar(chave, 5)
                if self.confirmar:
                    _jv()._ui("ok", "Feito" if acao == "ok" else "+5 min")
                else:
                    _jv()._ui("ok", "Tomado" if (acao == "ok" and self.d.get("remedio")) else ("+5 min" if acao != "ok" else "Ok"))
            except Exception as ex:  # noqa: BLE001
                print("alarme:", str(ex)[:120])
        threading.Thread(target=tarefa, daemon=True).start()
        self.fechar()

    def fechar(self) -> None:
        if self in AlarmeMax.ABERTOS:
            AlarmeMax.ABERTOS.remove(self)
        self.timer.stop()
        self.close()


class ChatJanela(QWidget):
    """Pop-up de conversa (Ctrl+Alt+J / Ctrl+Alt+C), no modelo aprovado ("Rascunho v2"):
    caixa arredondada embaixo no centro, avatar do robo no meio da borda de cima, "Pressione Esc para ignorar"
    e a conversa crescendo PARA CIMA. Tudo e desenhado no paintEvent; o unico widget de verdade e o campo de texto.
    Documentacao: docs/pop-up-de-conversa.md"""

    LARG = 640          # largura da caixa
    MARG = 18           # folga em volta (sombra)
    CARD_H = 132        # altura da caixa de mensagem
    AV_R = 25           # raio do avatar
    PILL_H = 30         # aviso "Pressione Esc para ignorar"
    FUNDO = QColor(36, 36, 36)
    BORDA = QColor(255, 255, 255, 26)
    LIMA = QColor(198, 236, 36)
    TEXTO = QColor(242, 242, 242)
    APOIO = QColor(138, 138, 138)

    def __init__(self, ponte: Ponte):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        from PySide6.QtGui import QPalette
        from PySide6.QtWidgets import QLineEdit
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setWindowTitle("Jarvis - Conversa")
        if os.path.exists(os.path.join(PASTA, "jarvis.ico")):
            self.setWindowIcon(QIcon(os.path.join(PASTA, "jarvis.ico")))
        self.campo = QLineEdit(self)
        self.campo.setObjectName("campo")
        self.campo.setPlaceholderText("Mensagem")
        self.campo.setFrame(False)
        self.campo.setFont(fonte(11.5))
        # SO o campo recebe estilo, e com fundo transparente: um "QWidget { background: ... }" pintaria a janela
        # inteira como um retangulo e quebraria os cantos arredondados (era o bug da versao anterior)
        self.campo.setStyleSheet("QLineEdit#campo { background: transparent; border: none; color: #f2f2f2;"
                                 " selection-background-color: #c6ec24; selection-color: #0c0f08; }")
        pal = self.campo.palette()
        pal.setColor(QPalette.PlaceholderText, self.APOIO)
        self.campo.setPalette(pal)
        self.campo.returnPressed.connect(self._enviar)
        self.campo.textChanged.connect(lambda _t: self.update())
        # soltar arquivo: a JANELA recebe (antes faltava isto e nada acontecia); o campo nao engole o arquivo como texto
        self.setAcceptDrops(True)
        self.campo.setAcceptDrops(False)
        self.arrastando = False
        self.estado = "ocioso"
        self.rolagem = 0.0          # quantos px a conversa foi rolada para cima (roda do mouse)
        self.alvos = []             # (retangulo, funcao) dos botoes desenhados
        self.sob = None             # botao com o mouse em cima
        self.bolhas = []            # (retangulo, texto) das bolhas na tela, para copiar com duplo clique
        self.copiado_t = 0.0
        self.msgs = []              # o que aparece: so a conversa de agora (compacto) ou o historico todo (expandido)
        self.todas = []             # historico inteiro
        self.expandido = False      # abre sempre compacto; o botao de expandir mostra o historico
        self.aberto_em = time.time()
        self._cache_alt = (None, 0)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)      # mascote piscando e "digitando…" (so com a janela aberta)
        ponte.chat.connect(self.atualizar)
        ponte.estado.connect(self._estado)
        self.atualizar()

    # ---------------------------------------------------------------- tamanho e posicao
    def _conv_max(self) -> int:
        try:
            tela = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
            return int(tela.availableGeometry().height() * 0.55)
        except Exception:  # noqa: BLE001
            return 420

    def _altura_conversa(self) -> int:
        chave = (len(self.msgs), self.msgs[-1].get("quando") if self.msgs else 0, self._pensando())
        if self._cache_alt[0] != chave:
            self._cache_alt = (chave, sum(h for _, h in self._medidas()))
        return self._cache_alt[1]

    def _redimensionar(self) -> None:
        conv = min(self._altura_conversa(), self._conv_max())
        if conv:      # painel unico: avatar na borda de cima, conversa dentro, caixa de mensagem embaixo
            alt = self.MARG + self.AV_R + (self.AV_R + 26) + conv + 10 + self._card_h() + self.MARG
        else:
            alt = self.MARG + (self.PILL_H + 16) + self.AV_R + self._card_h() + self.MARG
        larg = self.LARG + 2 * self.MARG
        if self.isVisible():                         # a base fica parada: a conversa cresce para cima
            base = self.geometry().bottom()
            self.setGeometry(self.geometry().x(), base - alt + 1, larg, alt)
        else:
            self.resize(larg, alt)
        self._posicionar_campo()

    def _card_h(self) -> int:
        base = 100 if getattr(self, "msgs", None) else self.CARD_H      # com conversa o X sobe para o painel e a caixa fica mais baixa
        if not self._anexo_pendente():
            return base
        topo = 12 if getattr(self, "msgs", None) else 40          # onde o campo ficaria sem a previa
        return base + int(self._y_anexo() + self.ANEXO_H + 10 - topo)

    def _anexo_pendente(self) -> str:
        """Arquivo anexado que ainda nao foi enviado numa mensagem: aparece como previa dentro da caixa."""
        jv = _jv()
        arq = str(getattr(jv, "ARQUIVO_ATUAL", [""])[0] or "")
        if not arq or arq == str(getattr(jv, "_ANEXO_MOSTRADO", [""])[0] or "") or not os.path.isfile(arq):
            return ""
        return arq

    def _y_anexo(self) -> float:
        return 34.0 if not getattr(self, "msgs", None) else 12.0      # sem conversa, abaixo do avatar

    def _card(self) -> QRectF:
        return QRectF(self.MARG, self.height() - self.MARG - self._card_h(), self.LARG, self._card_h())

    def _posicionar_campo(self) -> None:
        c = self._card()
        topo = 12 if getattr(self, "msgs", None) else 40
        if self._anexo_pendente():
            topo = self._y_anexo() + self.ANEXO_H + 10
        self.campo.setGeometry(int(c.left() + 22), int(c.top() + topo), int(c.width() - 44 - 44), 34)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._posicionar_campo()

    def mostrar(self):
        self._redimensionar()
        if not self.isVisible():
            try:
                tela = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
                if _config().get("popup_central", True):
                    self.move(tela.center().x() - self.width() // 2, tela.bottom() - self.height() - 10)
                else:
                    self.move(tela.right() - self.width() - 8, tela.bottom() - self.height() - 8)
            except Exception:  # noqa: BLE001
                pass
        self.rolagem = 0.0
        if not self.isVisible():        # cada vez que abre: compacto, sem o historico (como a Lume)
            self.expandido = False
            self.aberto_em = time.time()
            self.atualizar()
        self.show()
        self.raise_()
        self.activateWindow()
        self.campo.setFocus()
        self.timer.start(66)

    def _alternar_expandido(self):
        self.expandido = not self.expandido
        base = self.geometry().bottom()
        self.atualizar()
        g = self.geometry()
        self.setGeometry(g.x(), base - g.height() + 1, g.width(), g.height())

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    # ---------------------------------------------------------------- dados
    def atualizar(self):
        self.todas = list(getattr(_jv(), "_CHAT", []))[-60:]
        if self.expandido:
            self.msgs = self.todas
        else:       # compacto: so o que foi dito desde que a janela abriu, e no maximo a ultima troca
            agora = [m for m in self.todas if float(m.get("quando") or 0) >= self.aberto_em - 1]
            self.msgs = agora[-2:]
        self.rolagem = 0.0
        self._cache_alt = (None, 0)
        self._redimensionar()
        self.update()

    def _estado(self, estado, texto=""):
        if estado in ("ocioso", "ouvindo", "pensando", "falando"):
            if (estado == "pensando") != (self.estado == "pensando"):
                self.estado = estado
                self._cache_alt = (None, 0)
                self._redimensionar()
            self.estado = estado
            self.update()

    def _pensando(self) -> bool:
        return self.estado == "pensando" and bool(self.msgs) and self.msgs[-1].get("papel") == "voce"

    def _medidas(self):
        """[(mensagem, altura)] de cada bolha + a linha da hora, de cima para baixo."""
        fm = QFontMetrics(fonte(10.5))
        maxw = int(self.LARG * 0.72) - 28
        saida = []
        for m in self.msgs:
            txt = str(m.get("texto", "")).strip() or "…"
            br = fm.boundingRect(QRect(0, 0, maxw, 100000), Qt.TextWordWrap, txt)
            saida.append((m, br.height() + 20 + 18 + 10 + (self.ANEXO_H + 6 if m.get("arquivo") else 0)))
        if self._pensando():
            saida.append(({"papel": "jarvis", "_digitando": True}, 38 + 10))
        return saida

    # ---------------------------------------------------------------- acoes
    def _enviar(self):
        txt = self.campo.text().strip()
        if not txt:
            return
        self.campo.clear()
        threading.Thread(target=_jv().processar_texto, args=(txt,), daemon=True).start()

    def _arquivo_do_arrasto(self, md) -> str:
        for u in (md.urls() if md.hasUrls() else []):
            c = u.toLocalFile()
            if c and os.path.isfile(c):
                return c
        return ""

    def dragEnterEvent(self, e):
        md = e.mimeData()
        if self._arquivo_do_arrasto(md) or md.hasText():
            self.arrastando = bool(self._arquivo_do_arrasto(md))
            e.acceptProposedAction()
            self.update()

    def dragMoveEvent(self, e):
        e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self.arrastando = False
        self.update()

    def dropEvent(self, e):
        md = e.mimeData()
        self.arrastando = False
        caminho = self._arquivo_do_arrasto(md)
        if caminho:
            _jv().ARQUIVO_ATUAL[0] = caminho
            self.campo.setPlaceholderText(f"Pergunte sobre {os.path.basename(caminho)}")
            print(f"[conversa] arquivo solto: {os.path.basename(caminho)}")
            self._redimensionar()
            self._posicionar_campo()
        elif md.hasText():                 # link ou texto arrastado do navegador: vai para o campo
            self.campo.insert(md.text().strip())
        e.acceptProposedAction()
        self.activateWindow()
        self.campo.setFocus()
        self.update()

    def _tirar_arquivo(self):
        _jv().ARQUIVO_ATUAL[0] = ""
        self.campo.setPlaceholderText("Mensagem")
        self._redimensionar()
        self._posicionar_campo()
        self.update()

    def _anexar(self):
        from PySide6.QtWidgets import QFileDialog
        caminho, _ = QFileDialog.getOpenFileName(self, "Anexar arquivo")
        if caminho:
            _jv().ARQUIVO_ATUAL[0] = caminho
            self.campo.setPlaceholderText(f"Pergunte sobre {os.path.basename(caminho)}")
            self._redimensionar()
            self._posicionar_campo()
        self.campo.setFocus()

    def _microfone(self):
        _jv()._ui("ouvindo", "")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(e)

    def wheelEvent(self, e):
        total = self._altura_conversa()
        visivel = min(total, self._conv_max())
        self.rolagem = max(0.0, min(float(total - visivel), self.rolagem + e.angleDelta().y() / 2))
        self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        sob = next((i for i, (r, _f) in enumerate(self.alvos) if r.contains(pos)), None)
        if sob != self.sob:
            self.sob = sob
            self.setCursor(Qt.PointingHandCursor if sob is not None else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, e):
        pos = e.position()
        for r, fn in self.alvos:
            if r.contains(pos):
                fn()
                return
        self.campo.setFocus()

    def mouseDoubleClickEvent(self, e):
        for r, txt in self.bolhas:               # duplo clique numa bolha copia o texto
            if r.contains(e.position()):
                QGuiApplication.clipboard().setText(txt)
                self.copiado_t = time.time()
                self.update()
                return

    # ---------------------------------------------------------------- desenho
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        self.alvos, self.bolhas = [], []
        c = self._card()
        t = time.time()
        if self.msgs:
            # conversa DENTRO de um painel (nada de baloes soltos na area de trabalho)
            cont = QRectF(self.MARG, self.MARG + self.AV_R, self.LARG, c.bottom() - self.MARG - self.AV_R)
            self._sombra(p, cont)
            p.setBrush(self.FUNDO)
            p.setPen(QPen(self.BORDA, 1))
            p.drawRoundedRect(cont.adjusted(0.5, 0.5, -0.5, -0.5), 22, 22)
            area = QRectF(cont.left() + 16, cont.top() + self.AV_R + 26, cont.width() - 32,
                          c.top() - 10 - (cont.top() + self.AV_R + 26))
            self._desenhar_conversa(p, area)
            if self._altura_conversa() > area.height() + 1:      # tem mais conversa acima: o topo some em degrade
                g = QLinearGradient(0, area.top() - 2, 0, area.top() + 30)
                g.setColorAt(0, self.FUNDO)
                g.setColorAt(1, QColor(self.FUNDO.red(), self.FUNDO.green(), self.FUNDO.blue(), 0))
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawRect(QRectF(area.left() - 4, area.top() - 2, area.width() + 8, 32))
            p.setPen(QPen(QColor(255, 255, 255, 16), 1))                # divisoria entre conversa e caixa
            p.drawLine(QPointF(c.left() + 18, c.top() + 0.5), QPointF(c.right() - 18, c.top() + 0.5))
            topo_avatar = cont.top()
        else:
            conv_base = c.top() - self.AV_R - 14
            fm = QFontMetrics(fonte(9, QFont.DemiBold))
            txt = "Pressione Esc para ignorar"
            w = fm.horizontalAdvance(txt) + 30
            pill = QRectF(self.width() / 2 - w / 2, conv_base - self.PILL_H, w, self.PILL_H)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(28, 28, 28, 235))
            p.drawRoundedRect(pill, 9, 9)
            p.setPen(self.TEXTO)
            p.setFont(fonte(9, QFont.DemiBold))
            p.drawText(pill, Qt.AlignCenter, txt)
            self._sombra(p, c)
            p.setBrush(self.FUNDO)
            p.setPen(QPen(self.BORDA, 1))
            p.drawRoundedRect(c.adjusted(0.5, 0.5, -0.5, -0.5), 20, 20)
            topo_avatar = c.top()
        # fechar (X) dentro da caixa, em cima a direita
        fx = QRectF(c.right() - 46, topo_avatar + 14, 32, 32)      # no canto de cima do painel
        self._botao_redondo(p, fx, QColor(255, 255, 255, 34 if self._hover(fx) else 22))
        p.setPen(QPen(self.TEXTO, 2.2, Qt.SolidLine, Qt.RoundCap))
        k = 5.5
        p.drawLine(QPointF(fx.center().x() - k, fx.center().y() - k), QPointF(fx.center().x() + k, fx.center().y() + k))
        p.drawLine(QPointF(fx.center().x() + k, fx.center().y() - k), QPointF(fx.center().x() - k, fx.center().y() + k))
        self.alvos.append((fx, self.hide))
        if self.todas:      # expandir / recolher o historico (setas para fora / para dentro)
            ex = QRectF(fx.left() - 40, fx.top(), 32, 32)
            self._botao_redondo(p, ex, QColor(255, 255, 255, 34 if self._hover(ex) else 22))
            p.setPen(QPen(self.TEXTO, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            cx, cy0, a, b = ex.center().x(), ex.center().y(), 6.0, 2.6
            for sx, sy in ((1, -1), (-1, 1)):
                if self.expandido:     # recolher: setas apontando para o centro
                    q = QPointF(cx + sx * b, cy0 + sy * b)
                    p.drawLine(q, QPointF(cx + sx * a, cy0 + sy * a))
                    p.drawPolyline(QPolygonF([QPointF(q.x() + sx * 3.4, q.y()), q, QPointF(q.x(), q.y() + sy * 3.4)]))
                else:                  # expandir: setas apontando para fora
                    q = QPointF(cx + sx * a, cy0 + sy * a)
                    p.drawLine(QPointF(cx + sx * b, cy0 + sy * b), q)
                    p.drawPolyline(QPolygonF([QPointF(q.x() - sx * 3.4, q.y()), q, QPointF(q.x(), q.y() - sy * 3.4)]))
            self.alvos.append((ex, self._alternar_expandido))
        # linha de baixo: + (anexar) | microfone | enviar
        cy = c.bottom() - 33
        mais = QRectF(c.left() + 20, cy - 17, 34, 34)
        if self._hover(mais):
            self._botao_redondo(p, mais, QColor(255, 255, 255, 20))
        p.setPen(QPen(self.TEXTO, 2.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(mais.center().x() - 6.5, cy), QPointF(mais.center().x() + 6.5, cy))
        p.drawLine(QPointF(mais.center().x(), cy - 6.5), QPointF(mais.center().x(), cy + 6.5))
        self.alvos.append((mais, self._anexar))
        arq = str(getattr(_jv(), "ARQUIVO_ATUAL", [""])[0] or "")
        pend = self._anexo_pendente()
        if pend:         # previa do arquivo dentro da caixa, antes de enviar, com o x para tirar
            ar = QRectF(c.left() + 18, c.top() + self._y_anexo(), 290, self.ANEXO_H)
            self._desenhar_anexo(p, ar, pend, folga=22)
            xr = QRectF(ar.right() - 30, ar.top() + 8, 22, 22)      # x dentro do cartao (fora dele batia no avatar)
            p.setPen(QPen(QColor(255, 255, 255, 40), 1))
            p.setBrush(QColor(70, 70, 70) if self._hover(xr) else QColor(58, 58, 58))
            p.drawEllipse(xr)
            p.setPen(QPen(self.TEXTO, 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(xr.center().x() - 3.6, xr.center().y() - 3.6), QPointF(xr.center().x() + 3.6, xr.center().y() + 3.6))
            p.drawLine(QPointF(xr.center().x() + 3.6, xr.center().y() - 3.6), QPointF(xr.center().x() - 3.6, xr.center().y() + 3.6))
            self.alvos.insert(0, (xr.adjusted(-3, -3, 3, 3), self._tirar_arquivo))   # antes do clique que abre o arquivo
        arq = ""         # a etiqueta pequena aqui embaixo saiu: antes de enviar vale a previa acima, depois ela vai para a mensagem
        if arq:          # etiqueta do arquivo: icone de pagina, nome e um x para tirar
            fe = fonte(8.5)
            nome = QFontMetrics(fe).elidedText(os.path.basename(arq), Qt.ElideMiddle, 230)
            wn = QFontMetrics(fe).horizontalAdvance(nome)
            et = QRectF(mais.right() + 8, cy - 13, wn + 62, 26)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 24))
            p.drawRoundedRect(et, 8, 8)
            pg = QRectF(et.left() + 9, cy - 7, 11, 14)            # folhinha com a ponta dobrada
            p.setPen(QPen(self.TEXTO, 1.3))
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(QPolygonF([QPointF(pg.right() - 4, pg.top()), QPointF(pg.left(), pg.top()), QPointF(pg.left(), pg.bottom()),
                                      QPointF(pg.right(), pg.bottom()), QPointF(pg.right(), pg.top() + 4), QPointF(pg.right() - 4, pg.top())]))
            p.setPen(self.TEXTO)
            p.setFont(fe)
            p.drawText(QRectF(pg.right() + 7, et.top(), wn + 4, et.height()), Qt.AlignVCenter | Qt.AlignLeft, nome)
            xr = QRectF(et.right() - 24, cy - 8, 16, 16)
            p.setPen(QPen(self.TEXTO if self._hover(xr) else self.APOIO, 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(xr.left() + 4, xr.top() + 4), QPointF(xr.right() - 4, xr.bottom() - 4))
            p.drawLine(QPointF(xr.right() - 4, xr.top() + 4), QPointF(xr.left() + 4, xr.bottom() - 4))
            self.alvos.append((xr.adjusted(-4, -4, 4, 4), self._tirar_arquivo))
        env = QRectF(c.right() - 59, cy - 19, 38, 38)
        mic = QRectF(env.left() - 46, cy - 17, 34, 34)
        ouvindo = self.estado == "ouvindo"
        if self._hover(mic) or ouvindo:
            self._botao_redondo(p, mic, QColor(198, 236, 36, 60) if ouvindo else QColor(255, 255, 255, 20))
        self._icone_mic(p, mic.center(), self.LIMA if ouvindo else self.TEXTO)
        self.alvos.append((mic, self._microfone))
        self._botao_redondo(p, env, self.LIMA.lighter(110) if self._hover(env) else self.LIMA)
        p.setPen(QPen(QColor(12, 15, 8), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        ex, ey = env.center().x(), env.center().y()
        p.drawLine(QPointF(ex, ey + 7), QPointF(ex, ey - 7))
        p.drawPolyline(QPolygonF([QPointF(ex - 6, ey - 1), QPointF(ex, ey - 7), QPointF(ex + 6, ey - 1)]))
        self.alvos.append((env, self._enviar))
        if self.arrastando:          # arrastando um arquivo por cima: borda tracejada verde e o convite
            p.setPen(QPen(self.LIMA, 1.6, Qt.DashLine))
            p.setBrush(QColor(198, 236, 36, 18))
            p.drawRoundedRect(c.adjusted(3, 3, -3, -3), 18, 18)
            p.setPen(self.LIMA)
            p.setFont(fonte(9.5, QFont.DemiBold))
            p.drawText(QRectF(c.left(), c.top() + 30, c.width(), 22), Qt.AlignCenter, "Solte aqui para conversar sobre o arquivo")
        # avatar no meio da borda de cima da caixa
        self._avatar(p, QPointF(self.width() / 2, topo_avatar), t)
        if time.time() - self.copiado_t < 1.4:
            p.setPen(self.LIMA)
            p.setFont(fonte(8.5, QFont.DemiBold))
            p.drawText(QRectF(c.left(), c.top() + 16, c.width(), 18), Qt.AlignCenter, "Copiado")
        p.end()

    def _hover(self, r: QRectF) -> bool:
        return self.underMouse() and r.contains(QPointF(self.mapFromGlobal(QCursor.pos())))

    def _sombra(self, p, r: QRectF) -> None:
        p.setPen(Qt.NoPen)
        for i in range(6, 0, -1):
            p.setBrush(QColor(0, 0, 0, 12))
            p.drawRoundedRect(r.adjusted(-i * 1.6, -i * 1.0 + 3, i * 1.6, i * 2.2), 22 + i, 22 + i)

    def _botao_redondo(self, p, r, cor):
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        p.drawEllipse(r)

    def _icone_mic(self, p, ctr, cor):
        cx, cy = ctr.x(), ctr.y()
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        p.drawRoundedRect(QRectF(cx - 3.5, cy - 9, 7, 12), 3.5, 3.5)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, 1.8, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - 6.5, cy - 6, 13, 12), 200 * 16, 140 * 16)
        p.drawLine(QPointF(cx, cy + 6), QPointF(cx, cy + 9))

    def _avatar(self, p, ctr, t):
        """Circulo na cor do usuario com o mesmo robo Jarvis da ilha."""
        r = self.AV_R
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawEllipse(QPointF(ctr.x(), ctr.y() + 3), r + 1.5, r + 1.5)
        p.setBrush(QColor(10, 12, 10))
        p.drawEllipse(ctr, r, r)
        desenhar_robo_jarvis(p, ctr.x(), ctr.y() + 3, r * 1.35, t, (0.0, 0.0),
                             self.estado, None, cor_estado("ocioso"))

    ANEXO_H = 64        # cartao do arquivo enviado, embaixo da sua mensagem

    def _miniatura(self, caminho: str):
        """Miniatura do arquivo (1a pagina do PDF ou a propria imagem); None = icone de pagina. Guardada em cache."""
        cache = self.__dict__.setdefault("_mini_cache", {})
        if caminho in cache:
            return cache[caminho]
        img = None
        try:
            ext = os.path.splitext(caminho)[1].lower()
            if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
                img = QImage(caminho)
            elif ext == ".pdf":
                import pypdfium2 as pdfium
                import pypdfium2.raw as pdfium_c
                doc = pdfium.PdfDocument(caminho)
                try:
                    pg = doc[0]
                    w, h = pg.get_size()
                    bmp = pg.render(scale=160 / max(w, h, 1), force_bitmap_format=pdfium_c.FPDFBitmap_BGRA)
                    img = QImage(bmp.buffer, bmp.width, bmp.height, bmp.stride, QImage.Format_ARGB32).copy()
                finally:
                    doc.close()
        except Exception as e:  # noqa: BLE001
            print("[conversa] sem miniatura:", str(e)[:80], flush=True)
            img = None
        pm = QPixmap.fromImage(img) if img is not None and not img.isNull() else None
        cache[caminho] = pm
        return pm

    def _info_arquivo(self, caminho: str) -> str:
        ext = os.path.splitext(caminho)[1].lower().lstrip(".").upper() or "Arquivo"
        try:
            tam = os.path.getsize(caminho)
            tam_t = f"{tam / 1048576:.1f} MB".replace(".", ",") if tam >= 1048576 else f"{max(1, tam // 1024)} KB"
        except OSError:
            tam_t = ""
        if ext == "PDF":
            try:
                import pypdfium2 as pdfium
                doc = pdfium.PdfDocument(caminho)
                n = len(doc)
                doc.close()
                return f"PDF · {n} página{'s' if n != 1 else ''}" + (f" · {tam_t}" if tam_t else "")
            except Exception:  # noqa: BLE001
                pass
        return ext + (f" · {tam_t}" if tam_t else "")

    def _desenhar_anexo(self, p, r: QRectF, caminho: str, folga: float = 0.0):
        p.setPen(QPen(com_alfa(self.LIMA, 0.55), 1))
        p.setBrush(QColor(44, 44, 44))
        p.drawRoundedRect(r, 14, 14)
        mini = QRectF(r.left() + 9, r.top() + 8, 38, r.height() - 16)
        pm = self._miniatura(caminho)
        if pm is not None:
            alvo = pm.scaled(int(mini.width() * 2), int(mini.height() * 2), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            caminho_r = QPainterPath()
            caminho_r.addRoundedRect(mini, 6, 6)
            p.save()
            p.setClipPath(caminho_r)
            fonte_r = QRectF((alvo.width() - mini.width() * 2) / 2, (alvo.height() - mini.height() * 2) / 2,
                             mini.width() * 2, mini.height() * 2)
            p.drawPixmap(mini, alvo, fonte_r)
            p.restore()
        else:            # sem miniatura: folhinha com a ponta dobrada
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 22))
            p.drawRoundedRect(mini, 6, 6)
            f = QRectF(mini.center().x() - 8, mini.center().y() - 10, 16, 20)
            p.setPen(QPen(self.TEXTO, 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(QPolygonF([QPointF(f.right() - 5, f.top()), QPointF(f.left(), f.top()), QPointF(f.left(), f.bottom()),
                                      QPointF(f.right(), f.bottom()), QPointF(f.right(), f.top() + 5), QPointF(f.right() - 5, f.top())]))
        tx = mini.right() + 12
        larg = r.right() - 14 - folga - tx
        p.setPen(self.TEXTO)
        p.setFont(fonte(9.5, QFont.DemiBold))
        p.drawText(QRectF(tx, r.top() + 12, larg, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(fonte(9.5, QFont.DemiBold)).elidedText(os.path.basename(caminho), Qt.ElideMiddle, int(larg)))
        p.setPen(self.APOIO)
        p.setFont(fonte(8.3))
        p.drawText(QRectF(tx, r.top() + 33, larg, 18), Qt.AlignLeft | Qt.AlignVCenter, self._info_arquivo(caminho))
        self.alvos.append((r, lambda c=caminho: threading.Thread(target=lambda: os.startfile(c) if hasattr(os, "startfile") else None,
                                                                   daemon=True).start()))

    def _desenhar_conversa(self, p, area: QRectF):
        """Bolhas de baixo para cima: a mais nova fica logo acima do avatar."""
        p.save()
        p.setClipRect(area)
        fm = QFontMetrics(fonte(10.5))
        maxw = int(self.LARG * 0.72) - 28
        y = area.bottom() + self.rolagem
        hoje = time.strftime("%d/%m")
        t = time.time()
        for m, h in reversed(self._medidas()):
            y -= h
            if y + h < area.top() - 40:
                break
            if y > area.bottom():
                continue
            voce = m.get("papel") == "voce"
            if m.get("_digitando"):
                bol = QRectF(area.left() + 4, y, 64, 34)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(50, 50, 50))
                p.drawRoundedRect(bol, 16, 16)
                p.setPen(Qt.NoPen)
                for i in range(3):
                    a = 0.35 + 0.65 * max(0.0, math.sin(t * 6 - i * 0.7))
                    p.setBrush(QColor(242, 242, 242, int(255 * a)))
                    p.drawEllipse(QPointF(bol.left() + 20 + i * 12, bol.center().y()), 3.2, 3.2)
                continue
            txt = str(m.get("texto", "")).strip() or "…"
            br = fm.boundingRect(QRect(0, 0, maxw, 100000), Qt.TextWordWrap, txt)
            bw, bh = min(maxw, br.width()) + 28, br.height() + 20
            x = area.right() - 4 - bw if voce else area.left() + 4
            bol = QRectF(x, y, bw, bh)
            base = bol.bottom()
            if m.get("arquivo"):        # previa do arquivo enviado, logo abaixo da mensagem
                aw = 290.0
                ar = QRectF(area.right() - 4 - aw if voce else area.left() + 4, bol.bottom() + 6, aw, self.ANEXO_H)
                self._desenhar_anexo(p, ar, str(m["arquivo"]))
                base = ar.bottom()
            if voce:
                p.setPen(Qt.NoPen)
                p.setBrush(self.LIMA)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(50, 50, 50))
            p.drawRoundedRect(bol, 16, 16)
            p.setPen(QColor(12, 15, 8) if voce else self.TEXTO)
            p.setFont(fonte(10.5))
            p.drawText(bol.adjusted(14, 10, -14, -10), Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop, txt)
            self.bolhas.append((bol, txt))
            tm = time.localtime(m.get("quando", 0) or 0)
            dia = time.strftime("%d/%m", tm)
            meta = time.strftime("%H:%M", tm) + ("" if dia == hoje else f" · {dia}")
            meta = (f"{meta} · voz" if m.get("origem") == "voz" else meta) if voce else f"Jarvis · {meta}"
            p.setPen(self.APOIO)
            p.setFont(fonte(7.8))
            mx, mw = (x, bw) if base == bol.bottom() else ((area.right() - 4 - 290 if voce else area.left() + 4), 290)
            p.drawText(QRectF(mx + 4, base + 2, mw - 8, 16),
                       (Qt.AlignRight if voce else Qt.AlignLeft) | Qt.AlignVCenter, meta)
        p.restore()


class CapturaTrecho(QWidget):
    """Ctrl+Alt+S: congela a tela, arrasta para selecionar e escolhe Copiar/Transcrever/Traduzir."""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setCursor(Qt.CrossCursor)
        self.inicio = self.fim = None
        self.foto = None
        self.botoes = []

    def mostrar(self):
        try:
            _jv().lembrar_janela()          # para colar o texto lido de volta onde o cursor estava
        except Exception:  # noqa: BLE001
            pass
        tela = QGuiApplication.primaryScreen()
        self.foto = tela.grabWindow(0)
        self.setGeometry(tela.geometry())
        self.inicio = self.fim = None
        self.botoes = []
        self.showFullScreen()
        self.raise_(); self.activateWindow(); self.setFocus()

    def paintEvent(self, e):
        p = QPainter(self)
        if self.foto:
            p.drawPixmap(0, 0, self.foto)
        p.fillRect(self.rect(), QColor(0, 0, 0, 90))
        if self.inicio and self.fim:
            r = QRect(self.inicio, self.fim).normalized()
            if self.foto:
                p.drawPixmap(r, self.foto, r)
            p.setPen(QPen(QColor("#b6e61e"), 2)); p.setBrush(Qt.NoBrush); p.drawRect(r)
            if self.botoes:
                for rect, rotulo, _ in self.botoes:
                    p.setBrush(QColor(16, 18, 8, 235)); p.setPen(QPen(QColor("#b6e61e"), 1))
                    p.drawRoundedRect(rect, 10, 10)
                    p.setPen(QColor("#f2f2ea")); p.setFont(fonte(9, QFont.DemiBold))
                    p.drawText(rect, Qt.AlignCenter, rotulo)
        else:
            p.setPen(QColor("#ffffff")); p.setFont(fonte(11, QFont.DemiBold))
            p.drawText(self.rect(), Qt.AlignHCenter | Qt.AlignTop, "\nArraste para selecionar o trecho · Esc cancela")

    def mousePressEvent(self, e):
        for rect, _, acao in self.botoes:
            if rect.contains(e.position().toPoint()):
                acao(); return
        self.inicio = self.fim = e.position().toPoint(); self.botoes = []; self.update()

    def mouseMoveEvent(self, e):
        if self.inicio:
            self.fim = e.position().toPoint(); self.update()

    def mouseReleaseEvent(self, e):
        if not self.inicio:
            return
        r = QRect(self.inicio, self.fim).normalized()
        if r.width() < 8 or r.height() < 8:
            self.inicio = self.fim = None; self.update(); return
        y = min(r.bottom() + 10, self.height() - 48)
        x = max(8, min(r.left(), self.width() - 340))
        self.botoes = [(QRect(x + i * 112, y, 104, 36), rot, (lambda m=modo: self._agir(m, r)))
                       for i, (rot, modo) in enumerate((("Copiar", "copiar"), ("Transcrever", "ocr"), ("Traduzir", "traduzir")))]
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()

    def _agir(self, modo, r):
        recorte = self.foto.copy(r)
        self.hide()
        from PySide6.QtWidgets import QApplication
        if modo == "copiar":
            QApplication.clipboard().setPixmap(recorte)
            return
        caminho = os.path.join(tempfile.gettempdir(), "jarvis_trecho.png")
        recorte.save(caminho)
        def run():
            try:
                import jarvis_ocr
                texto = jarvis_ocr.ocr_imagem(caminho)
            except Exception:  # noqa: BLE001
                texto = ""
            if not texto:
                _jv()._ui("resposta", "Trecho|||Nao achei texto nesse trecho.|||OCR")
                return
            if modo == "traduzir" and getattr(self, "ponte", None) is not None:
                self.ponte.tradutor.emit(texto)     # abre a caixa lado a lado ja com o texto lido
                return
            if modo == "traduzir":
                try:
                    texto = _jv().traduzir_texto(texto) or texto
                except Exception:  # noqa: BLE001
                    pass
            jv = _jv()
            colou = jv._copiar_texto(texto) and jv.colar_na_janela()
            origem = "OCR · colado onde você estava" if colou else "OCR · copiado, é só colar"
            jv._ui("resposta", f"{'Traducao' if modo == 'traduzir' else 'Texto do trecho'}|||{texto[:1500]}|||{origem}")
        threading.Thread(target=run, daemon=True).start()


# ------------------------------------------------------------------ inicio
def _icone() -> QIcon:
    arq = os.path.join(PASTA, "jarvis.ico")
    if os.path.exists(arq):
        return QIcon(arq)
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    q = QPainter(pm)
    q.setRenderHint(QPainter.Antialiasing)
    desenhar_robo(q, 32, 34, 52, "ocioso", 0.0, QColor(CORES["ocioso"]))
    q.end()
    return QIcon(pm)


_TRAVA = []   # mantem o socket da instancia unica vivo


def _instancia_unica() -> None:
    """So uma ilha por vez. Ao reiniciar apos atualizar, espera a antiga fechar."""
    import socket
    for _ in range(60):
        try:
            sk = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sk.bind(("127.0.0.1", 47831))
            _TRAVA.append(sk)
            return
        except OSError:
            time.sleep(0.5)
    print("O Jarvis ja esta aberto (veja o icone na bandeja, perto do relogio).")
    os._exit(0)


def _lancador() -> str:
    """Caminho do Jarvis.vbs (o atalho sem janela). Vale o que o atalho passou; senao procura na pasta do Jarvis."""
    v = os.path.join(PASTA, "Jarvis.vbs")          # o da pasta onde este codigo esta rodando manda
    if os.path.exists(v):
        return v
    v = os.environ.get("JARVIS_VBS", "")
    return v if v and os.path.exists(v) else ""


def _relancar() -> None:
    """Abre uma copia nova pelo atalho e fecha esta.

    O Windows pode matar os processos filhos junto com o pai (objeto de trabalho); por isso a copia nova nasce FORA daqui:
    1) pelo Agendador de Tarefas (o proprio Windows inicia, sem depender deste processo); 2) por um 'cmd start' que
    escapa do objeto de trabalho; 3) o jeito antigo. O resultado de cada tentativa vai para jarvis_reinicio.txt."""
    vbs = _lancador()
    if not vbs:
        return
    import subprocess
    sem_janela = 0x08000000
    diario = os.path.join(PASTA, "jarvis_reinicio.txt")

    def anotar(t):
        try:
            with open(diario, "a", encoding="utf-8") as f:
                f.write(time.strftime("%d/%m/%Y %H:%M:%S ") + t + "\n")
        except Exception:  # noqa: BLE001
            pass
    iniciou = False
    try:
        nome = "JarvisReiniciar"
        r1 = subprocess.run(["schtasks", "/Create", "/TN", nome, "/SC", "ONCE", "/ST", "00:00", "/F", "/RL", "LIMITED",
                             "/TR", 'wscript.exe "' + vbs + '"'], capture_output=True, text=True, timeout=15, creationflags=sem_janela)
        r2 = subprocess.run(["schtasks", "/Run", "/TN", nome], capture_output=True, text=True, timeout=15, creationflags=sem_janela)
        anotar(f"agendador: criar={r1.returncode} executar={r2.returncode}")
        iniciou = r1.returncode == 0 and r2.returncode == 0
    except Exception as e:  # noqa: BLE001
        anotar("agendador falhou: " + str(e)[:80])
    if not iniciou:
        for flags, rot in ((0x01000000 | 0x00000008 | 0x00000200, "breakaway"), (0x00000008 | 0x00000200, "simples")):
            try:
                subprocess.Popen(["cmd.exe", "/c", "start", "", "/b", "wscript.exe", vbs], creationflags=flags, close_fds=True)
                anotar("cmd start (" + rot + ")")
                break
            except Exception as e:  # noqa: BLE001
                anotar(rot + " falhou: " + str(e)[:80])
    # Rede de seguranca: o agendador as vezes diz "ok" e nao abre nada. Um vigia separado espera ~25 s e,
    # se o log do Jarvis nao foi reescrito (= ninguem iniciou), abre o Jarvis ele mesmo.
    try:
        log = os.path.join(PASTA, "jarvis_log.txt")
        codigo = (
            "import os,sys,time,subprocess\n"
            f"log={log!r}; vbs={vbs!r}; t0={time.time()!r}\n"
            "def conta():\n"
            "    try:\n"
            "        return open(log,'r',encoding='utf-8',errors='replace').read().count('iniciando --'), os.path.getsize(log)\n"
            "    except OSError:\n"
            "        return 0, 0\n"
            "n0, s0 = conta()\n"
            "time.sleep(25)\n"
            "n1, s1 = conta()\n"
            "ok = n1 > n0 or s1 < s0   # uma sessao nova escreve 'iniciando' (o log da copia que fecha nao conta)\n"
            "if not ok:\n"
            "    subprocess.Popen(['wscript.exe',vbs],creationflags=0x08000000)\n"
            "    open(" + repr(diario) + ",'a',encoding='utf-8').write(time.strftime('%d/%m/%Y %H:%M:%S ')+'vigia: agendador nao abriu, abri pelo vigia\\n')\n"
        )
        py = sys.executable
        if py.lower().endswith("python.exe"):
            pw = py[:-10] + "pythonw.exe"
            py = pw if os.path.exists(pw) else py
        for flags in (0x01000000 | 0x00000008 | 0x00000200 | 0x08000000, 0x00000008 | 0x00000200 | 0x08000000):
            try:
                subprocess.Popen([py, "-c", codigo], creationflags=flags, close_fds=True)
                anotar("vigia armado")
                break
            except Exception as e:  # noqa: BLE001
                anotar("vigia falhou: " + str(e)[:80])
    except Exception as e:  # noqa: BLE001
        anotar("vigia erro: " + str(e)[:80])
    time.sleep(0.6)            # da tempo do Windows registrar a abertura antes de fechar esta copia
    _sair_limpo()


def _sincronizar_desinstalar() -> None:
    """A atualizacao automatica so troca os .py: a entrada de "Aplicativos instalados" do Windows ficava parada na
    versao do ultimo instalador (ex.: 1.0.18). Aqui ela passa a mostrar a versao de verdade. So mexe se a entrada
    do instalador ja existir (nunca cria uma)."""
    try:
        import winreg
        arq = os.path.join(PASTA, ".jarvis_versao_instalador")
        if not os.path.exists(arq):      # o atualizador as vezes nao gravou o numero: busca o VERSAO do commit instalado
            try:
                import urllib.request
                with open(os.path.join(PASTA, ".jarvis_versao"), encoding="utf-8-sig") as f:
                    sha = f.read().strip()
                req = urllib.request.Request(f"https://raw.githubusercontent.com/heitormota20-alt/Jarvis/{sha or 'main'}/instalador/VERSAO",
                                             headers={"User-Agent": "jarvis"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    num = r.read().decode("utf-8-sig").strip()
                if num and num[0].isdigit() and len(num) < 20:
                    with open(arq, "w", encoding="utf-8") as f:
                        f.write(num)
            except Exception:  # noqa: BLE001
                pass
        v = _versao()
        if not v or not v[0].isdigit():
            return
        chave = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{8E5C2B7A-4D1F-4C3E-9A6B-2F7D1E0C9A51}_is1"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chave, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            atual, _ = winreg.QueryValueEx(k, "DisplayVersion")
            if atual != v:
                winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, v)
    except Exception:  # noqa: BLE001
        pass


def iniciar(funcao_jarvis) -> None:
    """Abre a ilha no topo da tela e roda o Jarvis (voz) em segundo plano."""
    _instancia_unica()
    threading.Thread(target=_sincronizar_desinstalar, daemon=True).start()   # pode ir a rede: fora da abertura
    try:     # relogio do Windows a 1 ms: sem isso os temporizadores do Qt andam de 15,6 em 15,6 ms e a animacao engasga
        import ctypes
        ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:  # noqa: BLE001
        pass
    threading.Thread(target=baixar_icones, daemon=True).start()
    jv = _jv()
    try:     # sem isso o Windows agrupa as janelas sob o python.exe e a barra mostra um icone generico
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Jarvis.Assistente")
    except Exception:  # noqa: BLE001
        pass
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(_icone())         # vale para toda janela (Central, chat...) que nao defina a sua
    ponte = Ponte()
    ilha = Ilha(ponte)
    ilha.show()
    _ILHA[0] = ilha

    def _avisar_aberta():   # a tela de boas-vindas so fecha quando ve este arquivo (nao deixa a pessoa perdida)
        try:
            with open(os.path.join(PASTA, ".ilha_aberta"), "w", encoding="utf-8") as f:
                f.write(str(time.time()))
        except OSError:
            pass
    QTimer.singleShot(400, _avisar_aberta)
    try:     # rede neural de presenca (humor + aprendizado); Ajustes: "presenca": false desliga
        import jarvis_presenca
        ilha.presenca = jarvis_presenca.iniciar(_config())
    except Exception as e:  # noqa: BLE001
        ilha.presenca = None
        print("presenca indisponivel:", str(e)[:100])
    ilha.barra = None
    try:     # a barra de tarefas personalizada saiu do Jarvis: garante que a barra do Windows esta normal
        import jarvis_barra
        jarvis_barra.restaurar_barra_windows()
    except Exception:  # noqa: BLE001
        pass
    bandeja = QSystemTrayIcon(_icone(), app)
    menu = QMenu()
    chat_win = ChatJanela(ponte)
    captura_win = CapturaTrecho()
    ilha.captura_win = captura_win
    ponte.captura.connect(captura_win.mostrar)
    captura_win.ponte = ponte
    try:     # Ctrl+Alt+T: traducao lado a lado (rascunho aprovado em 22/12)
        import jarvis_tradutor
        tradutor_win = jarvis_tradutor.Tradutor()
        ilha.tradutor_win = tradutor_win
        ponte.tradutor.connect(lambda t: tradutor_win.mostrar(t) if t else tradutor_win.alternar())
    except Exception as e:  # noqa: BLE001
        print("tradutor indisponivel:", str(e)[:100])
    ilha.chat_win = chat_win            # mantem a janela viva
    jv.CHAT_CB[0] = ponte.chat.emit
    jv.ABRIR_CHAT[0] = ponte.abrir.emit
    abrir_chat = QAction("Abrir chat  (Ctrl+Alt+C)")
    abrir_chat.triggered.connect(ponte.abrir.emit)
    menu.addAction(abrir_chat)
    falar_ja = QAction("Falar com o Jarvis  (Ctrl+Alt+O)")
    falar_ja.triggered.connect(lambda _c=False: threading.Thread(target=jv.ouvir_agora, daemon=True).start())
    menu.addAction(falar_ja)
    bandeja.activated.connect(lambda motivo: ponte.abrir.emit() if motivo == QSystemTrayIcon.DoubleClick else None)
    acao_mudo = QAction("Mutar o Jarvis  (Ctrl+Alt+M)")
    acao_mudo.setCheckable(True)
    acao_mudo.triggered.connect(lambda _c=False: jv.alternar_mudo())
    ponte.estado.connect(lambda e, t="": acao_mudo.setChecked(t == "1") if e == "mudo" else None)
    menu.addAction(acao_mudo)
    acao_att = QAction("Procurar atualização")
    acao_att.triggered.connect(procurar_atualizacao)
    menu.addAction(acao_att)
    rein = QAction("Reiniciar Jarvis")
    rein.triggered.connect(lambda: _relancar() if _lancador() else ilha.empurrar_aviso(
        {"app": "Jarvis", "titulo": "Reiniciar", "texto": "Abra pelo atalho Jarvis para poder reiniciar por aqui.",
         "tipo": "notif", "dur": 5.0}))
    menu.addAction(rein)
    sair = QAction("Sair do Jarvis")
    sair.triggered.connect(lambda: _sair_limpo())
    menu.addAction(sair)
    bandeja.setContextMenu(menu)

    # "Jarvis atualizado": ao abrir numa versao nova (atualizou antes de abrir ou reiniciou sozinho), conta o que mudou
    def _novidades():
        try:
            with open(os.path.join(PASTA, ".jarvis_versao"), encoding="utf-8-sig") as f:
                novo = f.read().strip()
        except OSError:
            return
        vista = str(_config().get("versao_vista") or "")
        if not novo or novo == vista:
            return
        _salvar_config("versao_vista", novo)
        if not vista:
            return                          # instalacao nova: nada para contar ainda

        def buscar():
            import urllib.request
            msgs = []
            try:
                req = urllib.request.Request(f"https://api.github.com/repos/heitormota20-alt/Jarvis/compare/{vista}...{novo}",
                                             headers={"User-Agent": "jarvis", "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    dados = json.loads(r.read())
                for c in reversed(dados.get("commits") or []):
                    linha = (c.get("commit", {}).get("message") or "").splitlines()[0].strip()
                    if linha and not linha.lower().startswith("merge"):
                        msgs.append(linha)
            except Exception:  # noqa: BLE001
                pass
            texto = " · ".join(msgs[:3]) + (f" (+{len(msgs) - 3})" if len(msgs) > 3 else "") if msgs else "Versão nova instalada."
            ilha.empurrar_aviso({"app": "Jarvis", "titulo": "Jarvis atualizado", "texto": texto, "tipo": "notif", "dur": 12.0})
        threading.Thread(target=buscar, daemon=True).start()
    QTimer.singleShot(6000, _novidades)

    # atualizacao automatica: quando os arquivos do Jarvis mudam na pasta, ele se reinicia sozinho
    def _mtimes():
        arquivos = sorted(glob.glob(os.path.join(PASTA, "jarvis_*.py")))   # todos, inclusive os que vierem novos
        return tuple((a, os.path.getmtime(a)) for a in arquivos if os.path.exists(a))

    base = _mtimes()
    vig = {"visto": None, "t": 0.0, "avisou": False}

    def _vigiar():
        atual = _mtimes()
        if atual == base:
            vig["visto"] = None
            return
        if vig["visto"] != atual:
            vig["visto"], vig["t"] = atual, time.time()   # espera a gravacao terminar
            return
        # espera ficar ocioso e sem o mouse na ilha / sem digitar (painel fixo NAO impede mais o reinicio)
        digitando = any(c.hasFocus() for c, _ in getattr(ilha, "_campos", []))
        if time.time() - vig["t"] < 4 or ilha.estado != "ocioso" or ilha.sobre or ilha.arrastando or digitando:
            return
        if _lancador():
            vig["visto"] = None
            ilha.empurrar_aviso({"app": "Jarvis", "titulo": "Atualização encontrada",
                                 "texto": "Reiniciando em 3 segundos, volto já.", "tipo": "notif", "dur": 3.6})
            QTimer.singleShot(3000, _relancar)
        elif not vig["avisou"]:
            vig["avisou"] = True
            ilha.empurrar_aviso({"app": "Jarvis", "titulo": "Atualização disponível",
                                 "texto": "Feche e abra o Jarvis para usar a versão nova.", "tipo": "notif", "dur": 8.0})

    def _buscar_atualizacao():
        """Pergunta ao GitHub se tem versao nova e, se tiver, baixa e troca os arquivos (o vigia acima reinicia)."""
        if _config().get("atualizar_sozinho", True) is False:
            return

        def run():
            try:
                import jarvis_atualizar
                jarvis_atualizar.main()
            except Exception as e:  # noqa: BLE001
                print("[atualizador] erro:", str(e)[:100])
        threading.Thread(target=run, daemon=True).start()

    def _procurar_agora():
        """Botao "Procurar atualizacao": olha o GitHub na hora (mesmo com "Atualizar sozinho" desligado) e avisa."""
        if getattr(ilha, "_procurando_att", False):
            return
        ilha._procurando_att = True
        ponte.estado.emit("att_info", "Procurando atualização...|||Olhando o GitHub.")

        def run():
            try:               # a fala vai aqui, fora da tela: falar() gera e toca a voz e travava a ilha e a Central
                jv.falar("Procurando atualização.")
            except Exception:  # noqa: BLE001
                pass
            try:
                import importlib
                import jarvis_atualizar
                importlib.reload(jarvis_atualizar)
                r = jarvis_atualizar.main(forcar=True)
            except Exception as e:  # noqa: BLE001
                print("[atualizador] erro:", str(e)[:100])
                r = "erro"
            finally:
                ilha._procurando_att = False
            ilha._att_resultado = (r, time.time())         # a Central mostra no robo do Sobre (✓ ou raio)
            cod = _texto_codigo(_info_codigo(buscar=True))
            msg = {"atualizado": "Atualização baixada|||" + (cod + ". " if cod else "") + "Reinicio sozinho em instantes para usar a versão nova.",
                   "em_dia": f"Você já está na versão mais nova|||Jarvis {_versao()}." + (f" {cod}." if cod else ""),
                   "sem_rede": "Sem acesso ao GitHub|||Confira a internet e tente de novo.",
                   }.get(r, "Não consegui atualizar|||Tento de novo sozinho daqui a pouco.")
            ponte.estado.emit("att_info", msg)
            try:
                jv.falar(msg.replace("|||", ". "))
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=run, daemon=True).start()

    _PROCURAR_ATT[0] = _procurar_agora
    jv.PROCURAR_ATT[0] = _procurar_agora    # "procura atualizacao" por voz (so emite sinais e abre uma thread)
    relogio = QTimer()
    relogio.timeout.connect(_vigiar)
    relogio.start(3000)
    ilha._relogio_atualizacao = relogio
    busca_att = QTimer()                      # a cada 5 min olha o GitHub (antes so olhava ao abrir)
    busca_att.timeout.connect(_buscar_atualizacao)
    busca_att.start(300000)
    ilha._busca_att = busca_att
    QTimer.singleShot(45000, _buscar_atualizacao)
    bandeja.setToolTip(f"Jarvis {_versao()}")
    bandeja.show()
    jv.UI = lambda estado, texto="": ponte.estado.emit(estado, texto)
    if CC is not None:
        CC.ouvir(lambda snap: ponte.dados.emit({"claude": snap}))
        CC.iniciar_servidor()

    def rodar():
        try:
            funcao_jarvis()
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            # antes qualquer erro aqui fechava tudo com codigo 0: sem erro no registro e sem aviso na tela
            import traceback
            print("ERRO na escuta (a ilha continua aberta):\n" + traceback.format_exc(), flush=True)
            jv.UI("resposta", "Parei de ouvir|||Tive um erro na escuta. O resto funciona. Para eu voltar a ouvir, clique com o "
                  "botão direito no ícone do Jarvis, perto do relógio, e escolha Reiniciar Jarvis.|||Jarvis")
            return
        _sair_limpo()

    threading.Thread(target=rodar, daemon=True).start()
    threading.Thread(target=_laco_dados, args=(ponte,), daemon=True).start()
    threading.Thread(target=_hotkey, args=(ponte,), daemon=True).start()
    threading.Thread(target=_laco_audio, args=(ponte,), daemon=True).start()
    app.exec()


DADOS_DEMO = None


def _dados_demo() -> dict:
    agora = dt.datetime.now().astimezone()
    return {
        "musica": {"id": "demo", "titulo": "Blinding Lights", "artista": "The Weeknd", "progresso": 0.42, "tocando": True,
                   "duracao": 200000, "pos_ms": 84000, "quando": time.time(), "volume": 62},
        "clima": {"temp": 27, "codigo": 2, "desc": "parcialmente nublado", "min": 19, "max": 30, "cidade": "São Bernardo do Campo"},
        "noticia": "Governo anuncia novo pacote de medidas para a economia",
        "agenda": [{"titulo": "Reunião de alinhamento ND", "inicio": (agora + dt.timedelta(minutes=35)).isoformat(),
                    "fim": (agora + dt.timedelta(minutes=95)).isoformat(), "dia_inteiro": False},
                   {"titulo": "Entrega carrossel Via Fórmula", "inicio": (agora + dt.timedelta(hours=4)).isoformat(),
                    "fim": (agora + dt.timedelta(hours=5)).isoformat(), "dia_inteiro": False}],
        "historico": [{"app": "WhatsApp", "titulo": "Maria", "texto": "Oi, viu o criativo novo?"},
                      {"app": "Chrome", "titulo": "ClickUp", "texto": "Tarefa atribuída a você"}],
    }


def previa() -> None:
    """python jarvis_ilha.py -> so a ilha, com dados de exemplo, alternando os estados."""
    app = QApplication(sys.argv)
    ponte = Ponte()
    ilha = Ilha(ponte)
    ilha.show()
    ponte.dados.emit(_dados_demo())
    ciclo = [("ocioso", ""), ("ouvindo", ""), ("pensando", ""), ("falando", "Pois não. Tocando suas favoritas."),
             ("resposta", "capital da Austrália|||A capital da Austrália é Camberra, e não Sydney, como muita gente pensa.|||Wikipedia"),
             ("ocioso", ""), ("notif", "")]
    idx = {"i": 0}

    def passo():
        e, tx = ciclo[idx["i"] % len(ciclo)]
        if e == "notif":
            ponte.dados.emit({"notifs_novas": [{"app": "WhatsApp", "titulo": "Maria", "texto": "Oi, viu o criativo novo?"}]})
        else:
            ponte.estado.emit(e, tx)
        idx["i"] += 1

    QTimer.singleShot(1500, passo)
    cron = QTimer()
    cron.timeout.connect(passo)
    cron.start(3500)
    app.exec()


if __name__ == "__main__":
    previa()

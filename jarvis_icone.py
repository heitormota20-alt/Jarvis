"""Icone do aplicativo do Jarvis: gera o jarvis.ico / jarvis_icone.png na cor do robozinho.

    renderizar(modelo, cor, tam)  -> QImage com o icone (para previa nos Ajustes ou para salvar)
    aplicar(modelo, cor)          -> grava jarvis.ico (varios tamanhos) e jarvis_icone.png ao lado do codigo

Modelos: "limao" (fundo na cor do robo, robo escuro - o icone original), "preto", "branco", "degrade".
"""
import os
import subprocess
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath

PASTA = os.path.dirname(os.path.abspath(__file__))
MODELOS = [("limao", "Cor do robô"), ("preto", "Preto"), ("branco", "Branco"), ("degrade", "Degradê")]
ESCURO = QColor(16, 16, 18)


def _cores(modelo: str, cor: QColor, S: float):
    """(brush do fundo, cor do robo)."""
    if modelo == "preto":
        return QBrush(QColor(14, 14, 18)), QColor(cor)
    if modelo == "branco":
        return QBrush(QColor(244, 245, 249)), QColor(cor).darker(135)
    if modelo == "degrade":
        h, s, v, _ = cor.getHsvF()
        c2 = QColor.fromHsvF((max(h, 0.0) + 0.12) % 1.0, min(1.0, s * 0.95), max(0.55, v * 0.85))
        g = QLinearGradient(0, 0, S, S)
        g.setColorAt(0, QColor(cor).lighter(108))
        g.setColorAt(1, c2)
        return QBrush(g), QColor(ESCURO)
    return QBrush(QColor(cor)), QColor(ESCURO)          # "limao"


def renderizar(modelo: str, cor: QColor, tam: int = 256) -> QImage:
    S = float(tam)
    img = QImage(tam, tam, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    fundo, fg = _cores(modelo, QColor(cor), S)
    # quadrado arredondado
    p.setPen(Qt.NoPen)
    p.setBrush(fundo)
    p.drawRoundedRect(QRectF(0, 0, S, S), S * 0.22, S * 0.22)
    # o robo (proporcoes tiradas do icone original, em fracoes do lado)
    cx = S / 2
    p.setBrush(fg)
    ant_y = S * 0.2456
    p.drawRect(QRectF(cx - S * 0.0235, ant_y, S * 0.047, S * 0.14))                       # haste
    p.drawEllipse(QPointF(cx, ant_y), S * 0.0646, S * 0.0646)                              # bolinha
    for lado in (-1, 1):                                                                   # orelhas
        x0 = cx - S * 0.3365 if lado < 0 else cx + S * 0.2395
        p.drawRoundedRect(QRectF(x0, S * 0.447, S * 0.097, S * 0.173), S * 0.045, S * 0.045)
    p.drawRoundedRect(QRectF(cx - S * 0.261, S * 0.343, S * 0.522, S * 0.367), S * 0.105, S * 0.105)   # cabeca
    p.setBrush(fundo)                                                                       # viseira
    p.drawRoundedRect(QRectF(cx - S * 0.2312, S * 0.4226, S * 0.4625, S * 0.2233), S * 0.082, S * 0.082)
    p.setBrush(fg)                                                                          # degrau da viseira
    p.drawRoundedRect(QRectF(cx - S * 0.0858, S * 0.4226 - 1, S * 0.1715, S * 0.0245 + 1), S * 0.012, S * 0.012)
    for lado in (-1, 1):                                                                    # olhos
        p.drawEllipse(QPointF(cx + lado * S * 0.1083, S * 0.546), S * 0.0526, S * 0.0526)
    p.end()
    return img


def _png(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


def _escrever_ico(caminho: str, modelo: str, cor: QColor) -> None:
    import struct
    tamanhos = [16, 24, 32, 48, 64, 128, 256]
    blobs = [(t, _png(renderizar(modelo, cor, t))) for t in tamanhos]
    cab = struct.pack("<HHH", 0, 1, len(blobs))
    desloc = 6 + 16 * len(blobs)
    ent, dados = b"", b""
    for t, b in blobs:
        ent += struct.pack("<BBBBHHII", 0 if t >= 256 else t, 0 if t >= 256 else t, 0, 0, 1, 32, len(b), desloc + len(dados))
        dados += b
    tmp = caminho + ".novo"
    with open(tmp, "wb") as f:
        f.write(cab + ent + dados)
    os.replace(tmp, caminho)


def aplicar(modelo: str, cor) -> bool:
    """Grava o icone novo ao lado do codigo e pede ao Windows para atualizar o cache de icones."""
    try:
        cor = QColor(cor)
        _escrever_ico(os.path.join(PASTA, "jarvis.ico"), modelo, cor)
        renderizar(modelo, cor, 256).save(os.path.join(PASTA, "jarvis_icone.png"), "PNG")
        if sys.platform == "win32":
            try:
                subprocess.Popen(["ie4uinit.exe", "-show"], creationflags=0x08000000)     # atualiza o cache de icones
            except Exception:  # noqa: BLE001
                pass
        return True
    except Exception as e:  # noqa: BLE001
        print("icone:", str(e)[:100])
        return False

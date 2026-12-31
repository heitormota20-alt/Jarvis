"""Central do Jarvis: janela propria (estilo da ilha) para configurar o assistente.

Paginas: Inicio (resumo em cartoes), Atalhos (escolher entre TODOS os apps do PC o que aparece no Inicio da ilha),
Visual (tamanho, margens, brilho e comportamentos). Cerebro/Voz/Rotinas/Sistema abrem a pagina correspondente da ilha.
Aberta por `ilha.abrir_central("pagina")` (engrenagem e "Personalizar").
"""
from __future__ import annotations

import datetime as dt
import threading
import re
import sys
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QShortcut)
from PySide6.QtWidgets import QLineEdit, QWidget

W, H = 1080, 700
NAV_W = 232
# identidade do Figma "JARVIS" (mesma da tela Espaco de trabalho do primeiro uso): lateral escura, conteudo claro
BRANCO = QColor("#141C13")         # titulos e textos principais (o nome ficou do tempo do tema escuro)
CINZA, CINZA2 = QColor("#495445"), QColor("#6E7A69")
TINTA2 = QColor("#2A3327")
MUSGO = QColor("#42563A")
LIMA = QColor("#C6FA33")
LIMA_FORTE = QColor(166, 222, 30)  # botoes, selecao e chips ligados
VERDE = QColor("#567425")
ERRO = QColor("#B42318")
AVISO = QColor("#8A5A00")
LINHA = QColor("#D8E0D0")
CARTAO = QColor("#F6F8F3")
FUNDO = QColor("#FCFCFC")
LATERAL = QColor("#191D18")
LAT_TEXTO, LAT_APOIO, LAT_ATIVO = QColor("#F2F5EC"), QColor("#A7B39E"), QColor("#323C29")

NAV = [("inicio", "Início", "◈"), ("atalhos", "Atalhos", "⊞"), ("visual", "Visual", "◐"), ("comportamento", "Comportamento", "◉"),
       ("usarpc", "Usar o PC", "➤"),
       ("cerebro", "Cérebro", "✦"), ("voz", "Voz", "♪"), ("rotinas", "Rotinas", "↻"), ("conexoes", "Conexões", "⇄"),
       ("paginas", "Páginas da ilha", "▤"), ("sobre", "Sobre", "ⓘ")]
PAGINA_ILHA = {}

# Busca nos ajustes (Ctrl+K), como no Kobi: (titulo, onde fica, destino, palavras extras).
# destino = pagina da Central ou ("ilha", indice da pagina na ilha, ver jarvis_ilha.PAGINAS)
INDICE_BUSCA = [
    ("Quem responde (IA)", "Cérebro", "cerebro", "cerebro ia inteligencia modelo chave api automatico gratis"),
    ("Groq", "Cérebro", "cerebro", "groq chave gratis rapido llama gpt oss"),
    ("Gemini", "Cérebro", "cerebro", "gemini google chave gratis"),
    ("ChatGPT", "Cérebro", "cerebro", "chatgpt openai gpt chave"),
    ("Claude", "Cérebro", "cerebro", "claude anthropic chave"),
    ("Cérebro no PC (Gemma / Ollama)", "Cérebro", "cerebro", "local gemma ollama offline sem internet"),
    ("Quem entende sua voz", "Cérebro", "cerebro", "reconhecimento fala parakeet whisper transcricao entender microfone"),
    ("Parakeet", "Cérebro", "cerebro", "parakeet nvidia offline preciso"),
    ("Nome do assistente", "Cérebro", "cerebro", "nome chamar jarvis apelido palavra ativacao max"),
    ("Voz do Jarvis", "Voz", "voz", "voz falar fala kokoro edge microsoft dora"),
    ("Microfone", "Voz", "voz", "microfone mic trocar escolher escutar ouvir headset webcam entrada audio"),
    ("Voz mais grave, aguda, rápida ou lenta", "Voz", "voz", "tom grave aguda velocidade efeito robotico"),
    ("Atalhos rápidos da ilha", "Atalhos", "atalhos", "atalhos apps programas inicio sites"),
    ("Recolher a ilha com janela maximizada", "Comportamento", "comportamento", "tirinha esconder ocultar recolher ilha maximizada navegador chrome"),
    ("Tamanho e posição da ilha", "Visual", "visual", "tamanho escala margem distancia topo posicao"),
    ("Brilho e cor", "Visual", "visual", "brilho cor destaque visual aparencia"),
    ("Sua cidade (clima)", "Comportamento", "comportamento", "cidade regiao local localizacao clima tempo previsao"),
    ("Clicar e escrever quando eu pedir", "Usar o PC", "usarpc", "usar pc computador clicar escrever preencher botao campo cadastro agente"),
    ("Esconder em tela cheia", "Comportamento", "comportamento", "tela cheia jogo video esconder"),
    ("Alertas de memória (RAM)", "Comportamento", "comportamento", "ram memoria alerta saude limpeza"),
    ("Atualizar sozinho", "Comportamento", "comportamento", "atualizar atualizacao versao reiniciar"),
    ("Jeito de falar e sarcasmo", "Comportamento", "comportamento", "personalidade tom amigo formal sarcastico sarcasmo humor"),
    ("Ditado (Ctrl + Windows)", "Comportamento", "comportamento", "ditado digitar falar texto cursor"),
    ("Aparecer em prints e lives", "Comportamento", "comportamento", "print captura live stream gravar tela esconder"),
    ("Alarme forte e de remédio", "Comportamento", "comportamento", "alarme remedio prioridade tela toda apito"),
    ("Lembrete de água", "Comportamento", "comportamento", "agua beber hidratacao lembrete intervalo minutos"),
    ("Limite de uso das IAs", "Cérebro", "cerebro", "limite cota uso pedidos restantes groq gemini"),
    ("Páginas da ilha (ordem e ocultar)", "Páginas da ilha", "paginas", "paginas ordem ocultar esconder menu abas painel"),
    ("Versão e procurar atualização", "Sobre", "sobre", "versao sobre atualizacao atualizar codigo commit"),
    ("Rotinas", "Rotinas", "rotinas", "rotina bom dia horario ao ligar alexa automacao"),
    ("Spotify, Gmail, Agenda, Trello, Todoist", "Conexões", "conexoes", "spotify gmail email agenda google trello todoist conectar integracoes ferramentas"),
    ("WhatsApp", "Conexões", "conexoes", "whatsapp zap waha mensagem"),
    ("Obsidian e notas", "Conexões", "conexoes", "obsidian notas vault memoria"),
    ("Robô: expressões, cor e modelo", "Ilha › Robô", ("ilha", 11), "robo mascote expressao cor icone modelo personalidade sarcastico"),
    ("Memória do Jarvis", "Ilha › Memória", ("ilha", 14), "memoria lembrar fatos"),
    ("Bluetooth e baterias", "Ilha › Dispositivos", ("ilha", 16), "bluetooth bateria fone controle mouse teclado dispositivos"),
    ("Saída de áudio", "Ilha › Saída de áudio", ("ilha", 6), "audio saida som fone caixa volume"),
    ("Sistema e limpeza de disco", "Ilha › Sistema", ("ilha", 17), "sistema disco limpeza cpu ram vram saude"),
    ("Lembretes e alarmes", "Ilha › Lembretes", ("ilha", 9), "lembrete alarme remedio urgente"),
    ("Hidratação", "Ilha › Hábitos", ("ilha", 8), "agua copos hidratacao habitos"),
    ("Foco (pomodoro)", "Ilha › Foco", ("ilha", 7), "foco pomodoro concentracao 25 minutos"),
]


def buscar_ajustes(texto: str) -> list:
    """Os itens do indice que combinam com o texto (todas as palavras precisam aparecer). Mais relevantes primeiro."""
    q = _sem_acento(texto).split()
    if not q:
        return []
    achados = []
    for item in INDICE_BUSCA:
        tit = _sem_acento(item[0])
        tudo = tit + " " + _sem_acento(item[1]) + " " + item[3]
        if all(w in tudo for w in q):
            achados.append((0 if tit.startswith(q[0]) else 1 if q[0] in tit else 2, item))
    achados.sort(key=lambda a: a[0])
    return [a[1] for a in achados]

TOGGLES = [("ilha_esconder_tela_cheia", True, "Esconder a ilha e a barra em tela cheia de verdade"),
           ("alertas_saude", True, "Avisar quando a RAM passar do limite e sugerir limpeza"),
           ("gemma_liberar_apps_pesados", True, "Liberar o Gemma da memória com Photoshop, Premiere e similares abertos"),
           ("atualizar_sozinho", True, "Atualizar e reiniciar o Jarvis sozinho")]


def _rect_path(r):
    c = QPainterPath()
    c.addRect(r)
    return c


def _f(tam, peso=QFont.Normal):
    f = QFont("Segoe UI", 1)
    f.setPointSizeF(tam)
    f.setWeight(peso)
    return f


_RESERVA = {"inter": ["Segoe UI", "Arial"], "grotesk": ["Segoe UI Semibold", "Segoe UI", "Arial"],
            "mono": ["Cascadia Mono", "Consolas", "Courier New"]}


def _fm(px, peso=400, tipo="inter", track=0.0):
    """Fonte da marca em pixels (Inter, Space Grotesk, IBM Plex Mono); sem elas, a reserva do Windows."""
    try:
        import jarvis_marca
        fams = jarvis_marca.carregar_fontes().get(tipo, {})
    except Exception:  # noqa: BLE001
        fams = {}
    fam = fams.get(peso) or (next(iter(fams.values())) if fams else None)
    f = QFont()
    f.setFamilies(([fam] if fam else []) + _RESERVA[tipo])
    f.setPixelSize(max(1, int(round(px))))
    f.setWeight(QFont.Weight(peso))
    if track:
        f.setLetterSpacing(QFont.AbsoluteSpacing, track)
    return f


def _robo(p, t) -> None:
    """Robo do Jarvis (268 x 220 na origem, igual ao do primeiro uso) com o visor em onda."""
    import math
    preto = QColor("#0D100A")
    p.setPen(Qt.NoPen)
    p.setBrush(preto)
    p.drawRoundedRect(QRectF(128, 19, 12, 70), 6, 6)
    p.drawEllipse(QPointF(134, 20), 20, 20)
    p.drawRoundedRect(QRectF(0, 120, 40, 68), 15, 15)
    p.drawRoundedRect(QRectF(228, 120, 40, 68), 15, 15)
    p.drawRoundedRect(QRectF(26, 70, 216, 150), 53, 53)
    p.setBrush(LIMA)
    p.drawRoundedRect(QRectF(50, 95, 168, 100), 32, 32)
    p.setBrush(preto)
    for i, (x, h) in enumerate(((16, 17), (29, 35), (42, 26), (55, 13), (85, 13), (98, 26), (111, 35), (124, 18))):
        hh = max(8.0, h * (0.55 + 0.45 * abs(math.sin(t * 3.1 + i * 0.85))))
        p.drawRoundedRect(QRectF(60 + x, 142 - hh / 2, 8, hh), 4, 4)


def _robo_busca(p, t, estado="") -> None:
    """Robo do Sobre (300 x 240 na origem): ondas na antena e setas girando no visor enquanto procura atualizacao;
    estado "em_dia" mostra ✓ e "atualizado" mostra um raio."""
    import math
    preto = QColor("#0D100A")
    procurando = estado == "procurando"
    # ondas da antena
    for k, raio in enumerate((17, 30)):
        if procurando:
            a = 0.25 + 0.75 * max(0.0, math.sin(t * 4.0 - k * 1.2))
        else:
            a = 0.35 if k == 0 else 0.18
        p.setPen(QPen(QColor(13, 16, 10, int(255 * a)), 6.5, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        caixa = QRectF(150 - raio, 30 - raio, 2 * raio, 2 * raio)
        p.drawArc(caixa, int(140 * 16), int(80 * 16))
        p.drawArc(caixa, int(-40 * 16), int(80 * 16))
    p.setPen(Qt.NoPen)
    p.setBrush(preto)
    p.drawRoundedRect(QRectF(144, 30, 12, 62), 6, 6)
    p.drawEllipse(QPointF(150, 30), 13, 13)
    p.drawRoundedRect(QRectF(16, 124, 40, 68), 15, 15)
    p.drawRoundedRect(QRectF(244, 124, 40, 68), 15, 15)
    p.drawRoundedRect(QRectF(42, 74, 216, 150), 53, 53)
    p.setBrush(LIMA)
    p.drawRoundedRect(QRectF(66, 99, 168, 100), 32, 32)
    c = QPointF(150, 149)
    if estado == "em_dia":
        p.setPen(QPen(preto, 11, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(QPointF(c.x() - 26, c.y() + 2), QPointF(c.x() - 7, c.y() + 21))
        p.drawLine(QPointF(c.x() - 7, c.y() + 21), QPointF(c.x() + 28, c.y() - 18))
        return
    if estado == "atualizado":
        raio_p = QPainterPath()
        for i, (x, y) in enumerate(((8, -34), (-18, 6), (0, 6), (-8, 34), (20, -8), (2, -8))):
            (raio_p.moveTo if i == 0 else raio_p.lineTo)(c.x() + x, c.y() + y)
        raio_p.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(preto)
        p.drawPath(raio_p)
        return
    ang = (t * 220.0) % 360 if procurando else (t * 25.0) % 360
    p.save()
    p.translate(c)
    p.rotate(ang)
    p.setPen(QPen(preto, 9, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    caixa = QRectF(-27, -27, 54, 54)
    for k in range(2):
        p.drawArc(caixa, int((20 + 180 * k) * 16), int(120 * 16))
    p.setPen(Qt.NoPen)
    p.setBrush(preto)
    for k in range(2):
        a = math.radians(140 + 180 * k)
        px, py = 27 * math.cos(a), -27 * math.sin(a)
        tx, ty = -math.sin(a), -math.cos(a)        # tangente no sentido do arco
        nx, ny = math.cos(a), -math.sin(a)          # para fora do circulo
        seta = QPainterPath()
        seta.moveTo(px + tx * 12, py + ty * 12)
        seta.lineTo(px + nx * 10 - tx * 2, py + ny * 10 - ty * 2)
        seta.lineTo(px - nx * 10 - tx * 2, py - ny * 10 - ty * 2)
        seta.closeSubpath()
        p.drawPath(seta)
    p.restore()


def _jv():
    return sys.modules.get("jarvis_voz")


def _jl():
    return sys.modules.get("jarvis_ilha")


def _pop():
    return sys.modules.get("jarvis_popups")


def _cfg() -> dict:
    try:
        return _jv()._config()
    except Exception:  # noqa: BLE001
        return {}


def _salvar(chave, valor) -> None:
    try:
        cfg = _jv()._config()
        cfg[chave] = valor
        _jv()._salvar_config(cfg)
    except Exception:  # noqa: BLE001
        pass


def _sem_acento(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


_ICONES_PLATAFORMA = {'google': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#4285F4" d="M12.48 10.92v3.28h7.84c-.24 1.84-.853 3.187-1.787 4.133-1.147 1.147-2.933 2.4-6.053 2.4-4.827 0-8.6-3.893-8.6-8.72s3.773-8.72 8.6-8.72c2.6 0 4.507 1.027 5.907 2.347l2.307-2.307C18.747 1.44 16.133 0 12.48 0 5.867 0 .307 5.387.307 12s5.56 12 12.173 12c3.573 0 6.267-1.173 8.373-3.36 2.16-2.16 2.84-5.213 2.84-7.667 0-.76-.053-1.467-.173-2.053H12.48z"/></svg>', 'spotify': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#1DB954" d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/></svg>', 'todoist': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#E44332" d="M21 0H3C1.35 0 0 1.35 0 3v3.858s3.854 2.24 4.098 2.38c.31.18.694.177 1.004 0 .26-.147 8.02-4.608 8.136-4.675.279-.161.58-.107.748-.01.164.097.606.348.84.48.232.134.221.502.013.622l-9.712 5.59c-.346.2-.69.204-1.048.002C3.478 10.907.998 9.463 0 8.882v2.02l4.098 2.38c.31.18.694.177 1.004 0 .26-.147 8.02-4.609 8.136-4.676.279-.16.58-.106.748-.008.164.096.606.347.84.48.232.133.221.5.013.62-.208.121-9.288 5.346-9.712 5.59-.346.2-.69.205-1.048.002C3.478 14.951.998 13.506 0 12.926v2.02l4.098 2.38c.31.18.694.177 1.004 0 .26-.147 8.02-4.609 8.136-4.676.279-.16.58-.106.748-.009.164.097.606.348.84.48.232.133.221.502.013.622l-9.712 5.59c-.346.199-.69.204-1.048.001C3.478 18.994.998 17.55 0 16.97V21c0 1.65 1.35 3 3 3h18c1.65 0 3-1.35 3-3V3c0-1.65-1.35-3-3-3z"/></svg>', 'trello': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#0052CC" d="M21.147 0H2.853A2.86 2.86 0 000 2.853v18.294A2.86 2.86 0 002.853 24h18.294A2.86 2.86 0 0024 21.147V2.853A2.86 2.86 0 0021.147 0zM10.34 17.287a.953.953 0 01-.953.953h-4a.954.954 0 01-.954-.953V5.38a.953.953 0 01.954-.953h4a.954.954 0 01.953.953zm9.233-5.467a.944.944 0 01-.953.947h-4a.947.947 0 01-.953-.947V5.38a.953.953 0 01.953-.953h4a.954.954 0 01.953.953z"/></svg>', 'whatsapp': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#25D366" d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/></svg>', 'obsidian': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#7C3AED" d="M19.355 18.538a68.967 68.959 0 0 0 1.858-2.954.81.81 0 0 0-.062-.9c-.516-.685-1.504-2.075-2.042-3.362-.553-1.321-.636-3.375-.64-4.377a1.707 1.707 0 0 0-.358-1.05l-3.198-4.064a3.744 3.744 0 0 1-.076.543c-.106.503-.307 1.004-.536 1.5-.134.29-.29.6-.446.914l-.31.626c-.516 1.068-.997 2.227-1.132 3.59-.124 1.26.046 2.73.815 4.481.128.011.257.025.386.044a6.363 6.363 0 0 1 3.326 1.505c.916.79 1.744 1.922 2.415 3.5zM8.199 22.569c.073.012.146.02.22.02.78.024 2.095.092 3.16.29.87.16 2.593.64 4.01 1.055 1.083.316 2.198-.548 2.355-1.664.114-.814.33-1.735.725-2.58l-.01.005c-.67-1.87-1.522-3.078-2.416-3.849a5.295 5.295 0 0 0-2.778-1.257c-1.54-.216-2.952.19-3.84.45.532 2.218.368 4.829-1.425 7.531zM5.533 9.938c-.023.1-.056.197-.098.29L2.82 16.059a1.602 1.602 0 0 0 .313 1.772l4.116 4.24c2.103-3.101 1.796-6.02.836-8.3-.728-1.73-1.832-3.081-2.55-3.831zM9.32 14.01c.615-.183 1.606-.465 2.745-.534-.683-1.725-.848-3.233-.716-4.577.154-1.552.7-2.847 1.235-3.95.113-.235.223-.454.328-.664.149-.297.288-.577.419-.86.217-.47.379-.885.46-1.27.08-.38.08-.72-.014-1.043-.095-.325-.297-.675-.68-1.06a1.6 1.6 0 0 0-1.475.36l-4.95 4.452a1.602 1.602 0 0 0-.513.952l-.427 2.83c.672.59 2.328 2.316 3.335 4.711.09.21.175.43.253.653z"/></svg>', 'monday': '<?xml version="1.0" encoding="UTF-8"?>\n<svg width="256px" height="156px" viewBox="0 0 256 156" version="1.1" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" preserveAspectRatio="xMidYMid">\n    <g>\n        <path d="M31.8458633,153.488694 C20.3244423,153.513586 9.68073708,147.337265 3.98575204,137.321731 C-1.62714067,127.367831 -1.29055839,115.129325 4.86093879,105.498969 L62.2342919,15.4033556 C68.2125882,5.54538256 79.032489,-0.333585033 90.5563073,0.0146553508 C102.071737,0.290611552 112.546041,6.74705604 117.96667,16.9106216 C123.315033,27.0238906 122.646488,39.1914174 116.240607,48.6847625 L58.9037201,138.780375 C52.9943022,147.988884 42.7873202,153.537154 31.8458633,153.488694 L31.8458633,153.488694 Z" fill="#F62B54"></path>\n        <path d="M130.25575,153.488484 C118.683837,153.488484 108.035731,147.301291 102.444261,137.358197 C96.8438154,127.431292 97.1804475,115.223704 103.319447,105.620522 L160.583402,15.7315506 C166.47539,5.73210989 177.327374,-0.284878136 188.929728,0.0146553508 C200.598885,0.269918151 211.174058,6.7973526 216.522421,17.0078646 C221.834319,27.2183766 221.056375,39.4588356 214.456008,48.9278699 L157.204209,138.816842 C151.313487,147.985468 141.153618,153.5168 130.25575,153.488484 Z" fill="#FFCC00"></path>\n        <ellipse fill="#00CA72" cx="226.465527" cy="125.324379" rx="29.5375538" ry="28.9176274"></ellipse>\n    </g>\n</svg>', 'lume': '<svg class="lucide lucide-waypoints" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#65A30D" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" > <path d="m10.586 5.414-5.172 5.172" /> <path d="m18.586 13.414-5.172 5.172" /> <path d="M6 12h12" /> <circle cx="12" cy="20" r="2" /> <circle cx="12" cy="4" r="2" /> <circle cx="20" cy="12" r="2" /> <circle cx="4" cy="12" r="2" /> </svg>'}

_GOOGLE_G = ('<svg viewBox="0 0 48 48" xmlns="http://www.w3.org/2000/svg">'
             '<path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>'
             '<path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>'
             '<path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>'
             '<path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>')
_CELULAR_SVG = ('<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><rect x="6" y="2" width="12" height="20" rx="3" '
                'fill="none" stroke="#0D100A" stroke-width="2"/><circle cx="12" cy="18" r="1.2" fill="#0D100A"/></svg>')
_SVG_CACHE: dict = {}


def _svg(p, svg: str, rect: QRectF, manter=True) -> None:
    """Desenha um SVG dentro de rect (mantendo a proporcao, centralizado)."""
    try:
        from PySide6.QtCore import QByteArray
        from PySide6.QtSvg import QSvgRenderer
        r = _SVG_CACHE.get(svg)
        if r is None:
            r = _SVG_CACHE[svg] = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        if manter:
            vb = r.viewBoxF()
            if vb.width() > 0 and vb.height() > 0:
                esc = min(rect.width() / vb.width(), rect.height() / vb.height())
                w, h = vb.width() * esc, vb.height() * esc
                rect = QRectF(rect.center().x() - w / 2, rect.center().y() - h / 2, w, h)
        r.render(p, rect)
    except Exception:  # noqa: BLE001
        pass


def _branco(svg: str) -> str:
    return re.sub(r'fill="#[0-9A-Fa-f]{6}"', 'fill="#FFFFFF"', svg)


_GMAIL_M = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 88 66"><path fill="#4285F4" d="M6 66h14V32L0 17v43a6 6 0 0 0 6 6z"/>'
            '<path fill="#34A853" d="M68 66h14a6 6 0 0 0 6-6V17L68 32z"/><path fill="#FBBC04" d="M68 6v26l20-15V9c0-7.4-8.5-11.6-14.4-7.2z"/>'
            '<path fill="#EA4335" d="M20 32V6l24 18L68 6v26L44 50z"/><path fill="#C5221F" d="M0 9v8l20 15V6l-5.6-4.2C8.5-2.6 0 1.6 0 9z"/></svg>')
_AGENDA_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect x="2" y="3" width="20" height="19" rx="3" fill="#4285F4"/>'
               '<rect x="4.5" y="8" width="15" height="11.5" rx="1" fill="#fff"/><rect x="6.5" y="1.5" width="2" height="4" rx="1" fill="#1A73E8"/>'
               '<rect x="15.5" y="1.5" width="2" height="4" rx="1" fill="#1A73E8"/><rect x="7" y="10.5" width="3" height="3" fill="#EA4335"/>'
               '<rect x="11" y="10.5" width="3" height="3" fill="#FBBC04"/><rect x="7" y="14.5" width="3" height="3" fill="#34A853"/></svg>')


def desenhar_tile_app(p, r: QRectF, tipo: str) -> None:
    """Icone do app ocupando o quadrado todo (WhatsApp verde, Spotify redondo, Todoist vermelho...)."""
    ic = _ICONES_PLATAFORMA.get(tipo, "")
    p.save()
    cam = QPainterPath()
    if tipo == "spotify":
        cam.addEllipse(r)
    else:
        cam.addRoundedRect(r, r.width() * 0.26, r.width() * 0.26)
    p.setClipPath(cam)
    p.setPen(Qt.NoPen)
    meio = lambda f: QRectF(r.center().x() - r.width() * f / 2, r.center().y() - r.height() * f / 2, r.width() * f, r.height() * f)  # noqa: E731
    if tipo == "whatsapp":
        p.fillRect(r, QColor("#25D366"))
        _svg(p, _branco(ic), meio(0.64))
    elif tipo == "google":
        p.fillRect(r, QColor("#FFFFFF"))
        _svg(p, _GOOGLE_G, meio(0.68))
    elif tipo == "gmail":
        p.fillRect(r, QColor("#FFFFFF"))
        lg = r.width() * 0.66
        _svg(p, _GMAIL_M, QRectF(r.center().x() - lg / 2, r.center().y() - lg * 0.375, lg, lg * 0.75))
    elif tipo == "agenda":
        p.fillRect(r, QColor("#FFFFFF"))
        _svg(p, _AGENDA_SVG, meio(0.62))
    elif tipo == "spotify":
        p.fillRect(r, QColor("#000000"))
        _svg(p, ic.replace("#1DB954", "#1ED760"), r)
    elif tipo in ("todoist", "trello"):
        p.fillRect(r, QColor("#FFFFFF"))
        _svg(p, ic, meio(1.14), manter=False)
    elif tipo == "obsidian":
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor("#8B5CF6"))
        g.setColorAt(1, QColor("#5B21B6"))
        p.fillRect(r, g)
        _svg(p, _branco(ic), meio(0.6))
    elif tipo == "monday":
        p.fillRect(r, QColor("#1F2346"))
        _svg(p, ic, meio(0.7))
    else:
        p.fillRect(r, LIMA)
        _svg(p, _CELULAR_SVG, meio(0.56))
    p.restore()
    if tipo in ("google", "gmail", "agenda"):
        p.setPen(QPen(QColor("#E3E8DB"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), r.width() * 0.26, r.width() * 0.26)


class Central(QWidget):
    def __init__(self, ilha):
        super().__init__()
        self.ilha = ilha
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setWindowTitle("Central do Jarvis")
        self.resize(W, H)
        self.pagina = "inicio"
        self.alvos: list = []
        self.sliders: list = []
        self.sobre = None
        self.arr_slider = None
        self.pend: dict = {}
        self.arr_janela = None
        self.rolagem = 0.0
        self.busca = QLineEdit(self)
        self.busca.setPlaceholderText("Buscar entre os apps do seu PC…")
        self.busca.setStyleSheet(
            "QLineEdit{background:#FFFFFF;border:1px solid #D8E0D0;border-radius:17px;"
            "color:#141C13;padding:0 14px;font-family:'Segoe UI';font-size:10pt;}"
            "QLineEdit:focus{border:1px solid #567425;}")
        self.busca.textChanged.connect(lambda _t: self._refiltrar())
        self.busca.hide()
        self.busca_cfg = QLineEdit(self)          # busca nos ajustes (Ctrl+K)
        self.busca_cfg.setPlaceholderText("Buscar qualquer configuração…  (ex.: \"voz\", \"spotify\", \"chave\")")
        self.busca_cfg.setStyleSheet(
            "QLineEdit{background:#FFFFFF;border:1px solid #D8E0D0;border-radius:15px;"
            "color:#141C13;padding:0 12px;font-family:'Segoe UI';font-size:9.5pt;}"
            "QLineEdit:focus{border:1px solid #567425;}")
        self.busca_cfg.textChanged.connect(lambda _t: self._busca_mudou())
        self.busca_cfg.returnPressed.connect(lambda: self._busca_ir(0))
        self._busca_res: list = []
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._busca_focar)
        QShortcut(QKeySequence("Escape"), self.busca_cfg, activated=self.busca_cfg.clear)
        estilo = ("QLineEdit{background:#FFFFFF;border:1px solid #D8E0D0;border-radius:10px;"
                  "color:#141C13;padding:0 12px;font-family:'Segoe UI';font-size:10pt;}"
                  "QLineEdit:focus{border:1px solid #567425;}")
        self.cb_chave = QLineEdit(self)
        self.cb_chave.setPlaceholderText("Cole aqui a chave")
        self.cb_chave.setEchoMode(QLineEdit.Password)
        self.cb_chave.returnPressed.connect(self._cb_ok)
        self.nome_ia = QLineEdit(self)
        self.nome_ia.setPlaceholderText("Jarvis")
        self.nome_ia.setMaxLength(20)
        self.nome_ia.returnPressed.connect(self._salvar_nome_ia)
        self.cidade_ed = QLineEdit(self)
        self.cidade_ed.setPlaceholderText("Digite o nome da cidade")
        self.cidade_ed.setMaxLength(60)
        self.cidade_ed.returnPressed.connect(self._cidade_salvar)
        QShortcut(QKeySequence("Escape"), self.cidade_ed, activated=self._cidade_fechar, context=Qt.WidgetShortcut)
        self.cidade_ed.textChanged.connect(self._cidade_digitou)
        for tecla, d in (("Down", 1), ("Up", -1)):
            QShortcut(QKeySequence(tecla), self.cidade_ed, activated=lambda d=d: self._cidade_seta(d), context=Qt.WidgetShortcut)
        self._cidade_txt = ""       # aviso do cartao "Sua cidade" (procurando, nao achei)
        self._cidade_sug, self._cidade_pos = [], 0      # cidades que combinam com o que foi digitado, e a marcada
        self._r_cidade = QRectF()
        self._mics = [0.0, None]    # quando a lista foi pedida e a lista
        self.rot_nome = QLineEdit(self)
        self.rot_nome.setPlaceholderText("Nome (ex.: Modo estudo)")
        self.rot_passos = QLineEdit(self)
        self.rot_passos.setPlaceholderText("Passos separados por ;  (ex.: abrir o Chrome; tocar lofi; iniciar foco de 25 minutos)")
        self.rot_frase = QLineEdit(self)
        self.rot_frase.setPlaceholderText("bom dia")
        self.rot_hora = QLineEdit(self)
        self.rot_hora.setPlaceholderText("07:30")
        self.rot_hora.setMaxLength(5)
        self.rot_a = QLineEdit(self)
        self.rot_b = QLineEdit(self)
        self.rot_a.returnPressed.connect(lambda: self.rot_b.setFocus() if self.rot_b.isVisible() else self._rot_bloco_ok())
        self.rot_b.returnPressed.connect(self._rot_bloco_ok)
        self.rot_frase.textChanged.connect(lambda _t: self.update())     # a dica "Diga: Jarvis, ..." acompanha
        for c in (self.cb_chave, self.nome_ia, self.cidade_ed, self.rot_nome, self.rot_passos, self.rot_frase, self.rot_hora, self.rot_a, self.rot_b):
            c.setStyleSheet(estilo)
            c.hide()
        self.rot_ed = None          # criador de rotinas aberto: {"antigo", "quando", "blocos", "escolher", "novo", "erro"}
        self.cb_sel = ""
        self.cb_auto = False
        self._nome_ok = ""
        self._rot_cache = None
        self._filtrados: list = []
        self._t0 = time.time()
        self._t = QTimer(self)
        self._t.timeout.connect(self._tique)
        self._t.start(1000)

    def _tique(self) -> None:
        """No Inicio o robo mexe (60 ms, so a area dele); nas outras paginas, 1 vez por segundo. Escondida, nada."""
        if not self.isVisible():
            return
        if self.pagina in ("inicio", "sobre") and not self.isMinimized():
            if self._t.interval() != 60:
                self._t.setInterval(60)
            if getattr(self, "_r_robo", None) is not None:
                self.update(self._r_robo.toAlignedRect())
                if time.time() - getattr(self, "_ult_total", 0.0) < 1.0:
                    return
            self._ult_total = time.time()
        elif self.pagina == "voz" and not self.isMinimized():
            if self._t.interval() != 120:           # so as barrinhas do microfone; a pagina inteira, 1 vez por segundo
                self._t.setInterval(120)
            if time.time() - getattr(self, "_ult_total", 0.0) < 1.0 and getattr(self, "_r_mic", None) is not None:
                self.update(self._r_mic.toAlignedRect())
                return
            self._ult_total = time.time()
        elif self._t.interval() != 1000:
            self._t.setInterval(1000)
        self.update()

    # ------------------------------------------------------------------ busca nos ajustes
    def _busca_focar(self) -> None:
        self.busca_cfg.setFocus()
        self.busca_cfg.selectAll()

    def _busca_mudou(self) -> None:
        self._busca_res = buscar_ajustes(self.busca_cfg.text())[:7]
        aberta = bool(self.busca_cfg.text().strip())
        self.busca.setVisible(self.pagina == "atalhos" and not aberta)     # o campo da pagina nao cobre a lista
        self.update()

    def _busca_ir(self, i: int) -> None:
        if not (0 <= i < len(self._busca_res)):
            return
        destino = self._busca_res[i][2]
        self.busca_cfg.blockSignals(True)
        self.busca_cfg.clear()
        self.busca_cfg.blockSignals(False)
        self._busca_res = []
        self.busca_cfg.clearFocus()
        if isinstance(destino, tuple):
            self._abrir_na_ilha(destino[1])
        else:
            self.ir(destino)
        self.update()

    def _busca_desenhar(self, p) -> None:
        g = self.busca_cfg.geometry()
        self._texto(p, QRectF(g.right() - 52, g.top(), 44, g.height()), "Ctrl K", 0, CINZA2, alin=Qt.AlignRight | Qt.AlignVCenter,
                    fonte=_fm(9, 500, "mono", 0.4))
        if not self.busca_cfg.text().strip():
            return
        res = self._busca_res
        caixa = QRectF(g.left(), g.bottom() + 6, max(g.width(), 360), 14 + 44 * max(1, len(res)))
        p.setPen(QPen(QColor("#B9C7AC"), 1))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(caixa, 12, 12)
        if not res:
            self._texto(p, caixa.adjusted(16, 0, -16, 0), "Nada encontrado. Tente outra palavra.", 9.5, CINZA)
            self.alvos.append((caixa, lambda: None))
            return
        self.alvos.append((caixa, lambda: None))           # clique no fundo da lista nao vaza para a pagina
        for i, (tit, onde, _d, _w) in enumerate(res):
            r = QRectF(caixa.left() + 6, caixa.top() + 7 + i * 44, caixa.width() - 12, 42)
            if self._sob(r) or (i == 0 and self.sobre is None):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#EEF3E6"))
                p.drawRoundedRect(r, 9, 9)
            self._texto(p, QRectF(r.left() + 12, r.top() + 4, r.width() - 24, 18), tit, 10, BRANCO, QFont.DemiBold)
            self._texto(p, QRectF(r.left() + 12, r.top() + 22, r.width() - 24, 15), onde, 8.5, CINZA2)
            self.alvos.append((r, lambda i=i: self._busca_ir(i)))

    # ------------------------------------------------------------------ abrir
    def mostrar(self, pagina: str = "inicio") -> None:
        self.ir(pagina)
        tela = self.screen()
        if tela is not None and not self.isVisible():
            g = tela.availableGeometry()
            self.move(g.x() + (g.width() - self.width()) // 2, g.y() + max(20, (g.height() - self.height()) // 2))
        self.show()
        self.raise_()
        self.activateWindow()
        try:
            pop = _pop()
            if pop is not None:
                pop.atualizar_apps()
        except Exception:  # noqa: BLE001
            pass

    def ir(self, pagina: str) -> None:
        if pagina in PAGINA_ILHA:
            self._abrir_na_ilha(PAGINA_ILHA[pagina])
            return
        self.pagina = pagina
        self.rolagem = 0.0
        self.busca.setVisible(pagina == "atalhos")
        self.cb_chave.setVisible(False)
        self.nome_ia.setVisible(False)
        self.cidade_ed.setVisible(False)
        self._cidade_txt = ""
        self._nome_ok = ""
        self.rot_ed = None
        self._rot_widgets()
        self._rot_cache = None
        if pagina == "atalhos":
            self.busca.clear()
            self._refiltrar()
        self.update()

    def _abrir_na_ilha(self, idx: int) -> None:
        try:
            il = self.ilha
            il.pagina = idx
            il.fixa = True
            il.ultimo_dentro = time.time()
            il.update()
        except Exception:  # noqa: BLE001
            pass

    def _acento(self) -> QColor:
        return QColor(LIMA_FORTE)

    # ------------------------------------------------------------------ dados
    def _refiltrar(self) -> None:
        pop = _pop()
        lista = list(pop._APPS["lista"]) if pop is not None else []
        if not lista and pop is not None:
            try:
                pop._carregar_cache()
                lista = list(pop._APPS["lista"])
            except Exception:  # noqa: BLE001
                pass
        q = _sem_acento(self.busca.text().strip())
        if q:
            ini = [a for a in lista if _sem_acento(a["nome"]).startswith(q)]
            lista = ini + [a for a in lista if q in _sem_acento(a["nome"]) and a not in ini]
        self._filtrados = lista
        self.rolagem = 0.0
        self.update()

    def _atalhos_brutos(self) -> list:
        try:
            import jarvis_paineis as N
            cur = _cfg().get("atalhos_rapidos")
            return list(cur) if isinstance(cur, list) else list(N.PADRAO)
        except Exception:  # noqa: BLE001
            return []

    def _alternar_app(self, app: dict) -> None:
        cur = self._atalhos_brutos()
        ach = [i for i, it in enumerate(cur) if isinstance(it, dict) and it.get("id") == app["id"]]
        if ach:
            cur.pop(ach[0])
        elif len(cur) < 6:
            cur.append({"nome": app["nome"], "id": app["id"]})
        _salvar("atalhos_rapidos", cur)
        self.update()

    def _alternar_preset(self, nome: str) -> None:
        cur = self._atalhos_brutos()
        if nome in cur:
            cur.remove(nome)
        elif len(cur) < 6:
            cur.append(nome)
        _salvar("atalhos_rapidos", cur)
        self.update()

    def _remover_indice(self, i: int) -> None:
        cur = self._atalhos_brutos()
        if 0 <= i < len(cur):
            cur.pop(i)
            _salvar("atalhos_rapidos", cur)
        self.update()

    # ------------------------------------------------------------------ desenho (helpers)
    def _texto(self, p, rect, txt, tam, cor, peso=QFont.Normal, alin=Qt.AlignLeft | Qt.AlignVCenter, elide=True, fonte=None):
        # titulos de pagina (grandes e em negrito) saem na Space Grotesk, como no Figma
        f = fonte or (_fm(tam * 1.42, 700, "grotesk", -0.4) if tam >= 15 and peso in (QFont.Bold, QFont.ExtraBold, QFont.Black) else _f(tam, peso))
        p.setFont(f)
        p.setPen(cor)
        if elide:
            txt = QFontMetrics(f).elidedText(str(txt), Qt.ElideRight, int(rect.width()))
        p.drawText(rect, alin, txt)

    def _cartao(self, p, r, raio=12, forte=False):
        p.setPen(QPen(QColor("#B9C7AC") if forte else LINHA, 1))
        p.setBrush(QColor("#EEF3E6") if forte else CARTAO)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), min(raio, 12), min(raio, 12))

    def _sob(self, r) -> bool:
        return self.sobre is not None and self.sobre.toRect() == r.toRect()

    def _slider(self, p, rect, valor, lo, hi, aplicar, chave):
        trilho = QRectF(rect.left(), rect.center().y() - 3, rect.width(), 6)
        frac = 0.0 if hi == lo else max(0.0, min(1.0, (valor - lo) / (hi - lo)))
        ac = self._acento()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 28, 19, 30))
        p.drawRoundedRect(trilho, 3, 3)
        p.setBrush(QColor(ac.red(), ac.green(), ac.blue(), 210))
        p.drawRoundedRect(QRectF(trilho.left(), trilho.top(), max(6.0, trilho.width() * frac), 6), 3, 3)
        p.setPen(QPen(QColor("#869571"), 1))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(trilho.left() + trilho.width() * frac, rect.center().y()), 8, 8)
        self.sliders.append((rect, lo, hi, aplicar, chave))

    def _mover_slider(self, x: float, final: bool) -> None:
        rect, lo, hi, aplicar, chave = self.arr_slider
        v = lo + max(0.0, min(1.0, (x - rect.left()) / max(1.0, rect.width()))) * (hi - lo)
        v = round(v, 2) if hi - lo <= 3 else float(round(v))
        if chave.startswith("_"):                    # chaves internas (voz): so aplicam ao soltar, sem gravar a chave
            if final:
                aplicar(v)
                self.pend.pop(chave, None)
                self.arr_slider = None
            else:
                self.pend[chave] = v
            self.update()
            return
        if chave in ("escala", "ilha_margem") and not final:
            self.pend[chave] = v                     # tamanho e margem mexem na propria ilha: so aplicam ao soltar
        else:
            aplicar(v)
        if final:
            self.pend.pop(chave, None)
            _salvar(chave, v)
            self.arr_slider = None
        self.update()

    # ------------------------------------------------------------------ desenho
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.alvos, self.sliders = [], []
        if self.pagina != "cerebro" and self.cb_chave.isVisible():
            self.cb_chave.hide()
        if self.pagina != "comportamento" and self.cidade_ed.isVisible():
            self.cidade_ed.hide()
        if self.pagina != "cerebro" and self.nome_ia.isVisible():
            self.nome_ia.hide()
        ac = self._acento()
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 20, 20)
        p.fillPath(cam, FUNDO)
        p.save()
        p.setClipPath(cam)
        p.fillRect(QRectF(0, 0, NAV_W, self.height()), LATERAL)
        p.restore()
        p.setPen(QPen(QColor(0, 0, 0, 60), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(cam)
        self._lateral(p, ac)
        # topo: caminho em mono, nome da pessoa e minimizar / fechar
        rotulo = next((r for c, r, _i in NAV if c == self.pagina), "Início")
        self._texto(p, QRectF(NAV_W + 38, 30, 250, 26), f"CONFIGURAÇÕES / {rotulo.upper()}", 0, MUSGO,
                    fonte=_fm(11, 500, "mono", 1.05))
        x = self.width() - 16
        for nome, rot in (("fechar", "✕"), ("min", "–")):
            r = QRectF(x - 30, 30, 30, 26)
            if self._sob(r):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(180, 35, 24, 40) if nome == "fechar" else QColor(20, 28, 19, 18))
                p.drawRoundedRect(r, 8, 8)
            self._texto(p, r, rot, 10, CINZA, QFont.DemiBold, Qt.AlignCenter)
            self.alvos.append((r, self.showMinimized if nome == "min" else self.close))
            x -= 34
        fp = _fm(10, 500, "mono", 0.6)
        sessao = self._nome_usuario().upper()[:24]
        wp = QFontMetrics(fp).horizontalAdvance(sessao) + 22
        pil = QRectF(x - 10 - wp, 30, wp, 26)
        bx = NAV_W + 38 + 262
        self.busca_cfg.setGeometry(int(bx), 28, int(max(220, pil.left() - 14 - bx)), 30)
        if not self.busca_cfg.isVisible():
            self.busca_cfg.show()
        p.setPen(QPen(LINHA, 1))
        p.setBrush(QColor("#F0F4EA"))
        p.drawRoundedRect(pil.adjusted(0.5, 0.5, -0.5, -0.5), 13, 13)
        self._texto(p, pil, sessao, 0, MUSGO, alin=Qt.AlignCenter, fonte=fp)
        area = QRectF(NAV_W + 38, 78, self.width() - NAV_W - 38 - 36, self.height() - 78 - 26)
        if self.pagina == "atalhos":
            self._pg_atalhos(p, area, ac)
        elif self.pagina == "visual":
            self._pg_visual(p, area, ac)
        elif self.pagina == "comportamento":
            self._pg_comportamento(p, area, ac)
            self._lista_cidades(p)
        elif self.pagina == "usarpc":
            self._pg_usarpc(p, area)
        elif self.pagina == "cerebro":
            self._pg_cerebro(p, area, ac)
        elif self.pagina == "voz":
            self._pg_voz(p, area, ac)
        elif self.pagina == "rotinas":
            self._pg_rotinas(p, area, ac)
        elif self.pagina == "conexoes":
            self._pg_conexoes(p, area, ac)
        elif self.pagina == "paginas":
            self._pg_paginas(p, area, ac)
        elif self.pagina == "sobre":
            self._pg_sobre(p, area, ac)
        else:
            self._pg_inicio(p, area, ac)
        self._busca_desenhar(p)
        p.end()

    def _lateral(self, p, ac) -> None:
        # logo: icone do programa (robo no quadrado lima) + "Jarvis"
        ico = getattr(self, "_pix_icone", None)
        if ico is None:
            import os
            ico = self._pix_icone = QPixmap(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_icone.png"))
        if not ico.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.save()
            cam = QPainterPath()
            cam.addRoundedRect(QRectF(20, 30, 34, 34), 9, 9)
            p.setClipPath(cam)
            p.drawPixmap(QRectF(20, 30, 34, 34), ico, QRectF(ico.rect()))
            p.restore()
            x_nome = 64
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(LIMA)
            p.drawEllipse(QRectF(20, 42.5, 9, 9))
            x_nome = 38
        self._texto(p, QRectF(x_nome, 30, NAV_W - x_nome - 12, 34), "Jarvis", 0, FUNDO, fonte=_fm(29, 700, "grotesk", -1))
        self._texto(p, QRectF(20, 89, NAV_W - 40, 16), "CONFIGURAÇÕES", 0, LAT_APOIO, fonte=_fm(10, 500, "mono", 0.9))
        y = 112.0
        fi = QFont()
        fi.setFamilies(["Segoe UI Symbol", "Segoe UI"])
        for chave, rot, icone in NAV:
            r = QRectF(20, y, NAV_W - 40, 42)
            ativo = chave == self.pagina
            if ativo or self._sob(r):
                p.setPen(Qt.NoPen)
                p.setBrush(LAT_ATIVO if ativo else QColor(20, 28, 19, 14))
                p.drawRoundedRect(r, 8, 8)
            fi.setPixelSize(15 if ativo else 14)
            self._texto(p, QRectF(r.left() + 10, r.top(), 20, r.height()), icone, 0, LIMA if ativo else LAT_APOIO,
                        alin=Qt.AlignCenter, elide=False, fonte=fi)
            self._texto(p, QRectF(r.left() + 37, r.top(), r.width() - 45, r.height()), rot, 0, LAT_TEXTO,
                        fonte=_fm(13, 600))
            self.alvos.append((r, lambda c=chave: self.ir(c)))
            y += 46
        self._texto(p, QRectF(20, self.height() - 38, NAV_W - 40, 15), "JARVIS DESKTOP", 0, LAT_APOIO,
                    fonte=_fm(9, 500, "mono", 0.85))

    # --- Inicio
    def _saudacao(self) -> str:
        h = dt.datetime.now().hour
        return "Bom dia" if 5 <= h < 12 else ("Boa tarde" if 12 <= h < 18 else "Boa noite")

    def _nome_usuario(self) -> str:
        try:
            n = (_pop()._PERFIL.get("nome") or "").strip()
            if n:
                return n.split()[0]
        except Exception:  # noqa: BLE001
            pass
        return "amigo"

    def _resumo(self) -> list:
        jv = _jv()
        cfg = _cfg()
        try:
            cer = jv.cerebro_atual()
            cerebro = "Gemma local (Ollama)" if cer == "local" else jv._nome_prov(cer)
        except Exception:  # noqa: BLE001
            cerebro = "Gemma local"
        try:
            voz = "ElevenLabs" if (jv._eleven_chave() and str(cfg.get("voz_motor", "")).lower() != "local") else "Voz local"
        except Exception:  # noqa: BLE001
            voz = "Voz local"
        try:
            n_at = len(__import__("jarvis_paineis").atalhos_ativos())
        except Exception:  # noqa: BLE001
            n_at = 0
        esc = float(cfg.get("escala", 1.0) or 1.0)
        return [("Cérebro", cerebro, "Quem entende e responde", "cerebro"),
                ("Voz", voz, "Como o Jarvis fala com você", "voz"),
                ("Atalhos", f"{n_at} no Início da ilha", "Programas e sites com um clique", "atalhos"),
                ("Visual", f"Tamanho {esc * 100:.0f}%", "Modo, tamanho e brilho da ilha", "visual"),
                ("Rotinas", f"{self._n_rotinas()} salvas", "Vários passos com um comando", "rotinas"),
                ("Alertas", "Saúde do PC", "Avisos, limpeza e o que ele faz sozinho", "comportamento"),
                ("Celular", "Em breve", "Controle o Jarvis pelo celular", None)]

    def _pg_inicio(self, p, area, ac) -> None:
        # boas-vindas: cartao verde-limao com o robo (igual ao Espaco de trabalho)
        hero = QRectF(area.left(), area.top(), area.width(), 196)
        p.setPen(QPen(QColor("#A9DA1C"), 1))
        p.setBrush(LIMA)
        p.drawRoundedRect(hero.adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        tx = hero.left() + 28
        larg_txt = hero.width() - 28 - 230
        self._texto(p, QRectF(tx, hero.top() + 40, larg_txt, 17), "SEU ASSISTENTE PESSOAL", 0, QColor("#35451E"),
                    fonte=_fm(11, 500, "mono", 1.0))
        titulo = f"{self._saudacao()}, {self._nome_usuario()}."
        tam = 42
        while tam > 26 and QFontMetrics(_fm(tam, 700, "grotesk", -1.7 * tam / 46)).horizontalAdvance(titulo) > larg_txt:
            tam -= 1
        self._texto(p, QRectF(tx, hero.top() + 66, larg_txt, 50), titulo, 0, QColor("#141C13"),
                    fonte=_fm(tam, 700, "grotesk", -1.7 * tam / 46))
        for i, ln in enumerate(("Diga “Jarvis” e peça o que precisar.", "Aqui você ajusta como ele se comporta.")):
            self._texto(p, QRectF(tx, hero.top() + 124 + i * 22, larg_txt, 22), ln, 0, QColor("#263819"), fonte=_fm(15))
        t = time.time() - self._t0
        import math
        self._r_robo = QRectF(hero.right() - 222, hero.top() + 14, 200, 170)
        p.save()
        p.setClipRect(hero)
        p.translate(hero.right() - 212, hero.top() + 22 + math.sin(t * 1.3) * 2.5)
        p.scale(0.66, 0.66)
        _robo(p, t)
        p.restore()
        # suas configuracoes
        y = hero.bottom() + 26
        self._texto(p, QRectF(area.left(), y, 400, 30), "Suas configurações", 0, BRANCO, fonte=_fm(24, 700, "grotesk", -0.6))
        cols, gap = 4, 14.0
        cw = (area.width() - gap * (cols - 1)) / cols
        ch = 104.0
        y0 = y + 42
        for i, (tit, valor, desc, destino) in enumerate(self._resumo()):
            r = QRectF(area.left() + (i % cols) * (cw + gap), y0 + (i // cols) * (ch + gap), cw, ch)
            self._cartao(p, r, 12, forte=self._sob(r) and destino is not None)
            self._texto(p, QRectF(r.left() + 16, r.top() + 14, r.width() - 32, 16), f"{i + 1:02d} / {tit.upper()}", 0, MUSGO,
                        fonte=_fm(10, 500, "mono", 0.8))
            self._texto(p, QRectF(r.left() + 16, r.top() + 38, r.width() - 32, 22), valor, 0, BRANCO, fonte=_fm(16, 600))
            self._texto(p, QRectF(r.left() + 16, r.top() + 64, r.width() - 32, 34), desc, 0, CINZA,
                        alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False, fonte=_fm(12))
            if destino:
                self.alvos.append((r, lambda d=destino: self.ir(d)))
        # experimente dizer (faixa igual a do atalho no Espaco de trabalho)
        yf = y0 + 2 * ch + gap + 22
        faixa = QRectF(area.left(), yf, area.width(), 56)
        p.setPen(QPen(LINHA, 1))
        p.setBrush(CARTAO)
        p.drawRoundedRect(faixa.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        self._texto(p, QRectF(faixa.left() + 16, faixa.top(), 130, faixa.height()), "Experimente dizer", 0, CINZA, fonte=_fm(13))
        fc = _fm(11, 500, "mono")
        x = faixa.left() + 152
        for frase in ("Jarvis, abre o Chrome", "Jarvis, timer de 10 minutos", "Jarvis, como está meu PC?"):
            w = QFontMetrics(fc).horizontalAdvance(frase) + 18
            if x + w > faixa.right() - 12:
                break
            chip = QRectF(x, faixa.top() + 15.5, w, 25)
            p.setPen(QPen(LINHA, 1))
            p.setBrush(FUNDO)
            p.drawRoundedRect(chip, 5, 5)
            self._texto(p, chip, frase, 0, MUSGO, alin=Qt.AlignCenter, elide=False, fonte=fc)
            x += w + 8

    # --- Visual: modos da ilha + previa ao vivo + ajustes
    MODOS = [("notch", "Notch", "Colada no topo da tela"), ("ilha", "Ilha", "Flutuante, solta do topo"),
             ("linha", "Linha", "Só um tracinho no topo")]

    def _forma_ilha(self, p, estilo, x, y, w, h, esc, cor, alfa=255):
        """Desenha a ilha recolhida no estilo pedido (x = centro)."""
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(cor.red(), cor.green(), cor.blue(), alfa))
        if estilo == "linha":
            p.drawRoundedRect(QRectF(x - 34 * esc, y + 2, 68 * esc, 3.2), 1.6, 1.6)
            return
        r = QRectF(x - w / 2, y, w, h)
        cam = QPainterPath()
        if estilo == "notch":
            cam.addRoundedRect(QRectF(r.left(), r.top() - h, r.width(), h * 2), h * 0.5, h * 0.5)
            cam = cam.intersected(_rect_path(r))
        else:
            cam.addRoundedRect(r, h / 2, h / 2)
        p.drawPath(cam)

    def _previa(self, p, r, ac) -> None:
        il = self.ilha
        esc = self.pend.get("escala", il.esc_base)
        topo = self.pend.get("ilha_topo", il.topo)
        marg = self.pend.get("ilha_margem", il.marg_int)
        bri = self.pend.get("ilha_brilho", il.brilho)
        self._cartao(p, r, 16)
        tela = QRectF(r.left() + 14, r.top() + 14, r.width() - 28, r.height() - 28)
        cam = QPainterPath()
        cam.addRoundedRect(tela, 12, 12)
        p.save()
        p.setClipPath(cam)
        from PySide6.QtGui import QLinearGradient
        g = QLinearGradient(tela.topLeft(), tela.bottomRight())
        g.setColorAt(0, QColor(36, 52, 96))
        g.setColorAt(0.55, QColor(88, 56, 120))
        g.setColorAt(1, QColor(190, 92, 84))
        p.fillRect(tela, g)
        k = 0.5                                       # escala da previa
        cx = tela.center().x()
        b = int(max(0.0, min(100.0, bri)) * 0.55)
        fundo = QColor(8 + b, 8 + b, 10 + b)
        # recolhida (em cima, na posicao real)
        self._forma_ilha(p, il.estilo, cx, tela.top() + topo * k, 190 * esc * k + 40, 30 * esc * k + 8, esc, fundo, 250)
        if il.estilo != "linha":
            self._texto(p, QRectF(cx - 60, tela.top() + topo * k, 120, 30 * esc * k + 8), "♪  Tocando agora", 7.5 * min(1.3, esc),
                        QColor(225, 229, 242), QFont.Normal, Qt.AlignCenter)
        # expandida (embaixo, mostrando margens e brilho)
        pw, ph = 300 * esc * k + 90, 110 * esc * k + 40
        pw, ph = min(pw, tela.width() - 40), min(ph, tela.height() - 74)
        pr = QRectF(cx - pw / 2, tela.top() + 62, pw, ph)
        pc = QPainterPath()
        pc.addRoundedRect(pr, 14, 14)
        p.fillPath(pc, fundo)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.drawPath(pc)
        m = marg * k * 0.9
        # fileira de icones
        p.setPen(Qt.NoPen)
        for i in range(7):
            p.setBrush(QColor(255, 255, 255, 60 if i else 120))
            p.drawEllipse(QPointF(pr.left() + m + 8 + i * 17, pr.top() + m + 7), 5, 5)
        # cartoes
        area = QRectF(pr.left() + m, pr.top() + m + 20, pr.width() - 2 * m, pr.bottom() - m - (pr.top() + m + 20))
        n = 3
        gap = 6.0
        cw = (area.width() - gap * (n - 1)) / n
        for i in range(n):
            p.setBrush(QColor(255, 255, 255, 22 + (i == 0) * 14))
            p.drawRoundedRect(QRectF(area.left() + i * (cw + gap), area.top(), cw, max(10.0, area.height())), 7, 7)
        p.restore()
        self._texto(p, QRectF(tela.left() + 10, tela.bottom() - 22, 200, 16), "Prévia ao vivo", 7.5, QColor(255, 255, 255, 170))

    def _mini_modo(self, p, r, estilo, ac) -> None:
        cam = QPainterPath()
        cam.addRoundedRect(r, 8, 8)
        p.save()
        p.setClipPath(cam)
        p.fillRect(r, QColor(34, 40, 66))
        fundo = QColor(10, 10, 14)
        if estilo == "linha":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(230, 233, 245))
            p.drawRoundedRect(QRectF(r.center().x() - 16, r.top() + 8, 32, 3), 1.5, 1.5)
        else:
            self._forma_ilha(p, estilo, r.center().x(), r.top() + (0 if estilo == "notch" else 7), 64, 16, 1.0, fundo)
        p.restore()

    def _pg_visual(self, p, area, ac) -> None:
        il = self.ilha
        self._texto(p, QRectF(area.left(), area.top(), area.width(), 30), "Visual da ilha", 16, BRANCO, QFont.Bold)
        # previa
        self._previa(p, QRectF(area.left(), area.top() + 38, area.width(), 214), ac)
        # modos
        y = area.top() + 266
        self._texto(p, QRectF(area.left(), y, 300, 20), "Modo da ilha", 11, BRANCO, QFont.DemiBold)
        n = len(self.MODOS)
        gap = 12.0
        cw = (area.width() - gap * (n - 1)) / n
        for i, (chave, nome, desc) in enumerate(self.MODOS):
            r = QRectF(area.left() + i * (cw + gap), y + 26, cw, 66)
            on = il.estilo == chave
            self._cartao(p, r, 14, forte=on or self._sob(r))
            if on:
                p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 210), 1.6))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(r, 14, 14)
            self._mini_modo(p, QRectF(r.left() + 10, r.top() + 10, 76, 46), chave, ac)
            self._texto(p, QRectF(r.left() + 98, r.top() + 10, r.width() - 106, 22), nome, 10.5, BRANCO, QFont.DemiBold)
            self._texto(p, QRectF(r.left() + 98, r.top() + 30, r.width() - 106, 30), desc, 8, CINZA, QFont.Normal, Qt.AlignLeft | Qt.AlignTop, elide=False)
            self.alvos.append((r, lambda c=chave: (il._set_estilo(c), self.update())))
        # sliders
        card = QRectF(area.left(), y + 106, area.width(), 4 * 34 + 52)
        self._cartao(p, card, 16)

        def a_esc(v):
            il.esc = float(v)

        def a_topo(v):
            il.topo = float(v)

        def a_marg(v):
            il.marg_int = float(v)

        def a_bri(v):
            il.brilho = float(v)
        linhas = [("Tamanho", il.esc_base, 0.8, 1.6, a_esc, "escala", lambda v: f"{v * 100:.0f}%"),
                  ("Distância do topo", il.topo, 0, 60, a_topo, "ilha_topo", lambda v: f"{v:.0f} px"),
                  ("Margem interna", il.marg_int, 6, 30, a_marg, "ilha_margem", lambda v: f"{v:.0f} px"),
                  ("Brilho", il.brilho, 0, 100, a_bri, "ilha_brilho", lambda v: f"{v:.0f}%")]
        yy = card.top() + 12
        for rot, val, lo, hi, ap, chave, fmt in linhas:
            val = self.pend.get(chave, val)
            self._texto(p, QRectF(card.left() + 22, yy, 170, 30), rot, 10, TINTA2, QFont.DemiBold)
            lw = card.width() - 22 - 190 - 110
            self._slider(p, QRectF(card.left() + 200, yy + 3, lw, 24), val, lo, hi, ap, chave)
            self._texto(p, QRectF(card.left() + 200 + lw + 14, yy, 80, 30), fmt(val), 10, BRANCO, QFont.DemiBold)
            yy += 34
        r = QRectF(card.left() + 22, card.bottom() - 38, 150, 28)
        self._cartao(p, r, 14, forte=self._sob(r))
        self._texto(p, r, "Restaurar padrão", 9, TINTA2, QFont.DemiBold, Qt.AlignCenter)
        self.alvos.append((r, self._restaurar))

    # --- helpers de chips
    def _chips(self, p, x, y, itens, ativo, fn, larg_max, ac):
        fm = QFontMetrics(_f(9, QFont.DemiBold))
        x0 = x
        for nome, v in itens:
            w = fm.horizontalAdvance(nome) + 30
            if x + w > x0 + larg_max:
                x, y = x0, y + 36
            r = QRectF(x, y, w, 28)
            on = ativo(v)
            p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 190) if on else QColor(20, 28, 19, 30), 1))
            p.setBrush(QColor(ac.red(), ac.green(), ac.blue(), 80) if on else QColor(20, 28, 19, 12))
            p.drawRoundedRect(r, 14, 14)
            self._texto(p, r, nome, 9, BRANCO if on else TINTA2, QFont.DemiBold, Qt.AlignCenter)
            self.alvos.append((r, lambda f=fn, v=v: f(v)))
            x += w + 8
        return y + 36

    # --- Cerebro: quem responde (IA) e quem entende sua voz (reconhecimento de fala), no modelo do Kobi
    _CB_OPCOES = [
        ("auto", "Automático grátis", "Recomendado", "Groq + Gemini de graça; troca sozinho no limite"),
        ("groq", "Groq", "Mais rápido", "Grátis com limite diário"),
        ("gemini", "Gemini (Google)", "", "Grátis com limite diário"),
        ("openai", "ChatGPT (OpenAI)", "", "Pago por uso"),
        ("claude", "Claude (Anthropic)", "", "Pago por uso"),
        ("local", "No meu PC (Gemma)", "Não recomendado", "Sem internet, mas precisa de PC forte e é mais lento"),
    ]
    _CB_DICA = {"gemini": "Entre com sua conta Google e clique em Criar chave (grátis)",
                "groq": "Entre no Groq (grátis) e clique em Create API Key",
                "openai": "Crie uma chave (precisa de saldo na conta OpenAI)",
                "claude": "Crie uma chave (precisa de créditos na Anthropic)"}

    def _cb_tem(self, prov) -> bool:
        try:
            if prov == "jarvis":
                return _jv().ia_jarvis_disponivel()
            if prov == "auto":
                return any(_jv()._chave_prov(p) for p in ("groq", "gemini"))
            return prov == "local" or bool(_jv()._chave_prov(prov))
        except Exception:  # noqa: BLE001
            return False

    def _cb_escolher(self, prov) -> None:
        if prov == "jarvis":
            self.cb_sel = ""
            self.cb_chave.hide()
            if self._cb_tem("jarvis"):
                import threading
                threading.Thread(target=lambda: _jv().cerebro_usar("jarvis"), daemon=True).start()
            self.update()
            return
        self.cb_auto = prov == "auto"
        if prov == "local" and not self._ollama_ok():
            self.cb_sel = ""
            self.cb_chave.hide()
            self._baixar_local()
        elif self._cb_tem(prov):
            self.cb_sel = ""
            self.cb_chave.hide()
            import threading
            threading.Thread(target=lambda: _jv().cerebro_usar(prov), daemon=True).start()
        else:
            self.cb_sel = "groq" if prov == "auto" else prov      # Automatico gratis sem chave: comeca pelo Groq
            try:
                _jv().CEREBRO_ESTADO[:] = ["", ""]
            except Exception:  # noqa: BLE001
                pass
            QTimer.singleShot(250, lambda: self.cb_chave.setFocus())
        self.update()

    def _ollama_ok(self) -> bool:
        try:
            import jarvis_conexoes
            return jarvis_conexoes.ollama_pronto()
        except Exception:  # noqa: BLE001
            return True

    def _baixar_local(self) -> None:
        """Cerebro no PC: baixa o Ollama (versao sem instalar, dentro da pasta do Jarvis) e o Gemma em segundo plano."""
        try:
            import jarvis_conexoes
            jarvis_conexoes.preparar_local_fundo(lambda ok: _jv().cerebro_usar("local") if ok else None)
        except Exception as e:  # noqa: BLE001
            print("cerebro local:", e)
        self.update()

    def _cb_remover(self, prov) -> None:
        import threading
        self.cb_sel = ""
        threading.Thread(target=lambda: _jv().cerebro_remover(prov), daemon=True).start()
        self.update()

    def _cb_abrir(self) -> None:
        try:
            import os
            os.startfile(_jv()._PROVS[self.cb_sel]["url"])  # noqa: S606
        except Exception:  # noqa: BLE001
            pass

    def _cb_ok(self) -> None:
        import threading
        prov, chave = self.cb_sel, self.cb_chave.text()
        if not prov:
            return
        if not chave.strip():
            self.cb_chave.setFocus()
            return
        self.cb_chave.clear()
        auto = getattr(self, "cb_auto", False)

        def _fazer():
            jv = _jv()
            jv.cerebro_conectar(prov, chave)
            if jv._chave_prov(prov):
                if auto:
                    jv.cerebro_usar("auto")
                self.cb_sel = ""
        threading.Thread(target=_fazer, daemon=True).start()

    def _linha_opcao(self, p, rr, titulo, selo, desc, marcado, ac, selo_ruim=False, direita="", cor_dir=None, status=None):
        self._cartao(p, rr, 12, forte=marcado or self._sob(rr))
        if marcado:
            p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 190), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rr, 12, 12)
        p.setPen(QPen(TINTA2, 1.5))
        p.setBrush(LIMA_FORTE if marcado else Qt.NoBrush)
        p.drawEllipse(QPointF(rr.left() + 20, rr.center().y()), 6.5, 6.5)
        fm = QFontMetrics(_f(10, QFont.DemiBold))
        wt = min(fm.horizontalAdvance(titulo) + 4, rr.width() - 150)
        self._texto(p, QRectF(rr.left() + 38, rr.top() + 5, wt, 20), titulo, 10, BRANCO, QFont.DemiBold)
        if selo:
            fs = _f(7.5, QFont.DemiBold)
            ws = QFontMetrics(fs).horizontalAdvance(selo) + 14
            rs = QRectF(rr.left() + 44 + wt, rr.top() + 8, ws, 16)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(180, 35, 24, 28) if selo_ruim else QColor(166, 222, 30, 90))
            p.drawRoundedRect(rs, 8, 8)
            self._texto(p, rs, selo, 0, ERRO if selo_ruim else MUSGO, alin=Qt.AlignCenter, fonte=fs)
        larg_dir = 82 if direita else 0
        if status:                    # cerebro: terceira linha com o uso de hoje e a barrinha do limite
            txt, frac, cor_s = status
            self._texto(p, QRectF(rr.left() + 38, rr.top() + 24, rr.width() - 50 - larg_dir, 16), desc, 8.3, CINZA)
            bw = 64 if frac is not None else 0
            self._texto(p, QRectF(rr.left() + 38, rr.top() + 40, rr.width() - 60 - bw - 12, 14), txt, 7.8,
                        cor_s or CINZA2, QFont.DemiBold)
            if frac is not None:
                br = QRectF(rr.right() - 14 - bw, rr.top() + 45, bw, 5)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(20, 28, 19, 26))
                p.drawRoundedRect(br, 2.5, 2.5)
                livre = max(0.0, min(1.0, frac))
                p.setBrush(ERRO if livre < 0.1 else AVISO if livre < 0.3 else LIMA_FORTE)
                p.drawRoundedRect(QRectF(br.left(), br.top(), max(3.0, br.width() * livre), br.height()), 2.5, 2.5)
        elif rr.height() > 50:          # linha alta: a descricao quebra em ate duas linhas
            self._texto(p, QRectF(rr.left() + 38, rr.top() + 24, rr.width() - 50 - larg_dir, rr.height() - 27), desc, 8.3,
                        CINZA, QFont.Normal, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
        else:
            self._texto(p, QRectF(rr.left() + 38, rr.top() + 24, rr.width() - 50 - larg_dir, 16), desc, 8.3, CINZA)
        if direita:
            self._texto(p, QRectF(rr.right() - larg_dir - 10, rr.top() + 3, larg_dir, 22), direita, 8.5,
                        cor_dir or VERDE, QFont.DemiBold, Qt.AlignRight | Qt.AlignVCenter)

    def _cb_status(self, prov):
        """(texto, fracao livre ou None, cor) do uso de hoje; None se a IA nao tem chave."""
        jv = _jv()
        if prov in ("local",) or (prov != "auto" and not self._cb_tem(prov)):
            return None
        if prov == "auto":
            partes = []
            for pv, nome in (("groq", "Groq"), ("gemini", "Gemini")):
                if self._cb_tem(pv):
                    st = self._cb_status(pv)
                    partes.append(f"{nome}: " + (st[0].split(" · ")[0] if st else "—"))
            return (" · ".join(partes), None, None) if partes else None
        try:
            d = jv.limite_info(prov)
        except Exception:  # noqa: BLE001
            d = {}
        n = int(d.get("pedidos", 0))
        txt = f"Hoje: {n} pedido{'s' if n != 1 else ''}"
        frac, cor = None, None
        if d.get("ultimo_limite") and time.time() - float(d["ultimo_limite"]) < 6 * 3600:
            hora = time.strftime("%H:%M", time.localtime(float(d["ultimo_limite"])))
            txt += f" · bateu no limite às {hora}"
            cor = ERRO
        if d.get("lim"):
            lim, rest = int(d["lim"]), int(d.get("rest", 0))
            frac = rest / lim if lim else None
            if d.get("janela") == "dia":
                txt += f" · restam {rest:,} de {lim:,} hoje".replace(",", ".")
            else:
                txt += f" · {rest:,} de {lim:,} por minuto".replace(",", ".")
            if frac is not None and frac < 0.1 and cor is None:
                cor = ERRO
        elif prov == "gemini" and cor is None:
            txt += " · o Google não informa o limite (veja no AI Studio)"
        elif n == 0:
            txt += " · o limite aparece depois do primeiro uso"
        return txt, frac, cor

    def _cb_conferir(self, prov) -> None:
        import threading
        self._conferindo = prov

        def run():
            try:
                _jv().limite_conferir(prov)
            finally:
                self._conferindo = ""
        threading.Thread(target=run, daemon=True).start()
        self.update()

    _CB_CARTOES = {
        "jarvis": ("IA do Jarvis", "Incluso · sem chave", "", "Rápida e já configurada. Se uma IA ficar lotada, troca sozinha"),
        "auto": ("Automático grátis", "Recomendado", "", "Groq e Gemini de graça; troca sozinho no limite"),
        "groq": ("Groq", "Mais rápido", "", "Grátis com limite diário"),
        "gemini": ("Gemini (Google)", "Grátis", "", "Grátis com limite diário"),
        "openai": ("ChatGPT (OpenAI)", "Pago", "cinza", "Paga por uso, com a sua conta da OpenAI"),
        "claude": ("Claude (Anthropic)", "Pago", "cinza", "Paga por uso, com a sua conta da Anthropic"),
        "local": ("No meu PC (Gemma)", "Não recomendado", "ruim", "Funciona sem internet, mas precisa de PC forte e é mais lento"),
    }
    _CB_LOGO = {"jarvis": ("#C6FA33", "#1A2A00", "✦"), "auto": ("#C6FA33", "#141C13", "✦"), "groq": ("#F55036", "#FFFFFF", "g"), "gemini": (None, "#FFFFFF", "✧"),
                "openai": ("#0D0D0D", "#FFFFFF", "◎"), "claude": ("#D97757", "#FFFFFF", "✳"), "local": ("#191D18", "#C6FA33", "▣")}

    def _pilula(self, p, x, y, txt, tipo="") -> QRectF:
        f = _fm(10.5, 600)
        r = QRectF(x, y, QFontMetrics(f).horizontalAdvance(txt) + 16, 19)
        fundo, cor = {"cinza": ("#EEF1EA", CINZA2), "ruim": ("#FDE8E6", ERRO)}.get(tipo, ("#E7F5C2", QColor("#3C5214")))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fundo))
        p.drawRoundedRect(r, 9.5, 9.5)
        self._texto(p, r, txt, 0, QColor(cor), alin=Qt.AlignCenter, elide=False, fonte=f)
        return r

    def _logo_cerebro(self, p, r, prov) -> None:
        fundo, cor, g = self._CB_LOGO.get(prov, ("#191D18", "#FFFFFF", "?"))
        p.setPen(Qt.NoPen)
        if fundo is None:
            gr = QLinearGradient(r.topLeft(), r.bottomRight())
            for k, c in ((0, "#4285F4"), (0.5, "#9B72CB"), (1, "#D96570")):
                gr.setColorAt(k, QColor(c))
            p.setBrush(gr)
        else:
            p.setBrush(QColor(fundo))
        p.drawRoundedRect(r, 12, 12)
        fi = QFont()
        fi.setFamilies(["Segoe UI Symbol", "Segoe UI"])
        fi.setPixelSize(20)
        fi.setBold(True)
        self._texto(p, r, g, 0, QColor(cor), alin=Qt.AlignCenter, elide=False, fonte=fi)

    def _cartao_cerebro(self, p, r, prov, modo, atual) -> None:
        nome, selo, tipo_selo, desc = self._CB_CARTOES[prov]
        em_uso = prov == modo
        tem = self._cb_tem(prov)
        if em_uso:
            p.setPen(QPen(QColor("#9CCB2A"), 1.5))
            p.setBrush(QColor("#F3FBDC"))
            p.drawRoundedRect(r.adjusted(0.75, 0.75, -0.75, -0.75), 16, 16)
        else:
            self._cartao(p, r, 16, forte=self._sob(r))
        lg = QRectF(r.left() + 15, r.top() + 15, 42, 42)
        self._logo_cerebro(p, lg, prov)
        self._texto(p, QRectF(lg.right() + 12, lg.top(), r.right() - lg.right() - 24, 21), nome, 0, BRANCO, fonte=_fm(15, 600))
        self._pilula(p, lg.right() + 12, lg.top() + 23, selo, tipo_selo)
        if prov in ("groq", "gemini") and tem:
            desc = desc + ". Chave salva"
        self._texto(p, QRectF(r.left() + 15, lg.bottom() + 8, r.width() - 30, 36), desc, 0, CINZA, fonte=_fm(12.5),
                    alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
        # uso de hoje: texto curto a esquerda, "conferir" a direita, barrinha embaixo
        yb = r.bottom() - 15 - 32 - 30
        uso = self._cb_uso_curto(prov)
        if uso:
            txt, frac, cor = uso
            fu = _fm(11.5)
            larg_conf = 0
            if prov in ("groq", "openai", "claude"):
                conf = getattr(self, "_conferindo", "") == prov
                rot = "conferindo…" if conf else "conferir"
                larg_conf = QFontMetrics(_fm(11.5, 600)).horizontalAdvance(rot) + 6
                bc = QRectF(r.right() - 15 - larg_conf, yb, larg_conf, 16)
                self._texto(p, bc, rot, 0, AVISO if conf else VERDE, alin=Qt.AlignRight | Qt.AlignVCenter, elide=False,
                            fonte=_fm(11.5, 600))
                if not conf:
                    self.alvos.append((bc.adjusted(-4, -3, 4, 3), lambda pv=prov: self._cb_conferir(pv)))
            self._texto(p, QRectF(r.left() + 15, yb, r.width() - 30 - larg_conf - 8, 16), txt, 0, cor or CINZA2, fonte=fu)
            br = QRectF(r.left() + 15, yb + 20, r.width() - 30, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(LINHA)
            p.drawRoundedRect(br, 2, 2)
            if frac is not None:
                livre = max(0.0, min(1.0, frac))
                p.setBrush(ERRO if livre < 0.1 else AVISO if livre < 0.3 else VERDE)
                p.drawRoundedRect(QRectF(br.left(), br.top(), max(4.0, br.width() * (1.0 - livre)), 4), 2, 2)
        # botoes: principal + links pequenos (Trocar / Remover)
        yb = r.bottom() - 15 - 32
        links = []
        if prov not in ("auto", "local", "jarvis") and tem:
            links = [("Trocar", lambda pv=prov: self._cb_trocar(pv), CINZA), ("Remover", lambda pv=prov: self._cb_remover(pv), ERRO)]
        elif prov == "local" and not em_uso:
            try:
                import jarvis_conexoes
                est = jarvis_conexoes.LOCAL_ESTADO.get("msg", "")
            except Exception:  # noqa: BLE001
                est = ""
            links = [("baixando…" if est else ("Baixado" if self._ollama_ok() else "~1,8 GB"), None, CINZA2)]
        fl = _fm(12, 600)
        larg_links = sum(QFontMetrics(fl).horizontalAdvance(t) + 16 for t, _f, _c in links)
        bw = r.width() - 30 - larg_links
        b = QRectF(r.left() + 15, yb, bw, 32)
        if em_uso:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#141C13"))
            p.drawRoundedRect(b, 16, 16)
            self._texto(p, b, "✓ Em uso", 0, QColor("#F2F5EC"), alin=Qt.AlignCenter, elide=False, fonte=_fm(12.5, 600))
        else:
            rot = "Usar este" if (tem or prov == "local") else ("Entre na conta" if prov == "jarvis" else "+ Colocar chave")
            self._botao(p, b, rot, lambda pv=prov: self._cb_escolher(pv))
        x = b.right() + 4
        for t, fn, cor in links:
            w = QFontMetrics(fl).horizontalAdvance(t) + 16
            lr = QRectF(x, yb, w, 32)
            self._texto(p, lr, t, 0, cor, alin=Qt.AlignCenter, elide=False, fonte=fl)
            if fn:
                self.alvos.append((lr, fn))
            x += w

    def _cb_uso_curto(self, prov):
        """(texto curto, fracao livre ou None, cor) para o cartao; None sem chave."""
        if prov == "jarvis":
            if not self._cb_tem("jarvis"):
                return "Entre na sua conta do Jarvis para usar", None, CINZA2
            try:
                d = _jv().ia_jarvis_cota()
            except Exception:  # noqa: BLE001
                d = {}
            if not getattr(self, "_cota_pedida", False):      # pergunta a cota ao servidor uma vez (sem gastar pedido)
                self._cota_pedida = True
                import threading
                threading.Thread(target=lambda: (_jv().ia_jarvis_cota(True), self.update()), daemon=True).start()
            u, lim, est = d.get("usados"), d.get("limite"), d.get("estado")
            if est == "cota":
                return "Acabou por hoje: volta amanhã", 0.0, AVISO
            if est == "fora":
                return "Fora do ar agora; tenta de novo sozinha", None, AVISO
            if lim:
                rest = max(0, int(lim) - int(u or 0))
                return f"✓ Restam {rest} de {lim} pedidos hoje", rest / max(1, int(lim)), None
            return "✓ Pronta para usar", None, None
        if prov == "auto":
            partes = []
            for pv, nome in (("groq", "Groq"), ("gemini", "Gemini")):
                if self._cb_tem(pv):
                    st = self._cb_status(pv)
                    n = (re.findall(r"\d+", st[0].split(" · ")[0]) or ["0"])[0] if st else "0"
                    partes.append(f"{nome} {n}")
            return ("Hoje: " + " · ".join(partes), None, None) if partes else None
        st = self._cb_status(prov)
        if not st:
            return None
        txt, frac, cor = st
        # como foi a ultima resposta dessa IA: chave recusada / lotada / funcionando
        try:
            d = _jv().limite_info(prov)
        except Exception:  # noqa: BLE001
            d = {}
        cod, quando = int(d.get("status", 0) or 0), float(d.get("status_t", 0) or 0)
        hora = time.strftime("%H:%M", time.localtime(quando)) if quando else ""
        if cod in (401, 403):
            return f"Chave recusada às {hora}: troque a chave", None, ERRO
        if cod in (429, 503) and time.time() - quando < 600:
            return f"Lotada às {hora}, volta em instantes", None, AVISO
        partes = txt.split(" · ")
        n = (re.findall(r"\d+", partes[0]) or ["0"])[0]
        curto = f"Hoje: {n} pedido{'s' if n != '1' else ''}"
        if frac is not None:
            achou = re.search(r"restam ([\d.]+) de ([\d.]+)", txt)
            if achou:
                curto = f"Restam {achou.group(1)} de {achou.group(2)}"
        if cor == ERRO and "limite às" in txt:
            curto = "Bateu no limite às " + txt.split("limite às ")[1][:5]
        elif 200 <= cod < 300 and hora:
            curto = f"✓ ok às {hora} · " + curto[0].lower() + curto[1:]
        return curto, frac, cor

    def _cb_trocar(self, prov) -> None:
        self.cb_auto = False
        self.cb_sel = prov
        QTimer.singleShot(250, lambda: self.cb_chave.setFocus())
        self.update()

    def _pg_cerebro(self, p, area, ac) -> None:
        """Rascunho aprovado em 21/12: um cartao por IA (como Conexoes) + quem entende sua voz + nome do assistente."""
        jv = _jv()
        try:
            modo = jv.cerebro_modo()
            atual = jv.cerebro_atual()
            fase, msg = jv.CEREBRO_ESTADO
        except Exception:  # noqa: BLE001
            modo = atual = "local"
            fase, msg = "", ""
        nomes = {"local": "Gemma no seu PC", "gemini": "Gemini", "openai": "ChatGPT", "claude": "Claude", "groq": "Groq",
                 "jarvis": "IA do Jarvis (sem chave)"}
        sub = (f"Automático grátis, agora pelo {nomes.get(atual, atual)}" if modo == "auto"
               else "Usando agora: " + nomes.get(atual, atual))
        self._cabecalho(p, area, "Cérebro", sub + ". A voz, o robô e os atalhos continuam iguais.")
        y = area.top() + 66
        self._rotulo_secao(p, area.left(), y, "QUEM RESPONDE")
        gap = 14.0
        cw = (area.width() - 2 * gap) / 3
        ch = 178.0
        y0 = y + 24
        primeiro = "jarvis" if (self._cb_tem("jarvis") or modo != "auto") else "auto"
        # Simples: com a IA do Jarvis em uso, nada de chave na tela. As outras IAs ficam em "avançado".
        simples = atual == "jarvis" and self._cb_tem("jarvis") and not getattr(self, "cb_avancado", False) \
            and not self.cb_sel
        if simples:
            r = QRectF(area.left(), y0, cw, ch)
            self._cartao_cerebro(p, r, "jarvis", modo, atual)
            info = QRectF(r.right() + gap, y0, area.width() - cw - gap, ch)
            self._cartao(p, info, 16)
            self._texto(p, QRectF(info.left() + 22, info.top() + 22, info.width() - 44, 22), "Sua IA já está pronta",
                        0, BRANCO, fonte=_fm(17, 600))
            for k, linha in enumerate(("Não precisa de chave nem de conta extra.",
                                       "Se uma IA ficar lotada, o Jarvis troca sozinho por outra.",
                                       "É só falar com ele.")):
                self._texto(p, QRectF(info.left() + 22, info.top() + 54 + k * 22, info.width() - 44, 20), linha,
                            0, CINZA, fonte=_fm(12.5))
            lk = QRectF(info.left() + 22, info.bottom() - 40, 280, 22)
            self._texto(p, lk, "Tenho minha própria chave (avançado) ›", 0, CINZA2, fonte=_fm(12, 600))
            self.alvos.append((lk, lambda: (setattr(self, "cb_avancado", True), self.update())))
            y = y0 + ch + gap + 6
        else:
            for n, prov in enumerate((primeiro, "groq", "gemini", "openai", "claude", "local")):
                r = QRectF(area.left() + (n % 3) * (cw + gap), y0 + (n // 3) * (ch + gap), cw, ch)
                self._cartao_cerebro(p, r, prov, modo, atual)
            y = y0 + 2 * (ch + gap) + 6
            if getattr(self, "cb_avancado", False) and atual == "jarvis" and not self.cb_sel:
                vk = QRectF(area.right() - 230, y - 2, 230, 18)
                self._texto(p, vk, "‹ Mostrar só a IA do Jarvis", 0, CINZA2, alin=Qt.AlignRight | Qt.AlignVCenter,
                            fonte=_fm(11.5, 600))
                self.alvos.append((vk, lambda: (setattr(self, "cb_avancado", False), self.update())))
        prov = self.cb_sel
        if prov and prov in self._CB_DICA:
            # colocar ou trocar a chave: a caixa ocupa a faixa de baixo
            box = QRectF(area.left(), y + 4, area.width(), area.bottom() - y - 8)
            self._cartao(p, box, 16)
            nome = self._CB_CARTOES.get(prov, (prov,))[0]
            dica = self._CB_DICA[prov]
            if getattr(self, "cb_auto", False):
                dica = "Automático grátis: conecte o Groq (e, se quiser, o Gemini depois)"
            self._texto(p, QRectF(box.left() + 18, box.top() + 14, box.width() - 200, 20), f"Chave do {nome}", 0, BRANCO,
                        fonte=_fm(15, 600))
            self._texto(p, QRectF(box.left() + 18, box.top() + 36, box.width() - 200, 18), "1. " + dica, 0, CINZA, fonte=_fm(12.5))
            br = QRectF(box.right() - 168, box.top() + 16, 150, 30)
            self._botao(p, br, "Pegar a chave ↗", self._cb_abrir, forte=False)
            xr = QRectF(box.right() - 168 - 34, box.top() + 19, 24, 24)
            self._texto(p, xr, "✕", 0, CINZA2, alin=Qt.AlignCenter, elide=False, fonte=_fm(13))
            self.alvos.append((xr, lambda: (setattr(self, "cb_sel", ""), self.cb_chave.hide(), self.update())))
            self._texto(p, QRectF(box.left() + 18, box.top() + 64, 24, 32), "2.", 0, CINZA, fonte=_fm(12.5))
            self.cb_chave.setGeometry(int(box.left() + 40), int(box.top() + 62), int(box.width() - 40 - 140), 34)
            if not self.cb_chave.isVisible():
                self.cb_chave.show()
            bc = QRectF(box.right() - 126, box.top() + 62, 108, 34)
            self._botao(p, bc, "Conectar", self._cb_ok)
            aviso = msg if fase in ("conectando", "erro") else "Na nuvem, o que você pede vai para esse serviço. A chave fica só neste PC."
            self._texto(p, QRectF(box.left() + 18, box.top() + 102, box.width() - 36, 18), aviso, 0,
                        AVISO if fase == "conectando" else ERRO if fase == "erro" else CINZA2, fonte=_fm(11.5))
            self.nome_ia.hide()
            return
        self.cb_chave.hide()
        # quem entende sua voz + nome do assistente
        try:
            import jarvis_stt as S
            motor = S.motor()
            opcoes = S.OPCOES
            estado_voz = S.descricao_estado()
        except Exception:  # noqa: BLE001
            motor, opcoes, estado_voz = "whisper", [], "Motor de voz indisponível."
        wv = (area.width() - gap) * 0.61
        vr = QRectF(area.left(), y + 24, wv, area.bottom() - y - 28)
        nr = QRectF(vr.right() + gap, vr.top(), area.width() - wv - gap, vr.height())
        self._rotulo_secao(p, vr.left(), y, "QUEM ENTENDE SUA VOZ")
        self._rotulo_secao(p, nr.left(), y, "NOME DO ASSISTENTE")
        vr.setHeight(min(vr.height(), 84))
        nr.setHeight(vr.height())
        self._cartao(p, vr, 16)
        seg = QRectF(vr.left() + 14, vr.top() + 12, vr.width() - 28, 32)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#EEF1EA"))
        p.drawRoundedRect(seg, 10, 10)
        if opcoes:
            sw = (seg.width() - 6) / len(opcoes)
            for k, (chave, nome, _selo, _d) in enumerate(opcoes):
                sr = QRectF(seg.left() + 3 + k * sw, seg.top() + 3, sw, 26)
                on = chave == motor
                if on:
                    p.setPen(QPen(QColor(20, 28, 19, 18), 1))
                    p.setBrush(QColor("#FFFFFF"))
                    p.drawRoundedRect(sr, 8, 8)
                self._texto(p, sr, nome.split(" (")[0], 0, BRANCO if on else CINZA, alin=Qt.AlignCenter, fonte=_fm(12, 600))
                self.alvos.append((sr, lambda c=chave: self._voz_motor(c)))
        self._texto(p, QRectF(vr.left() + 14, seg.bottom() + 10, vr.width() - 28, 18), estado_voz, 0,
                    VERDE if "pelo" in estado_voz else AVISO, fonte=_fm(12, 600))
        self._cartao(p, nr, 16)
        self.nome_ia.setGeometry(int(nr.left() + 14), int(nr.top() + 12), int(nr.width() - 28 - 92), 34)
        if not self.nome_ia.isVisible():
            try:
                self.nome_ia.setText(jv.nome_ia())
            except Exception:  # noqa: BLE001
                self.nome_ia.setText("Jarvis")
            self.nome_ia.show()
        self._botao(p, QRectF(nr.right() - 14 - 84, nr.top() + 12, 84, 34), "Salvar", self._salvar_nome_ia)
        dica_nome = getattr(self, "_nome_ok", "") or "2 ou 3 sílabas, fácil de reconhecer."
        self._texto(p, QRectF(nr.left() + 14, nr.top() + 52, nr.width() - 28, 28), dica_nome, 0,
                    VERDE if getattr(self, "_nome_ok", "") else CINZA2, fonte=_fm(11.5),
                    alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)

    def _voz_motor(self, chave) -> None:
        try:
            import jarvis_stt as S
            jv = _jv()
            S.escolher(chave)
            if chave == "parakeet" and not S.parakeet_ativo():
                S.preparar_parakeet(lambda tit, txt: jv._ui("resposta", f"{tit}|||{txt}|||Voz"))
            elif chave in ("whisper", "groq"):
                S.descarregar_parakeet()                # devolve os ~700 MB do Parakeet
            elif chave == "auto" and S.parakeet_instalado() and not S.parakeet_ativo():
                S.preparar_parakeet()
        except Exception as e:  # noqa: BLE001
            print("motor de voz:", e)
        self.update()

    def _salvar_nome_ia(self) -> None:
        try:
            nome = _jv().definir_nome_ia(self.nome_ia.text())
            self.nome_ia.setText(nome)
            self._nome_ok = f"Pronto. Agora é só chamar: \"{nome}, …\"."
        except Exception as e:  # noqa: BLE001
            self._nome_ok = f"Não consegui salvar: {str(e)[:60]}"
        self.update()

    # --- Voz
    def _set_voz(self, chave) -> None:
        import threading

        def run():
            try:
                _jv().aplicar_preset(chave)
                _jv().falar({"parceiro": "E ai, mano. Assim que eu falo agora, bora trampar.",
                             "formal": "Pois nao. Assim estou soando agora.",
                             "robo": "Sistema de voz atualizado.",
                             "calmo": "Pronto. Assim, com calma."}.get(chave, "Assim estou soando agora."))
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=run, daemon=True).start()
        QTimer.singleShot(400, self.update)

    def _ajuste_voz(self, modo) -> None:
        import threading

        def run():
            try:
                msg = _jv().ajustar_voz(modo)
                if msg:
                    _jv().falar(msg)
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=run, daemon=True).start()

    _VOZ_DESC = {"parceiro": "Natural e próximo, como um colega", "formal": "Sério e educado, para o trabalho",
                 "robo": "Com efeito metálico, bem Jarvis", "calmo": "Mais lento e tranquilo"}

    def _voz_valores(self) -> dict:
        """Tom, velocidade e efeito atuais em 0..1 (para as barrinhas do ajuste fino)."""
        jv = _jv()
        cfg = jv._config()
        kok = bool(cfg.get("voz_kokoro"))
        if kok:
            tom = (float(cfg.get("tom_kokoro", 1.0)) - 0.8) / 0.4
            vel = (float(cfg.get("velocidade_kokoro", 1.0)) - 0.7) / 0.7
        else:
            tom = (jv._pct(cfg.get("tom_edge", "+0Hz")) + 30) / 50.0
            vel = (jv._pct(cfg.get("velocidade_edge", "+0%")) + 40) / 80.0
        ef = cfg.get("efeito", "nenhum")
        niv = jv.NIVEIS_EFEITO
        efv = niv.index(ef) / (len(niv) - 1) if ef in niv else 0.0
        return {"tom": max(0.0, min(1.0, tom)), "vel": max(0.0, min(1.0, vel)), "ef": efv}

    def _voz_definir(self, tipo, v) -> None:
        jv = _jv()
        cfg = jv._config()
        kok = bool(cfg.get("voz_kokoro"))
        v = max(0.0, min(1.0, float(v)))
        if tipo == "tom":
            if kok:
                cfg["tom_kokoro"] = round(0.8 + 0.4 * v, 2)
            else:
                cfg["tom_edge"] = f"{int(round(-30 + 50 * v)):+d}Hz"
        elif tipo == "vel":
            if kok:
                cfg["velocidade_kokoro"] = round(0.7 + 0.7 * v, 2)
            else:
                cfg["velocidade_edge"] = f"{int(round(-40 + 80 * v)):+d}%"
        else:
            niv = jv.NIVEIS_EFEITO
            cfg["efeito"] = niv[int(round(v * (len(niv) - 1)))]
        cfg["voz_base"] = cfg.get("voz") or cfg.get("voz_base", "")
        cfg.pop("voz", None)                    # virou uma voz personalizada
        jv._salvar_config(cfg)
        self.update()

    def _voz_teste(self) -> None:
        threading.Thread(target=lambda: _jv().falar("Assim estou soando agora."), daemon=True).start()

    def _voz_padrao(self) -> None:
        cfg = _jv()._config()
        self._set_voz(cfg.get("voz") or cfg.get("voz_base") or "parceiro")

    def _pg_voz(self, p, area, ac) -> None:
        """Rascunho aprovado em 21/12: 4 estilos grandes com ouvir, lista das outras vozes e ajuste fino com barrinhas."""
        jv = _jv()
        self._cabecalho(p, area, "Voz", "Clique numa voz para usar e ouvir como ela fala.")
        self._cartao_mic(p, area)
        try:
            atual = jv.voz_atual()
            vozes = list(jv.VOZES.items())
        except Exception:  # noqa: BLE001
            self._texto(p, QRectF(area.left(), area.top() + 70, area.width(), 24), "Vozes indisponíveis.", 10, CINZA)
            return
        estilos = [(k, d) for k, d in vozes if k in self._VOZ_DESC]
        outras = [(k, d) for k, d in vozes if k not in self._VOZ_DESC]
        y = area.top() + 66
        self._rotulo_secao(p, area.left(), y, "ESTILOS")
        gap = 12.0
        cw = (area.width() - 3 * gap) / 4
        t = time.time() - self._t0
        import math
        for n, (k, d) in enumerate(estilos):
            r = QRectF(area.left() + n * (cw + gap), y + 24, cw, 132)
            on = k == atual
            if on:
                p.setPen(QPen(QColor("#9CCB2A"), 1.5))
                p.setBrush(QColor("#F3FBDC"))
                p.drawRoundedRect(r.adjusted(0.75, 0.75, -0.75, -0.75), 16, 16)
            else:
                self._cartao(p, r, 16, forte=self._sob(r))
            nome = {"robo": "Robô"}.get(k, d[0])
            self._texto(p, QRectF(r.left() + 16, r.top() + 14, r.width() - 90, 24), nome, 0, BRANCO, fonte=_fm(18, 700, "grotesk"))
            if on:
                self._pilula(p, r.right() - 16 - 62, r.top() + 17, "Em uso")
            self._texto(p, QRectF(r.left() + 16, r.top() + 42, r.width() - 32, 36), self._VOZ_DESC[k], 0, CINZA, fonte=_fm(12.5),
                        alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
            c = QPointF(r.left() + 32, r.bottom() - 30)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#141C13") if on else LIMA)
            p.drawEllipse(c, 16, 16)
            tri = QPainterPath()
            tri.moveTo(c.x() - 4, c.y() - 6)
            tri.lineTo(c.x() + 7, c.y())
            tri.lineTo(c.x() - 4, c.y() + 6)
            tri.closeSubpath()
            p.setBrush(LIMA if on else QColor("#141C13"))
            p.drawPath(tri)
            p.setBrush(VERDE)
            for b, h in enumerate((3, 6, 9, 5, 10, 7, 4, 8, 11, 6, 3, 5)):
                hh = h
                p.drawRoundedRect(QRectF(c.x() + 26 + b * 5, c.y() - hh, 3, 2 * hh), 1.5, 1.5)
            self.alvos.append((r, lambda kk=k: self._set_voz(kk)))
        # outras vozes
        y = y + 24 + 132 + 18
        wl = (area.width() - gap) * 0.6
        self._rotulo_secao(p, area.left(), y, "OUTRAS VOZES", len(outras))
        lw = (wl - 6) / 2
        for n, (k, d) in enumerate(outras):
            r = QRectF(area.left() + (n % 2) * (lw + 6), y + 24 + (n // 2) * 40, lw, 34)
            on = k == atual
            p.setPen(QPen(QColor("#9CCB2A") if on else LINHA, 1.5 if on else 1))
            p.setBrush(QColor("#F3FBDC") if on else (QColor("#F6F8F3") if self._sob(r) else QColor("#FFFFFF")))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
            c = QPointF(r.left() + 18, r.center().y())
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#EEF1EA"))
            p.drawEllipse(c, 11, 11)
            tri = QPainterPath()
            tri.moveTo(c.x() - 2.5, c.y() - 4)
            tri.lineTo(c.x() + 4.5, c.y())
            tri.lineTo(c.x() - 2.5, c.y() + 4)
            tri.closeSubpath()
            p.setBrush(TINTA2)
            p.drawPath(tri)
            self._texto(p, QRectF(r.left() + 38, r.top(), r.width() - 120, r.height()), d[0], 0, BRANCO, fonte=_fm(13, 500))
            self._texto(p, QRectF(r.right() - 90, r.top(), 80, r.height()), "PC" if d[1] == "kokoro" else "Microsoft", 0, CINZA2,
                        alin=Qt.AlignRight | Qt.AlignVCenter, fonte=_fm(11))
            self.alvos.append((r, lambda kk=k: self._set_voz(kk)))
        # ajuste fino
        ax = area.left() + wl + gap
        aw = area.width() - wl - gap
        self._rotulo_secao(p, ax, y, "AJUSTE FINO")
        card = QRectF(ax, y + 24, aw, 156)
        self._cartao(p, card, 16)
        try:
            vals = self._voz_valores()
        except Exception:  # noqa: BLE001
            vals = {"tom": 0.5, "vel": 0.5, "ef": 0.0}
        yy = card.top() + 16
        for rot, a, b, tipo in (("Tom", "Grave", "Agudo", "tom"), ("Velocidade", "Lenta", "Rápida", "vel"), ("Efeito", "Nenhum", "Forte", "ef")):
            v = self.pend.get("_voz_" + tipo, vals[tipo])
            self._texto(p, QRectF(card.left() + 16, yy, 80, 24), rot, 0, BRANCO, fonte=_fm(12.5, 600))
            fa = _fm(11)
            wa = QFontMetrics(fa).horizontalAdvance(a) + 16
            wb = QFontMetrics(fa).horizontalAdvance(b) + 4
            self._texto(p, QRectF(card.left() + 96, yy, wa, 24), a, 0, CINZA2, fonte=fa)
            self._texto(p, QRectF(card.right() - 16 - wb, yy, wb, 24), b, 0, CINZA2, fonte=fa, alin=Qt.AlignRight | Qt.AlignVCenter)
            sl = QRectF(card.left() + 96 + wa, yy, card.width() - 96 - wa - 16 - wb - 8, 24)
            self._slider(p, sl, v, 0.0, 1.0, lambda vv, tp=tipo: self._voz_definir(tp, vv), "_voz_" + tipo)
            yy += 32
        bt = QRectF(card.left() + 16, card.bottom() - 46, (card.width() - 32) * 0.52, 32)
        self._botao(p, bt, "▶  Ouvir teste", self._voz_teste, forte=False)
        bp = QRectF(bt.right() + 8, bt.top(), card.right() - 16 - bt.right() - 8, 32)
        self._texto(p, bp, "Voltar ao padrão", 0, VERDE, alin=Qt.AlignCenter, elide=False, fonte=_fm(12.5, 600))
        self.alvos.append((bp, self._voz_padrao))
        self._texto(p, QRectF(ax, card.bottom() + 10, aw, 34), "Por voz: “Jarvis, troca a voz” ou “quais vozes você tem?”", 0, CINZA2,
                    fonte=_fm(11.5), alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)

    # --- Rotinas (criador no modelo da Alexa: QUANDO + O QUE o Jarvis faz)
    def _rotinas(self) -> list:
        c = self._rot_cache
        if not c or time.time() - c[0] > 1.2:
            try:
                lista = _jv()._rot_carregar()
            except Exception:  # noqa: BLE001
                lista = []
            self._rot_cache = c = (time.time(), lista)
        return c[1]

    def _n_rotinas(self) -> int:
        try:
            return len(self._rotinas())
        except Exception:  # noqa: BLE001
            return 0

    @staticmethod
    def _rm():
        import jarvis_rotinas
        return jarvis_rotinas

    def _rot_widgets(self) -> None:
        """Mostra so os campos de texto que a tela atual do criador usa."""
        ed = self.rot_ed if self.pagina == "rotinas" else None
        tipo = ((ed or {}).get("quando") or {}).get("tipo")
        novo = (ed or {}).get("novo")
        campos = []
        if novo:
            c = self._rm().info(novo["tipo"])
            campos = c[3] if c else []
        self.rot_nome.setVisible(ed is not None)
        self.rot_frase.setVisible(ed is not None and tipo == "voz")
        self.rot_hora.setVisible(ed is not None and tipo == "horario")
        self.rot_a.setVisible(bool(novo) and len(campos) >= 1)
        self.rot_b.setVisible(bool(novo) and len(campos) >= 2)
        self.rot_passos.hide()

    def _rot_novo(self, rotina=None) -> None:
        r = rotina or {}
        self.rot_ed = {"antigo": r.get("nome", ""), "quando": dict(r.get("quando") or {"tipo": "voz", "frase": ""}),
                       "blocos": [dict(b) for b in (r.get("blocos") or [])], "escolher": False, "novo": None, "erro": ""}
        if rotina and not rotina.get("blocos"):          # rotina antiga (passos em texto): cada passo vira "Pedido livre"
            self.rot_ed["blocos"] = [{"tipo": "comando", "texto": str(p)} for p in rotina.get("passos") or []]
        q = self.rot_ed["quando"]
        self.rot_nome.setText(r.get("nome", ""))
        self.rot_frase.setText(str(q.get("frase", "")))
        self.rot_hora.setText(str(q.get("hora", "")))
        if not rotina:
            self.rot_ed["escolher"] = False
        self.rolagem = 0.0
        self._rot_widgets()
        self.rot_nome.setFocus()
        self.update()

    def _rot_fechar(self) -> None:
        self.rot_ed = None
        self.rolagem = 0.0
        self._rot_cache = None
        self._rot_widgets()
        self.update()

    def _rot_quando(self, tipo) -> None:
        q = self.rot_ed["quando"]
        q["tipo"] = tipo
        if tipo == "horario" and not q.get("dias"):
            q["dias"] = [0, 1, 2, 3, 4]
        self.rot_ed["erro"] = ""
        self._rot_widgets()
        (self.rot_frase if tipo == "voz" else self.rot_hora).setFocus()
        self.update()

    def _rot_dia(self, d) -> None:
        q = self.rot_ed["quando"]
        dias = set(q.get("dias") or [])
        dias.symmetric_difference_update({d})
        q["dias"] = sorted(dias)
        self.update()

    def _rot_dias(self, dias) -> None:
        self.rot_ed["quando"]["dias"] = list(dias)
        self.update()

    def _rot_escolher(self, on=True) -> None:
        self.rot_ed["escolher"] = on
        self.rot_ed["novo"] = None
        self._rot_widgets()
        self.update()

    def _rot_tile(self, tipo, idx=None) -> None:
        """Escolheu um bloco: sem campos entra direto; com campos abre o mini formulario."""
        c = self._rm().info(tipo)
        if not c:
            return
        if not c[3] and idx is None:
            self.rot_ed["blocos"].append({"tipo": tipo})
            self._rot_escolher(False)
            return
        if not c[3]:
            return
        self.rot_ed["novo"] = {"tipo": tipo, "idx": idx}
        b = self.rot_ed["blocos"][idx] if idx is not None else {}
        for ed, campo in zip((self.rot_a, self.rot_b), c[3]):
            ed.setPlaceholderText(campo[1])
            ed.setText(str(b.get(campo[0], "")))
        self._rot_widgets()
        self.rot_a.setFocus()
        self.update()

    def _rot_bloco_ok(self) -> None:
        ed = self.rot_ed
        if not ed or not ed.get("novo"):
            return
        c = self._rm().info(ed["novo"]["tipo"])
        b = {"tipo": c[0]}
        for w, campo in zip((self.rot_a, self.rot_b), c[3]):
            v = w.text().strip()
            if not v:
                w.setFocus()
                return
            b[campo[0]] = v
        idx = ed["novo"].get("idx")
        if idx is None:
            ed["blocos"].append(b)
        else:
            ed["blocos"][idx] = b
        self._rot_escolher(False)

    def _rot_bloco_tirar(self, i) -> None:
        self.rot_ed["blocos"].pop(i)
        self.update()

    def _rot_bloco_subir(self, i) -> None:
        bl = self.rot_ed["blocos"]
        if i > 0:
            bl[i - 1], bl[i] = bl[i], bl[i - 1]
        self.update()

    def _rot_bloco_editar(self, i) -> None:
        self.rot_ed["escolher"] = True
        self._rot_tile(self.rot_ed["blocos"][i]["tipo"], i)

    def _rot_salvar(self) -> None:
        ed = self.rot_ed
        if not ed:
            return
        R = self._rm()
        nome = self.rot_nome.text().strip()
        q = dict(ed["quando"])
        erro = ""
        if not nome:
            erro, foco = "Dê um nome para a rotina.", self.rot_nome
        elif q.get("tipo") == "horario" and not R.hora_valida(self.rot_hora.text()):
            erro, foco = "Escreva o horário assim: 07:30.", self.rot_hora
        elif q.get("tipo") == "horario" and not q.get("dias"):
            erro, foco = "Escolha pelo menos um dia.", None
        elif not ed["blocos"]:
            erro, foco = "Adicione pelo menos uma ação.", None
        if erro:
            ed["erro"] = erro
            if foco is not None:
                foco.setFocus()
            self.update()
            return
        if q.get("tipo") == "voz":
            q = {"tipo": "voz", "frase": re.sub(r"^\s*jarvis[,\s]*", "", self.rot_frase.text().strip(), flags=re.I)}
        elif q.get("tipo") == "horario":
            q = {"tipo": "horario", "hora": R.hora_valida(self.rot_hora.text()), "dias": sorted(q.get("dias") or [])}
        else:
            q = {"tipo": "ligar"}
        try:
            _jv().rotina_salvar_completa({"nome": nome, "quando": q, "blocos": ed["blocos"]}, ed.get("antigo", ""))
        except Exception as e:  # noqa: BLE001
            ed["erro"] = f"Não consegui salvar: {str(e)[:60]}"
            self.update()
            return
        self._rot_fechar()

    def _rot_rodar(self, nome) -> None:
        import threading
        threading.Thread(target=lambda: _jv().rotina_executar(nome), daemon=True).start()

    def _rot_apagar(self, nome) -> None:
        try:
            _jv().rotina_apagar(nome)
        except Exception:  # noqa: BLE001
            pass
        self._rot_cache = None
        self.update()

    def _rotulo_mono(self, p, x, y, txt) -> None:
        self._texto(p, QRectF(x, y, 300, 16), txt, 0, MUSGO, fonte=_fm(10, 500, "mono", 0.9))

    def _botao(self, p, r, txt, fn, forte=True) -> None:
        p.setPen(Qt.NoPen if forte else QPen(LINHA, 1))
        p.setBrush(QColor(LIMA) if forte else (QColor("#EEF3E6") if self._sob(r) else QColor("#FFFFFF")))
        if forte and self._sob(r):
            p.setBrush(QColor(LIMA_FORTE))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), r.height() / 2, r.height() / 2)
        self._texto(p, r, txt, 9, BRANCO, QFont.DemiBold, Qt.AlignCenter)
        self.alvos.append((r, fn))

    _MODELOS_ROTINA = [
        ("☀", "Começar o dia", {"tipo": "voz", "frase": "bom dia"},
         [{"tipo": "resumo_dia"}, {"tipo": "clima"}, {"tipo": "agenda"}, {"tipo": "tarefas"}]),
        ("◔", "Modo foco", {"tipo": "voz", "frase": "modo foco"},
         [{"tipo": "musica", "consulta": "lofi"}, {"tipo": "foco", "min": "25"}]),
        ("☾", "Fim do expediente", {"tipo": "horario", "hora": "18:00", "dias": [0, 1, 2, 3, 4]},
         [{"tipo": "pausar"}, {"tipo": "tarefas"}, {"tipo": "falar", "texto": "Bom trabalho hoje. Hora de descansar."}]),
        ("⏻", "Ao ligar o PC", {"tipo": "ligar"}, [{"tipo": "clima"}, {"tipo": "agenda"}]),
    ]

    def _rot_modelo(self, nome, quando, blocos) -> None:
        self._rot_novo({"nome": nome, "quando": dict(quando), "blocos": [dict(b) for b in blocos]})
        self.rot_ed["antigo"] = ""                       # modelo: vira uma rotina nova ao salvar

    def _rot_menu(self, rt) -> None:
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QMenu, QMessageBox
        m = QMenu(self)
        a_rodar = m.addAction("Executar agora")
        a_editar = m.addAction("Editar")
        m.addSeparator()
        a_apagar = m.addAction("Apagar…")
        esc = m.exec(QCursor.pos())
        if esc is a_rodar:
            self._rot_rodar(rt["nome"])
        elif esc is a_editar:
            self._rot_novo(rt)
        elif esc is a_apagar:
            caixa = QMessageBox(self)
            caixa.setWindowTitle("Apagar rotina")
            caixa.setText(f"Apagar a rotina \"{rt['nome']}\"?")
            caixa.setInformativeText("Ela some deste PC e da sua conta. Não dá para desfazer.")
            sim = caixa.addButton("Apagar", QMessageBox.DestructiveRole)
            caixa.addButton("Cancelar", QMessageBox.RejectRole)
            caixa.exec()
            if caixa.clickedButton() is sim:
                self._rot_apagar(rt["nome"])
        self.update()

    def _rot_passos_vis(self, rt) -> list:
        """(icone, texto) de cada passo, para as etiquetas do cartao."""
        R = self._rm()
        out = []
        for b in rt.get("blocos") or []:
            if not isinstance(b, dict):
                continue
            c = R.info(b.get("tipo", ""))
            txt = R.rotulo(b)
            if b.get("tipo") == "whatsapp":
                txt = "WhatsApp para " + str(b.get("contato", "")).strip()
            elif b.get("tipo") == "falar":
                txt = "Falar"
            out.append(("@whatsapp" if b.get("tipo") == "whatsapp" else (c[2] if c else "✦"), txt))
        if not out:
            out = [("@whatsapp" if "whatsapp" in str(x).lower() else "✦", str(x)) for x in rt.get("passos") or [] if str(x).strip()]
        return out

    def _pg_rotinas(self, p, area, ac) -> None:
        """Rascunho aprovado em 21/12: cartoes em 2 colunas com o gatilho em texto e os passos em etiquetas;
        modelos prontos embaixo."""
        try:
            self._rm()
        except Exception as e:  # noqa: BLE001
            self._texto(p, area, f"Criador de rotinas indisponível: {str(e)[:80]}", 10, ERRO, alin=Qt.AlignCenter)
            return
        if self.rot_ed is not None:
            return self._pg_rotina_editor(p, area, ac)
        R = self._rm()
        self._cabecalho(p, QRectF(area.left(), area.top(), area.width() - 190, area.height()), "Rotinas",
                        "Um pedido seu, várias ações em sequência. Diga a frase ou deixe num horário.")
        self._botao(p, QRectF(area.right() - 170, area.top() + 4, 170, 40), "+  Nova rotina", lambda: self._rot_novo())
        lista = self._rotinas()
        y = area.top() + 66
        self._rotulo_secao(p, area.left(), y, "SUAS ROTINAS", len(lista))
        gap = 12.0
        cw = (area.width() - gap) / 2
        ch = 112.0
        modelos_h = 24 + 40 + 10
        grade = QRectF(area.left() - 4, y + 22, area.width() + 8, area.bottom() - y - 22 - modelos_h - 6)
        fi = QFont()
        fi.setFamilies(["Segoe UI Symbol", "Segoe UI Emoji", "Segoe UI"])
        if not lista:
            self._texto(p, grade, "Nenhuma rotina ainda. Comece por um modelo abaixo ou clique em \"Nova rotina\".", 0, CINZA,
                        alin=Qt.AlignCenter, fonte=_fm(13))
        else:
            linhas = (len(lista) + 1) // 2
            self.rolagem = max(0.0, min(self.rolagem, max(0.0, linhas * (ch + gap) - grade.height())))
            p.save()
            p.setClipRect(grade)
            n_alvos = len(self.alvos)
            for k, rt in enumerate(lista):
                r = QRectF(area.left() + (k % 2) * (cw + gap), grade.top() + 2 + (k // 2) * (ch + gap) - self.rolagem, cw, ch)
                if r.bottom() < grade.top() or r.top() > grade.bottom():
                    continue
                self._cartao(p, r, 16, forte=self._sob(r))
                q = (rt.get("quando") or {}).get("tipo") or "voz"
                ic = QRectF(r.left() + 16, r.top() + 16, 38, 38)
                if any(g == "@whatsapp" for g, _t in self._rot_passos_vis(rt)):
                    desenhar_tile_app(p, ic, "whatsapp")
                else:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor("#E7F5C2"))
                    p.drawRoundedRect(ic, 10, 10)
                    fi.setPixelSize(16)
                    self._texto(p, ic, {"voz": "🗣", "horario": "⏰", "ligar": "⏻"}.get(q, "🗣"), 0, QColor("#3C5214"),
                                alin=Qt.AlignCenter, elide=False, fonte=fi)
                larg = r.width() - 16 - 38 - 12 - 170
                self._texto(p, QRectF(ic.right() + 12, ic.top() - 1, larg, 20), rt["nome"], 0, BRANCO, fonte=_fm(15, 600))
                if q == "voz":
                    quando = "Diga " + R.quando_texto(rt).replace('"', "“", 1).rstrip('"') + "”"
                else:
                    quando = R.quando_texto(rt)
                self._texto(p, QRectF(ic.right() + 12, ic.top() + 20, larg, 18), quando, 0, CINZA, fonte=_fm(12))
                # botoes: executar (circulo), editar, mais
                cy = ic.center().y()
                br = QRectF(r.right() - 16 - 28, cy - 14, 28, 28)
                self._texto(p, br, "⋯", 0, CINZA2 if not self._sob(br) else BRANCO, alin=Qt.AlignCenter, elide=False, fonte=_fm(18, 600))
                self.alvos.append((br, lambda x=rt: self._rot_menu(x)))
                be = QRectF(br.left() - 6 - 66, cy - 16, 66, 32)
                self._botao(p, be, "Editar", lambda x=rt: self._rot_novo(x), forte=False)
                bx = QRectF(be.left() - 8 - 36, cy - 18, 36, 36)
                p.setPen(Qt.NoPen)
                p.setBrush(LIMA_FORTE if self._sob(bx) else LIMA)
                p.drawEllipse(bx)
                tri = QPainterPath()
                c = bx.center()
                tri.moveTo(c.x() - 4, c.y() - 6.5)
                tri.lineTo(c.x() + 7, c.y())
                tri.lineTo(c.x() - 4, c.y() + 6.5)
                tri.closeSubpath()
                p.setBrush(QColor("#141C13"))
                p.drawPath(tri)
                self.alvos.append((bx, lambda n=rt["nome"]: self._rot_rodar(n)))
                # passos em etiquetas
                x = r.left() + 16
                yp = r.bottom() - 16 - 26
                passos = self._rot_passos_vis(rt)
                fp = _fm(11.5)
                for n, (g, txt) in enumerate(passos):
                    w = min(QFontMetrics(fp).horizontalAdvance(txt) + 34, 200)
                    sobra = len(passos) - n
                    limite = r.right() - 16 - (40 if sobra > 1 else 0)
                    if x + w > limite and limite - x >= 90:
                        w = limite - x                       # cabe encurtando o texto
                    if x + w > limite:
                        self._texto(p, QRectF(x, yp, 40, 26), f"+{sobra}", 0, CINZA2, fonte=_fm(11.5, 600))
                        break
                    er = QRectF(x, yp, w, 26)
                    p.setPen(QPen(QColor("#E3E8DB"), 1))
                    p.setBrush(QColor("#FFFFFF"))
                    p.drawRoundedRect(er, 8, 8)
                    if g == "@whatsapp":
                        desenhar_tile_app(p, QRectF(er.left() + 6, er.center().y() - 8, 16, 16), "whatsapp")
                    else:
                        fi.setPixelSize(11)
                        self._texto(p, QRectF(er.left() + 6, er.top(), 18, er.height()), g, 0, VERDE, alin=Qt.AlignCenter,
                                    elide=False, fonte=fi)
                    self._texto(p, QRectF(er.left() + 25, er.top(), er.width() - 31, er.height()), txt, 0, TINTA2, fonte=fp)
                    x += w
                    if n < len(passos) - 1:
                        self._texto(p, QRectF(x, yp, 16, 26), "→", 0, QColor("#A7B39E"), alin=Qt.AlignCenter, elide=False,
                                    fonte=_fm(11))
                        x += 16
            p.restore()
            self.alvos[n_alvos:] = [a for a in self.alvos[n_alvos:] if grade.contains(a[0].center())]
        # modelos prontos
        ym = area.bottom() - modelos_h + 4
        self._rotulo_secao(p, area.left(), ym, "COMECE POR UM MODELO")
        x = area.left()
        fm = _fm(13, 500)
        for g, nome, quando, blocos in self._MODELOS_ROTINA:
            w = QFontMetrics(fm).horizontalAdvance(nome) + 50
            mr = QRectF(x, ym + 24, w, 40)
            p.setPen(QPen(QColor("#B9C7AC"), 1, Qt.DashLine))
            p.setBrush(QColor("#F3FBDC") if self._sob(mr) else FUNDO)
            p.drawRoundedRect(mr.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
            fi.setPixelSize(14)
            self._texto(p, QRectF(mr.left() + 10, mr.top(), 22, mr.height()), g, 0, VERDE, alin=Qt.AlignCenter, elide=False, fonte=fi)
            self._texto(p, QRectF(mr.left() + 36, mr.top(), w - 40, mr.height()), nome, 0, BRANCO, fonte=fm)
            self.alvos.append((mr, lambda n=nome, q=quando, b=blocos: self._rot_modelo(n, q, b)))
            x += w + 10

    def _pg_rotina_editor(self, p, area, ac) -> None:
        R = self._rm()
        ed = self.rot_ed
        self._texto(p, QRectF(area.left(), area.top(), 400, 30), "Editar rotina" if ed.get("antigo") else "Nova rotina", 16, BRANCO, QFont.Bold)
        self._botao(p, QRectF(area.right() - 150, area.top() + 2, 150, 36), "Salvar rotina", self._rot_salvar)
        self._botao(p, QRectF(area.right() - 262, area.top() + 2, 102, 36), "Cancelar", self._rot_fechar, forte=False)
        if ed.get("erro"):
            self._texto(p, QRectF(area.left(), area.top() + 32, area.width() - 280, 18), ed["erro"], 9, ERRO, QFont.DemiBold)
        y0 = area.top() + 58
        esq = QRectF(area.left(), y0, 330, area.bottom() - y0)
        # NOME
        c1 = QRectF(esq.left(), esq.top(), esq.width(), 84)
        self._cartao(p, c1, 14)
        self._rotulo_mono(p, c1.left() + 16, c1.top() + 12, "NOME")
        self.rot_nome.setGeometry(int(c1.left() + 16), int(c1.top() + 36), int(c1.width() - 32), 34)
        # QUANDO
        c2 = QRectF(esq.left(), c1.bottom() + 12, esq.width(), esq.bottom() - c1.bottom() - 12)
        self._cartao(p, c2, 14)
        self._rotulo_mono(p, c2.left() + 16, c2.top() + 12, "QUANDO")
        q = ed["quando"]
        tipo = q.get("tipo") or "voz"
        opcoes = (("voz", "🗣", "Quando eu disser uma frase"), ("horario", "⏰", "Num horário"), ("ligar", "⏻", "Ao ligar o PC"))
        fi = QFont()
        fi.setFamilies(["Segoe UI Symbol", "Segoe UI Emoji", "Segoe UI"])
        fi.setPixelSize(14)
        y = c2.top() + 38
        for chave, ic, rot in opcoes:
            r = QRectF(c2.left() + 14, y, c2.width() - 28, 40)
            on = chave == tipo
            p.setPen(QPen(QColor(LIMA_FORTE) if on else LINHA, 1.5 if on else 1))
            p.setBrush(QColor(198, 250, 51, 70) if on else (QColor("#EEF3E6") if self._sob(r) else QColor("#FFFFFF")))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
            self._texto(p, QRectF(r.left() + 10, r.top(), 22, r.height()), ic, 0, BRANCO, alin=Qt.AlignCenter, elide=False, fonte=fi)
            self._texto(p, QRectF(r.left() + 40, r.top(), r.width() - 70, r.height()), rot, 9.5, BRANCO, QFont.DemiBold if on else QFont.Normal)
            cc = QPointF(r.right() - 18, r.center().y())     # bolinha de radio
            p.setPen(QPen(QColor(MUSGO) if on else QColor("#B9C7AC"), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(cc, 7, 7)
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(MUSGO))
                p.drawEllipse(cc, 3.5, 3.5)
            self.alvos.append((r, lambda c=chave: self._rot_quando(c)))
            y += 46
        y += 8
        x = c2.left() + 16
        lw = c2.width() - 32
        if tipo == "voz":
            self._texto(p, QRectF(x, y, 60, 34), "Jarvis,", 10, BRANCO, QFont.DemiBold)
            self.rot_frase.setGeometry(int(x + 56), int(y), int(lw - 56), 34)
            dica = self.rot_frase.text().strip() or "…"
            self._texto(p, QRectF(x, y + 42, lw, 34), f"Diga \"Jarvis, {dica}\" e a rotina roda. Em branco, vale \"Jarvis, rotina {self.rot_nome.text().strip() or 'nome'}\".",
                        8.5, CINZA, alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
        elif tipo == "horario":
            self._texto(p, QRectF(x, y, 60, 34), "Às", 10, BRANCO, QFont.DemiBold)
            self.rot_hora.setGeometry(int(x + 30), int(y), 84, 34)
            y += 46
            dias = set(q.get("dias") or [])
            dx = x
            for i, nd in enumerate(R.DIAS):
                r = QRectF(dx, y, 38, 30)
                on = i in dias
                p.setPen(QPen(QColor(LIMA_FORTE) if on else LINHA, 1))
                p.setBrush(QColor(198, 250, 51, 120) if on else QColor("#FFFFFF"))
                p.drawRoundedRect(r, 8, 8)
                self._texto(p, r, nd, 8, BRANCO if on else CINZA, QFont.DemiBold, Qt.AlignCenter)
                self.alvos.append((r, lambda d=i: self._rot_dia(d)))
                dx += 42
            y += 38
            self._chips(p, x, y, [("Todo dia", tuple(range(7))), ("Seg a Sex", (0, 1, 2, 3, 4)), ("Fim de semana", (5, 6))],
                        lambda v: sorted(dias) == list(v), self._rot_dias, lw, ac)
        else:
            self._texto(p, QRectF(x, y, lw, 52), "Roda uma vez por dia, quando o Jarvis abre junto com o PC (uns 40 segundos depois).",
                        8.5, CINZA, alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
        # O JARVIS VAI
        dir_ = QRectF(esq.right() + 16, y0, area.right() - esq.right() - 16, area.bottom() - y0)
        self._cartao(p, dir_, 14)
        self._rotulo_mono(p, dir_.left() + 16, dir_.top() + 12, "O JARVIS VAI")
        corpo = QRectF(dir_.left() + 14, dir_.top() + 38, dir_.width() - 28, dir_.height() - 50)
        if ed.get("novo"):
            return self._rot_form_bloco(p, corpo)
        if ed.get("escolher"):
            return self._rot_grade_blocos(p, corpo, fi)
        blocos = ed["blocos"]
        p.save()
        p.setClipRect(corpo)
        lh = 44.0
        total = len(blocos) * (lh + 6) + 50
        self.rolagem = max(0.0, min(self.rolagem, max(0.0, total - corpo.height())))
        yy = corpo.top() - self.rolagem
        if not blocos:
            self._texto(p, QRectF(corpo.left(), yy, corpo.width(), 40), "Nenhuma ação ainda. Adicione a primeira abaixo.", 9, CINZA)
            yy += 46
        for i, b in enumerate(blocos):
            r = QRectF(corpo.left(), yy, corpo.width(), lh)
            c = R.info(b.get("tipo", "")) or ("", "", "•", [])
            p.setPen(QPen(LINHA, 1))
            p.setBrush(QColor("#EEF3E6") if self._sob(r) else QColor("#FFFFFF"))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
            self._texto(p, QRectF(r.left() + 10, r.top(), 20, lh), str(i + 1), 0, MUSGO, alin=Qt.AlignCenter, fonte=_fm(11, 500, "mono"))
            self._texto(p, QRectF(r.left() + 32, r.top(), 22, lh), c[2], 0, BRANCO, alin=Qt.AlignCenter, elide=False, fonte=fi)
            self._texto(p, QRectF(r.left() + 60, r.top(), r.width() - 140, lh), R.rotulo(b), 9.5, BRANCO)
            if c[3]:
                self.alvos.append((r.intersected(corpo), lambda k=i: self._rot_bloco_editar(k)))
            for j, (txt, fn) in enumerate((("↑", lambda k=i: self._rot_bloco_subir(k)), ("✕", lambda k=i: self._rot_bloco_tirar(k)))):
                br = QRectF(r.right() - 70 + j * 34, r.center().y() - 13, 26, 26)
                if i == 0 and txt == "↑":
                    continue
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(20, 28, 19, 22) if self._sob(br) else QColor(20, 28, 19, 8))
                p.drawEllipse(br)
                self._texto(p, br, txt, 9, CINZA, QFont.DemiBold, Qt.AlignCenter)
                self.alvos.append((br.intersected(corpo), fn))
            yy += lh + 6
        ra = QRectF(corpo.left(), yy + 2, corpo.width(), 40)
        pen = QPen(QColor(MUSGO) if self._sob(ra) else QColor("#9FB08F"), 1.2)
        pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(198, 250, 51, 40) if self._sob(ra) else Qt.NoBrush)
        p.drawRoundedRect(ra.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        self._texto(p, ra, "+  Adicionar ação", 9.5, MUSGO, QFont.DemiBold, Qt.AlignCenter)
        self.alvos.append((ra.intersected(corpo), lambda: self._rot_escolher(True)))
        p.restore()

    def _rot_grade_blocos(self, p, corpo, fi) -> None:
        R = self._rm()
        self._texto(p, QRectF(corpo.left(), corpo.top() - 2, corpo.width() - 90, 22), "Escolha uma ação", 10, BRANCO, QFont.DemiBold)
        self._botao(p, QRectF(corpo.right() - 84, corpo.top() - 4, 84, 26), "Voltar", lambda: self._rot_escolher(False), forte=False)
        cols = 3
        gw = (corpo.width() - (cols - 1) * 8) / cols
        gh = 44.0
        for i, (tipo, rot, ic, _campos) in enumerate(R.CATALOGO):
            r = QRectF(corpo.left() + (i % cols) * (gw + 8), corpo.top() + 30 + (i // cols) * (gh + 8), gw, gh)
            p.setPen(QPen(QColor(LIMA_FORTE) if self._sob(r) else LINHA, 1))
            p.setBrush(QColor(198, 250, 51, 60) if self._sob(r) else QColor("#FFFFFF"))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
            self._texto(p, QRectF(r.left() + 8, r.top(), 22, gh), ic, 0, BRANCO, alin=Qt.AlignCenter, elide=False, fonte=fi)
            self._texto(p, QRectF(r.left() + 34, r.top(), r.width() - 40, gh), rot, 8.8, BRANCO, QFont.DemiBold)
            self.alvos.append((r, lambda t=tipo: self._rot_tile(t)))

    def _rot_form_bloco(self, p, corpo) -> None:
        R = self._rm()
        novo = self.rot_ed["novo"]
        c = R.info(novo["tipo"])
        self._texto(p, QRectF(corpo.left(), corpo.top() - 2, corpo.width(), 22), c[1], 11, BRANCO, QFont.DemiBold)
        y = corpo.top() + 30
        for w, campo in zip((self.rot_a, self.rot_b), c[3]):
            w.setGeometry(int(corpo.left()), int(y), int(corpo.width()), 36)
            y += 46
        if novo["tipo"] == "whatsapp":
            self._texto(p, QRectF(corpo.left(), y, corpo.width(), 36),
                        "Por segurança, o Jarvis mostra a mensagem na ilha e só envia depois do seu \"sim\", mesmo quando a rotina roda sozinha.",
                        8.5, CINZA, alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
            y += 44
        self._botao(p, QRectF(corpo.left(), y + 4, 150, 36), "Salvar ação" if novo.get("idx") is not None else "Adicionar", self._rot_bloco_ok)
        self._botao(p, QRectF(corpo.left() + 160, y + 4, 100, 36), "Voltar", lambda: self._rot_escolher(novo.get("idx") is None), forte=False)

    # --- Comportamento
    # --- pecas comuns das paginas novas (rascunhos aprovados em 21/12)
    def _cabecalho(self, p, area, titulo, sub) -> None:
        self._texto(p, QRectF(area.left(), area.top() - 4, area.width(), 36), titulo, 0, BRANCO, fonte=_fm(28, 700, "grotesk", -0.6))
        self._texto(p, QRectF(area.left(), area.top() + 34, area.width(), 18), sub, 0, CINZA, fonte=_fm(13))

    def _rotulo_secao(self, p, x, y, txt, n=None, w=400) -> None:
        f = _fm(10.5, 500, "mono", 1.1)
        self._texto(p, QRectF(x, y, w, 16), txt, 0, MUSGO, fonte=f)
        if n is not None:
            wt = QFontMetrics(f).horizontalAdvance(txt)
            fs = _fm(10.5, 500, "mono")
            rb = QRectF(x + wt + 8, y - 1, QFontMetrics(fs).horizontalAdvance(str(n)) + 14, 17)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#E7F5C2"))
            p.drawRoundedRect(rb, 8, 8)
            self._texto(p, rb, str(n), 0, QColor("#3C5214"), alin=Qt.AlignCenter, elide=False, fonte=fs)

    def _chave(self, p, cx_dir, cy, on) -> QRectF:
        tr = QRectF(cx_dir - 38, cy - 11, 38, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(VERDE if on else LINHA)
        p.drawRoundedRect(tr, 11, 11)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(tr.right() - 11 if on else tr.left() + 11, cy), 8, 8)
        return tr

    def _segmentos(self, p, x_dir, cy, ops, ativo, fn) -> float:
        """Controle segmentado (fundo cinza, opcao marcada em branco). Devolve a largura."""
        f = _fm(12, 600)
        fm = QFontMetrics(f)
        ws = [fm.horizontalAdvance(r) + 24 for r, _v in ops]
        w = sum(ws) + 6 + 2 * (len(ops) - 1)
        caixa = QRectF(x_dir - w, cy - 15, w, 30)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#EEF1EA"))
        p.drawRoundedRect(caixa, 10, 10)
        x = caixa.left() + 3
        for (rot, v), wi in zip(ops, ws):
            r = QRectF(x, caixa.top() + 3, wi, 24)
            on = ativo(v)
            if on:
                p.setPen(QPen(QColor(20, 28, 19, 18), 1))
                p.setBrush(QColor("#FFFFFF"))
                p.drawRoundedRect(r, 8, 8)
            self._texto(p, r, rot, 0, BRANCO if on else CINZA, alin=Qt.AlignCenter, elide=False, fonte=f)
            self.alvos.append((r, lambda vv=v: (fn(vv), self.update())))
            x += wi + 2
        return w

    def _grupo(self, p, r, icone, titulo) -> float:
        self._cartao(p, r, 16)
        ic = QRectF(r.left() + 18, r.top() + 15, 30, 30)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E7F5C2"))
        p.drawRoundedRect(ic, 9, 9)
        fi = QFont()
        fi.setFamilies(["Segoe UI Symbol", "Segoe UI Emoji", "Segoe UI"])
        fi.setPixelSize(14)
        self._texto(p, ic, icone, 0, QColor("#3C5214"), alin=Qt.AlignCenter, elide=False, fonte=fi)
        self._texto(p, QRectF(ic.right() + 10, ic.top(), r.width() - 80, 30), titulo, 0, BRANCO, fonte=_fm(16, 700, "grotesk"))
        return ic.bottom() + 8

    def _linha_ajuste(self, p, r, y, titulo, desc, alt=58, reserva=60) -> QRectF:
        """Uma linha dentro de um grupo: divisor, titulo e explicacao. Devolve o retangulo da linha."""
        p.setPen(QPen(QColor("#E6EBDF"), 1))
        p.drawLine(QPointF(r.left() + 18, y), QPointF(r.right() - 18, y))
        lr = QRectF(r.left() + 18, y, r.width() - 36, alt)
        larg = lr.width() - reserva
        self._texto(p, QRectF(lr.left(), y + 10, larg, 18), titulo, 0, BRANCO, fonte=_fm(13, 600))
        self._texto(p, QRectF(lr.left(), y + 29, larg, 30), desc, 0, CINZA, fonte=_fm(12),
                    alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
        return lr

    # --- cartoes no alto da pagina: microfone (Voz) e cidade (Comportamento)
    def _cartao_topo(self, p, area, rotulo, valor, sub="") -> QRectF:
        w = (area.width() - 14) / 2
        r = QRectF(area.right() - w, area.top() - 12, w, 64)
        self._cartao(p, r, 14)
        self._rotulo_secao(p, r.left() + 16, r.top() + 11, rotulo, w=120)
        self._texto(p, QRectF(r.left() + 16, r.top() + 31, r.width() - 32 - 100, 20), valor, 0, BRANCO, fonte=_fm(13, 600))
        if sub:
            x = r.left() + 16 + QFontMetrics(_fm(10.5, 500, "mono", 1.1)).horizontalAdvance(rotulo) + 10
            self._texto(p, QRectF(x, r.top() + 10, r.right() - 116 - x, 18), sub, 0, CINZA2, fonte=_fm(11))
        return r

    def _mic_lista(self) -> list:
        """Microfones ligados; pede de novo ao Windows a cada 5 s, fora da tela para nao travar."""
        if time.time() - self._mics[0] > 5:
            self._mics[0] = time.time()

            def run():
                self._mics[1] = _jv().microfones_nomes()
            threading.Thread(target=run, daemon=True).start()
        return self._mics[1] or []

    def _cartao_mic(self, p, area) -> None:
        jv = _jv()
        lista = self._mic_lista()
        escolhido = str(_cfg().get("microfone", "") or "")
        padrao = next((m["nome"] for m in lista if m["padrao"]), "")
        if escolhido:
            nome = escolhido
        elif padrao:
            nome = padrao
        else:
            nome = "Procurando..." if self._mics[1] is None else "Nenhum microfone ligado"
        sit = {"preparando": "preparando a escuta…", "sem": "não abriu, tentando de novo", "mudo": "mudo",
               "quieto": "não está chegando som", "ouvindo": "fale: as barras mexem"}[jv.mic_situacao()]
        if escolhido and lista and not any(jv._nome_mic(escolhido) in jv._nome_mic(m["nome"]) for m in lista):
            sit = "desligado, uso o padrão"
        r = self._cartao_topo(p, area, "MICROFONE", nome, sit)
        nivel = float(jv.NIVEL_MIC[0]) if sit.startswith("fale") else 0.0
        self._r_mic = r
        bx = r.right() - 16 - 78
        p.setPen(Qt.NoPen)
        for k in range(12):
            p.setBrush(VERDE if nivel * 12 > k else LINHA)
            p.drawRoundedRect(QRectF(bx + k * 6.6, r.top() + 10, 4, 8), 1.5, 1.5)
        self._botao(p, QRectF(r.right() - 16 - 78, r.top() + 27, 78, 27), "Trocar", self._mic_menu, forte=False)

    def _mic_menu(self) -> None:
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QMenu
        lista = self._mics[1] or []
        atual = str(_cfg().get("microfone", "") or "")
        padrao = next((m["nome"] for m in lista if m["padrao"]), "")
        m = QMenu(self)
        opcoes = [("Padrão do Windows" + (f" ({padrao})" if padrao else ""), "")] + [(d["nome"], d["nome"]) for d in lista]
        for rot, nome in opcoes:
            a = m.addAction(rot.replace("&", "&&"))
            a.setCheckable(True)
            a.setChecked(nome == atual)
            a.triggered.connect(lambda _c=False, n=nome: (_jv().definir_microfone(n), self.update()))
        m.exec(QCursor.pos())

    def _cartao_cidade(self, p, area, cfg) -> None:
        local = cfg.get("cidade_local") if isinstance(cfg.get("cidade_local"), dict) else {}
        cidade = str(cfg.get("cidade") or "")
        if cidade and local.get("name") == cidade and local.get("admin1") and local["admin1"] != cidade:
            cidade += f", {local['admin1']}"
        editando = self.cidade_ed.isVisible()
        r = self._cartao_topo(p, area, "SUA CIDADE", "" if editando else cidade or "Ainda não informada",
                              "" if editando else self._cidade_txt or "para o clima e a previsão")
        bt = QRectF(r.right() - 16 - 78, r.top() + 27, 78, 27)
        if editando:
            self._r_cidade = r
            self.cidade_ed.setGeometry(int(r.left() + 12), int(r.top() + 27), int(bt.left() - r.left() - 22), 27)
            self._botao(p, bt, "Cancelar", self._cidade_fechar, forte=False)
        else:
            self._botao(p, bt, "Mudar" if cidade else "Informar", self._cidade_editar, forte=False)

    def _lista_cidades(self, p) -> None:
        """A lista que abre embaixo do campo: por cima do resto da pagina, um clique salva."""
        if not self.cidade_ed.isVisible() or not self.cidade_ed.text().strip():
            return
        r, itens = self._r_cidade, self._cidade_sug
        alt = 38.0
        caixa = QRectF(r.left(), r.bottom() + 6, r.width(), 12 + alt * max(1, len(itens)))
        for k in range(6, 0, -1):                   # sombra leve
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 28, 19, 7))
            p.drawRoundedRect(caixa.adjusted(-k, -k + 3, k, k + 3), 14 + k, 14 + k)
        p.setPen(QPen(LINHA, 1))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(caixa, 14, 14)
        self.alvos.append((caixa.adjusted(0, -6, 0, 0), lambda: None))     # clique na lista nao vaza para os botoes de baixo
        if not itens:
            aviso = self._cidade_txt or "Não é do Brasil? Aperte Enter para procurar"
            self._texto(p, caixa.adjusted(18, 0, -18, 0), aviso, 0, CINZA, fonte=_fm(12.5), alin=Qt.AlignLeft | Qt.AlignVCenter)
            return
        for k, c in enumerate(itens):
            lr = QRectF(caixa.left() + 6, caixa.top() + 6 + k * alt, caixa.width() - 12, alt)
            if self._sob(lr) or k == self._cidade_pos:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#EEF7D8") if k == self._cidade_pos else QColor("#F6F8F3"))
                p.drawRoundedRect(lr, 10, 10)
            f = _fm(13.5, 600)
            self._texto(p, QRectF(lr.left() + 12, lr.top(), lr.width() - 24, alt), c["name"], 0, BRANCO, fonte=f,
                        alin=Qt.AlignLeft | Qt.AlignVCenter)
            x = lr.left() + 12 + QFontMetrics(f).horizontalAdvance(c["name"]) + 10
            if x < lr.right() - 60:
                self._texto(p, QRectF(x, lr.top(), lr.right() - 12 - x, alt), c["admin1"], 0, CINZA, fonte=_fm(12.5),
                            alin=Qt.AlignLeft | Qt.AlignVCenter)
            self.alvos.append((lr, lambda cc=c: self._cidade_escolher(cc)))

    def _cidade_digitou(self, texto) -> None:
        import jarvis_cidades
        self._cidade_txt = ""
        self._cidade_sug = jarvis_cidades.buscar(texto)
        self._cidade_pos = 0
        self.update()

    def _cidade_seta(self, d) -> None:
        if self._cidade_sug:
            self._cidade_pos = (self._cidade_pos + d) % len(self._cidade_sug)
            self.update()

    def _cidade_escolher(self, c) -> None:
        _jv().definir_cidade("", mostrar=False, lugar=c)
        self._cidade_fechar()
        self._cidade_txt = "✓ salva"
        self.update()

    def _cidade_editar(self) -> None:
        self._cidade_txt = ""
        self._cidade_sug = []
        self.cidade_ed.setText("")
        self.cidade_ed.show()
        self.cidade_ed.setFocus()
        self.update()

    def _cidade_fechar(self) -> None:
        self.cidade_ed.hide()
        self._cidade_txt = ""
        self.update()

    def _cidade_salvar(self) -> None:
        """Enter: a cidade marcada na lista; se nao ha nenhuma do Brasil, procura no resto do mundo."""
        texto = self.cidade_ed.text().strip()
        if not texto:
            self._cidade_fechar()
            return
        if self._cidade_sug:
            self._cidade_escolher(self._cidade_sug[self._cidade_pos])
            return
        self._cidade_txt = "Procurando…"
        self.update()

        def run():
            self._cidade_res = _jv().definir_cidade(texto, mostrar=False)
        self._cidade_res = None
        threading.Thread(target=run, daemon=True).start()
        QTimer.singleShot(150, self._cidade_ver)

    def _cidade_ver(self) -> None:
        if self._cidade_res is None:
            QTimer.singleShot(150, self._cidade_ver)
            return
        ok, fala = self._cidade_res
        if ok:
            self.cidade_ed.hide()
            self._cidade_txt = "✓ salva"
        else:
            self._cidade_txt = ("Não encontrei essa cidade. Confira o nome" if "ncontrei" in fala
                                else "Sem internet para procurar fora do Brasil")
        self.update()

    def _pg_usarpc(self, p, area) -> None:
        """Usar o PC (desenho aprovado em 31/12): por enquanto so os pedidos diretos, sem IA."""
        self._cabecalho(p, area, "Usar o PC", "O Jarvis clica e escreve no programa aberto, só quando você pede.")
        cfg, g = _cfg(), 14.0
        cw, y0 = (area.width() - g) / 2, area.top() + 70
        r = QRectF(area.left(), y0, cw, 192)
        y = self._grupo(p, r, "◉", "O que ele pode fazer")
        for tit, desc, chave, padrao in (("Clicar e escrever quando eu pedir", "“Clica em Salvar”, “escreve Maria no Nome”", "usar_pc", True),
                                         ("Só mostrar, sem clicar", "Aponta onde clicaria, para você conferir", "usar_pc_mostrar", False)):
            on = bool(cfg.get(chave, padrao))
            lr = self._linha_ajuste(p, r, y, tit, desc, 58)
            self._chave(p, lr.right(), lr.center().y(), on)
            self.alvos.append((lr, lambda c=chave, v=on: (_salvar(c, not v), self.update())))
            y += 58
        r2 = QRectF(area.left() + cw + g, y0, cw, 240)
        y = self._grupo(p, r2, "✦", "Sempre vale")
        for tit, desc in (("Enviar, apagar e comprar", "Só com o seu ok, a cada vez"), ("Senhas", "Ele não lê nem preenche"),
                          ("Parar na hora", "Esc duas vezes ou “Jarvis, para”")):
            self._linha_ajuste(p, r2, y, tit, desc, 52)
            y += 52

    def _pg_comportamento(self, p, area, ac) -> None:
        """Rascunho aprovado em 21/12: 4 grupos (Personalidade, Ilha na tela, Desempenho, Ditado e alarmes)."""
        self._cabecalho(p, area, "Comportamento", "Como o Jarvis age e fala. Tudo vale na hora.")
        cfg = _cfg()
        self._cartao_cidade(p, area, cfg)
        il = self.ilha

        def lig(chave, padrao=True):
            v = cfg.get(chave, padrao)
            return v is not False and bool(v)

        def linha_chave(r, y, titulo, desc, on, fn, alt=58):
            lr = self._linha_ajuste(p, r, y, titulo, desc, alt)
            self._chave(p, lr.right(), lr.center().y(), on)
            self.alvos.append((lr, lambda: (fn(not on), self.update())))
            return y + alt

        def linha_seg(r, y, titulo, desc, ops, ativo, fn, alt=58):
            fm = QFontMetrics(_fm(12, 600))
            ws = sum(fm.horizontalAdvance(o[0]) + 26 for o in ops) + 6
            lr = self._linha_ajuste(p, r, y, titulo, desc, alt, ws + 14)
            self._segmentos(p, lr.right(), lr.center().y(), ops, ativo, fn)
            return y + alt

        gap = 14.0
        cw = (area.width() - gap) / 2
        x1, x2 = area.left(), area.left() + cw + gap
        y0 = area.top() + 70
        # Personalidade
        nivel = str(cfg.get("sarcasmo", "leve")).lower()
        tom = str(cfg.get("tom", "amigo")).lower()
        tom = tom if tom in ("formal", "sarcastico") else "amigo"
        r = QRectF(x1, y0, cw, 258)
        y = self._grupo(p, r, "✦", "Personalidade")
        self._texto(p, QRectF(r.left() + 18, y, 200, 18), "Jeito de falar", 0, CINZA, fonte=_fm(12))
        jeitos = [("Amigo", "amigo", "“Pronto! Abri o Chrome pra você.”"),
                  ("Sarcástico", "sarcastico", "“Abri o Chrome. De nada, como sempre.”"),
                  ("Formal", "formal", "“O Chrome foi aberto, senhor.”")]
        jw = (r.width() - 36 - 16) / 3
        for n, (nome, val, frase) in enumerate(jeitos):
            jr = QRectF(r.left() + 18 + n * (jw + 8), y + 24, jw, 92)
            on = tom == val
            p.setPen(QPen(QColor("#9CCB2A") if on else LINHA, 1.5 if on else 1))
            p.setBrush(QColor("#F3FBDC") if on else QColor("#FFFFFF"))
            p.drawRoundedRect(jr.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
            self._texto(p, QRectF(jr.left() + 12, jr.top() + 10, jw - 40, 18), nome, 0, BRANCO, fonte=_fm(13, 600))
            c = QPointF(jr.right() - 18, jr.top() + 19)
            if on:
                p.setPen(QPen(VERDE, 4))
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(c, 5.5, 5.5)
            else:
                p.setPen(QPen(QColor("#B9C7AC"), 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, 6.5, 6.5)
            fit = _fm(11)
            fit.setItalic(True)
            self._texto(p, QRectF(jr.left() + 12, jr.top() + 34, jw - 22, 54), frase, 0, CINZA2, fonte=fit,
                        alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
            self.alvos.append((jr, lambda v=val: (il._set_tom(v), self.update())))
        linha_seg(r, y + 132, "Sarcasmo", "Quanto de ironia ele coloca nas respostas",
                  [("Nenhum", "nenhum"), ("Leve", "leve"), ("Médio", "medio")], lambda v: nivel == v, il._set_sarcasmo, 64)
        # Ilha na tela
        r2 = QRectF(x1, r.bottom() + gap, cw, 64 + 4 * 45 + 10)
        y = self._grupo(p, r2, "◐", "Ilha e tela")
        li = 45      # 4 linhas no mesmo espaco
        y = linha_chave(r2, y, "Recolher com janela maximizada", "Vira uma tirinha; só aparece quando você chama",
                        lig("ilha_tirinha"), lambda v: _salvar("ilha_tirinha", v), li)
        y = linha_chave(r2, y, "Esconder em tela cheia", "Some em jogos e vídeos em tela cheia",
                        lig("ilha_esconder_tela_cheia"), lambda v: _salvar("ilha_esconder_tela_cheia", v), li)
        y = linha_chave(r2, y, "Aparecer em prints e lives", "Desligue para a ilha não sair em gravações",
                        not bool(cfg.get("esconder_dos_prints", False)), lambda v: il._set_prints(not v), li)
        linha_chave(r2, y, "Colar sozinho depois de ler", "O texto lido da tela vai para onde você estava",
                    lig("ocr_colar"), lambda v: _salvar("ocr_colar", v), li)
        # Desempenho
        la = 52      # linhas um pouco mais baixas na coluna da direita: cabe o lembrete de agua
        r3 = QRectF(x2, y0, cw, 64 + 3 * la + 10)
        y = self._grupo(p, r3, "◉", "Desempenho")
        y = linha_chave(r3, y, "Avisar quando a RAM passar do limite", "E sugerir uma limpeza (sempre pede antes)",
                        lig("alertas_saude"), lambda v: _salvar("alertas_saude", v), la)
        y = linha_chave(r3, y, "Liberar o Gemma da memória", "Com Photoshop, Premiere e afins abertos",
                        lig("gemma_liberar_apps_pesados"), lambda v: _salvar("gemma_liberar_apps_pesados", v), la)
        linha_chave(r3, y, "Atualizar e reiniciar sozinho", "Baixa a versão nova quando você abre o Jarvis",
                    lig("atualizar_sozinho"), lambda v: _salvar("atualizar_sozinho", v), la)
        # Ditado, alarmes e agua
        r4 = QRectF(x2, r3.bottom() + gap, cw, 64 + 4 * la + 10)
        y = self._grupo(p, r4, "⏰", "Ditado, alarmes e água")
        y = linha_chave(r4, y, "Ditado (Ctrl + Win)", "Fale e o texto aparece em qualquer app",
                        cfg.get("ditado", True) is not False, il._set_ditado, la)
        y = linha_seg(r4, y, "Alarme de remédio", "Forte apita até você confirmar",
                      [("Simples", False), ("Forte", True)], lambda v: (cfg.get("alarme_remedio_max", True) is not False) == v,
                      lambda v: _salvar("alarme_remedio_max", v), la)
        y = linha_seg(r4, y, "Alarme urgente", "Na prioridade máxima",
                      [("Cartão", False), ("Tela toda", True)], lambda v: bool(cfg.get("alarme_tela_cheia", False)) == v,
                      lambda v: _salvar("alarme_tela_cheia", v), la)
        try:
            agua_min = int(float(cfg.get("agua_lembrete_min", 60) or 0))
        except (TypeError, ValueError):
            agua_min = 60
        linha_seg(r4, y, "Lembrete de água", "Das 8h às 22h",
                  [("Não", 0), ("30 min", 30), ("1 h", 60), ("2 h", 120)], lambda v: agua_min == v,
                  lambda v: _salvar("agua_lembrete_min", v), la)

    # --- Conexoes (antes em "Ajustes avancados" da ilha)
    _CONEXOES = [("gmail", "Gmail", "Ler, responder e enviar e-mails. Só envia com o seu OK"),
                 ("agenda", "Google Agenda", "Compromissos do dia e lembrete antes de cada um"),
                 ("spotify", "Spotify", "Música, volume, capa e letra"),
                 ("todoist", "Todoist", "Tarefas e lembretes: ver, criar e concluir"),
                 ("trello", "Trello", "Tarefas como cartões, com prazo e anexos"),
                 ("whatsapp", "WhatsApp", "Mandar mensagens sem abrir o WhatsApp (sempre pergunta antes)"),
                 ("obsidian", "Obsidian e notas", "Responder com o que você já anotou no seu cofre"),
                 ("monday", "Monday", "Boards e itens: criar tarefas da ata"),
                 ("celular", "Celular", "Falar com o Jarvis pelo celular"),
                 ("lume", "Lume (ponte)", "Sua assistente pessoal puxa tarefas, lembretes e atas e organiza")]

    def _conectado(self, tipo, cfg) -> bool:
        if tipo == "obsidian":
            return bool(str(cfg.get("obsidian_vault", "")).strip())
        if tipo == "celular":
            return False
        if tipo == "monday":
            return bool(cfg.get("monday_token"))
        if tipo == "lume":
            return bool(cfg.get("ponte_lume", False))
        try:
            import jarvis_conexoes
            return jarvis_conexoes.conectado(tipo, cfg)
        except Exception:  # noqa: BLE001
            return False

    def _conectar(self, tipo) -> None:
        if tipo == "celular":
            return
        if tipo == "lume":
            ligar = not bool(_cfg().get("ponte_lume", False))
            _salvar("ponte_lume", ligar)
            try:
                import jarvis_ponte
                jv = _jv()
                if jv is not None:
                    jarvis_ponte.AVISO_CB[0] = lambda tit, txt: jv._ui("resposta", f"{tit}|||{txt}|||Lume")
                jarvis_ponte.iniciar() if ligar else jarvis_ponte.parar()
            except Exception as e:  # noqa: BLE001
                print("ponte Lume falhou:", e)
            self.update()
            return
        if tipo == "monday":
            def ligar():
                try:
                    import jarvis_monday
                    print(jarvis_monday.conectar())
                except Exception as e:  # noqa: BLE001
                    print("monday falhou:", e)
                self.update()
            threading.Thread(target=ligar, daemon=True).start()
            return
        if tipo == "obsidian":
            from PySide6.QtWidgets import QFileDialog
            d = QFileDialog.getExistingDirectory(self, "Escolha a pasta do seu cofre do Obsidian",
                                                 str(_cfg().get("obsidian_vault", "")))
            if d:
                _salvar("obsidian_vault", d)
            self.update()
            return

        def abrir():
            try:
                import jarvis_conexoes
                jarvis_conexoes.dialogo(tipo, self, escuro=False)
            except Exception as e:  # noqa: BLE001
                print("conexao falhou:", e)
            try:
                _jl()._CFG["t"] = 0.0
            except Exception:  # noqa: BLE001
                pass
            self.update()
        QTimer.singleShot(0, abrir)

    def _desconectar(self, tipo, nome) -> None:
        """Sempre pergunta antes (regra 2 do projeto). Tira o acesso deste PC; a conta no app continua igual."""
        from PySide6.QtWidgets import QMessageBox
        caixa = QMessageBox(self)
        caixa.setWindowTitle("Desconectar")
        caixa.setText(f"Desconectar o {nome} deste Jarvis?")
        info = "O Jarvis para de usar esse app até você conectar de novo. Nada é apagado na sua conta."
        outro = {"gmail": "agenda", "agenda": "gmail"}.get(tipo)
        if outro and self._conectado(outro, _cfg()):
            info += " O Google Agenda continua conectado." if outro == "agenda" else " O Gmail continua conectado."
        caixa.setInformativeText(info)
        sim = caixa.addButton("Desconectar", QMessageBox.DestructiveRole)
        caixa.addButton("Cancelar", QMessageBox.RejectRole)
        caixa.exec()
        if caixa.clickedButton() is not sim:
            return

        def tirar(*chaves):
            cfg = _jv()._config()
            for k in chaves:
                cfg.pop(k, None)
            _jv()._salvar_config(cfg)

        try:
            if tipo in ("gmail", "agenda"):
                self._desconectar_google(tipo)
            elif tipo == "spotify":
                import os
                tirar("spotify_client_id")
                try:
                    os.remove(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".spotify_cache"))
                except OSError:
                    pass
            elif tipo == "todoist":
                tirar("todoist_token", "todoist_ics", "todoist_oauth", "todoist_refresh", "todoist_expira")
            elif tipo == "trello":
                tirar("trello_key", "trello_token")
            elif tipo == "monday":
                tirar("monday_token", "monday_refresh")
            elif tipo == "obsidian":
                tirar("obsidian_vault")
            elif tipo == "whatsapp":
                def zap():
                    try:
                        import jarvis_waha
                        jarvis_waha.desconectar()
                    except Exception as e:  # noqa: BLE001
                        print("whatsapp: desconectar falhou:", e)
                    QTimer.singleShot(0, self.update)
                threading.Thread(target=zap, daemon=True).start()
            try:
                _jl()._CFG["t"] = 0.0
            except Exception:  # noqa: BLE001
                pass
        except Exception as e:  # noqa: BLE001
            print("desconectar falhou:", e)
        self.update()

    def _desconectar_google(self, tipo) -> None:
        """Gmail e Agenda usam o mesmo acesso do Google: tira so o escolhido. O acesso inteiro sai quando o outro nao usa."""
        import jarvis_google
        cfg = _jv()._config()
        if tipo == "gmail":
            if cfg.get("gmail_via_google") and not jarvis_google.tem_agenda(cfg):
                jarvis_google.desconectar()
            _jv().gmail_desconectar()
            return
        if cfg.get("gmail_via_google"):
            cfg["google_escopos"] = str(cfg.get("google_escopos", "")).replace(jarvis_google.ESC_AGENDA, "").strip()
            cfg.pop("agenda_ics", None)
            _jv()._salvar_config(cfg)
            jarvis_google._CACHE_EV.update({"t": 0.0, "lista": []})
            return
        jarvis_google.desconectar()
        cfg = _jv()._config()
        cfg.pop("agenda_ics", None)
        _jv()._salvar_config(cfg)

    def _selo(self, p, x, y, ok, txt) -> None:
        f = _fm(11, 600)
        w = QFontMetrics(f).horizontalAdvance(txt) + (26 if ok else 16)
        r = QRectF(x, y, w, 20)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E7F5C2") if ok else QColor("#EEF1EA"))
        p.drawRoundedRect(r, 10, 10)
        if ok:
            p.setBrush(VERDE)
            p.drawEllipse(QPointF(r.left() + 11, r.center().y()), 3.5, 3.5)
        self._texto(p, r.adjusted(20 if ok else 8, 0, 0, 0), txt, 0, QColor("#3C5214") if ok else CINZA2, fonte=f, elide=False)

    def _cartao_conexao(self, p, r, tipo, nome, desc, ok, cfg) -> None:
        breve = tipo == "celular"
        if breve:
            pen = QPen(QColor("#C9D3BF"), 1, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(FUNDO)
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        else:
            self._cartao(p, r, 14, forte=self._sob(r))
        pad = 15.0
        tile = QRectF(r.left() + pad, r.top() + 14, 46, 46)
        desenhar_tile_app(p, tile, tipo)
        self._texto(p, QRectF(tile.right() + 12, tile.top() + 2, r.right() - tile.right() - 24, 22), nome, 0, BRANCO,
                    fonte=_fm(15.5, 600))
        estado = "Em breve" if breve else ("Conectado" if ok else "Não conectado")
        if tipo == "lume":      # ponte com a Lume: liga e desliga, nao tem login
            estado = "Ligada · só na sua rede" if ok else "Desligada"
        self._selo(p, tile.right() + 12, tile.top() + 26, ok, estado)
        if tipo in ("gmail", "agenda") and ok:      # mostra qual conta esta ligada
            conta = str(cfg.get("gmail_user" if tipo == "gmail" else "google_email") or "")
            desc = "Lê, responde e envia com o seu OK" if tipo == "gmail" else "Só leitura dos seus compromissos"
            if conta:
                desc = QFontMetrics(_fm(12.5)).elidedText(conta, Qt.ElideRight, int(r.width() - 2 * pad)) + "\n" + desc
        if tipo == "obsidian" and ok:
            desc = "Cofre: " + str(cfg.get("obsidian_vault"))
        self._texto(p, QRectF(r.left() + pad, tile.bottom() + 9, r.width() - 2 * pad, 36), desc, 0, CINZA, fonte=_fm(12.5),
                    alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
        yb = r.bottom() - 14 - 30
        if breve:
            self._texto(p, QRectF(r.left() + pad, yb, r.width() - 2 * pad, 30), "Chega numa próxima versão", 0, CINZA,
                        fonte=_fm(12.5))
        elif tipo == "lume":
            self._botao(p, QRectF(r.left() + pad, yb, r.width() - 2 * pad, 30), "Desligar" if ok else "Ligar",
                        lambda: self._conectar("lume"), forte=not ok)
        elif ok:
            rot = "Trocar pasta" if tipo == "obsidian" else "Reconectar"
            w = QFontMetrics(_fm(12.5, 600)).horizontalAdvance(rot) + 30
            self._botao(p, QRectF(r.left() + pad, yb, w, 30), rot, lambda t=tipo: self._conectar(t), forte=False)
            bd = QRectF(r.left() + pad + w + 6, yb, 100, 30)
            self._texto(p, bd.adjusted(8, 0, 0, 0), "Desconectar", 0,
                        QColor("#8F1C13") if self._sob(bd) else ERRO, fonte=_fm(12.5, 600))
            self.alvos.append((bd, lambda t=tipo, n=nome: self._desconectar(t, n)))
        else:
            self._botao(p, QRectF(r.left() + pad, yb, r.width() - 2 * pad, 30), "Conectar", lambda t=tipo: self._conectar(t))

    def _pg_conexoes(self, p, area, ac) -> None:
        """Rascunho aprovado em 21/12: grupos Conectadas / Disponiveis / Em breve, cartoes em 3 colunas, icone do app
        ocupando o quadrado, Reconectar + Desconectar (com confirmacao)."""
        self._texto(p, QRectF(area.left(), area.top() - 4, area.width(), 36), "Conexões", 0, BRANCO,
                    fonte=_fm(28, 700, "grotesk", -0.6))
        self._texto(p, QRectF(area.left(), area.top() + 34, area.width(), 18),
                    "Os apps que o Jarvis usa por você. As senhas e chaves ficam só neste PC.", 0, CINZA, fonte=_fm(13))
        cfg = _cfg()
        lig, disp, breve = [], [], []
        for tipo, nome, desc in self._CONEXOES:
            item = (tipo, nome, desc)
            if tipo == "celular":
                breve.append(item)
            elif self._conectado(tipo, cfg):
                lig.append(item)
            else:
                disp.append(item)
        gap, alt = 14.0, 150.0
        col_w = (area.width() - 2 * gap) / 3
        # rola quando nao cabe (roda do mouse); so o que esta visivel recebe clique
        vis = QRectF(area.left() - 4, area.top() + 60, area.width() + 8, area.bottom() - area.top() - 60)
        p.save()
        p.setClipRect(vis)
        n_alvos = len(self.alvos)
        y = area.top() + 66 - self.rolagem

        def rotulo(x, yy, txt, n=None):
            self._texto(p, QRectF(x, yy, 200, 16), txt, 0, MUSGO, fonte=_fm(10.5, 500, "mono", 1.1))
            if n is not None:
                wt = QFontMetrics(_fm(10.5, 500, "mono", 1.1)).horizontalAdvance(txt)
                rb = QRectF(x + wt + 8, yy - 1, 22, 17)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#E7F5C2"))
                p.drawRoundedRect(rb, 8, 8)
                self._texto(p, rb, str(n), 0, QColor("#3C5214"), alin=Qt.AlignCenter, fonte=_fm(10.5, 500, "mono"))

        def grade(itens, y0, col0=0):
            for n, (tipo, nome, desc) in enumerate(itens):
                col, lin = (col0 + n) % 3, (col0 + n) // 3
                r = QRectF(area.left() + col * (col_w + gap), y0 + lin * (alt + gap), col_w, alt)
                self._cartao_conexao(p, r, tipo, nome, desc, tipo != "celular" and self._conectado(tipo, cfg), cfg)
            return y0 + ((col0 + len(itens) + 2) // 3) * (alt + gap)

        if lig:
            rotulo(area.left(), y, "CONECTADAS", len(lig))
            y = grade(lig, y + 24) + 4
        if disp or breve:
            # disponiveis e "em breve" na mesma linha: o celular fica na ultima coluna, com o proprio rotulo
            if disp:
                rotulo(area.left(), y, "DISPONÍVEIS", len(disp))
            if breve:
                col_b = len(disp) % 3 if len(disp) % 3 else (0 if not disp else 3)
                if col_b == 3:
                    yb = grade(disp, y + 24)
                    rotulo(area.left(), yb, "EM BREVE")
                    grade(breve, yb + 24)
                else:
                    rotulo(area.left() + col_b * (col_w + gap), y, "EM BREVE")
                    grade(disp, y + 24)
                    grade(breve, y + 24 + (len(disp) // 3) * (alt + gap), col0=col_b)
            else:
                y = grade(disp, y + 24)
        p.restore()
        linhas_l = (len(lig) + 2) // 3
        linhas_d = (len(disp) + len(breve) + 2) // 3
        total = (24 + linhas_l * (alt + gap) + 4 if lig else 0) + (24 + linhas_d * (alt + gap) if (disp or breve) else 0)
        if breve and disp and len(disp) % 3 == 0:
            total += 24
        self.rolagem = max(0.0, min(self.rolagem, max(0.0, total - vis.height() + 10)))
        self.alvos[n_alvos:] = [a for a in self.alvos[n_alvos:] if vis.contains(a[0])]

    # --- Paginas da ilha: ordem e o que aparece
    def _pg_paginas(self, p, area, ac) -> None:
        """Rascunho aprovado em 21/12: previa da barra do painel, blocos em 3 colunas com chave liga/desliga,
        arrastar para mudar a ordem (Inicio fica fixo em primeiro)."""
        self._texto(p, QRectF(area.left(), area.top() - 4, area.width(), 36), "Páginas da ilha", 0, BRANCO,
                    fonte=_fm(28, 700, "grotesk", -0.6))
        self._texto(p, QRectF(area.left(), area.top() + 34, area.width(), 18),
                    "Arraste para mudar a ordem e use a chave para mostrar ou esconder. Vale na hora.", 0, CINZA, fonte=_fm(13))
        il, jl = self.ilha, _jl()
        self._tiles_pag = []
        try:
            itens = il._menu(todas=True)
            paginas = jl.PAGINAS
        except Exception:  # noqa: BLE001
            return
        ocultas = set(_cfg().get("menu_ocultas") or [])
        arr = getattr(self, "_arr_pag", None)
        if arr and arr.get("ativo"):
            itens = self._ordem_arrastando(itens, arr)
        visiveis = [it for it in itens if it[0] == 0 or paginas[it[0]][0] not in ocultas]
        rot_mono = _fm(10.5, 500, "mono", 1.1)
        # previa da barra do painel
        y = area.top() + 66
        self._texto(p, QRectF(area.left(), y, 300, 16), "PRÉVIA DO PAINEL", 0, MUSGO, fonte=rot_mono)
        passo = 34.0
        barra = QRectF(area.left(), y + 24, 24 + passo * len(visiveis) - 4, 46)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0B0D0A"))
        p.drawRoundedRect(barra, 18, 18)
        for n, (idx, _r) in enumerate(visiveis):
            c = QPointF(barra.left() + 12 + n * passo + 15, barra.center().y())
            if n == 0:
                p.setBrush(QColor("#2A3322"))
                p.drawRoundedRect(QRectF(c.x() - 15, c.y() - 15, 30, 30), 9, 9)
            try:
                jl.desenhar_icone(p, paginas[idx][0], c.x(), c.y(), 5.4, LIMA if n == 0 else QColor("#C9D1C2"))
            except Exception:  # noqa: BLE001
                pass
            p.setPen(Qt.NoPen)
        # titulo da grade
        y = barra.bottom() + 24
        self._texto(p, QRectF(area.left(), y, 300, 16), "PÁGINAS", 0, MUSGO, fonte=rot_mono)
        wt = QFontMetrics(rot_mono).horizontalAdvance("PÁGINAS")
        selo = f"{len(visiveis)} de {len(itens)} na ilha"
        fs = _fm(10.5, 500, "mono")
        rb = QRectF(area.left() + wt + 8, y - 1, QFontMetrics(fs).horizontalAdvance(selo) + 14, 17)
        p.setBrush(QColor("#E7F5C2"))
        p.drawRoundedRect(rb, 8, 8)
        self._texto(p, rb, selo, 0, QColor("#3C5214"), alin=Qt.AlignCenter, elide=False, fonte=fs)
        fr = _fm(12.5, 600)
        wr = QFontMetrics(fr).horizontalAdvance("Restaurar padrão")
        rr = QRectF(area.right() - wr, y - 3, wr, 22)
        self._texto(p, rr, "Restaurar padrão", 0, QColor("#3C5214") if self._sob(rr) else VERDE, fonte=fr, elide=False)
        self.alvos.append((rr, lambda: (il._menu_padrao(), self.update())))
        # blocos
        gap = 9.0
        cw = (area.width() - 2 * gap) / 3
        th = 46.0
        y0 = y + 26
        movel = arr.get("idx") if arr and arr.get("ativo") else None
        for n, (idx, rotulo) in enumerate(itens):
            r = QRectF(area.left() + (n % 3) * (cw + gap), y0 + (n // 3) * (th + gap), cw, th)
            vis = idx == 0 or paginas[idx][0] not in ocultas
            self._tiles_pag.append((r, idx))
            if idx == movel:
                p.setPen(QPen(QColor("#B9C7AC"), 1, Qt.DashLine))
                p.setBrush(QColor("#EEF3E6"))
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
                continue
            self._bloco_pagina(p, r, idx, rotulo, vis, jl, paginas, il)
        if movel is not None:
            r = QRectF(arr["pos"].x() - arr["dx"], arr["pos"].y() - arr["dy"], cw, th)
            rot = dict(itens).get(movel, "")
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 28, 19, 30))
            p.drawRoundedRect(r.translated(0, 4), 12, 12)
            self._bloco_pagina(p, r, movel, rot, movel == 0 or paginas[movel][0] not in ocultas, jl, paginas, None)

    def _bloco_pagina(self, p, r, idx, rotulo, vis, jl, paginas, il) -> None:
        p.save()
        if not vis:
            p.setOpacity(0.65)
        p.setPen(QPen(LINHA, 1, Qt.SolidLine if vis else Qt.DashLine))
        p.setBrush(CARTAO if vis else FUNDO)
        if vis and self._sob(r):
            p.setBrush(QColor("#EEF3E6"))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        # alca de arrastar (6 pontinhos)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#A7B39E"))
        for a in range(3):
            for b in range(2):
                p.drawEllipse(QPointF(r.left() + 13 + b * 4.5, r.center().y() - 5 + a * 5), 1.3, 1.3)
        ic = QRectF(r.left() + 28, r.center().y() - 13, 26, 26)
        p.setPen(QPen(QColor("#E3E8DB"), 1))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(ic, 8, 8)
        try:
            jl.desenhar_icone(p, paginas[idx][0], ic.center().x(), ic.center().y(), 4.6, TINTA2)
        except Exception:  # noqa: BLE001
            pass
        self._texto(p, QRectF(ic.right() + 10, r.top(), r.width() - 110, r.height()), rotulo, 0, BRANCO, fonte=_fm(13, 600))
        if idx == 0:
            self._texto(p, QRectF(r.right() - 50, r.top(), 38, r.height()), "fixa", 0, CINZA2, fonte=_fm(10.5),
                        alin=Qt.AlignRight | Qt.AlignVCenter)
        else:
            sw = QRectF(r.right() - 46, r.center().y() - 10, 34, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(VERDE if vis else LINHA)
            p.drawRoundedRect(sw, 10, 10)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(sw.right() - 10 if vis else sw.left() + 10, sw.center().y()), 8, 8)
            if il is not None:
                self.alvos.append((sw.adjusted(-6, -8, 6, 8), lambda i=idx: (il._menu_alternar(i), self.update())))
        p.restore()

    def _ordem_arrastando(self, itens, arr):
        """Ordem mostrada enquanto arrasta: o bloco ja aparece onde vai cair (Inicio sempre em primeiro)."""
        movel = next((it for it in itens if it[0] == arr["idx"]), None)
        tiles = getattr(self, "_tiles_base", None) or []
        if movel is None or not tiles:
            return itens
        resto = [it for it in itens if it[0] != arr["idx"]]
        pos = arr["pos"]
        melhor, dist = 1, 1e18
        for k, (r, _i) in enumerate(tiles):
            d = (r.center().x() - pos.x()) ** 2 + (r.center().y() - pos.y()) ** 2
            if d < dist:
                melhor, dist = k, d
        melhor = max(1, min(len(resto), melhor))
        arr["alvo"] = melhor
        return resto[:melhor] + [movel] + resto[melhor:]

    def _pag_press(self, pos) -> bool:
        if self.pagina != "paginas":
            return False
        for r, idx in getattr(self, "_tiles_pag", []):
            if r.contains(pos) and idx != 0:
                self._tiles_base = list(self._tiles_pag)
                self._arr_pag = {"idx": idx, "ini": QPointF(pos), "pos": QPointF(pos), "ativo": False,
                                 "dx": pos.x() - r.left(), "dy": pos.y() - r.top()}
                return True
        return False

    def _pag_move(self, pos) -> bool:
        arr = getattr(self, "_arr_pag", None)
        if not arr:
            return False
        arr["pos"] = QPointF(pos)
        if not arr["ativo"] and (abs(pos.x() - arr["ini"].x()) + abs(pos.y() - arr["ini"].y())) > 6:
            arr["ativo"] = True
        if arr["ativo"]:
            self.update()
        return True

    def _pag_soltar(self) -> bool:
        arr = getattr(self, "_arr_pag", None)
        if not arr:
            return False
        self._arr_pag = None
        if arr.get("ativo") and "alvo" in arr:
            try:
                jl = _jl()
                seq = [i for i, _ in self.ilha._menu(todas=True)]
                seq.remove(arr["idx"])
                seq.insert(arr["alvo"], arr["idx"])
                jl._salvar_config("menu_ordem", [jl.PAGINAS[i][0] for i in seq])
                jl._CFG["t"] = 0.0
                self.ilha.update()
            except Exception as e:  # noqa: BLE001
                print("ordem das paginas falhou:", e)
        self.update()
        return True

    # --- Sobre
    def _pg_sobre(self, p, area, ac) -> None:
        """Rascunho aprovado em 21/12: cartao verde-limao com o robo grande (como o Inicio) + 4 cartoes de detalhes."""
        import math
        import webbrowser
        jl = _jl()
        try:
            versao = jl._versao()
            info = jl._info_codigo()
        except Exception:  # noqa: BLE001
            versao, info = "", {}
        hero = QRectF(area.left(), area.top(), area.width(), 236)
        p.setPen(QPen(QColor("#A9DA1C"), 1))
        p.setBrush(LIMA)
        p.drawRoundedRect(hero.adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        tx = hero.left() + 28
        larg = hero.width() - 28 - 250
        self._texto(p, QRectF(tx, hero.top() + 36, larg, 17), "SOBRE O JARVIS", 0, QColor("#35451E"),
                    fonte=_fm(11, 500, "mono", 1.0))
        self._texto(p, QRectF(tx, hero.top() + 60, larg, 52), f"Jarvis {versao}".strip(), 0, QColor("#141C13"),
                    fonte=_fm(42, 700, "grotesk", -1.5))
        for i, ln in enumerate(("Seu assistente pessoal para Windows.", "Ele se atualiza sozinho pelo GitHub quando você abre.")):
            self._texto(p, QRectF(tx, hero.top() + 116 + i * 22, larg, 22), ln, 0, QColor("#263819"), fonte=_fm(15))
        procurando = bool(getattr(self.ilha, "_procurando_att", False)) if getattr(self, "ilha", None) else False
        fb = _fm(13, 600)
        rot = "Procurando atualização…" if procurando else "Procurar atualização"
        b1 = QRectF(tx, hero.top() + 172, QFontMetrics(fb).horizontalAdvance(rot) + 36, 38)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2A3327") if self._sob(b1) else QColor("#141C13"))
        p.drawRoundedRect(b1, 19, 19)
        self._texto(p, b1, rot, 0, QColor("#F2F5EC"), alin=Qt.AlignCenter, elide=False, fonte=fb)
        self.alvos.append((b1, lambda: (getattr(jl, "procurar_atualizacao", lambda: None)(),
                                        QTimer.singleShot(300, self.update),
                                        QTimer.singleShot(4000, self.update),
                                        QTimer.singleShot(12000, self.update))))
        b2 = QRectF(b1.right() + 10, b1.top(), QFontMetrics(fb).horizontalAdvance("O que mudou") + 36, 38)
        p.setBrush(QColor(255, 255, 255, 200 if self._sob(b2) else 140))
        p.drawRoundedRect(b2, 19, 19)
        self._texto(p, b2, "O que mudou", 0, QColor("#141C13"), alin=Qt.AlignCenter, elide=False, fonte=fb)
        self.alvos.append((b2, lambda: webbrowser.open("https://github.com/heitormota20-alt/Jarvis/commits/main")))
        t = time.time() - self._t0
        self._r_robo = QRectF(hero.right() - 266, hero.top() + 6, 258, hero.height() - 8)
        p.save()
        p.setClipRect(hero)
        res = getattr(self.ilha, "_att_resultado", None)
        estado = "procurando" if procurando else (res[0] if res and time.time() - res[1] < 90 else "")
        p.translate(hero.right() - 272, hero.top() + 6 + math.sin(t * 1.3) * 2.5)
        p.scale(0.88, 0.88)
        _robo_busca(p, t, estado)
        p.restore()
        # detalhes
        y = hero.bottom() + 26
        self._texto(p, QRectF(area.left(), y, 300, 16), "DETALHES", 0, MUSGO, fonte=_fm(10.5, 500, "mono", 1.1))
        sha = (info.get("sha") or "")[:7]
        cards = [("VERSÃO", versao or "?", "Número do instalador", None),
                 ("CÓDIGO", sha or "—", (f"Atualizado em {info['data']}" if info.get("data") else "Sem registro do código"), None),
                 ("ATUALIZAÇÃO", "Automática", "Ao abrir o Jarvis", None),
                 ("FEITO POR", "Heitor Mota", "Código no GitHub ↗", "https://github.com/heitormota20-alt/Jarvis")]
        gap = 14.0
        cw = (area.width() - 3 * gap) / 4
        for n, (k, v, d, url) in enumerate(cards):
            r = QRectF(area.left() + n * (cw + gap), y + 26, cw, 100)
            self._cartao(p, r, 12, forte=url is not None and self._sob(r))
            self._texto(p, QRectF(r.left() + 16, r.top() + 16, r.width() - 32, 16), k, 0, MUSGO,
                        fonte=_fm(10, 500, "mono", 0.9))
            self._texto(p, QRectF(r.left() + 16, r.top() + 38, r.width() - 32, 24), v, 0, BRANCO, fonte=_fm(17, 600))
            self._texto(p, QRectF(r.left() + 16, r.top() + 66, r.width() - 32, 20), d, 0, VERDE if url else CINZA,
                        fonte=_fm(12, 600 if url else 400))
            if url:
                self.alvos.append((r, lambda u=url: webbrowser.open(u)))
        if info.get("msg"):
            self._texto(p, QRectF(area.left(), y + 140, area.width(), 20), "Última mudança: " + info["msg"], 0, CINZA2,
                        fonte=_fm(12))

    def _restaurar(self) -> None:
        il = self.ilha
        try:
            il.esc, il.marg_int, il.brilho = 1.0, 14.0, 0.0
            il.topo = il._topo_padrao()
            for k, v in (("escala", 1.0), ("ilha_margem", 14), ("ilha_brilho", 0)):
                _salvar(k, v)
            cfg = _jv()._config()
            cfg.pop("ilha_topo", None)
            _jv()._salvar_config(cfg)
        except Exception:  # noqa: BLE001
            pass
        self.update()

    # --- Atalhos: todos os apps do PC
    def _pg_atalhos(self, p, area, ac) -> None:
        """Rascunho aprovado em 21/12: os 6 atalhos em blocos grandes (arrastar reordena), sites com icone e a lista
        de programas com "+ Adicionar" / "Na ilha"."""
        import jarvis_paineis as N
        pop = _pop()
        self._cabecalho(p, area, "Atalhos rápidos", "Os programas e sites que aparecem no Início da ilha. Arraste para mudar a ordem.")
        brutos = self._atalhos_brutos()
        ativos = N.atalhos_ativos()
        y = area.top() + 66
        self._rotulo_secao(p, area.left(), y, "NA ILHA", f"{len(brutos)} de 6")
        gap = 10.0
        sw = (area.width() - 5 * gap) / 6
        sh = 92.0
        self._tiles_at = []
        arr = getattr(self, "_arr_at", None)
        ordem = list(range(len(ativos)))
        if arr and arr.get("ativo") and "alvo" in arr:
            ordem.remove(arr["k"])
            ordem.insert(arr["alvo"], arr["k"])
        base = []
        for slot in range(6):
            r = QRectF(area.left() + slot * (sw + gap), y + 24, sw, sh)
            base.append(r)
            if slot >= len(ativos):
                p.setPen(QPen(QColor("#C9D3BF"), 1, Qt.DashLine))
                p.setBrush(FUNDO)
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
                self._texto(p, r.adjusted(0, -10, 0, -10), "+", 0, QColor("#A7B39E"), alin=Qt.AlignCenter, elide=False, fonte=_fm(22))
                self._texto(p, r.adjusted(0, 24, 0, 0), "Livre", 0, CINZA2, alin=Qt.AlignCenter, elide=False, fonte=_fm(11))
                continue
            k = ordem[slot]
            nome, tipo, alvo = ativos[k]
            self._tiles_at.append((r, k))
            if arr and arr.get("ativo") and k == arr["k"]:
                p.setPen(QPen(QColor("#B9C7AC"), 1, Qt.DashLine))
                p.setBrush(QColor("#EEF3E6"))
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
                continue
            self._bloco_atalho(p, r, slot, nome, tipo, alvo, brutos, N, True)
        self._tiles_at_base = base
        if arr and arr.get("ativo"):
            k = arr["k"]
            nome, tipo, alvo = ativos[k]
            r = QRectF(arr["pos"].x() - arr["dx"], arr["pos"].y() - arr["dy"], sw, sh)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 28, 19, 30))
            p.drawRoundedRect(r.translated(0, 4), 16, 16)
            self._bloco_atalho(p, r, ordem.index(k), nome, tipo, alvo, brutos, N, False)
        # sites e servicos
        y = y + 24 + sh + 20
        self._rotulo_secao(p, area.left(), y, "SITES E SERVIÇOS")
        x, y2 = area.left(), y + 24
        fs = _fm(12.5, 600)
        for nome, tipo, alvo in N.PRESETS:
            if tipo != "site":
                continue
            on = nome in brutos
            w = QFontMetrics(fs).horizontalAdvance(nome + (" ✓" if on else "")) + 48
            if x + w > area.right():
                x, y2 = area.left(), y2 + 42
            r = QRectF(x, y2, w, 34)
            p.setPen(QPen(QColor("#B9C7AC") if on else LINHA, 1))
            p.setBrush(QColor("#EEF3E6") if on else (QColor("#F6F8F3") if self._sob(r) else QColor("#FFFFFF")))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 17, 17)
            ic = QRectF(r.left() + 8, r.center().y() - 10, 20, 20)
            try:
                pm = N.icone_atalho(nome, tipo, alvo)
            except Exception:  # noqa: BLE001
                pm = None
            if pm is not None:
                p.drawPixmap(ic.toRect(), pm.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#EEF1EA"))
                p.drawRoundedRect(ic, 6, 6)
            self._texto(p, QRectF(ic.right() + 7, r.top(), w - 40, r.height()), nome + (" ✓" if on else ""), 0, BRANCO, fonte=fs)
            self.alvos.append((r, lambda n=nome: self._alternar_preset(n)))
            x += w + 8
        # programas do PC
        y = y2 + 34 + 20
        self._rotulo_secao(p, area.left(), y + 9, "PROGRAMAS DO SEU PC", len(self._filtrados))
        self.busca.setGeometry(int(area.right() - 300), int(y), 300, 34)
        grade = QRectF(area.left() - 4, y + 44, area.width() + 8, area.bottom() - (y + 44))
        p.save()
        p.setClipRect(grade)
        n_alvos = len(self.alvos)
        cols = 3
        cw = (area.width() - 2 * 8.0) / cols
        ch = 46.0
        linhas = (len(self._filtrados) + cols - 1) // cols
        self.rolagem = max(0.0, min(self.rolagem, max(0.0, linhas * (ch + 8) - grade.height())))
        ids = {it["id"] for it in brutos if isinstance(it, dict)}
        if not self._filtrados:
            self._texto(p, grade, "Carregando a lista de programas do Windows…" if (pop is None or pop._APPS.get("carregando") or not pop._APPS.get("lista")) else "Nada encontrado.",
                        0, CINZA, alin=Qt.AlignCenter, fonte=_fm(13))
        cheio = len(brutos) >= 6
        fa = _fm(12, 600)
        for i, a in enumerate(self._filtrados):
            r = QRectF(area.left() + (i % cols) * (cw + 8), grade.top() + 2 + (i // cols) * (ch + 8) - self.rolagem, cw, ch)
            if r.bottom() < grade.top() or r.top() > grade.bottom():
                continue
            on = a["id"] in ids
            self._cartao(p, r, 12, forte=self._sob(r))
            ic = QRectF(r.left() + 10, r.center().y() - 14, 28, 28)
            pm = pop.icone_app(a) if pop is not None else None
            if pm is not None:
                p.drawPixmap(ic.toRect(), pm.scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                try:
                    pop._distintivo(p, ic, a["nome"], raio=8)
                except Exception:  # noqa: BLE001
                    pass
            if on:
                acao = self._pilula(p, r.right() - 12 - QFontMetrics(_fm(10.5, 600)).horizontalAdvance("Na ilha") - 16,
                                    r.center().y() - 9.5, "Na ilha")
            else:
                rot = "Cheio" if cheio else "+ Adicionar"
                wa = QFontMetrics(fa).horizontalAdvance(rot) + 4
                acao = QRectF(r.right() - 12 - wa, r.top(), wa, r.height())
                self._texto(p, acao, rot, 0, CINZA2 if cheio else VERDE, alin=Qt.AlignRight | Qt.AlignVCenter, elide=False, fonte=fa)
            self._texto(p, QRectF(ic.right() + 10, r.top(), acao.left() - ic.right() - 18, r.height()), a["nome"], 0, BRANCO,
                        fonte=_fm(13, 500))
            self.alvos.append((r, lambda a=a: self._alternar_app(a)))
        p.restore()
        self.alvos[n_alvos:] = [al for al in self.alvos[n_alvos:] if grade.contains(al[0].center())]

    def _bloco_atalho(self, p, r, slot, nome, tipo, alvo, brutos, N, com_x) -> None:
        self._cartao(p, r, 16, forte=self._sob(r))
        self._texto(p, QRectF(r.left() + 9, r.top() + 6, 20, 14), str(slot + 1), 0, CINZA2, fonte=_fm(10, 500, "mono"))
        ic = QRectF(r.center().x() - 22, r.top() + 14, 44, 44)
        try:
            pm = N.icone_atalho(nome, tipo, alvo)
        except Exception:  # noqa: BLE001
            pm = None
        if pm is not None:
            p.drawPixmap(ic.toRect(), pm.scaled(88, 88, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#EEF1EA"))
            p.drawRoundedRect(ic, 12, 12)
            self._texto(p, ic, nome[:1].upper(), 0, TINTA2, alin=Qt.AlignCenter, elide=False, fonte=_fm(18, 700))
        self._texto(p, QRectF(r.left() + 6, ic.bottom() + 6, r.width() - 12, 18), nome, 0, BRANCO, alin=Qt.AlignCenter,
                    fonte=_fm(12.5, 600))
        if com_x:
            rx = QRectF(r.right() - 24, r.top() + 4, 20, 20)
            self._texto(p, rx, "✕", 0, ERRO if self._sob(rx) else QColor("#A7B39E"), alin=Qt.AlignCenter, elide=False,
                        fonte=_fm(11))
            idx = self._indice_bruto(brutos, nome, tipo, alvo)
            self.alvos.append((rx, lambda k=idx: self._remover_indice(k)))

    def _at_press(self, pos) -> bool:
        if self.pagina != "atalhos":
            return False
        for r, k in getattr(self, "_tiles_at", []):
            if r.contains(pos):
                self._arr_at = {"k": k, "ini": QPointF(pos), "pos": QPointF(pos), "ativo": False,
                                "dx": pos.x() - r.left(), "dy": pos.y() - r.top()}
                return True
        return False

    def _at_move(self, pos) -> bool:
        arr = getattr(self, "_arr_at", None)
        if not arr:
            return False
        arr["pos"] = QPointF(pos)
        if not arr["ativo"] and (abs(pos.x() - arr["ini"].x()) + abs(pos.y() - arr["ini"].y())) > 6:
            arr["ativo"] = True
        if arr["ativo"]:
            n = len(getattr(self, "_tiles_at", []))
            base = getattr(self, "_tiles_at_base", [])[:n]
            if base:
                arr["alvo"] = min(range(len(base)), key=lambda i: abs(base[i].center().x() - pos.x()))
            self.update()
        return True

    def _at_soltar(self) -> bool:
        arr = getattr(self, "_arr_at", None)
        if not arr:
            return False
        self._arr_at = None
        if arr.get("ativo") and "alvo" in arr:
            try:
                import jarvis_paineis as N
                brutos = self._atalhos_brutos()
                ativos = N.atalhos_ativos()
                idx = [self._indice_bruto(brutos, *a) for a in ativos]
                if all(i >= 0 for i in idx):
                    itens = [brutos[i] for i in idx]
                    it = itens.pop(arr["k"])
                    itens.insert(arr["alvo"], it)
                    resto = [b for n, b in enumerate(brutos) if n not in idx]
                    _salvar("atalhos_rapidos", itens + resto)
            except Exception as e:  # noqa: BLE001
                print("ordem dos atalhos falhou:", e)
        self.update()
        return True

    @staticmethod
    def _indice_bruto(brutos, nome, tipo, alvo) -> int:
        for i, it in enumerate(brutos):
            if tipo == "appid" and isinstance(it, dict) and it.get("id") == alvo:
                return i
            if tipo != "appid" and it == nome:
                return i
        return -1

    # ------------------------------------------------------------------ mouse
    def _em(self, pos):
        for r, fn in reversed(self.alvos):
            if r.contains(pos):
                return r, fn
        return None

    def mousePressEvent(self, e) -> None:
        if e.button() != Qt.LeftButton:
            return
        pos = e.position()
        for sl in self.sliders:
            if sl[0].adjusted(-10, -12, 10, 12).contains(pos):
                self.arr_slider = sl
                self._mover_slider(pos.x(), False)
                return
        a = self._em(pos)
        if a:
            a[1]()
            return
        if self._pag_press(pos) or self._at_press(pos):
            return
        if pos.y() < 52:
            self.arr_janela = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e) -> None:
        if self._pag_move(e.position()) or self._at_move(e.position()):
            return
        if self.arr_slider is not None:
            self._mover_slider(e.position().x(), False)
            return
        if self.arr_janela is not None:
            self.move(e.globalPosition().toPoint() - self.arr_janela)
            return
        a = self._em(e.position())
        novo = a[0] if a else None
        if novo != self.sobre:
            self.sobre = novo
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        self._pag_soltar()
        self._at_soltar()
        if self.arr_slider is not None:
            self._mover_slider(e.position().x(), True)
        self.arr_janela = None

    def leaveEvent(self, _e) -> None:
        self.sobre = None
        self.update()

    def wheelEvent(self, e) -> None:
        if self.pagina in ("atalhos", "rotinas", "conexoes"):
            self.rolagem -= e.angleDelta().y() / 120.0 * 60.0
            self.update()

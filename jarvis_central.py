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
    ("Voz mais grave, aguda, rápida ou lenta", "Voz", "voz", "tom grave aguda velocidade efeito robotico"),
    ("Atalhos rápidos da ilha", "Atalhos", "atalhos", "atalhos apps programas inicio sites"),
    ("Tamanho e posição da ilha", "Visual", "visual", "tamanho escala margem distancia topo posicao"),
    ("Brilho e cor", "Visual", "visual", "brilho cor destaque visual aparencia"),
    ("Esconder em tela cheia", "Comportamento", "comportamento", "tela cheia jogo video esconder"),
    ("Alertas de memória (RAM)", "Comportamento", "comportamento", "ram memoria alerta saude limpeza"),
    ("Atualizar sozinho", "Comportamento", "comportamento", "atualizar atualizacao versao reiniciar"),
    ("Jeito de falar e sarcasmo", "Comportamento", "comportamento", "personalidade tom amigo formal sarcastico sarcasmo humor"),
    ("Ditado (Ctrl + Windows)", "Comportamento", "comportamento", "ditado digitar falar texto cursor"),
    ("Aparecer em prints e lives", "Comportamento", "comportamento", "print captura live stream gravar tela esconder"),
    ("Alarme forte e de remédio", "Comportamento", "comportamento", "alarme remedio prioridade tela toda apito"),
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


_ICONES_PLATAFORMA = {'google': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#4285F4" d="M12.48 10.92v3.28h7.84c-.24 1.84-.853 3.187-1.787 4.133-1.147 1.147-2.933 2.4-6.053 2.4-4.827 0-8.6-3.893-8.6-8.72s3.773-8.72 8.6-8.72c2.6 0 4.507 1.027 5.907 2.347l2.307-2.307C18.747 1.44 16.133 0 12.48 0 5.867 0 .307 5.387.307 12s5.56 12 12.173 12c3.573 0 6.267-1.173 8.373-3.36 2.16-2.16 2.84-5.213 2.84-7.667 0-.76-.053-1.467-.173-2.053H12.48z"/></svg>', 'spotify': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#1DB954" d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/></svg>', 'todoist': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#E44332" d="M21 0H3C1.35 0 0 1.35 0 3v3.858s3.854 2.24 4.098 2.38c.31.18.694.177 1.004 0 .26-.147 8.02-4.608 8.136-4.675.279-.161.58-.107.748-.01.164.097.606.348.84.48.232.134.221.502.013.622l-9.712 5.59c-.346.2-.69.204-1.048.002C3.478 10.907.998 9.463 0 8.882v2.02l4.098 2.38c.31.18.694.177 1.004 0 .26-.147 8.02-4.609 8.136-4.676.279-.16.58-.106.748-.008.164.096.606.347.84.48.232.133.221.5.013.62-.208.121-9.288 5.346-9.712 5.59-.346.2-.69.205-1.048.002C3.478 14.951.998 13.506 0 12.926v2.02l4.098 2.38c.31.18.694.177 1.004 0 .26-.147 8.02-4.609 8.136-4.676.279-.16.58-.106.748-.009.164.097.606.348.84.48.232.133.221.502.013.622l-9.712 5.59c-.346.199-.69.204-1.048.001C3.478 18.994.998 17.55 0 16.97V21c0 1.65 1.35 3 3 3h18c1.65 0 3-1.35 3-3V3c0-1.65-1.35-3-3-3z"/></svg>', 'trello': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#0052CC" d="M21.147 0H2.853A2.86 2.86 0 000 2.853v18.294A2.86 2.86 0 002.853 24h18.294A2.86 2.86 0 0024 21.147V2.853A2.86 2.86 0 0021.147 0zM10.34 17.287a.953.953 0 01-.953.953h-4a.954.954 0 01-.954-.953V5.38a.953.953 0 01.954-.953h4a.954.954 0 01.953.953zm9.233-5.467a.944.944 0 01-.953.947h-4a.947.947 0 01-.953-.947V5.38a.953.953 0 01.953-.953h4a.954.954 0 01.953.953z"/></svg>', 'whatsapp': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#25D366" d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/></svg>', 'obsidian': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#7C3AED" d="M19.355 18.538a68.967 68.959 0 0 0 1.858-2.954.81.81 0 0 0-.062-.9c-.516-.685-1.504-2.075-2.042-3.362-.553-1.321-.636-3.375-.64-4.377a1.707 1.707 0 0 0-.358-1.05l-3.198-4.064a3.744 3.744 0 0 1-.076.543c-.106.503-.307 1.004-.536 1.5-.134.29-.29.6-.446.914l-.31.626c-.516 1.068-.997 2.227-1.132 3.59-.124 1.26.046 2.73.815 4.481.128.011.257.025.386.044a6.363 6.363 0 0 1 3.326 1.505c.916.79 1.744 1.922 2.415 3.5zM8.199 22.569c.073.012.146.02.22.02.78.024 2.095.092 3.16.29.87.16 2.593.64 4.01 1.055 1.083.316 2.198-.548 2.355-1.664.114-.814.33-1.735.725-2.58l-.01.005c-.67-1.87-1.522-3.078-2.416-3.849a5.295 5.295 0 0 0-2.778-1.257c-1.54-.216-2.952.19-3.84.45.532 2.218.368 4.829-1.425 7.531zM5.533 9.938c-.023.1-.056.197-.098.29L2.82 16.059a1.602 1.602 0 0 0 .313 1.772l4.116 4.24c2.103-3.101 1.796-6.02.836-8.3-.728-1.73-1.832-3.081-2.55-3.831zM9.32 14.01c.615-.183 1.606-.465 2.745-.534-.683-1.725-.848-3.233-.716-4.577.154-1.552.7-2.847 1.235-3.95.113-.235.223-.454.328-.664.149-.297.288-.577.419-.86.217-.47.379-.885.46-1.27.08-.38.08-.72-.014-1.043-.095-.325-.297-.675-.68-1.06a1.6 1.6 0 0 0-1.475.36l-4.95 4.452a1.602 1.602 0 0 0-.513.952l-.427 2.83c.672.59 2.328 2.316 3.335 4.711.09.21.175.43.253.653z"/></svg>', 'monday': '<?xml version="1.0" encoding="UTF-8"?>\n<svg width="256px" height="156px" viewBox="0 0 256 156" version="1.1" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" preserveAspectRatio="xMidYMid">\n    <g>\n        <path d="M31.8458633,153.488694 C20.3244423,153.513586 9.68073708,147.337265 3.98575204,137.321731 C-1.62714067,127.367831 -1.29055839,115.129325 4.86093879,105.498969 L62.2342919,15.4033556 C68.2125882,5.54538256 79.032489,-0.333585033 90.5563073,0.0146553508 C102.071737,0.290611552 112.546041,6.74705604 117.96667,16.9106216 C123.315033,27.0238906 122.646488,39.1914174 116.240607,48.6847625 L58.9037201,138.780375 C52.9943022,147.988884 42.7873202,153.537154 31.8458633,153.488694 L31.8458633,153.488694 Z" fill="#F62B54"></path>\n        <path d="M130.25575,153.488484 C118.683837,153.488484 108.035731,147.301291 102.444261,137.358197 C96.8438154,127.431292 97.1804475,115.223704 103.319447,105.620522 L160.583402,15.7315506 C166.47539,5.73210989 177.327374,-0.284878136 188.929728,0.0146553508 C200.598885,0.269918151 211.174058,6.7973526 216.522421,17.0078646 C221.834319,27.2183766 221.056375,39.4588356 214.456008,48.9278699 L157.204209,138.816842 C151.313487,147.985468 141.153618,153.5168 130.25575,153.488484 Z" fill="#FFCC00"></path>\n        <ellipse fill="#00CA72" cx="226.465527" cy="125.324379" rx="29.5375538" ry="28.9176274"></ellipse>\n    </g>\n</svg>'}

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
    if tipo == "google":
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
        for c in (self.cb_chave, self.nome_ia, self.rot_nome, self.rot_passos, self.rot_frase, self.rot_hora, self.rot_a, self.rot_b):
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
            cerebro = "Gemma local (Ollama)" if cer == "local" else jv._PROVS[cer]["nome"]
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
        esc = self.pend.get("escala", il.esc)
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
        linhas = [("Tamanho", il.esc, 0.7, 1.6, a_esc, "escala", lambda v: f"{v * 100:.0f}%"),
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
            if prov == "auto":
                return any(_jv()._chave_prov(p) for p in ("groq", "gemini"))
            return prov == "local" or bool(_jv()._chave_prov(prov))
        except Exception:  # noqa: BLE001
            return False

    def _cb_escolher(self, prov) -> None:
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

    def _pg_cerebro(self, p, area, ac) -> None:
        jv = _jv()
        self._texto(p, QRectF(area.left(), area.top(), area.width(), 30), "Cérebro", 16, BRANCO, QFont.Bold)
        try:
            modo = jv.cerebro_modo()
            atual = jv.cerebro_atual()
            fase, msg = jv.CEREBRO_ESTADO
        except Exception:  # noqa: BLE001
            modo = atual = "local"
            fase, msg = "", ""
        nomes = {"local": "Gemma no seu PC", "gemini": "Gemini", "openai": "ChatGPT", "claude": "Claude", "groq": "Groq"}
        sub = (f"Automático grátis, agora pelo {nomes.get(atual, atual)}" if modo == "auto"
               else "Usando agora: " + nomes.get(atual, atual))
        self._texto(p, QRectF(area.left(), area.top() + 32, area.width(), 18),
                    sub + ". A voz, o robô e os atalhos continuam iguais.", 9, CINZA)
        col = (area.width() - 24) * 0.56
        esq = QRectF(area.left(), area.top() + 64, col, area.height() - 64)
        dir_ = QRectF(esq.right() + 24, esq.top(), area.width() - col - 24, esq.height())

        # ------- coluna da esquerda: quem responde
        self._texto(p, QRectF(esq.left(), esq.top(), esq.width(), 18), "QUEM RESPONDE", 0, MUSGO, fonte=_fm(10, 500, "mono", 0.9))
        y = esq.top() + 24
        local_ok = None
        for prov, nome, selo, desc in self._CB_OPCOES:
            stt = self._cb_status(prov)
            rr = QRectF(esq.left(), y, esq.width(), 58 if stt else 46)
            sel = prov == modo or prov == self.cb_sel or (prov == "auto" and getattr(self, "cb_auto", False) and self.cb_sel)
            direita, cor_d = "", None
            if prov == "auto":
                tem = [n for n, pv in (("Groq", "groq"), ("Gemini", "gemini")) if self._cb_tem(pv)]
                direita = " + ".join(tem) if tem else "+ chave"
            elif prov == "local":
                if local_ok is None:
                    local_ok = self._ollama_ok()
                try:
                    import jarvis_conexoes
                    est = jarvis_conexoes.LOCAL_ESTADO.get("msg", "")
                except Exception:  # noqa: BLE001
                    est = ""
                direita = "baixando…" if est else ("pronto" if local_ok else "baixar")
                cor_d = AVISO if est else None
            elif self._cb_tem(prov):
                direita = "ativo" if prov == atual else "chave salva"
            else:
                direita = "+ chave"
            self._linha_opcao(p, rr, nome, selo, desc, sel, ac, selo_ruim=prov == "local", direita=direita, cor_dir=cor_d,
                              status=stt)
            self.alvos.append((rr, lambda pv=prov: self._cb_escolher(pv)))
            if stt and prov in ("groq", "openai", "claude"):       # essas informam o limite; o pedido gasta 1 da cota
                conf = getattr(self, "_conferindo", "") == prov
                bc = QRectF(rr.right() - 150, rr.top() + 6, 64, 16)
                self._texto(p, bc, "conferindo…" if conf else "conferir", 7.5, AVISO if conf else VERDE, QFont.DemiBold,
                            Qt.AlignRight | Qt.AlignVCenter)
                if not conf:
                    self.alvos.append((bc.adjusted(-4, -3, 4, 3), lambda pv=prov: self._cb_conferir(pv)))
            if prov not in ("auto", "local") and self._cb_tem(prov):
                br = QRectF(rr.right() - 80, rr.top() + 25, 70, 14) if stt else QRectF(rr.right() - 70, rr.bottom() - 16, 60, 13)
                self._texto(p, br, "remover", 7.5, ERRO, QFont.DemiBold, Qt.AlignRight | Qt.AlignVCenter)
                self.alvos.append((br.adjusted(-4, -2, 4, 2), lambda pv=prov: self._cb_remover(pv)))
            y += rr.height() + 6
        try:
            import jarvis_conexoes
            est = jarvis_conexoes.LOCAL_ESTADO.get("msg", "")
        except Exception:  # noqa: BLE001
            est = ""
        prov = self.cb_sel
        if prov and not self._cb_tem(prov) and prov in self._CB_DICA:
            box = QRectF(esq.left(), y + 2, esq.width(), 124)
            self._cartao(p, box, 12)
            dica = self._CB_DICA[prov]
            if getattr(self, "cb_auto", False):
                dica = "Automático grátis: conecte o Groq (e, se quiser, o Gemini depois)"
            self._texto(p, QRectF(box.left() + 14, box.top() + 4, box.width() - 150, 34), "1.  " + dica, 8.6, TINTA2,
                        QFont.Normal, Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, elide=False)
            br = QRectF(box.right() - 134, box.top() + 8, 120, 26)
            p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 190), 1))
            p.setBrush(QColor(ac.red(), ac.green(), ac.blue(), 90))
            p.drawRoundedRect(br, 13, 13)
            self._texto(p, br, "Pegar a chave ↗", 8.5, BRANCO, QFont.DemiBold, Qt.AlignCenter)
            self.alvos.append((br, self._cb_abrir))
            self._texto(p, QRectF(box.left() + 14, box.top() + 42, 26, 30), "2.", 9, TINTA2)
            self.cb_chave.setGeometry(int(box.left() + 38), int(box.top() + 40), int(box.width() - 38 - 112), 30)
            if not self.cb_chave.isVisible():
                self.cb_chave.show()
            bc = QRectF(box.right() - 100, box.top() + 40, 86, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(LIMA_FORTE if self.cb_chave.text().strip() else QColor(166, 222, 30, 110))
            p.drawRoundedRect(bc, 15, 15)
            self._texto(p, bc, "Conectar", 9, BRANCO, QFont.DemiBold, Qt.AlignCenter)
            self.alvos.append((bc, self._cb_ok))
            if fase in ("conectando", "erro"):
                self._texto(p, QRectF(box.left() + 14, box.top() + 78, box.width() - 28, 40), msg, 8.5,
                            AVISO if fase == "conectando" else ERRO, QFont.Normal, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                            elide=False)
            else:
                self._texto(p, QRectF(box.left() + 14, box.top() + 78, box.width() - 28, 40),
                            "Na nuvem, o que você pede vai para esse serviço. A chave fica só neste PC.",
                            8, CINZA2, QFont.Normal, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
        else:
            self.cb_chave.hide()
            if est:
                self._texto(p, QRectF(esq.left(), y + 4, esq.width(), 36), est, 8.5, AVISO, QFont.Normal,
                            Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)

        # ------- coluna da direita: quem entende sua voz + nome
        self._texto(p, QRectF(dir_.left(), dir_.top(), dir_.width(), 18), "QUEM ENTENDE SUA VOZ", 0, MUSGO,
                    fonte=_fm(10, 500, "mono", 0.9))
        try:
            import jarvis_stt as S
            motor = S.motor()
            opcoes = S.OPCOES
            estado_voz = S.descricao_estado()
        except Exception:  # noqa: BLE001
            motor, opcoes, estado_voz = "whisper", [], "Motor de voz indisponível."
        y = dir_.top() + 24
        for chave, nome, selo, desc in opcoes:
            rr = QRectF(dir_.left(), y, dir_.width(), 60)
            self._linha_opcao(p, rr, nome, selo, desc, chave == motor, ac)
            self.alvos.append((rr, lambda c=chave: self._voz_motor(c)))
            y += 66
        self._texto(p, QRectF(dir_.left(), y, dir_.width(), 34), estado_voz, 8.5, VERDE if "pelo" in estado_voz else AVISO,
                    QFont.DemiBold, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
        y += 38
        self._texto(p, QRectF(dir_.left(), y, dir_.width(), 18), "NOME DO ASSISTENTE", 0, MUSGO, fonte=_fm(10, 500, "mono", 0.9))
        y += 24
        self.nome_ia.setGeometry(int(dir_.left()), int(y), int(dir_.width() - 96), 32)
        if not self.nome_ia.isVisible():
            try:
                self.nome_ia.setText(jv.nome_ia())
            except Exception:  # noqa: BLE001
                self.nome_ia.setText("Jarvis")
            self.nome_ia.show()
        bs = QRectF(dir_.right() - 86, y, 86, 32)
        p.setPen(Qt.NoPen)
        p.setBrush(LIMA_FORTE)
        p.drawRoundedRect(bs, 16, 16)
        self._texto(p, bs, "Salvar", 9, BRANCO, QFont.DemiBold, Qt.AlignCenter)
        self.alvos.append((bs, self._salvar_nome_ia))
        y += 40
        dica_nome = getattr(self, "_nome_ok", "") or ("Escolha um nome fácil de reconhecer, com 2 ou 3 sílabas e som "
                                                      "diferente das palavras do dia a dia (ex.: Max, Luna, Jarvis).")
        self._texto(p, QRectF(dir_.left(), y, dir_.width(), 46), dica_nome, 8.3, VERDE if getattr(self, "_nome_ok", "") else CINZA2,
                    QFont.Normal, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)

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

    def _pg_voz(self, p, area, ac) -> None:
        jv = _jv()
        self._texto(p, QRectF(area.left(), area.top(), area.width(), 30), "Voz", 16, BRANCO, QFont.Bold)
        self._texto(p, QRectF(area.left(), area.top() + 32, area.width(), 18), "Um clique e pronto, sem instalar nada. Parceiro, Formal, Robo e Calmo sao os estilos; o resto e o catalogo.", 9, CINZA)
        try:
            atual = jv.voz_atual()
            vozes = list(jv.VOZES.items())
        except Exception:  # noqa: BLE001
            self._texto(p, QRectF(area.left(), area.top() + 70, area.width(), 24), "Vozes indisponíveis.", 10, CINZA)
            return
        y = area.top() + 66
        cols, gap = 3, 10.0
        cw = (area.width() - gap * (cols - 1)) / cols
        for i, (chave, d) in enumerate(vozes):
            r = QRectF(area.left() + (i % cols) * (cw + gap), y + (i // cols) * 54, cw, 46)
            on = chave == atual
            self._cartao(p, r, 12, forte=on or self._sob(r))
            if on:
                p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 200), 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(r, 12, 12)
            self._texto(p, QRectF(r.left() + 14, r.top() + 5, r.width() - 24, 22), d[0], 10, BRANCO, QFont.DemiBold)
            self._texto(p, QRectF(r.left() + 14, r.top() + 25, r.width() - 24, 16), "Local" if d[1] == "kokoro" else "Microsoft", 8, CINZA2)
            self.alvos.append((r, lambda c=chave: self._set_voz(c)))
        y += ((len(vozes) + cols - 1) // cols) * 54 + 12
        self._texto(p, QRectF(area.left(), y, 300, 18), "Ajuste fino", 10, TINTA2, QFont.DemiBold)
        y += 26
        y = self._chips(p, area.left(), y, [("Mais grave", "grave"), ("Mais aguda", "aguda"), ("Mais rápida", "rapida"), ("Mais lenta", "lenta"),
                                            ("Efeito +", "efeito_mais"), ("Efeito −", "efeito_menos")], lambda v: False, self._ajuste_voz, area.width(), ac)
        self._texto(p, QRectF(area.left(), y + 4, area.width(), 34), "Por voz: \"Jarvis, troca a voz\" ou \"quais vozes você tem?\".", 8.5, CINZA2,
                    QFont.Normal, Qt.AlignLeft | Qt.AlignTop, elide=False)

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

    def _pg_rotinas(self, p, area, ac) -> None:
        try:
            self._rm()
        except Exception as e:  # noqa: BLE001
            self._texto(p, area, f"Criador de rotinas indisponível: {str(e)[:80]}", 10, ERRO, alin=Qt.AlignCenter)
            return
        if self.rot_ed is not None:
            return self._pg_rotina_editor(p, area, ac)
        R = self._rm()
        self._texto(p, QRectF(area.left(), area.top(), area.width() - 180, 30), "Rotinas", 16, BRANCO, QFont.Bold)
        self._texto(p, QRectF(area.left(), area.top() + 32, area.width() - 180, 18),
                    "Escolha quando acontece e o que o Jarvis faz. Sem digitar comando.", 9, CINZA)
        self._botao(p, QRectF(area.right() - 160, area.top() + 6, 160, 36), "+  Nova rotina", lambda: self._rot_novo())
        lista = self._rotinas()
        grade = QRectF(area.left(), area.top() + 66, area.width(), area.height() - 66)
        if not lista:
            self._texto(p, grade, "Nenhuma rotina ainda. Clique em \"Nova rotina\".", 10, CINZA, QFont.Normal, Qt.AlignCenter)
            return
        p.save()
        p.setClipRect(grade)
        ch = 84.0
        self.rolagem = max(0.0, min(self.rolagem, max(0.0, len(lista) * (ch + 10) - grade.height())))
        fi = QFont()
        fi.setFamilies(["Segoe UI Symbol", "Segoe UI Emoji", "Segoe UI"])
        fi.setPixelSize(13)
        for i, rt in enumerate(lista):
            r = QRectF(grade.left(), grade.top() + i * (ch + 10) - self.rolagem, grade.width(), ch)
            if r.bottom() < grade.top() or r.top() > grade.bottom():
                continue
            self._cartao(p, r, 14, forte=self._sob(r))
            larg = r.width() - 290
            self._texto(p, QRectF(r.left() + 18, r.top() + 12, larg, 22), rt["nome"], 11, BRANCO, QFont.DemiBold)
            q = (rt.get("quando") or {}).get("tipo") or "voz"
            ic = {"voz": "🗣", "horario": "⏰", "ligar": "⏻"}.get(q, "🗣")
            quando = R.quando_texto(rt)
            fq = _fm(11, 500, "mono", 0.3)
            wq = min(larg, QFontMetrics(fq).horizontalAdvance(quando) + 44)
            pq = QRectF(r.left() + 18, r.top() + 38, wq, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(198, 250, 51, 90))
            p.drawRoundedRect(pq, 11, 11)
            self._texto(p, QRectF(pq.left() + 8, pq.top(), 18, pq.height()), ic, 0, BRANCO, alin=Qt.AlignCenter, elide=False, fonte=fi)
            self._texto(p, QRectF(pq.left() + 28, pq.top(), pq.width() - 34, pq.height()), quando, 0, BRANCO, fonte=fq)
            passos = rt.get("passos") or []
            self._texto(p, QRectF(r.left() + 18, r.top() + 62, larg, 16),
                        f"{len(passos)} {'ação' if len(passos) == 1 else 'ações'}: " + "  →  ".join(str(x) for x in passos), 8.5, CINZA)
            bx = QRectF(r.right() - 270, r.center().y() - 16, 106, 32)
            self._botao(p, bx, "▶  Executar", lambda n=rt["nome"]: self._rot_rodar(n))
            be = QRectF(r.right() - 156, r.center().y() - 16, 86, 32)
            self._botao(p, be, "Editar", lambda x=rt: self._rot_novo(x), forte=False)
            xr = QRectF(r.right() - 54, r.center().y() - 16, 32, 32)
            p.setPen(QPen(LINHA, 1))
            p.setBrush(QColor(180, 35, 24, 30) if self._sob(xr) else QColor("#FFFFFF"))
            p.drawEllipse(xr)
            self._texto(p, xr, "✕", 9, CINZA, QFont.Normal, Qt.AlignCenter)
            self.alvos.append((xr.intersected(grade), lambda n=rt["nome"]: self._rot_apagar(n)))
        p.restore()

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
    def _pg_comportamento(self, p, area, ac) -> None:
        self._texto(p, QRectF(area.left(), area.top(), area.width(), 30), "Comportamento", 16, BRANCO, QFont.Bold)
        self._texto(p, QRectF(area.left(), area.top() + 32, area.width(), 18), "Clique para ligar ou desligar. Vale na hora.", 9, CINZA)
        cfg = _cfg()
        y = area.top() + 66
        for chave, padrao, rot in TOGGLES:
            on = cfg.get(chave, padrao) is not False and bool(cfg.get(chave, padrao))
            r = QRectF(area.left(), y, area.width(), 44)
            self._cartao(p, r, 12, forte=self._sob(r))
            self._texto(p, QRectF(r.left() + 16, r.top(), r.width() - 90, r.height()), rot, 9.5, TINTA2)
            tr = QRectF(r.right() - 58, r.center().y() - 10, 40, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(ac.red(), ac.green(), ac.blue(), 210) if on else QColor(20, 28, 19, 38))
            p.drawRoundedRect(tr, 10, 10)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(tr.right() - 10 if on else tr.left() + 10, tr.center().y()), 7.5, 7.5)
            self.alvos.append((r, lambda c=chave, v=not on: (_salvar(c, v), self.update())))
            y += 52
        # o que antes ficava em "Ajustes avancados" da ilha (Personalidade)
        il = self.ilha
        nivel = str(cfg.get("sarcasmo", "leve")).lower()
        tom = str(cfg.get("tom", "amigo")).lower()
        tom = tom if tom in ("formal", "sarcastico") else "amigo"
        linhas = [
            ("Jeito de falar", [("Amigo", "amigo"), ("Sarcástico", "sarcastico"), ("Formal", "formal")], il._set_tom, lambda v: tom == v),
            ("Sarcasmo", [("Nenhum", "nenhum"), ("Leve", "leve"), ("Médio", "medio")], il._set_sarcasmo, lambda v: nivel == v),
            ("Ditado (Ctrl + Win)", [("Ligado", True), ("Desligado", False)], il._set_ditado,
             lambda v: (cfg.get("ditado", True) is not False) == v),
            ("Em prints e lives", [("Aparece", False), ("Esconde", True)], il._set_prints,
             lambda v: bool(cfg.get("esconder_dos_prints", False)) == v),
            ("Alarme de remédio", [("Forte", True), ("Simples", False)], lambda v: _salvar("alarme_remedio_max", v),
             lambda v: (cfg.get("alarme_remedio_max", True) is not False) == v),
            ("Alarme forte", [("Cartão", False), ("Tela toda", True)], lambda v: _salvar("alarme_tela_cheia", v),
             lambda v: bool(cfg.get("alarme_tela_cheia", False)) == v),
        ]
        y += 6
        self._texto(p, QRectF(area.left(), y, area.width(), 18), "PERSONALIDADE E ALARMES", 0, MUSGO, fonte=_fm(10, 500, "mono", 0.9))
        y += 26
        for rot, ops, fn, ativa in linhas:
            self._texto(p, QRectF(area.left(), y, 160, 28), rot, 9.5, TINTA2, QFont.DemiBold)
            self._chips(p, area.left() + 170, y, ops, ativa, lambda v, f=fn: (f(v), self.update()), area.width() - 170, ac)
            y += 36


    # --- Conexoes (antes em "Ajustes avancados" da ilha)
    _CONEXOES = [("google", "Google Agenda e Gmail", "Compromissos e e-mails num clique, com a sua conta Google"),
                 ("spotify", "Spotify", "Música, volume, capa e letra"),
                 ("todoist", "Todoist", "Tarefas e lembretes: ver, criar e concluir"),
                 ("trello", "Trello", "Tarefas como cartões, com prazo e anexos"),
                 ("whatsapp", "WhatsApp", "Mandar mensagens sem abrir o WhatsApp (sempre pergunta antes)"),
                 ("obsidian", "Obsidian e notas", "Responder com o que você já anotou no seu cofre"),
                 ("monday", "Monday", "Boards e itens: criar tarefas da ata"),
                 ("celular", "Celular", "Falar com o Jarvis pelo celular")]

    def _conectado(self, tipo, cfg) -> bool:
        if tipo == "obsidian":
            return bool(str(cfg.get("obsidian_vault", "")).strip())
        if tipo == "celular":
            return False
        if tipo == "monday":
            return bool(cfg.get("monday_token"))
        try:
            import jarvis_conexoes
            if tipo == "google":
                return jarvis_conexoes.conectado("agenda", cfg) or jarvis_conexoes.conectado("gmail", cfg)
            return jarvis_conexoes.conectado(tipo, cfg)
        except Exception:  # noqa: BLE001
            return False

    def _conectar(self, tipo) -> None:
        if tipo == "celular":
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

    _DESC_CONEXAO = {"google": "Agenda e Gmail num clique, com a sua conta Google"}

    def _desconectar(self, tipo, nome) -> None:
        """Sempre pergunta antes (regra 2 do projeto). Tira o acesso deste PC; a conta no app continua igual."""
        from PySide6.QtWidgets import QMessageBox
        caixa = QMessageBox(self)
        caixa.setWindowTitle("Desconectar")
        caixa.setText(f"Desconectar o {nome} deste Jarvis?")
        caixa.setInformativeText("O Jarvis para de usar esse app até você conectar de novo. Nada é apagado na sua conta.")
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
            if tipo == "google":
                try:
                    import jarvis_google
                    jarvis_google.desconectar()
                except Exception:  # noqa: BLE001
                    pass
                tirar("agenda_ics", "gmail_user", "gmail_senha", "gmail_refresh", "gmail_via_google")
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
        self._selo(p, tile.right() + 12, tile.top() + 26, ok, estado)
        if tipo == "obsidian" and ok:
            desc = "Cofre: " + str(cfg.get("obsidian_vault"))
        self._texto(p, QRectF(r.left() + pad, tile.bottom() + 9, r.width() - 2 * pad, 36), desc, 0, CINZA, fonte=_fm(12.5),
                    alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
        yb = r.bottom() - 14 - 30
        if breve:
            self._texto(p, QRectF(r.left() + pad, yb, r.width() - 2 * pad, 30), "Chega numa próxima versão", 0, CINZA,
                        fonte=_fm(12.5))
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
        nomes = {"google": "Google"}
        lig, disp, breve = [], [], []
        for tipo, nome, desc in self._CONEXOES:
            item = (tipo, nomes.get(tipo, nome), self._DESC_CONEXAO.get(tipo, desc))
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
        p.translate(hero.right() - 262, hero.top() + 14 + math.sin(t * 1.3) * 2.5)
        p.scale(0.9, 0.9)
        _robo(p, t)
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
        import jarvis_paineis as N
        pop = _pop()
        self._texto(p, QRectF(area.left(), area.top(), area.width(), 30), "Atalhos rápidos", 16, BRANCO, QFont.Bold)
        brutos = self._atalhos_brutos()
        self._texto(p, QRectF(area.left(), area.top() + 32, area.width(), 18),
                    f"Escolha até 6 entre os programas instalados no seu PC. Eles aparecem no Início da ilha ({len(brutos)}/6).", 9, CINZA)
        # escolhidos
        x, y = area.left(), area.top() + 62
        ativos = N.atalhos_ativos()
        for i, (nome, tipo, alvo) in enumerate(ativos):
            w = QFontMetrics(_f(9, QFont.DemiBold)).horizontalAdvance(nome) + 66
            if x + w > area.right():
                x, y = area.left(), y + 40
            r = QRectF(x, y, w, 32)
            self._cartao(p, r, 16, forte=True)
            pm = N.icone_atalho(nome, tipo, alvo)
            if pm is not None:
                p.drawPixmap(QRectF(r.left() + 8, r.center().y() - 10, 20, 20).toRect(), pm.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self._texto(p, QRectF(r.left() + 34, r.top(), w - 62, r.height()), nome, 9, BRANCO, QFont.DemiBold)
            rx = QRectF(r.right() - 26, r.top() + 4, 22, 24)
            self._texto(p, rx, "✕", 8.5, TINTA2, QFont.Normal, Qt.AlignCenter)
            idx = self._indice_bruto(brutos, nome, tipo, alvo)
            self.alvos.append((rx, lambda k=idx: self._remover_indice(k)))
            x += w + 8
        if not ativos:
            self._texto(p, QRectF(area.left(), y, area.width(), 30), "Nenhum atalho escolhido. Clique nos programas abaixo.", 9, CINZA2)
        ytop = y + 48
        # sites
        self._texto(p, QRectF(area.left(), ytop, 300, 18), "Sites e serviços", 9.5, TINTA2, QFont.DemiBold)
        x, y2 = area.left(), ytop + 24
        for nome, tipo, alvo in N.PRESETS:
            if tipo != "site":
                continue
            on = nome in brutos
            w = QFontMetrics(_f(9, QFont.DemiBold)).horizontalAdvance(nome) + 30
            if x + w > area.right():
                x, y2 = area.left(), y2 + 36
            r = QRectF(x, y2, w, 28)
            p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 190) if on else QColor(20, 28, 19, 30), 1))
            p.setBrush(QColor(ac.red(), ac.green(), ac.blue(), 80) if on else QColor(20, 28, 19, 12))
            p.drawRoundedRect(r, 14, 14)
            self._texto(p, r, nome, 9, BRANCO if on else TINTA2, QFont.DemiBold, Qt.AlignCenter)
            self.alvos.append((r, lambda n=nome: self._alternar_preset(n)))
            x += w + 8
        # busca + grade de apps
        yb = y2 + 46
        self.busca.setGeometry(int(area.left()), int(yb), int(min(420, area.width())), 34)
        self._texto(p, QRectF(area.left() + 440, yb, area.width() - 440, 34),
                    f"{len(self._filtrados)} programas", 8.5, CINZA2, QFont.Normal, Qt.AlignRight | Qt.AlignVCenter)
        grade = QRectF(area.left(), yb + 46, area.width(), area.bottom() - (yb + 46))
        p.save()
        p.setClipRect(grade)
        cols, gap = 3, 10.0
        cw = (grade.width() - gap * (cols - 1)) / cols
        ch = 52.0
        linhas = (len(self._filtrados) + cols - 1) // cols
        self.rolagem = max(0.0, min(self.rolagem, max(0.0, linhas * (ch + 8) - grade.height())))
        ids = {it["id"] for it in brutos if isinstance(it, dict)}
        if not self._filtrados:
            self._texto(p, grade, "Carregando a lista de programas do Windows…" if (pop is None or pop._APPS.get("carregando") or not pop._APPS.get("lista")) else "Nada encontrado.",
                        10, CINZA, QFont.Normal, Qt.AlignCenter)
        for i, a in enumerate(self._filtrados):
            r = QRectF(grade.left() + (i % cols) * (cw + gap), grade.top() + (i // cols) * (ch + 8) - self.rolagem, cw, ch)
            if r.bottom() < grade.top() or r.top() > grade.bottom():
                continue
            on = a["id"] in ids
            self._cartao(p, r, 12, forte=on or self._sob(r))
            if on:
                p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 200), 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(r, 12, 12)
            ic = QRectF(r.left() + 12, r.center().y() - 15, 30, 30)
            pm = pop.icone_app(a) if pop is not None else None
            if pm is not None:
                p.drawPixmap(ic.toRect(), pm.scaled(60, 60, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                try:
                    pop._distintivo(p, ic, a["nome"], raio=9)
                except Exception:  # noqa: BLE001
                    pass
            self._texto(p, QRectF(r.left() + 52, r.top(), r.width() - 90, r.height()), a["nome"], 9.5, TINTA2)
            if on:
                p.setPen(QPen(ac, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                cx, cy = r.right() - 22, r.center().y()
                p.drawLine(QPointF(cx - 5, cy), QPointF(cx - 1.5, cy + 4))
                p.drawLine(QPointF(cx - 1.5, cy + 4), QPointF(cx + 5, cy - 4))
            self.alvos.append((r.intersected(grade), lambda a=a: self._alternar_app(a)))
        p.restore()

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
        if self._pag_press(pos):
            return
        if pos.y() < 52:
            self.arr_janela = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e) -> None:
        if self._pag_move(e.position()):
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

"""Jarvis: responder/mandar mensagem no WhatsApp com confirmacao ("posso mandar?").

Gratis e sem API: o Jarvis entende o pedido por voz, mostra o rascunho num card na ilha e so envia depois do "Sim, manda"
(botao ou voz). O envio usa o WhatsApp Desktop do Windows:
  - se o contato estiver em jarvis_config.json -> "contatos_whatsapp": {"jose angelo": "5511999999999"}, abre a conversa
    direto pelo link whatsapp://send?phone=...&text=... e aperta Enter (mais confiavel);
  - senao, busca o nome com Ctrl+F no WhatsApp Desktop, abre o primeiro resultado, cola o texto e aperta Enter.
Antes de cada tecla ele confere que a janela em foco e a do WhatsApp; se nao for, cancela e avisa.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import threading
import time
import unicodedata
import urllib.parse

ESTADO = {"ativo": False, "etapa": "", "contato": "", "texto": "", "erro": "", "gen": 0}
_CFG = {"ui": None, "config": None, "notifs": None}


def configurar(ui=None, config=None, notifs=None) -> None:
    if ui is not None:
        _CFG["ui"] = ui
    if config is not None:
        _CFG["config"] = config
    if notifs is not None:
        _CFG["notifs"] = notifs


def _ui(estado: str, texto: str = "") -> None:
    fn = _CFG["ui"]
    if fn:
        try:
            fn(estado, texto)
        except Exception:  # noqa: BLE001
            pass


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower().strip()


# ------------------------------------------------------------------ entender o pedido
_PARA = r"(?:pra|para|pro|pra o|para o|pra a|para a|ao|a)"
_RE_MANDAR = re.compile(
    r"(?:manda|mande|envia|envie|escreve|escreva|manda ai|enviar|mandar)\s+(?:uma?\s+)?(?:mensagem|msg|zap|whats\w*)?\s*"
    r"(?:no\s+(?:zap|whats\w*)\s+)?" + _PARA + r"\s+(?P<c>.+?)\s*(?:no\s+(?:zap|whats\w*)\s*)?"
    r"(?:,|:|\s)\s*(?:dizendo|falando|escrevendo|perguntando|avisando|que)\s*[:,]?\s+(?P<m>.+)$", re.I)
_RE_RESPONDER = re.compile(
    r"(?:responde|responda|responder|retruca|manda de volta)\s+(?:a\s+|o\s+)?(?P<c>.+?)?\s*"
    r"(?:dizendo|falando|com|escrevendo)\s*[:,]?\s+(?P<m>.+)$", re.I)
_RE_AVISAR = re.compile(
    r"(?:diz|diga|fala|fale|avisa|avise|pergunta|pergunte|manda dizer)\s+(?:pra|para|pro|ao|o|a)\s+(?P<c>[^,:]+?)\s+(?:no\s+(?:zap|whats\w*)\s+)?"
    r"(?P<w>que|se|o que|como|quando|onde)\s+(?P<m>.+)$", re.I)


def _ultimo_contato() -> str:
    for n in reversed(_CFG["notifs"] or []):
        if "whatsapp" in _sem_acento(str(n.get("app", ""))) or "whatsapp" in _sem_acento(str(n.get("aumid", ""))):
            return str(n.get("titulo", "")).strip()
    return ""


def extrair(fala: str):
    """(contato, texto) do pedido, ou None. 'responde dizendo X' usa o remetente da ultima notificacao do WhatsApp."""
    f = re.sub(r"\s+", " ", fala or "").strip(" .!")
    m = _RE_MANDAR.search(f)
    contato = texto = ""
    if m:
        contato, texto = m.group("c"), m.group("m")
    elif _RE_AVISAR.search(f):
        m = _RE_AVISAR.search(f)
        contato = m.group("c")
        texto = (m.group("w") + " " if m.group("w").lower() != "que" else "") + m.group("m")
    else:
        m = _RE_RESPONDER.search(f)
        if m:
            contato, texto = (m.group("c") or ""), m.group("m")
    if not texto:
        return None
    contato = re.sub(r"(?i)\b(no|pelo|via)\s+(zap|whats\w*)\b", "", contato).strip(" ,.")
    contato = re.sub(r"(?i)^(a|o|ao|pra|para|pro)\s+", "", contato).strip()
    if not contato or re.fullmatch(r"(?i)(ele|ela|esse cara|essa pessoa|la|ai|isso)", contato):
        contato = _ultimo_contato()
    if not contato:
        return None
    texto = re.sub(r"(?i)^que\s+", "", texto.strip(" ,"))
    if texto and texto[-1] not in ".!?" and re.match(r"(?i)(o que|como|quando|onde|quem|por que|porque|qual|quais|quanto|quantos|que horas)\b", texto):
        texto += "?"
    return contato, texto[:1].upper() + texto[1:]


# ------------------------------------------------------------------ fluxo: preparar -> confirmar/cancelar
def preparar(contato: str, texto: str):
    ESTADO["gen"] += 1
    ESTADO.update({"ativo": True, "etapa": "confirmando", "contato": contato, "texto": texto, "erro": ""})
    _ui("zap", json.dumps({"gen": ESTADO["gen"]}))
    return True, f"Mando pro {contato}: {texto}. Posso enviar?"


def aguardando() -> bool:
    return bool(ESTADO["ativo"] and ESTADO["etapa"] == "confirmando")


def cancelar() -> None:
    ESTADO["gen"] += 1
    ESTADO.update({"ativo": False, "etapa": ""})


def confirmar() -> None:
    if not aguardando():
        return
    ESTADO["etapa"] = "enviando"
    gen = ESTADO["gen"]
    threading.Thread(target=_enviar_thread, args=(gen,), daemon=True).start()


def _enviar_thread(gen: int) -> None:
    contato, texto = ESTADO["contato"], ESTADO["texto"]
    erro = ""
    try:
        erro = enviar(contato, texto)
    except Exception as e:  # noqa: BLE001
        erro = f"falhou: {str(e)[:60]}"
    if ESTADO["gen"] != gen:
        return
    if erro:
        ESTADO["etapa"], ESTADO["erro"] = "erro", erro
        time.sleep(4.0)
    else:
        ESTADO["etapa"] = "enviado"
        time.sleep(2.4)
    if ESTADO["gen"] == gen:
        ESTADO.update({"ativo": False, "etapa": ""})


# ------------------------------------------------------------------ envio pelo WhatsApp Desktop
_VK = {"ctrl": 0x11, "enter": 0x0D, "f": 0x46, "v": 0x56, "down": 0x28}


def _tecla(*nomes: str) -> None:
    u = ctypes.windll.user32
    vks = [_VK[n] for n in nomes]
    for vk in vks:
        u.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        u.keybd_event(vk, 0, 2, 0)
    time.sleep(0.12)


def _titulo_foco() -> str:
    u = ctypes.windll.user32
    h = u.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    u.GetWindowTextW(h, buf, 256)
    return buf.value


def _whatsapp_em_foco(espera: float = 5.0) -> bool:
    fim = time.time() + espera
    while time.time() < fim:
        if "whatsapp" in _titulo_foco().lower():
            return True
        time.sleep(0.25)
    return False


def _clip_ler() -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=8, check=False)
    return (r.stdout or "").rstrip("\r\n")


def _clip_escrever(txt: str) -> None:
    subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $env:JARVIS_ZAP"],
                   env={**os.environ, "JARVIS_ZAP": txt}, capture_output=True, timeout=8, check=False)


def _colar(txt: str) -> None:
    _clip_escrever(txt)
    time.sleep(0.15)
    _tecla("ctrl", "v")
    time.sleep(0.25)


def _fone_do_contato(contato: str) -> str:
    cfg = (_CFG["config"]() if _CFG["config"] else {}) or {}
    mapa = cfg.get("contatos_whatsapp") or {}
    chave = _sem_acento(contato)
    for nome, fone in mapa.items():
        n = _sem_acento(str(nome))
        if n == chave or n in chave or chave in n:
            return re.sub(r"\D", "", str(fone))
    return ""


def enviar(contato: str, texto: str) -> str:
    """Devolve "" se enviou, ou a mensagem de erro."""
    if os.name != "nt":
        return "so funciona no Windows"
    antigo = ""
    try:
        antigo = _clip_ler()
    except Exception:  # noqa: BLE001
        pass
    try:
        fone = _fone_do_contato(contato)
        if fone:
            os.startfile("whatsapp://send?phone=" + fone + "&text=" + urllib.parse.quote(texto))  # noqa: S606
            if not _whatsapp_em_foco(7.0):
                return "nao consegui abrir o WhatsApp"
            time.sleep(1.6)
            if not _whatsapp_em_foco(1.0):
                return "o WhatsApp saiu de foco"
            _tecla("enter")
            return ""
        os.startfile("whatsapp:")  # noqa: S606
        if not _whatsapp_em_foco(7.0):
            return "nao consegui abrir o WhatsApp"
        time.sleep(1.2)
        _tecla("ctrl", "f")
        time.sleep(0.5)
        if not _whatsapp_em_foco(1.0):
            return "o WhatsApp saiu de foco"
        _colar(contato)
        time.sleep(1.5)
        if not _whatsapp_em_foco(1.0):
            return "o WhatsApp saiu de foco"
        _tecla("enter")                    # abre o primeiro resultado da busca
        time.sleep(1.0)
        if not _whatsapp_em_foco(1.0):
            return "o WhatsApp saiu de foco"
        _colar(texto)
        time.sleep(0.3)
        _tecla("enter")
        return ""
    finally:
        if antigo:
            try:
                _clip_escrever(antigo)
            except Exception:  # noqa: BLE001
                pass


# ------------------------------------------------------------------ caixa de entrada (previa das mensagens)
CAIXA: list = []      # ultimas mensagens do WhatsApp vindas das notificacoes: {contato, texto, audio, dur, t}
_RE_AUDIO = re.compile(r"(🎤|🎙|🎧|mensagem de voz|voice message|\báudio\b|\baudio\b)", re.I)


def registrar_msg(n: dict) -> dict:
    """Guarda a mensagem (da notificacao do Windows) e devolve {contato, texto, audio, dur, t}."""
    contato = str(n.get("titulo", "")).strip()
    texto = str(n.get("texto", "")).strip()
    audio = bool(_RE_AUDIO.search(texto))
    m = re.search(r"\b(\d{1,2}:\d{2})\b", texto)
    info = {"contato": contato, "texto": texto, "audio": audio, "dur": m.group(1) if (audio and m) else "", "t": time.time()}
    CAIXA.append(info)
    del CAIXA[:-12]
    return info


def ultimo_audio() -> str:
    """Contato do audio mais recente (ou da mensagem mais recente, se nao houver audio)."""
    for i in reversed(CAIXA):
        if i["audio"]:
            return i["contato"]
    return CAIXA[-1]["contato"] if CAIXA else ""


def enviar_agora(contato: str, texto: str) -> None:
    """Resposta digitada pelo proprio usuario: envia direto (sem o 'posso mandar?'), mostrando enviando/enviado no card."""
    ESTADO["gen"] += 1
    ESTADO.update({"ativo": True, "etapa": "enviando", "contato": contato, "texto": texto, "erro": ""})
    _ui("zap", json.dumps({"gen": ESTADO["gen"]}))
    threading.Thread(target=_enviar_thread, args=(ESTADO["gen"],), daemon=True).start()


def abrir_conversa(contato: str) -> str:
    """Abre a conversa no WhatsApp Desktop (para ouvir os audios, por exemplo). Devolve "" ou o erro."""
    if os.name != "nt":
        return "so funciona no Windows"
    fone = _fone_do_contato(contato)
    try:
        if fone:
            os.startfile("whatsapp://send?phone=" + fone)  # noqa: S606
            return "" if _whatsapp_em_foco(7.0) else "nao consegui abrir o WhatsApp"
        os.startfile("whatsapp:")  # noqa: S606
        if not _whatsapp_em_foco(7.0):
            return "nao consegui abrir o WhatsApp"
        if not contato:
            return ""
        antigo = ""
        try:
            antigo = _clip_ler()
        except Exception:  # noqa: BLE001
            pass
        try:
            time.sleep(1.2)
            _tecla("ctrl", "f")
            time.sleep(0.5)
            if not _whatsapp_em_foco(1.0):
                return "o WhatsApp saiu de foco"
            _colar(contato)
            time.sleep(1.5)
            if not _whatsapp_em_foco(1.0):
                return "o WhatsApp saiu de foco"
            _tecla("enter")
        finally:
            if antigo:
                try:
                    _clip_escrever(antigo)
                except Exception:  # noqa: BLE001
                    pass
        return ""
    except Exception as e:  # noqa: BLE001
        return str(e)[:60]


def abrir_conversa_async(contato: str) -> None:
    threading.Thread(target=abrir_conversa, args=(contato,), daemon=True).start()


# ------------------------------------------------------------------ voz: "sim, manda" / "nao"
_RE_SIM = re.compile(r"^(?:jarvis[, ]*)?(?:sim|pode|pode mandar|pode enviar|manda|manda ai|envia|enviar|confirma|isso|bora|claro|fechou|beleza|ok)\b")
_RE_NAO = re.compile(r"^(?:jarvis[, ]*)?(?:nao|cancela|cancelar|deixa|deixa quieto|esquece|para|melhor nao)\b")


def resposta_por_voz(t: str):
    """'sim' / 'nao' / None para a fala (ja sem acento), enquanto aguarda confirmacao."""
    t = re.sub(r"[,.!?;]", " ", t or "").strip()
    t = re.sub(r"\s+", " ", t)
    if len(t) > 40:
        return None
    if _RE_NAO.match(t):
        return "nao"
    if _RE_SIM.match(t):
        return "sim"
    return None

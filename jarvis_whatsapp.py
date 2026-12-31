"""Jarvis: responder/mandar mensagem no WhatsApp com confirmacao ("posso mandar?").

O Jarvis entende o pedido por voz, mostra o rascunho num card na ilha e so envia depois do "Sim, manda" (botao ou voz).
Se o WAHA estiver conectado (jarvis_waha.py, Ajustes > WhatsApp), o envio sai por ele: o card ja mostra o nome do
contato que o WAHA achou, e nada de teclas ou area de transferencia. Sem WAHA (ou se ele nao achar o contato), o envio
usa o WhatsApp Desktop do Windows, como antes:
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

ESTADO = {"ativo": False, "etapa": "", "contato": "", "texto": "", "erro": "", "gen": 0, "chat_id": "", "arquivo": ""}
_CFG = {"ui": None, "config": None, "notifs": None, "salvar": None}


def configurar(ui=None, config=None, notifs=None, salvar=None) -> None:
    if salvar is not None:
        _CFG["salvar"] = salvar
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
_COM_TEXTO = r"com\s+(?:o\s+|a\s+|um\s+|uma\s+)?(?:l?embrete|recado|texto|aviso|mensagem)(?:\s+(?:de|que|dizendo))?"
_RE_MANDAR = re.compile(
    r"(?:manda ai|manda|mande|mandar|mando|envia|envie|enviar|envio|enviu|escreve|escreva|escrever)\s+(?:uma?\s+)?(?:mensagem|msg|zap|whats\w*)?\s*"
    r"(?:no\s+(?:zap|whats\w*)\s+)?" + _PARA + r"\s+(?P<c>.+?)\s*(?:no\s+(?:zap|whats\w*)\s*)?"
    r"(?:,|:|\s)\s*(?P<k>dizendo|falando|escrevendo|perguntando|avisando|que|" + _COM_TEXTO + r")\s*[:,]?\s+(?P<m>.+)$", re.I)
# sem o texto ("quero mandar uma mensagem pra mim"): o Jarvis pergunta o que escrever
_RE_SO_CONTATO = re.compile(
    r"(?:manda|mande|mandar|mando|envia|envie|enviar|envio|enviu|escreve|escreva|escrever)\s+(?:uma?\s+)?(?:mensagem|msg|zap|whats\w*)\s*"
    r"(?:no\s+(?:zap|whats\w*)\s+)?" + _PARA + r"\s+(?P<c>[^,.!?]{1,40}?)\s*(?:no\s+(?:zap|whats\w*))?\s*[.!?]*$", re.I)
_RE_RESPONDER = re.compile(
    r"(?:responde|responda|responder|retruca|manda de volta)\s+(?:a\s+|o\s+)?(?P<c>.+?)?\s*"
    r"(?:dizendo|falando|com|escrevendo)\s*[:,]?\s+(?P<m>.+)$", re.I)
_RE_AVISAR = re.compile(
    r"(?P<v>diz|diga|fala|fale|avisa|avise|pergunta|pergunte|manda dizer)\s+(?:pra|para|pro|ao|o|a)\s+(?P<c>[^,:]+?)\s+(?:no\s+(?:zap|whats\w*)\s+)?"
    r"(?P<w>que|se|o que|como|quando|onde)\s+(?P<m>.+)$", re.I)


# mensagem para a propria pessoa ("manda pra mim dizendo...", "me manda uma mensagem dizendo..."): vai para o
# "Voce" do WhatsApp (a conversa consigo mesmo), achado pelo WAHA
EU = "você mesmo"
_RE_EU = re.compile(r"(?i)(mim|eu|voce|você|voce mesmo|você mesmo|(?:mim|eu) mesm[oa]|meu (?:numero|número|whats\w*|zap|celular))")
_RE_ME_MANDA = re.compile(r"(?i)^(?:jarvis[, ]*)?me\s+(?:manda|mande|mando|envia|envie|envio|enviu|escreve|escreva)\s+(?:uma\s+)?(?:mensagem|msg|lembrete)?\s*"
                          r"(?:no\s+(?:zap|whats\w*)\s+)?(?:dizendo|falando|escrevendo|com|que)\s+(?P<m>.+)$")


def _pergunta(palavra: str, resto: str) -> str:
    """'pergunta pra Julia se ela vem hoje' -> 'Você vem hoje?': a pergunta vai direto para a pessoa (segunda pessoa)."""
    resto = re.sub(r"(?i)\b(ele|ela)\b", "você", resto.strip(" .!"), count=1)
    texto = resto if palavra.lower() in ("se", "") else f"{palavra} {resto}"
    return texto if texto.endswith("?") else texto + "?"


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
        if m.group("k").lower() == "perguntando":
            p = re.match(r"(?i)(se|o que|como|quando|onde|que)\s+(.+)$", texto)
            texto = _pergunta(p.group(1), p.group(2)) if p else _pergunta("", texto)
    elif _RE_AVISAR.search(f):
        m = _RE_AVISAR.search(f)
        contato = m.group("c")
        if m.group("v").lower().startswith("pergunt"):
            texto = _pergunta(m.group("w"), m.group("m"))
        else:
            texto = (m.group("w") + " " if m.group("w").lower() != "que" else "") + m.group("m")
    else:
        m = _RE_ME_MANDA.search(f)
        if m:
            contato, texto = EU, m.group("m")
        else:
            m = _RE_RESPONDER.search(f)
            if m:
                contato, texto = (m.group("c") or ""), m.group("m")
    if not texto:
        m = _RE_SO_CONTATO.search(f)
        if not m:
            return None
        contato, texto = m.group("c"), ""
    contato = re.sub(r"(?i)\b(no|pelo|via)\s+(zap|whats\w*)\b", "", contato).strip(" ,.")
    contato = re.sub(r"(?i)^(a|o|ao|pra|para|pro)\s+", "", contato).strip()
    if _RE_EU.fullmatch(contato):
        contato = EU
    if not contato or re.fullmatch(r"(?i)(ele|ela|esse cara|essa pessoa|la|ai|isso)", contato):
        contato = _ultimo_contato()
    if not contato:
        return None
    texto = re.sub(r"(?i)^que\s+", "", texto.strip(" ,"))
    if texto and texto[-1] not in ".!?" and re.match(r"(?i)(o que|como|quando|onde|quem|por que|porque|qual|quais|quanto|quantos|que horas)\b", texto):
        texto += "?"
    return contato, texto[:1].upper() + texto[1:]


# ------------------------------------------------------------------ fluxo: preparar -> confirmar/cancelar
def _cfg() -> dict:
    return (_CFG["config"]() if _CFG["config"] else {}) or {}


def _waha():
    """Modulo do WAHA, so se ele estiver ligado no config (senao None e tudo segue pelo WhatsApp Desktop)."""
    try:
        import jarvis_waha
        return jarvis_waha if jarvis_waha.ativo(_cfg()) else None
    except Exception:  # noqa: BLE001
        return None


PEDINDO_TEXTO = {"contato": "", "t": 0.0}   # "o que eu escrevo?": a proxima fala vira a mensagem


def esperando_texto() -> str:
    """Contato que esta esperando o texto da mensagem (ate 60 s depois da pergunta), ou ""."""
    if PEDINDO_TEXTO["contato"] and time.time() - PEDINDO_TEXTO["t"] < 60:
        return PEDINDO_TEXTO["contato"]
    PEDINDO_TEXTO["contato"] = ""
    return ""


def preparar(contato: str, texto: str):
    chat_id = ""
    PEDINDO_TEXTO["contato"] = ""
    if not str(texto or "").strip():
        eu_mesmo = contato == EU or bool(_RE_EU.fullmatch(contato.strip()))
        PEDINDO_TEXTO.update({"contato": EU if eu_mesmo else contato, "t": time.time()})
        return True, "O que eu escrevo na mensagem para você?" if eu_mesmo else f"O que eu escrevo para {contato}?"
    w = _waha()
    if contato == EU or _RE_EU.fullmatch(contato.strip()):
        try:
            c = w.config(_cfg()) if w else None
            eu = w.eu(c) if (w and w.pronto(c)) else {}
        except Exception:  # noqa: BLE001
            eu = {}
        if not eu.get("id"):
            return False, ("Para mandar mensagem para você mesmo, o WhatsApp precisa estar conectado pelo WAHA "
                           "(Ajustes › WhatsApp). Agora ele não respondeu.")
        ESTADO["gen"] += 1
        ESTADO.update({"arquivo": "", "ativo": True, "etapa": "confirmando", "contato": "Você", "texto": texto, "erro": "",
                       "chat_id": str(eu["id"]), "foto": None, "eu": True})
        _ui("zap", json.dumps({"gen": ESTADO["gen"]}))
        _buscar_foto(w, str(eu["id"]), ESTADO["gen"])
        return True, f"Mando para você mesmo: {texto}. Posso enviar?"
    if w:                                   # com WAHA, o card ja mostra o contato que ele achou ("ze" -> "Ze Angelo")
        try:
            if w.pronto(w.config(_cfg())):
                achado = w.resolver(contato, _fone_do_contato(contato), _cfg())
                if not achado:
                    # nao cai na busca as cegas do WhatsApp Desktop: ela abriria o primeiro resultado (pessoa errada)
                    return False, (f"Não achei {contato} no seu WhatsApp. Fale o nome do jeito que está salvo no celular, "
                                   "ou mande uma mensagem para a pessoa uma vez para ela aparecer nas conversas.")
                chat_id, contato = achado[0], achado[1] or contato
        except Exception:  # noqa: BLE001
            pass
    ESTADO["gen"] += 1
    ESTADO.update({"ativo": True, "etapa": "confirmando", "contato": contato, "texto": texto, "erro": "", "chat_id": chat_id,
                   "foto": None, "eu": False, "arquivo": ""})
    _ui("zap", json.dumps({"gen": ESTADO["gen"]}))
    if chat_id and w:
        _buscar_foto(w, chat_id, ESTADO["gen"])
    return True, f"Mando pro {contato}: {texto}. Posso enviar?"


def preparar_arquivo(contato: str, fone: str, texto: str, arquivo: str, detalhe: str = "", origem: str = "", aviso: str = ""):
    """Boleto (PDF que ja existe) para um numero certo: mostra arquivo, nome e numero no cartao e espera o ok."""
    PEDINDO_TEXTO["contato"] = ""
    ESTADO["gen"] += 1
    ESTADO.update({"ativo": True, "etapa": "confirmando", "contato": contato, "texto": texto, "erro": "", "chat_id": "", "foto": None,
                   "eu": False, "arquivo": arquivo, "fone": fone, "detalhe": detalhe, "origem": origem, "aviso": aviso})
    _ui("zap", json.dumps({"gen": ESTADO["gen"]}))
    final = " ".join(fone[-4:])
    return True, (f"Boleto para {contato}, numero final {final}. " + (f"Atenção: {aviso}. " if aviso else "") + "Confira na ilha. Posso enviar?")


def _buscar_foto(w, chat_id: str, gen: int) -> None:
    """Foto do contato para o card (pelo WAHA), sem atrasar o card: chega e a ilha desenha no lugar da letra."""
    def tarefa():
        try:
            dados = w.foto(chat_id, _cfg())
        except Exception:  # noqa: BLE001
            dados = None
        if dados and ESTADO["gen"] == gen:
            ESTADO["foto"] = dados
    threading.Thread(target=tarefa, daemon=True).start()


def aguardando() -> bool:
    return bool(ESTADO["ativo"] and ESTADO["etapa"] == "confirmando")


RESULTADO: dict = {}   # gen -> "enviado" | "cancelado" | "erro: ..." (as rotinas esperam por isso)


def esperar_resultado(gen: int, limite: float = 180.0) -> str:
    """Espera o "sim"/"nao" do rascunho `gen`. Devolve "enviado", "cancelado", "sem_resposta" ou "erro: ..."."""
    fim = time.time() + limite
    while time.time() < fim:
        if gen in RESULTADO:
            return RESULTADO.pop(gen)
        if ESTADO["gen"] != gen:          # outro rascunho tomou o lugar deste: este nao foi enviado
            return RESULTADO.pop(gen, "cancelado")
        time.sleep(0.3)
    if ESTADO["gen"] == gen and aguardando():
        cancelar()
    RESULTADO.pop(gen, None)
    return "sem_resposta"


def cancelar() -> None:
    if aguardando():
        RESULTADO[ESTADO["gen"]] = "cancelado"
    ESTADO["gen"] += 1
    ESTADO.update({"ativo": False, "etapa": ""})


def confirmar() -> None:
    if not aguardando():
        return
    ESTADO["etapa"] = "enviando"
    gen = ESTADO["gen"]
    threading.Thread(target=_enviar_thread, args=(gen,), daemon=True).start()


def _enviar_thread(gen: int) -> None:
    contato, texto, chat_id = ESTADO["contato"], ESTADO["texto"], ESTADO.get("chat_id", "")
    erro = ""
    try:
        arq, fone = ESTADO.get("arquivo"), ESTADO.get("fone", "")
        erro = _enviar_arquivo(contato, fone, texto, arq) if arq else enviar(contato, texto, chat_id)
        if arq and not erro:
            _guardar_contato(contato, fone)      # so depois de enviado: da proxima vez nao pergunta o numero
    except Exception as e:  # noqa: BLE001
        erro = f"falhou: {str(e)[:60]}"
    RESULTADO[gen] = f"erro: {erro}" if erro else "enviado"
    for g in [g for g in RESULTADO if g < gen - 20]:
        RESULTADO.pop(g, None)
    if ESTADO["gen"] != gen:
        return
    if erro:
        ESTADO["etapa"], ESTADO["erro"] = "erro", erro
        time.sleep(14.0 if ESTADO.get("arquivo") else 4.0)
    else:
        ESTADO["etapa"] = "enviado"
        limpar_caixa(contato)            # respondeu: a conversa sai do cartao do Inicio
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


def enviar(contato: str, texto: str, chat_id: str = "") -> str:
    """Devolve "" se enviou, ou a mensagem de erro. Tenta o WAHA primeiro; o WhatsApp Desktop fica de reserva."""
    erro_waha = ""
    w = _waha()
    if w:
        enviou, erro_waha, reserva = w.enviar(contato, texto, chat_id, _fone_do_contato(contato), _cfg())
        if enviou:
            return ""
        if not reserva or ESTADO.get("eu"):  # pode ter saido (nao duplica) / "para mim" so existe pelo WAHA
            return erro_waha
    erro = _enviar_desktop(contato, texto)
    return erro_waha if (erro and erro_waha) else erro


def _enviar_desktop(contato: str, texto: str) -> str:
    """Envio pelo WhatsApp Desktop (teclas). Devolve "" se enviou, ou a mensagem de erro."""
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


def _guardar_contato(contato: str, fone: str) -> None:
    cfg = _cfg()
    mapa = dict(cfg.get("contatos_whatsapp") or {})
    if fone and mapa.get(contato) != fone and _CFG.get("salvar"):
        mapa[contato] = fone
        _CFG["salvar"]("contatos_whatsapp", mapa)


class _Tela:
    """Le os textos da janela do WhatsApp pela acessibilidade do Windows (aqui no PC, sem imagem da tela)."""

    def __init__(self):
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        try:
            from comtypes.gen import UIAutomationClient as U
        except ImportError:
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as U
        self.a = comtypes.client.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=U.IUIAutomation)

    def ler(self) -> tuple:
        """(todos os textos, textos dentro das caixas de escrever), sem acento e juntos."""
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        req = self.a.CreateCacheRequest()
        for p in (30001, 30003, 30005, 30045):
            req.AddProperty(p)
        r = self.a.ElementFromHandle(u.GetForegroundWindow()).FindAllBuildCache(4, self.a.RawViewCondition, req)
        tudo, caixas, soltos = [], [], []
        for k in range(min(r.Length, 8000)):
            e = r.GetElement(k)
            nome, ret = e.CachedName or "", e.CachedBoundingRectangle
            if nome:
                tudo.append(nome)
                soltos.append((nome, (ret.left + ret.right) / 2, (ret.top + ret.bottom) / 2))
            if e.CachedControlType == 50004:
                caixas.append((ret.left - 2, ret.top - 2, ret.right + 2, ret.bottom + 2))
                tudo.append(str(e.GetCachedPropertyValue(30045) or ""))
                soltos.append((tudo[-1], (ret.left + ret.right) / 2, (ret.top + ret.bottom) / 2))
        dentro = [n for n, x, y in soltos if any(a <= x <= c and b <= y <= d for a, b, c, d in caixas)]
        return _junto(" ".join(tudo)), _junto(" ".join(dentro))


def _junto(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _sem_acento(s))


_RE_SEM_WHATS = re.compile(r"naoestanowhatsapp|numerodetelefone.{0,40}invalido|isntonwhatsapp|phonenumbershared.{0,30}invalid")


def _enviar_arquivo(contato: str, fone: str, texto: str, arquivo: str) -> str:
    """Anexa o arquivo na conversa do numero e envia. Devolve "" ou o erro.
    Confere cada passo na tela antes de seguir: (1) o rascunho com ESTA mensagem apareceu na caixa de escrever, ou seja, a
    conversa aberta e a do numero certo; (2) a previa mostra o nome do arquivo. Sem conferir, nao aperta Enter."""
    if os.name != "nt":
        return "só funciona no Windows"
    if not os.path.isfile(arquivo):
        return "o arquivo do boleto não está mais lá"
    try:
        tela = _Tela()
    except Exception as e:  # noqa: BLE001
        print("[boleto] acessibilidade:", str(e)[:100])
        return "não consegui conferir a tela do WhatsApp, então não enviei"
    antigo = ""
    try:
        antigo = _clip_ler()
    except Exception:  # noqa: BLE001
        pass
    marca, nome = _junto(texto)[:48], _junto(os.path.splitext(os.path.basename(arquivo))[0])[:24]

    def esperar(cond, limite: float) -> bool:
        fim = time.time() + limite
        while time.time() < fim:
            if not _whatsapp_em_foco(1.5):
                return False
            try:
                if cond(*tela.ler()):
                    return True
            except Exception as e:  # noqa: BLE001
                print("[boleto] leitura:", str(e)[:80])
            time.sleep(0.4)
        return False
    invalido = [False]

    def certa(tudo, dentro):
        invalido[0] = bool(_RE_SEM_WHATS.search(tudo))
        return invalido[0] or marca in dentro
    try:
        _clip_arquivo(arquivo)
        os.startfile("whatsapp://send?phone=" + fone + "&text=" + urllib.parse.quote(texto))  # noqa: S606
        if not _whatsapp_em_foco(12.0):
            return "não consegui abrir o WhatsApp. Ele está instalado e conectado neste computador?"
        abriu = esperar(certa, 25.0)
        if invalido[0]:
            return "esse número não tem WhatsApp. Confira o número"
        if not abriu:
            return "não consegui conferir se a conversa certa abriu, então não enviei"
        _tecla("ctrl", "v")
        if not esperar(lambda tudo, _d: nome in tudo, 12.0):
            return "o boleto não apareceu na conversa, então não enviei"
        time.sleep(0.6)
        if marca not in tela.ler()[1]:           # a mensagem ficou para tras: escreve na legenda do arquivo
            _colar(texto)
            if not esperar(lambda _t, dentro: marca in dentro, 4.0):
                return "a mensagem não entrou junto do boleto, então não enviei. Confira no WhatsApp"
        if not _whatsapp_em_foco(1.0):
            return "o WhatsApp saiu da frente, então não enviei"
        _tecla("enter")
        if not esperar(lambda _t, dentro: marca not in dentro, 10.0):
            return "não sei se saiu: confira no WhatsApp"
        return ""
    finally:
        try:
            _clip_escrever(antigo) if antigo else None
        except Exception:  # noqa: BLE001
            pass


def _clip_arquivo(caminho: str) -> None:
    """Copia o ARQUIVO (como o Ctrl+C no Explorador), para colar na conversa."""
    r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", "Set-Clipboard -LiteralPath $env:JARVIS_ARQ"],
                       env={**os.environ, "JARVIS_ARQ": caminho}, capture_output=True, timeout=12, check=False)
    if r.returncode:
        raise RuntimeError("nao consegui copiar o arquivo")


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


def _mesmo_contato(a: str, b: str) -> bool:
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    return bool(a) and bool(b) and (a == b or a.startswith(b) or b.startswith(a))


def limpar_caixa(contato: str = "") -> None:
    """Tira as mensagens do contato do cartao do WhatsApp (respondido por aqui); sem contato, limpa tudo."""
    if not contato:
        CAIXA.clear()
        return
    CAIXA[:] = [m for m in CAIXA if not _mesmo_contato(m.get("contato", ""), contato)]


def ultimo_audio() -> str:
    """Contato do audio mais recente (ou da mensagem mais recente, se nao houver audio)."""
    for i in reversed(CAIXA):
        if i["audio"]:
            return i["contato"]
    return CAIXA[-1]["contato"] if CAIXA else ""


def enviar_agora(contato: str, texto: str) -> None:
    """Resposta digitada pelo proprio usuario: envia direto (sem o 'posso mandar?'), mostrando enviando/enviado no card."""
    ESTADO["gen"] += 1
    ESTADO.update({"ativo": True, "etapa": "enviando", "contato": contato, "texto": texto, "erro": "", "chat_id": "", "foto": None, "eu": False, "arquivo": ""})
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
_RE_NAO = re.compile(r"^(?:jarvis[, ]*)?(?:nao|cancela|cancelar|deixa|deixa quieto|esquece|para|melhor nao)\b")
# "sim" so vale como resposta curta e inteira ("sim", "pode mandar", "manda ver"): uma frase solta da conversa ao lado
# que comece com "isso" ou "ok" nao pode confirmar o envio.
_SIM_COMECO = {"sim", "pode", "manda", "mande", "mandar", "envia", "envie", "enviar", "confirma", "confirmo", "isso", "ok",
               "okay", "beleza", "claro", "fechou", "bora", "certo", "positivo",
               "pudge", "pod", "podi", "podes", "pode-se"}   # "pode" como o Whisper as vezes escreve
_SIM_RESTO = _SIM_COMECO | {"ai", "mesmo", "por", "favor", "ver", "la", "agora", "ja", "jarvis"}


def resposta_por_voz(t: str):
    """'sim' / 'nao' / None para a fala (ja sem acento), enquanto aguarda confirmacao."""
    t = re.sub(r"[,.!?;]", " ", t or "").strip()
    t = re.sub(r"\s+", " ", t)
    if len(t) > 40:
        return None
    if _RE_NAO.match(t):
        return "nao"
    palavras = t.split()
    if palavras and palavras[0] == "jarvis":
        palavras = palavras[1:]
    if 0 < len(palavras) <= 4 and palavras[0] in _SIM_COMECO and all(p in _SIM_RESTO for p in palavras):
        return "sim"
    return None

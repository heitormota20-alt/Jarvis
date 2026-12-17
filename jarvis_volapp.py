"""Volume por programa do Jarvis: "abaixa o Chrome", "Spotify em 40", "muta o Discord", "volume do YouTube".

Usa o misturador de volume do Windows (as mesmas sessoes de audio que aparecem em Configuracoes > Som > Misturador).
So mexe no volume daquele programa; o volume geral do PC continua como esta.
Precisa do pacote pycaw (gratis); se nao estiver instalado, o Jarvis instala sozinho na primeira vez.

Chamado pelo jarvis_voz.py:
  interpretar(texto_sem_acento) -> dict de acao ou None
  executar(acao)                -> (ok, texto_para_falar)
"""
from __future__ import annotations

import importlib
import re
import subprocess
import sys
import threading
import unicodedata

# nome falado -> pedacos do nome do processo (sem .exe). Cada nome falado pode valer varios programas.
_NAVEGADORES = ["chrome", "msedge", "firefox", "brave", "opera", "vivaldi"]
APELIDOS = {
    "chrome": ["chrome"], "google chrome": ["chrome"], "edge": ["msedge"], "microsoft edge": ["msedge"],
    "firefox": ["firefox"], "brave": ["brave"], "opera": ["opera"], "vivaldi": ["vivaldi"],
    "spotify": ["spotify"], "discord": ["discord"], "vlc": ["vlc"], "steam": ["steamwebhelper", "steam"],
    "teams": ["ms-teams", "teams"], "zoom": ["zoom"], "whatsapp": ["whatsapp"], "telegram": ["telegram"],
    "obs": ["obs64", "obs"], "youtube": _NAVEGADORES, "netflix": _NAVEGADORES, "navegador": _NAVEGADORES,
    "internet": _NAVEGADORES, "twitch": _NAVEGADORES, "deezer": ["deezer"], "itunes": ["itunes"],
    "skype": ["skype"], "slack": ["slack"], "reproductor": ["vlc"], "tidal": ["tidal"],
}
NOMES_BONITOS = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "brave": "Brave", "opera": "Opera",
                 "spotify": "Spotify", "discord": "Discord", "vlc": "VLC", "steamwebhelper": "Steam", "steam": "Steam",
                 "ms-teams": "Teams", "teams": "Teams", "zoom": "Zoom", "whatsapp": "WhatsApp", "telegram": "Telegram",
                 "obs64": "OBS", "obs": "OBS", "vivaldi": "Vivaldi"}
BONITO_DO_APELIDO = {"youtube": "YouTube", "netflix": "Netflix", "navegador": "navegador", "internet": "navegador",
                     "twitch": "Twitch", "google chrome": "Chrome", "microsoft edge": "Edge", "obs": "OBS"}

_NUMEROS = {"zero": 0, "dez": 10, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60,
            "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100, "metade": 50}
_PASSO = 15          # "abaixa o Chrome" = tira 15 pontos
_PASSO_POUCO = 8
_PASSO_MUITO = 30

_lock = threading.Lock()
_instalando = [False]


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


# ----------------------------------------------------------------------------- Windows (pycaw)
def _pycaw():
    """Devolve o modulo pycaw ou None (e instala em segundo plano na primeira vez)."""
    try:
        return importlib.import_module("pycaw.pycaw")
    except Exception:  # noqa: BLE001
        pass
    if not _instalando[0]:
        _instalando[0] = True

        def _inst():
            for cmd in (["uv", "pip", "install", "--python", sys.executable, "pycaw"],
                        [sys.executable, "-m", "pip", "install", "pycaw"]):
                try:
                    r = subprocess.run(cmd, capture_output=True, timeout=180,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    if r.returncode == 0:
                        importlib.invalidate_caches()
                        break
                except Exception:  # noqa: BLE001
                    continue
            _instalando[0] = False

        threading.Thread(target=_inst, daemon=True).start()
    return None


def _com_ligado() -> None:
    try:
        import comtypes
        comtypes.CoInitialize()
    except Exception:  # noqa: BLE001
        pass


def sessoes():
    """Lista os programas que abriram audio: [{"proc": "chrome", "volume": 0-100, "mudo": bool, "sessao": obj}]."""
    mod = _pycaw()
    if mod is None:
        return None
    _com_ligado()
    saida = []
    for s in mod.AudioUtilities.GetAllSessions():
        try:
            proc = s.Process
            if proc is None:
                continue
            nome = (proc.name() or "").lower()
            nome = nome[:-4] if nome.endswith(".exe") else nome
            if not nome:
                continue
            vol = s.SimpleAudioVolume
            saida.append({"proc": nome, "volume": int(round(vol.GetMasterVolume() * 100)),
                          "mudo": bool(vol.GetMute()), "sessao": s})
        except Exception:  # noqa: BLE001
            continue
    return saida


def _casa(sessao_proc: str, pedacos) -> bool:
    return any(p == sessao_proc or (len(p) >= 4 and p in sessao_proc) for p in pedacos)


def _achar(lista, app: str):
    """Sessoes que correspondem ao nome falado."""
    app = _sem_acento(app).strip()
    pedacos = APELIDOS.get(app)
    if pedacos is None:
        pedacos = [re.sub(r"[^a-z0-9-]", "", app)] if len(app) >= 3 else []
    return [s for s in lista if _casa(s["proc"], pedacos)]


def _nome_bonito(app: str, achadas) -> str:
    app = _sem_acento(app).strip()
    if app in BONITO_DO_APELIDO:
        return BONITO_DO_APELIDO[app]
    if achadas:
        return NOMES_BONITOS.get(achadas[0]["proc"], achadas[0]["proc"].capitalize())
    return app.capitalize()


def _lista_falada(lista) -> str:
    por_nome = {}
    for s in lista:
        n = NOMES_BONITOS.get(s["proc"], s["proc"].capitalize())
        por_nome[n] = max(por_nome.get(n, 0), s["volume"]) if not s["mudo"] else 0
    if not por_nome:
        return "Nenhum programa esta usando som agora."
    partes = [f"{n} em {v}" if v else f"{n} mudo" for n, v in sorted(por_nome.items())]
    return "Agora: " + ", ".join(partes) + "."


# ----------------------------------------------------------------------------- acao
def executar(acao: dict):
    """Executa {"app", "nivel"|"delta"|"mudo"|"status"|"listar"}. Devolve (ok, texto)."""
    with _lock:
        lista = sessoes()
        if lista is None:
            return False, "Estou instalando o controle de volume por programa. Tenta de novo em um minutinho."
        app = str(acao.get("app", "")).strip()
        if acao.get("listar") or not app:
            return True, _lista_falada(lista)
        achadas = _achar(lista, app)
        if not achadas:
            return False, (f"Nao achei o {BONITO_DO_APELIDO.get(_sem_acento(app), app.capitalize())} "
                           f"fazendo som agora. Ele precisa estar tocando ou ter tocado algo.")
        nome = _nome_bonito(app, achadas)
        if acao.get("status"):
            nivel = max(s["volume"] for s in achadas)
            return True, (f"{nome} esta mudo." if all(s["mudo"] for s in achadas) else f"{nome} esta em {nivel} por cento.")
        if "mudo" in acao and acao["mudo"] is not None:
            for s in achadas:
                s["sessao"].SimpleAudioVolume.SetMute(1 if acao["mudo"] else 0, None)
            return True, (f"{nome} mudo." if acao["mudo"] else f"{nome} com som de novo.")
        if acao.get("nivel") is not None:
            alvo = max(0, min(100, int(acao["nivel"])))
        else:
            atual = max(s["volume"] for s in achadas)
            alvo = max(0, min(100, atual + int(acao.get("delta", 0))))
        for s in achadas:
            vol = s["sessao"].SimpleAudioVolume
            if alvo > 0 and s["mudo"]:
                vol.SetMute(0, None)
            vol.SetMasterVolume(alvo / 100.0, None)
        return True, f"{nome} em {alvo} por cento."


# ----------------------------------------------------------------------------- fala -> acao
_VERBOS_BAIXAR = r"(?:abaixa|abaixar|abaixe|baixa|baixar|diminui|diminuir|diminua|reduz|reduzir|reduza|desce|descer)"
_VERBOS_SUBIR = r"(?:aumenta|aumentar|aumente|sobe|subir|suba|eleva|elevar|levanta|levantar)"
_VERBOS_NIVEL = r"(?:coloca|colocar|poe|por|deixa|deixar|bota|botar|ajusta|ajustar|muda|mudar|define|definir|seta|regula)"


def _achar_app(t: str):
    """Procura um nome de programa conhecido na fala (o maior casamento ganha)."""
    for nome in sorted(APELIDOS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(nome)}\b", t):
            return nome
    return None


def _numero(t: str):
    m = re.search(r"\b(\d{1,3})\s*(?:%|por ?cento)?", t)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(" + "|".join(_NUMEROS) + r")\b", t)
    return _NUMEROS[m.group(1)] if m else None


def interpretar(t: str):
    """t = fala sem acento e em minusculas. Devolve {"tipo":"volume_app",...} ou None quando nao e sobre volume de programa."""
    t = t.strip(" .!?,;")
    if not t or len(t) > 90:
        return None
    # lista geral
    if re.search(r"\b(volume|som) (dos|de todos os) (programas|apps|aplicativos)\b", t) or \
            re.search(r"\bquais? (programas|apps|aplicativos) (estao|ta|tao) (com som|tocando)\b", t):
        return {"tipo": "volume_app", "listar": True}
    app = _achar_app(t)
    if not app:
        return None
    # silenciar / liberar o som so desse programa
    if re.search(r"\b(desmuta|desmutar|desmute|tira (o )?mudo|volta (o )?som|libera (o )?som|devolve (o )?som|ativa (o )?som)\b", t):
        return {"tipo": "volume_app", "app": app, "mudo": False}
    if re.search(r"\b(muta|mutar|mute|silencia|silenciar|silencie|tira (o )?som|cala|calar|deixa mudo|coloca mudo)\b", t) \
            and not re.search(r"\b(jarvis|voce|tu)\b", t):
        return {"tipo": "volume_app", "app": app, "mudo": True}
    # consulta
    if re.search(r"\b(qual|quanto|como (ta|esta|anda)|ve|ver|mostra)\b.*\bvolume\b", t) or re.search(r"\bvolume d[oae]s? ", t) and \
            re.search(r"\b(qual|quanto|como)\b", t):
        return {"tipo": "volume_app", "app": app, "status": True}
    n = _numero(t)
    tem_volume = "volume" in t or "som" in t
    if n is not None and n <= 100 and not re.search(r"\b\d+\s*(minuto|minutos|min|hora|horas|segundo|segundos|dia|dias)\b", t):
        # "spotify em 40", "coloca o discord em 30", "volume do chrome em 50 por cento"
        if re.search(rf"\b{re.escape(app)}\b\s*(?:em|pra|para|no|a|ate|:)?\s*(?:\d|{'|'.join(_NUMEROS)})", t) or \
                re.search(rf"\b(?:{_VERBOS_NIVEL}|volume)\b", t):
            return {"tipo": "volume_app", "app": app, "nivel": n}
    if re.search(rf"\b{_VERBOS_BAIXAR}\b", t) or re.search(r"\b(mais baixo|menos alto|mais fraco)\b", t):
        passo = _PASSO_MUITO if re.search(r"\b(bastante|muito|um monte|demais)\b", t) else \
            (_PASSO_POUCO if re.search(r"\b(um pouco|um pouquinho|pouquinho|so um pouco|leve)\b", t) else _PASSO)
        return {"tipo": "volume_app", "app": app, "delta": -passo}
    if re.search(rf"\b{_VERBOS_SUBIR}\b", t) or re.search(r"\b(mais alto|mais forte|menos baixo)\b", t):
        passo = _PASSO_MUITO if re.search(r"\b(bastante|muito|um monte|demais)\b", t) else \
            (_PASSO_POUCO if re.search(r"\b(um pouco|um pouquinho|pouquinho|so um pouco|leve)\b", t) else _PASSO)
        return {"tipo": "volume_app", "app": app, "delta": passo}
    return None


# ------------------------------------------------------------------ abaixar a musica enquanto o Jarvis ouve/fala
_DUCK = {"q": None, "salvo": {}, "ligado": False}
_PROPRIOS = ("python", "pythonw", "jarvis")


def _duck_trabalhador() -> None:
    import queue as _q
    _com_ligado()
    fila = _DUCK["q"]
    while True:
        quer = fila.get()
        try:
            while True:                    # pega so o pedido mais recente
                quer = fila.get_nowait()
        except _q.Empty:
            pass
        try:
            mod = _pycaw()
            if mod is None:
                continue
            if quer and not _DUCK["ligado"]:
                fator = float(_DUCK.get("fator", 0.25))
                for s in mod.AudioUtilities.GetAllSessions():
                    try:
                        if s.Process is None or s.State != 1:          # 1 = tocando agora
                            continue
                        nome = (s.Process.name() or "").lower().removesuffix(".exe")
                        if nome in _PROPRIOS:
                            continue
                        vol = s.SimpleAudioVolume
                        atual = vol.GetMasterVolume()
                        novo = max(0.02, atual * fator)
                        vol.SetMasterVolume(novo, None)
                        _DUCK["salvo"][s.ProcessId] = (atual, novo)
                    except Exception:  # noqa: BLE001
                        continue
                _DUCK["ligado"] = True
            elif not quer and _DUCK["ligado"]:
                for s in mod.AudioUtilities.GetAllSessions():
                    try:
                        par = _DUCK["salvo"].get(s.ProcessId)
                        if not par:
                            continue
                        vol = s.SimpleAudioVolume
                        if abs(vol.GetMasterVolume() - par[1]) < 0.03:     # a pessoa nao mexeu no volume enquanto isso
                            vol.SetMasterVolume(par[0], None)
                    except Exception:  # noqa: BLE001
                        continue
                _DUCK["salvo"].clear()
                _DUCK["ligado"] = False
        except Exception:  # noqa: BLE001
            pass


def abaixar_musica(ligar: bool, fator: float = 0.25) -> None:
    """Abaixa (ligar=True) ou devolve (False) o volume dos apps que estao tocando. Nao trava quem chama."""
    if _DUCK["q"] is None:
        import queue as _q
        _DUCK["q"] = _q.Queue()
        threading.Thread(target=_duck_trabalhador, daemon=True).start()
    _DUCK["fator"] = fator
    _DUCK["q"].put(bool(ligar))

"""Ditado global do Jarvis (estilo Wispr Flow, 100% no seu PC).

Segure o atalho (padrao Ctrl+Windows), fale, solte: o texto e digitado onde o cursor estiver, em qualquer programa.
Segure junto o Shift para o Gemma/Claude polir o texto (pontuacao, tirar repeticoes) antes de colar.

Configuracao em jarvis_config.json (tudo opcional):
  "ditado": true                          liga/desliga o ditado
  "ditado_atalho": "ctrl+win"             teclas: ctrl, alt, shift, win, space, f1..f12, letras
  "ditado_modelo": "large-v3-turbo"       modelo do Whisper so para o ditado (na CPU o padrao e o mesmo da escuta)
  "ditado_vocabulario": ["Nova Dimensao"] palavras suas (nomes, clientes, termos) para ele acertar
"""
from __future__ import annotations

import ctypes
import re
import sys
import threading
import time
from ctypes import wintypes as wt

_jv = None            # modulo jarvis_voz (preenchido em iniciar)
_modelo_ditado = [None]
_ocupado = threading.Lock()
_carga = threading.Lock()      # so uma carga do modelo grande por vez
_proc_ini = [0.0]              # quando a transcricao em andamento comecou (vigia contra travamento)

_VK = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "space": 0x20, "esc": 0x1B, "tab": 0x09,
       "enter": 0x0D, "capslock": 0x14}
for _i in range(1, 13):
    _VK[f"f{_i}"] = 0x6F + _i
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    _VK[_c] = ord(_c.upper())


def _log(*a) -> None:
    print("[ditado]", *a)
    sys.stdout.flush()


def _u32():
    return ctypes.windll.user32


def _tecla(nome: str) -> bool:
    u = _u32()
    if nome == "win":
        return bool((u.GetAsyncKeyState(0x5B) | u.GetAsyncKeyState(0x5C)) & 0x8000)
    return bool(u.GetAsyncKeyState(_VK[nome]) & 0x8000)


def interpretar_atalho(txt: str) -> list:
    teclas = [t.strip().lower() for t in str(txt or "ctrl+win").lower().replace("windows", "win").split("+") if t.strip()]
    teclas = [t for t in teclas if t in _VK]
    return teclas or ["ctrl", "win"]


# ---------------------------------------------------------------- limpeza do texto
_FALADOS = [
    (r"\bponto de interrogacao\b|\bponto de interrogação\b", "?"),
    (r"\bponto de exclamacao\b|\bponto de exclamação\b", "!"),
    (r"\bponto final\b", "."),
    (r"\breticencias\b|\breticências\b", "..."),
    (r"\bdois pontos\b", ":"),
    (r"\bponto e virgula\b|\bponto e vírgula\b", ";"),
    (r"\bvirgula\b|\bvírgula\b", ","),
]
_HESITACAO = re.compile(r"(?<!\w)(?:h?[eé]{2,}h?|[aãe]h+m*|hum+|hmm+|ahn+|ãh+|[eé]h+)(?!\w)[,.…]*\s*", re.IGNORECASE)


def limpar_texto(txt: str) -> str:
    """Limpeza offline e instantanea: comandos falados (ponto, virgula, nova linha), hesitacoes e maiusculas."""
    t = " " + (txt or "").strip() + " "
    t = re.sub(r"\b(novo paragrafo|novo parágrafo)\b[,.]?", "\n\n", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(nova linha|proxima linha|próxima linha)\b[,.]?", "\n", t, flags=re.IGNORECASE)
    for rx, simb in _FALADOS:
        t = re.sub(r"\s*(?:" + rx + r")[,.]?", simb, t, flags=re.IGNORECASE)
    t = _HESITACAO.sub(" ", t)
    t = re.sub(r"\b(\w+)( \1\b){1,}", r"\1", t, flags=re.IGNORECASE)      # "eu eu eu quero" -> "eu quero"
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" +([,.;:!?])", r"\1", t)
    t = re.sub(r"([,.;:!?])(?=[^\s\n,.;:!?\d])", r"\1 ", t)
    t = re.sub(r" *\n *", "\n", t).strip()
    if t:
        t = t[0].upper() + t[1:]
        t = re.sub(r"([.!?]\s+)([a-zà-ú])", lambda m: m.group(1) + m.group(2).upper(), t)
        t = re.sub(r"(\n)([a-zà-ú])", lambda m: m.group(1) + m.group(2).upper(), t)
    return t


def _polir(txt: str) -> str:
    """Passa o texto pelo cerebro configurado (Gemma local por padrao) so para dar acabamento."""
    try:
        msgs = [
            {"role": "system", "content": "Voce revisa texto ditado em portugues do Brasil. Corrija pontuacao e acentos, tire "
             "hesitacoes e repeticoes, sem mudar o sentido e sem acrescentar nada. Responda somente com o texto final."},
            {"role": "user", "content": txt},
        ]
        r = _jv._ollama_livre(msgs, 400)
        return (r or txt).strip().strip('"') or txt
    except Exception as e:  # noqa: BLE001
        _log("nao consegui polir:", str(e)[:80])
        return txt


# ---------------------------------------------------------------- area de transferencia e colar
def _ler_clip():
    u, k = _u32(), ctypes.windll.kernel32
    u.OpenClipboard.argtypes = [ctypes.c_void_p]
    u.GetClipboardData.restype = ctypes.c_void_p
    u.GetClipboardData.argtypes = [wt.UINT]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    if not u.OpenClipboard(None):
        return None
    try:
        h = u.GetClipboardData(13)   # CF_UNICODETEXT
        if not h:
            return None
        p = k.GlobalLock(h)
        if not p:
            return None
        try:
            return ctypes.wstring_at(p)
        finally:
            k.GlobalUnlock(h)
    finally:
        u.CloseClipboard()


def _gravar_clip(txt: str) -> bool:
    u, k = _u32(), ctypes.windll.kernel32
    u.OpenClipboard.argtypes = [ctypes.c_void_p]
    u.SetClipboardData.argtypes = [wt.UINT, ctypes.c_void_p]
    u.SetClipboardData.restype = ctypes.c_void_p
    k.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
    k.GlobalAlloc.restype = ctypes.c_void_p
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    dados = (txt + "\0").encode("utf-16-le")
    for _ in range(10):
        if u.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        return False
    try:
        u.EmptyClipboard()
        h = k.GlobalAlloc(0x0002, len(dados))   # GMEM_MOVEABLE
        if not h:
            return False
        p = k.GlobalLock(h)
        ctypes.memmove(p, dados, len(dados))
        k.GlobalUnlock(h)
        return bool(u.SetClipboardData(13, h))
    finally:
        u.CloseClipboard()


def _tecla_evento(vk: int, subir: bool = False) -> None:
    _u32().keybd_event(vk, 0, 0x0002 if subir else 0, 0)


def _colar(txt: str) -> None:
    antes = _ler_clip()
    if not _gravar_clip(txt):
        _log("nao consegui usar a area de transferencia")
        return
    # espera soltar Ctrl/Win/Shift/Alt (senao o app recebe Ctrl+Shift+V ou atalhos do Windows)
    t0 = time.time()
    while time.time() - t0 < 1.5 and any(_tecla(n) for n in ("ctrl", "win", "shift", "alt")):
        time.sleep(0.02)
    _tecla_evento(0x11)
    _tecla_evento(0x56)
    _tecla_evento(0x56, True)
    _tecla_evento(0x11, True)
    if antes is not None:
        def _restaurar():
            time.sleep(0.6)
            _gravar_clip(antes)
        threading.Thread(target=_restaurar, daemon=True).start()


# ---------------------------------------------------------------- modelo e transcricao
def _prompt() -> str:
    vocab = [str(x) for x in (_jv._config().get("ditado_vocabulario") or []) if str(x).strip()]
    base = "Transcrição em português do Brasil, com pontuação e acentuação corretas."
    return base + (" " + ", ".join(vocab) + "." if vocab else "")


def _obter_modelo(esperar: bool = True):
    """Modelo do ditado: o mesmo da escuta (CPU) ou um maior (GPU). Carrega uma vez, em segundo plano.
    esperar=False: se o modelo grande ainda esta carregando, usa o da escuta na hora (nao deixa voce esperando)."""
    _uso[0] = time.time()
    if _modelo_ditado[0] is not None:
        return _modelo_ditado[0]
    if not esperar:
        # primeira vez (ou depois de descarregar): sobe o modelo grande em segundo plano e ja usa o da escuta agora
        if not _carga.locked():
            def _sobe():
                with _carga:
                    _carregar_modelo()
            threading.Thread(target=_sobe, daemon=True).start()
        return _jv.STT_ATUAL[0]
    with _carga:
        return _carregar_modelo()


_uso = [0.0]


def _vigia_ocioso() -> None:
    """Libera a memoria do modelo grande do ditado depois de um tempo sem uso (config: ditado_descarregar_min, padrao 8)."""
    while True:
        time.sleep(60)
        try:
            minutos = float(_jv._config().get("ditado_descarregar_min", 8) or 0)
            m = _modelo_ditado[0]
            if minutos <= 0 or m is None or m is _jv.STT_ATUAL[0] or _carga.locked():
                continue
            if time.time() - _uso[0] > minutos * 60:
                _modelo_ditado[0] = None
                del m
                import gc
                gc.collect()
                _log(f"modelo do ditado liberado da memoria ({minutos:.0f} min sem uso)")
        except Exception:  # noqa: BLE001
            pass


def _carregar_modelo():
    if _modelo_ditado[0] is not None:
        return _modelo_ditado[0]
    jv = _jv
    disp = getattr(jv, "DISPOSITIVO", ["cpu"])[0]
    cfg = jv._config()
    nome = str(cfg.get("ditado_modelo") or ("large-v3-turbo" if disp == "cuda" else jv.MODELO_STT))
    if disp == "cuda" and not cfg.get("ditado_modelo"):
        # nada de carregar dois modelos pesados ao mesmo tempo (era isso que travava o PC):
        # espera o Gemma terminar de subir e so entao confere se sobrou memoria de video
        if jv.cerebro_atual() == "local":
            _log("esperando o cerebro local terminar de carregar antes do ditado grande...")
            jv.GEMMA_PRONTO.wait(240)
            time.sleep(5)
        livre = jv.vram_livre_mb()
        if 0 <= livre < 3000:
            nome = jv.MODELO_STT
            _log(f"so {livre} MB de memoria de video livres: ditado usa o modelo leve (evita travar o PC)")
    if nome == jv.MODELO_STT or jv.STT_ATUAL[0] is None:
        _modelo_ditado[0] = jv.STT_ATUAL[0]
        return _modelo_ditado[0]
    t0 = time.time()
    try:
        _log(f"carregando o modelo '{nome}' em {disp} (so na primeira vez baixa o arquivo)...")
        m = jv.WhisperModel(jv.modelo_whisper(nome), device=disp, compute_type="float16" if disp == "cuda" else "int8")
        _modelo_ditado[0] = m
        _log(f"modelo '{nome}' pronto em {time.time() - t0:.1f}s")
    except Exception as e:  # noqa: BLE001
        _log(f"nao consegui carregar '{nome}' ({str(e)[:100]}); usando o modelo da escuta")
        _modelo_ditado[0] = jv.STT_ATUAL[0]
    return _modelo_ditado[0]


def _transcrever(audio) -> str:
    jv = _jv
    m = _obter_modelo(esperar=False)
    if m is None:
        return ""
    disp = getattr(jv, "DISPOSITIVO", ["cpu"])[0]
    segs, _ = m.transcribe(audio, language="pt", beam_size=5 if disp == "cuda" else 1, vad_filter=True,
                           vad_parameters={"min_silence_duration_ms": 400}, initial_prompt=_prompt(),
                           condition_on_previous_text=False)
    return " ".join(s.text.strip() for s in segs).strip()


# ---------------------------------------------------------------- gravacao
class _Gravador:
    def __init__(self):
        self.pedacos = []
        self.stream = None

    def iniciar(self):
        jv = _jv
        self.pedacos = []
        self.stream = jv.sd.InputStream(samplerate=jv.TAXA, channels=1, dtype="float32", blocksize=int(jv.TAXA * 0.05),
                                        device=jv._mic_escolhido(),
                                        callback=lambda indata, f, t, s: self.pedacos.append(indata[:, 0].copy()))
        self.stream.start()

    def parar(self):
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:  # noqa: BLE001
            pass
        self.stream = None
        if not self.pedacos:
            return None
        return _jv.np.concatenate(self.pedacos)


def _processar(audio, polir: bool) -> None:
    jv = _jv
    try:
        _proc_ini[0] = time.time()
        if audio is None or audio.size < jv.TAXA * 0.5:
            return
        t0 = time.time()
        bruto = _transcrever(audio)
        if not bruto:
            return
        texto = limpar_texto(bruto)
        if polir:
            texto = _polir(texto)
        _log(f"{audio.size / jv.TAXA:.1f}s de fala -> {time.time() - t0:.1f}s: {texto[:80]}")
        _colar(texto)
    except Exception as e:  # noqa: BLE001
        _log("erro:", str(e)[:120])
    finally:
        _proc_ini[0] = 0.0
        jv.DITANDO[0] = False
        jv._ui("ocioso", "", _dit=True)


_ligado_cache = [0.0, True]


def _ligado() -> bool:
    """Liga/desliga pelo painel (Ajustes > Personalidade) sem precisar reiniciar."""
    if time.time() - _ligado_cache[0] > 1.5:
        _ligado_cache[0] = time.time()
        _ligado_cache[1] = _jv._config().get("ditado", True) is not False
    return _ligado_cache[1]


def _laco(teclas: list) -> None:
    jv = _jv
    gravador = _Gravador()
    ativo = False
    inicio = 0.0
    while True:
        time.sleep(0.025)
        try:
            apertado = all(_tecla(t) for t in teclas)
        except Exception:  # noqa: BLE001
            continue
        if apertado and not ativo:
            if jv.MUDO[0] or jv.DITANDO[0] or _ocupado.locked() or not _ligado():
                continue
            ativo, inicio = True, time.time()
            jv.DITANDO[0] = True
            jv._ui("ouvindo", "", _dit=True)
            if "win" in teclas:
                _tecla_evento(0xE8)          # tecla "nula": impede o menu Iniciar de abrir ao soltar o Win
                _tecla_evento(0xE8, True)
            try:
                gravador.iniciar()
            except Exception as e:  # noqa: BLE001
                _log("microfone indisponivel:", str(e)[:80])
                ativo = False
                jv.DITANDO[0] = False
                jv._ui("ocioso", "", _dit=True)
        elif not ativo and jv.DITANDO[0] and _proc_ini[0] and time.time() - _proc_ini[0] > 45:
            _log("transcricao demorou demais; liberando o Jarvis")      # vigia: nunca fica preso em "Transcrevendo"
            _proc_ini[0] = 0.0
            jv.DITANDO[0] = False
            jv._ui("ocioso", "", _dit=True)
        elif ativo and (not apertado or time.time() - inicio > 120):
            ativo = False
            polir = _tecla("shift") and "shift" not in teclas
            audio = gravador.parar()
            jv._ui("pensando", "", _dit=True)
            threading.Thread(target=_processar, args=(audio, polir), daemon=True).start()


def iniciar(jv) -> None:
    """Chamado pelo jarvis_voz depois de carregar o modelo de voz."""
    global _jv
    _jv = jv
    cfg = jv._config()
    if not cfg.get("ditado", True) or sys.platform != "win32":
        return
    teclas = interpretar_atalho(cfg.get("ditado_atalho", "ctrl+win"))
    _log("ligado: segure", "+".join(teclas).upper(), "e fale (Shift junto = polir o texto)")
    threading.Thread(target=_laco, args=(teclas,), daemon=True, name="ditado").start()
    # por padrao o modelo grande do ditado so sobe no primeiro uso (economiza RAM na inicializacao);
    # "ditado_pre_carregar": true volta a carregar na abertura
    if cfg.get("ditado_pre_carregar", False):
        threading.Thread(target=lambda: (time.sleep(15), _obter_modelo(True)), daemon=True).start()
    threading.Thread(target=_vigia_ocioso, daemon=True, name="ditado-ocioso").start()

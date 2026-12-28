"""Abre o Jarvis instalado num Windows sem microfone, com um microfone de mentira (chiado baixo). Uso: com_microfone.py <pasta> <cenario>
Cenarios: normal | sem_saida (nenhuma caixa de som) | sem_whisper (o modelo de voz nao baixa; quem bloqueia o site e o teste)."""
import os
import runpy
import sys
import threading
import time

pasta, cenario = sys.argv[1], sys.argv[2]
sys.path.insert(0, pasta)
os.chdir(pasta)
import numpy as np  # noqa: E402
import sounddevice as sd  # noqa: E402

import builtins  # noqa: E402

PRONTO = [0.0]
FALAS = {"pedido": ["Jarvis, que horas são?", "Jarvis, quanto é quinze por cento de dois mil e quatrocentos?", "Jarvis, me conta uma curiosidade.",
                    "Jarvis, abre o Bloco de Notas.", "Jarvis, toca minha playlist favorita no Spotify."],
         "deezer": ["Jarvis, toca Rebirth do Angra no Deezer.", "Jarvis, pode.", "Jarvis, toca a playlist Metal Brasil no Deezer.", "Jarvis, toca músicas do Daft Punk no Deezer."], "tchau": ["Tchau."] * 4, "despedida": ["Jarvis, tchau."] * 3,
         "erro": ["Jarvis, quanto é quinze por cento de dois mil e quatrocentos?"] * 3}.get(cenario, [])
QUANDO = []
if cenario == "atalho":      # (segundos, aperta o atalho antes?, frase)
    ROTEIRO = [(35, False, "Me diz que horas são agora."), (60, True, "Me diz que horas são agora."), (90, False, "Jarvis, quais são as notícias?"),
               (112, True, "Quanto é quinze por cento de dois mil e quatrocentos?"), (150, True, "Jarvis, que dia é hoje?"),
               (185, False, "Me diz que horas são agora.")]
    FALAS, QUANDO = [f for _, _, f in ROTEIRO], [t for t, _, _ in ROTEIRO]


def apertar():
    import ctypes
    u = ctypes.windll.user32
    for t, sobe in ((0x11, 0), (0x12, 0), (0x4F, 0), (0x4F, 2), (0x12, 2), (0x11, 2)):
        u.keybd_event(t, 0, sobe, 0)
    _print("[qa] apertei Ctrl+Alt+O", flush=True)


def teclado():
    while not PRONTO[0]:
        time.sleep(0.2)
    for t, tecla, _ in ROTEIRO:
        if tecla:
            time.sleep(max(0, PRONTO[0] + t - 1.5 - time.time()))
            apertar()


INTERVALO = 5 if cenario == "tchau" else 45          # no "tchau", dentro dos 20 s sem precisar do nome
_print = builtins.print


def _espiar(*a, **k):
    if a and str(a[0]).startswith("Pronto."):
        PRONTO[0] = time.time()
    _print(*a, **k)


builtins.print = _espiar


def _gerar(frase):
    """A frase falada pela voz da Microsoft, em 16 kHz."""
    import asyncio
    import io
    import edge_tts
    import soundfile as sf

    async def baixar():
        return b"".join([p["data"] async for p in edge_tts.Communicate(frase, "pt-BR-FranciscaNeural").stream() if p["type"] == "audio"])
    for t in range(4):
        try:
            x, sr = sf.read(io.BytesIO(asyncio.run(baixar())), dtype="float32")
            x = x if x.ndim == 1 else x[:, 0]
            n = int(len(x) * 16000 / sr)
            return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype("float32") * 0.8
        except Exception as e:  # noqa: BLE001
            _print("[qa] gerando a fala de novo:", repr(e)[:120], flush=True)
            time.sleep(5)
    sys.exit("[qa] sem as falas de teste")


SONS = {f: None for f in FALAS}
for f in SONS:
    SONS[f] = _gerar(f)

MIC = {"name": "Microfone de teste", "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 48000.0, "index": 0, "hostapi": 0}
CAIXA = {"name": "Caixa de teste", "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000.0, "index": 1, "hostapi": 0}


class Entrada:
    def __init__(self, samplerate=16000, blocksize=1600, callback=None, **_k):
        self.taxa, self.bloco, self.cb, self.active = int(samplerate), int(blocksize or 1600), callback, False

    def start(self):
        self.active = True
        threading.Thread(target=self._rodar, daemon=True).start()

    def _rodar(self):
        r = np.random.default_rng(1)
        fila, dita = np.zeros(0, "float32"), 0
        while self.active:
            time.sleep(self.bloco / self.taxa)
            if self.taxa == 16000 and dita < len(FALAS) and PRONTO[0] and time.time() - PRONTO[0] > (QUANDO[dita] if QUANDO else (dita + 1) * INTERVALO):
                _print(f"[qa] falando no microfone: {FALAS[dita]}", flush=True)
                fila, dita = SONS[FALAS[dita]], dita + 1
            b = r.normal(0, 0.002, self.bloco).astype("float32")
            b[:min(len(fila), self.bloco)] += fila[:self.bloco]
            fila = fila[self.bloco:]
            if self.cb and self.active:
                self.cb(b[:, None], self.bloco, None, None)

    def stop(self):
        self.active = False

    close = abort = stop

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_a):
        self.stop()


class Saida:
    def __init__(self, samplerate=24000, **_k):
        if cenario == "sem_saida":
            raise sd.PortAudioError("Error querying device -1")
        self.taxa = samplerate

    def write(self, dados):
        time.sleep(len(dados) / self.taxa)

    def start(self):
        pass

    stop = close = abort = start

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        pass


def dispositivos(device=None, kind=None):
    if kind == "input":
        return MIC
    if kind == "output":
        if cenario == "sem_saida":
            raise sd.PortAudioError("Error querying device -1")
        return CAIXA
    todos = [MIC] if cenario == "sem_saida" else [MIC, CAIXA]
    return todos if device is None else todos[device]


def tocar(dados, taxa=24000, **_k):
    if cenario == "sem_saida":
        raise sd.PortAudioError("Error querying device -1")
    CORTOU.clear()
    if CORTOU.wait(min(len(dados) / taxa, 20)):
        _print("[qa] a fala foi cortada no meio", flush=True)


sd.InputStream, sd.OutputStream, sd.query_devices, sd.play = Entrada, Saida, dispositivos, tocar
CORTOU = threading.Event()
sd.stop = lambda *_a, **_k: CORTOU.set()
sd.wait = sd._terminate = sd._initialize = lambda *_a, **_k: None
if cenario == "erro":            # o reconhecimento de fala quebra no meio do 1o pedido (como um antivirus ou driver faria)
    import faster_whisper
    _ouvir = faster_whisper.WhisperModel.transcribe
    CAIU = [False]

    def _quebrar(self, audio, *a, **k):
        if PRONTO[0] and time.time() - PRONTO[0] > INTERVALO and not CAIU[0]:
            CAIU[0] = True
            _print("[qa] erro de proposito no reconhecimento de fala", flush=True)
            raise RuntimeError("erro de teste do QA")
        return _ouvir(self, audio, *a, **k)
    faster_whisper.WhisperModel.transcribe = _quebrar
if cenario == "atalho":
    threading.Thread(target=teclado, daemon=True).start()
print("[qa] microfone de teste ligado, cenario:", cenario, flush=True)
sys.argv = [os.path.join(pasta, "jarvis_voz.py"), "--ilha", "--sem-setup"]
runpy.run_path(sys.argv[0], run_name="__main__")

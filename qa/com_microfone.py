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
         "novidades": ["Jarvis, minha cidade é Salmourão, São Paulo.", "Jarvis, como está o clima hoje?", "Jarvis, modo foco de cinco minutos.",
                       "Jarvis, me lembra de beber água a cada quarenta minutos.", "Jarvis, timer de dois minutos."],
         "sem_hf": ["Jarvis, que horas são?"] * 2,
         "dois_microfones": ["Jarvis, que horas são?", "Jarvis, quanto é dez mais cinco?", "Jarvis, que dia é hoje?"],
         "tchau": ["Tchau."] * 4, "despedida": ["Jarvis, tchau."] * 3,
         "erro": ["Jarvis, quanto é quinze por cento de dois mil e quatrocentos?"] * 3}.get(cenario, [])
INTERVALO = 5 if cenario == "tchau" else 35          # no "tchau", dentro dos 20 s sem precisar do nome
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


MIC2 = {**MIC, "name": "Webcam de teste", "index": 2}
# dois_microfones: a frase 0 e dita na webcam (a escolhida no config), a 1 no microfone de teste (depois de trocar) e a 2 na webcam, que nao deve ser ouvida
ONDE = {0: 2, 1: 0, 2: 2} if cenario == "dois_microfones" else {}


def _trocar_no_meio():
    while not PRONTO[0] or time.time() - PRONTO[0] < INTERVALO + 20:
        time.sleep(1)
    _print("[qa] trocando para o Microfone de teste, como a Central faz", flush=True)
    sys.modules["jarvis_voz"].definir_microfone("Microfone de teste")


DITAS = [0]              # quantas frases ja foram ditas (trocar de microfone abre outra entrada)


class Entrada:
    def __init__(self, samplerate=16000, blocksize=1600, callback=None, device=None, **_k):
        self.disp = 0 if device is None else device
        self.taxa, self.bloco, self.cb, self.active = int(samplerate), int(blocksize or 1600), callback, False

    def start(self):
        self.active = True
        threading.Thread(target=self._rodar, daemon=True).start()

    def _rodar(self):
        r = np.random.default_rng(1)
        fila, dita = np.zeros(0, "float32"), DITAS[0]
        while self.active:
            time.sleep(self.bloco / self.taxa)
            if self.taxa == 16000 and dita < len(FALAS) and PRONTO[0] and time.time() - PRONTO[0] > (dita + 1) * INTERVALO:
                aqui = ONDE.get(dita, self.disp) == self.disp
                _print(f"[qa] falando {'no microfone em uso' if aqui else 'no OUTRO microfone'} ({self.disp}): {FALAS[dita]}", flush=True)
                fila, dita = (SONS[FALAS[dita]] if aqui else fila), dita + 1
                DITAS[0] = dita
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
    todos = [MIC] if cenario == "sem_saida" else [MIC, CAIXA] + ([MIC2] if ONDE else [])
    return todos if device is None else todos[device]


def tocar(dados, taxa=24000, **_k):
    if cenario == "sem_saida":
        raise sd.PortAudioError("Error querying device -1")
    time.sleep(min(len(dados) / taxa, 6))


sd.InputStream, sd.OutputStream, sd.query_devices, sd.play = Entrada, Saida, dispositivos, tocar
if ONDE:
    sd.query_hostapis = lambda *_a, **_k: [{"name": "MME"}]
    threading.Thread(target=_trocar_no_meio, daemon=True).start()
sd.wait = sd.stop = sd._terminate = sd._initialize = lambda *_a, **_k: None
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
print("[qa] microfone de teste ligado, cenario:", cenario, flush=True)
sys.argv = [os.path.join(pasta, "jarvis_voz.py"), "--ilha", "--sem-setup"]
runpy.run_path(sys.argv[0], run_name="__main__")

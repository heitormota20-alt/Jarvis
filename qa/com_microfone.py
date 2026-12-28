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
        while self.active:
            time.sleep(self.bloco / self.taxa)
            if self.cb and self.active:
                self.cb((r.normal(0, 0.002, (self.bloco, 1))).astype("float32"), self.bloco, None, None)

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
    time.sleep(min(len(dados) / taxa, 6))


sd.InputStream, sd.OutputStream, sd.query_devices, sd.play = Entrada, Saida, dispositivos, tocar
sd.wait = sd.stop = sd._terminate = sd._initialize = lambda *_a, **_k: None
print("[qa] microfone de teste ligado, cenario:", cenario, flush=True)
sys.argv = [os.path.join(pasta, "jarvis_voz.py"), "--ilha", "--sem-setup"]
runpy.run_path(sys.argv[0], run_name="__main__")

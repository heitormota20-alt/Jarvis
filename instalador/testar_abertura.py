"""Abre a ilha num Windows com microfone simulado e provoca erros na abertura. Uso: testar_abertura.py <pasta do Jarvis>"""
import os, subprocess, sys, time
P = os.path.abspath(sys.argv[1])
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
COMUM = """
import sys, os, runpy
sys.path.insert(0, %r); os.chdir(%r)
import sounddevice as sd
_q = sd.query_devices
def q(device=None, kind=None):
    if kind == "input": return {"name": "Microfone simulado", "index": 0, "max_input_channels": 1, "default_samplerate": 16000.0}
    return _q(device, kind)
sd.query_devices = q
%s
sys.argv = ["jarvis_voz.py", "--ilha", "--sem-setup"]
runpy.run_path(os.path.join(%r, "jarvis_voz.py"), run_name="__main__")
"""
MIC = """
import numpy as np, threading, time
class Mic:                       # 2 s de barulho, 3 s de silencio, para sempre
    def __init__(s, samplerate=16000, blocksize=1600, callback=None, **k): s.cb, s.n, s.vivo = callback, blocksize, False
    def start(s):
        s.vivo = True
        threading.Thread(target=s.laco, daemon=True).start()
    def laco(s):
        t0 = time.time()
        while s.vivo:
            time.sleep(0.1)
            t = time.time() - t0
            amp = 0.2 if t > 4 and (t % 5) < 2 else 0.0005
            s.cb((np.random.randn(s.n, 1) * amp).astype("float32"), s.n, None, None)
    def stop(s): s.vivo = False
    def close(s): s.vivo = False
sd.InputStream = Mic
"""
SEM_MODELO = """
import types
sys.modules.setdefault("av", types.ModuleType("av"))
import faster_whisper
def W(*a, **k): raise OSError("download do modelo falhou (simulado)")
faster_whisper.WhisperModel = W
"""
def falas(tocar, *textos):
    return MIC + """
import types
sys.modules.setdefault("av", types.ModuleType("av"))
import faster_whisper
def tocar(*a, **k): %s
sd.play = tocar; sd.wait = lambda *a, **k: None
class W:
    n = 0
    def __init__(s, *a, **k): pass
    def transcribe(s, *a, **k):
        T = %r
        W.n += 1
        t = T[W.n - 2] if 2 <= W.n < len(T) + 2 else ""
        if t == "ERRO": raise RuntimeError("erro no reconhecimento (simulado)")
        if t: print("### fala:", t, flush=True)
        return iter([types.SimpleNamespace(text=t, no_speech_prob=0.0, avg_logprob=0.0)] if t else []), None
faster_whisper.WhisperModel = W
""" % (tocar, list(textos))
SEM_SOM = falas("raise RuntimeError('PC sem saida de som (simulado)')", "Jarvis, que horas são?", "Jarvis, que dia é hoje?")
ERRO = falas("pass", "Jarvis, que horas são?", "ERRO", "Jarvis, que dia é hoje?")
TCHAU = falas("pass", "Jarvis, que horas são?", "Tchau.", "Jarvis, que dia é hoje?")
TCHAU2 = falas("pass", "Jarvis, que horas são?", "Jarvis, tchau.")
open(os.path.join(P, "jarvis_config.json"), "w").write('{"atualizar_sozinho": false, "usuario_nome": "Teste"}')
for nome, extra, seg in (("modelo de voz nao baixa", SEM_MODELO, 60), ("PC sem saida de som", SEM_SOM, 75), ("erro no meio de um pedido", ERRO, 75), ("tchau sem o nome", TCHAU, 75), ("Jarvis, tchau (tem de fechar)", TCHAU2, 75), ("reconhecimento de verdade, com ruido", MIC, 150)):
    log = open("saida.txt", "wb")
    p = subprocess.Popen([sys.executable, "-u", "-c", COMUM % (P, P, extra, P)], stdout=log, stderr=subprocess.STDOUT, env=ENV)
    t = time.time()
    while p.poll() is None and time.time() - t < seg:
        time.sleep(1)
    cod = p.poll()
    print(f"=== {nome}: " + ("ABERTO depois de %d s" % seg if cod is None else f"FECHOU em {time.time() - t:.0f} s, codigo {cod}"), flush=True)
    p.kill()
    log.close()
    print(open("saida.txt", encoding="utf-8", errors="replace").read()[-2500:], flush=True)
    time.sleep(3)

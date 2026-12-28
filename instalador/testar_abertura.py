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
SEM_MODELO = """
import types
sys.modules.setdefault("av", types.ModuleType("av"))
import faster_whisper
def W(*a, **k): raise OSError("download do modelo falhou (simulado)")
faster_whisper.WhisperModel = W
"""
SEM_SOM = """
import types
sys.modules.setdefault("av", types.ModuleType("av"))
import faster_whisper
class W:
    def __init__(s, *a, **k): pass
    def transcribe(s, *a, **k): return iter(()), None
faster_whisper.WhisperModel = W
"""
for nome, extra, seg in (("modelo de voz nao baixa", SEM_MODELO, 60), ("PC sem saida de som", SEM_SOM, 75), ("tudo de verdade", "", 150)):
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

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
PEDIDOS = """
import threading, time, json, subprocess
def pedir():
    time.sleep(25)
    m = sys.modules.get("jarvis_voz") or sys.modules["__main__"]
    m.perguntar = lambda msgs: json.dumps({"fala": "Beleza.", "acao": [{"tipo": "abrir_app", "alvo": "Firefox"}, {"tipo": "habito", "op": "foco_iniciar", "min": "5 minutos"}]})
    rc = m.registrar_chat
    m.registrar_chat = lambda q, t, *a, **k: (print("### CHAT", q, "->", t, flush=True), rc(q, t, *a, **k))[1]
    fim = m._ui
    m._ui = lambda *a, **k: (print("### ALARME", a, flush=True) if a and a[0] == "alarme" else None, fim(*a, **k))[1]
    for f in ("Abra o firefox no google chrome e coloue no modo foco de 5 mintuso", "modo foco de 5 mintuso", "abre o Firefox",
              "quanto eu bebi de agua hoje", "timer de 5 segundos", "abre o bloco de notas", "me lembra de tomar agua a cada 40 minutos"):
        t = time.time()
        try: m.processar_texto(f)
        except BaseException as e: print("### EXC", repr(e), flush=True)
        print("### levou %.1f s" % (time.time() - t), flush=True)
        time.sleep(2)
    time.sleep(8)
    print("### firefox aberto:", "firefox.exe" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout, flush=True)
threading.Thread(target=pedir, daemon=True).start()
"""
SEM_MIC = """
def _sem(*a, **k): raise RuntimeError("sem microfone (simulado)")
sd.query_devices = _sem; sd.InputStream = _sem
"""
open(os.path.join(P, "jarvis_config.json"), "w").write('{"atualizar_sozinho": false, "usuario_nome": "Teste"}')
for nome, extra, seg in (("pedidos escritos sem o modelo de voz", SEM_MODELO + PEDIDOS, 150), ("pedidos escritos sem microfone", SEM_MIC + PEDIDOS, 150), ("pedidos falados", falas("pass", "Jarvis, que horas são?", "Jarvis, modo foco de 5 minutos", "Jarvis, abre o Firefox"), 90)):
    log = open("saida.txt", "wb")
    p = subprocess.Popen([sys.executable, "-u", "-c", COMUM % (P, P, extra, P)], stdout=log, stderr=subprocess.STDOUT, env=ENV)
    t = time.time()
    while p.poll() is None and time.time() - t < seg:
        time.sleep(1)
    cod = p.poll()
    print(f"=== {nome}: " + ("ABERTO depois de %d s" % seg if cod is None else f"FECHOU em {time.time() - t:.0f} s, codigo {cod}"), flush=True)
    p.kill()
    log.close()
    print(open("saida.txt", encoding="utf-8", errors="replace").read()[-7000:], flush=True)
    time.sleep(3)

"""PC novo com o Hugging Face recusando (429): a voz tem de carregar e entender. Uso: testar_voz.py <pasta do Jarvis>"""
import asyncio, os, shutil, sys, time, types
P = os.path.abspath(sys.argv[1]); sys.path.insert(0, P); os.chdir(P)
import sounddevice as sd
sys.modules.setdefault("av", types.ModuleType("av"))
import huggingface_hub
real = huggingface_hub.snapshot_download
def recusa(*a, **k):
    if k.get("local_files_only"): return real(*a, **k)
    raise OSError("429 Too Many Requests (simulado)")
huggingface_hub.snapshot_download = recusa
import jarvis_voz as v
sys.modules["jarvis_voz"] = v
v._ui = lambda *a, **k: None
import numpy as np
def ouvir(m):
    import edge_tts, soundfile as sf
    async def g(): await edge_tts.Communicate("Jarvis, abre o Firefox e liga o modo foco de cinco minutos", "pt-BR-AntonioNeural").save("fala.mp3")
    asyncio.run(g())
    d, tx = sf.read("fala.mp3", dtype="float32")
    if d.ndim > 1: d = d[:, 0]
    d = np.interp(np.arange(0, len(d), tx / 16000), np.arange(len(d)), d).astype("float32")
    print("### entendeu:", v.transcrever(m, d), flush=True)
def carrega(nome):
    t = time.time()
    try:
        m = v._carregar_stt(); print(f"### {nome}: CARREGOU em {time.time() - t:.0f}s", flush=True); return m
    except Exception as e:
        print(f"### {nome}: NAO CARREGOU ({type(e).__name__} {str(e)[:120]})", flush=True)
for escolhido in ("small", "base"):
    v.MODELO_STT = escolhido; v._modelo_stt_cpu = lambda e=escolhido: e
    m = carrega("PC novo, modelo " + escolhido)
    if m: ouvir(m)
    m = None
if hasattr(v, "modelo_whisper"):
    b = os.path.join(P, "modelos", "whisper-base"); alvo = os.path.join(b, "model.bin")
    carrega("segunda abertura")
    d = open(alvo, "rb").read(); os.remove(alvo); open(alvo + ".parcial", "wb").write(d[:90_000_000])
    carrega("download que parou no meio")
    os.remove(alvo); open(alvo + ".parcial", "wb").write(b"x" * 90_000_000)
    carrega("download estragado")
    v.WHISPER_URL = "https://github.com/heitormota20-alt/Jarvis/releases/download/nao-existe/{}-{}"; shutil.rmtree(b)
    carrega("nosso endereco e o Hugging Face fora do ar (esperado: nao carrega)")
os._exit(0)

"""Microfone e saida de audio num Windows de teste com um dispositivo de audio virtual."""
import sys, time, threading, traceback, faulthandler
faulthandler.dump_traceback_later(120, exit=True)
import os
P = sys.argv[1]; sys.path.insert(0, P); os.chdir(P)
import jarvis_voz as v
import sounddevice as sd
cfg = {}
v._config = lambda *a, **k: dict(cfg)
def salvar(c): cfg.clear(); cfg.update(c)
v._salvar_config = salvar
avisos = []
v._ui = lambda *a: avisos.append(a)
print("PORTAUDIO", [(i, d["name"], d["hostapi"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"]])
for t in ("Playback", "Recording"):
    print(t, v.listar_audio(t, forcar=True))
print("de outra thread:"); th = threading.Thread(target=lambda: print(v.microfones_nomes())); th.start(); th.join()
print(v.status_audio()); print(v.status_audio("Recording"))
for m in v.microfones_nomes():
    cfg["microfone"] = m["nome"]; i = v._mic_escolhido()
    print("ESCOLHA", m["nome"], "->", i, sd.query_devices(i)["name"] if i is not None else None)
cfg.clear()
print("SITUACAO antes", v.mic_situacao())
o = v.Ouvinte(); v.OUVINTE = o; o.iniciar(); v.STT_ATUAL[0] = object()
threading.Thread(target=lambda: [o.frase() for _ in range(99)], daemon=True).start()
time.sleep(1)
for nome in [m["nome"] for m in v.microfones_nomes()] + ["Microfone que nao existe", ""]:
    v.definir_microfone(nome); time.sleep(3)
    antes = o.t_som; print("TROCA", repr(nome), "pendente", o.trocar, "disp", o.dispositivo, "ativo", o.stream.active, "cfg", cfg, avisos[-1:])
# toca som na saida virtual e ve se o microfone virtual capta
import numpy as np
saidas = [i for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] and "CABLE" in d["name"]]
ms = [m["nome"] for m in v.microfones_nomes() if "CABLE" in m["nome"]]
if saidas and ms:
    v.definir_microfone(ms[0]); time.sleep(3)
    niveis = []
    def med():
        for _ in range(25): niveis.append(round(v.NIVEL_MIC[0], 2)); time.sleep(.1)
    th = threading.Thread(target=med); th.start()
    sd.play(.4 * np.sin(np.arange(48000 * 2) * .06).astype("float32"), 48000, device=saidas[0]); sd.wait(); th.join()
    print("SOM", v.mic_situacao(), "nivel max", max(niveis))
for d in v.listar_audio("Playback", forcar=True):
    print("SAIDA", d["nome"], v.trocar_audio_id(d["id"]), [x["nome"] for x in v.listar_audio("Playback", forcar=True) if x["padrao"]])
print("voz:", v.executar_acao({"tipo": "audio_trocar", "destino": "cable", "entrada": True}))
print(v.executar_acao({"tipo": "audio_status", "entrada": True}))
print("FIM"); sys.stdout.flush(); os._exit(0)

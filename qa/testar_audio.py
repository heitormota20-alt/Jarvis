"""Lista e troca de audio no Jarvis instalado, num Windows com um cabo de audio virtual. Uso: testar_audio.py <pasta>"""
import faulthandler
import os
import sys
import threading

faulthandler.dump_traceback_later(150, exit=True)
P = sys.argv[1]
sys.path.insert(0, P)
os.chdir(P)
import jarvis_voz as v  # noqa: E402

cfg = {}
v._config = lambda *a, **k: dict(cfg)
v._salvar_config = lambda c: (cfg.clear(), cfg.update(c))
ruins = []


def confere(ok, texto):
    print("PASSOU " if ok else "FALHOU ", texto, flush=True)
    if not ok:
        ruins.append(texto)


saidas = v.listar_audio("Playback", forcar=True)
print("saidas:", saidas)
print("microfones:", v.listar_audio("Recording", forcar=True))
confere(len(saidas) > 0, f"lista as saidas ({len(saidas)})")
fora = []
th = threading.Thread(target=lambda: fora.extend(v.listar_audio("Playback", forcar=True)))
th.start()
th.join()
confere(len(fora) == len(saidas), "lista igual a partir de outra thread (como a Central faz)")
for d in saidas + saidas[:1]:
    v.trocar_audio_id(d["id"])
    agora = [x["nome"] for x in v.listar_audio("Playback", forcar=True) if x["padrao"]]
    confere(agora == [d["nome"]], f"trocar para {d['nome']} (saida atual: {agora})")
if len(saidas) < 2:
    print("AVISO   so ha uma saida neste Windows: a troca entre duas nao foi testada")
for frase in ["troca o audio para o cable", "qual a saida de audio", "troca o audio para o fone que nao existe", "qual microfone voce esta usando"]:
    r = v.atalho_direto(frase)
    print("fala:", frase, "->", r, "=>", v.executar_acao(r[1]) if r and r[1].get("tipo", "").startswith("audio") else "(vai para a IA)")
sys.stdout.flush()
os._exit(1 if ruins else 0)

"""Exercita jarvis_deezer.py na busca do Deezer na web (mesma tela do programa, sem conta)."""
import os,sys,time,subprocess 
sys.path.insert(0,sys.argv[1])
import jarvis_deezer as d
import psutil
EDGE=os.path.join(os.environ["ProgramFiles(x86)"],r"Microsoft\Edge\Application\msedge.exe")
PERFIL=os.path.abspath("perfil2")
# 1) programa de verdade, sem conta
print("exe:",d.executavel(),"abertos:",len(d._processos()),flush=True)
t=time.time(); print("aberto pelo instalador ->",d.tocar("musica","rebirth angra"),round(time.time()-t,1),flush=True)
t=time.time(); print("reabrir ->",d.tocar("musica","rebirth angra",True),round(time.time()-t,1),flush=True)
print("pelo processo a parte ->",d.pedir("musica","evidências"),d.pedir("flow",""),flush=True)
t=time.time(); print("de novo, ja aberto ->",d.tocar("artista","angra"),round(time.time()-t,1),flush=True)
for p in d._processos(): p.kill()
time.sleep(2); t=time.time(); print("fechado ->",d.tocar("musica","rebirth angra"),round(time.time()-t,1),flush=True)
# 2) a mesma tela na web
import re; d._RE_ENTRAR=re.compile('(?!)')
d.executavel=lambda:EDGE
d._processos=lambda:[p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower()=="msedge.exe"]
def abrir(l):
    subprocess.Popen([EDGE,d.OPCAO,"--no-first-run","--lang=pt-BR","--user-data-dir="+PERFIL,l.replace("deezer://www.deezer.com/","https://www.deezer.com/br/")])
d._abrir=abrir
subprocess.Popen([EDGE,d.OPCAO,"--no-first-run","--lang=pt-BR","--user-data-dir="+PERFIL,"https://www.deezer.com/br/"]); time.sleep(20)
ap=d._apertar
def apertar(o):
    print("   aperta:",o.accName(0),"|",o.accDefaultAction(0),"|",o.accValue(0),flush=True); ap(o)
d._apertar=apertar
for b,q in (("musica","Rebirth do Angra"),("musica","Evidências Chitãozinho e Xororó"),("artista","Daft Punk"),("album","Holy Land Angra"),("playlist","Metal Brasil"),("playlist","Metal Brasil"),("musica","rebir de do angua"),("artista","draftpunk")):
    t=time.time(); print(b,q,"->",d.tocar(b,q),round(time.time()-t,1),"s",flush=True); time.sleep(6)
    it=d._ler(); print("   depois:",[n for p,n,*_ in it if p==43 and n and not n.startswith("Tocar ") ][-14:],flush=True)
os._exit(0)

"""Mede a abertura do Jarvis num Windows de teste, com o codigo atual (A) e com uma copia modificada (B). Nada disso vai para o app."""
import ctypes, os, re, shutil, statistics as st, subprocess, sys, time
A = sys.argv[1]; B = A + "_copia"
PY = os.path.join(A, ".venv", "Scripts", "python.exe")
SHA = sys.argv[2]
def grava(p, t): open(p, "w", encoding="utf-8", newline="").write(t)
for f in (".ilha_aberta",):
    if os.path.exists(os.path.join(A, f)): os.remove(os.path.join(A, f))
grava(os.path.join(A, "jarvis_config.json"), '{"usuario_nome":"Teste","setup_ok":true,"tom":"amigo"}')
grava(os.path.join(A, ".jarvis_versao"), SHA)
shutil.copytree(A, B, ignore=shutil.ignore_patterns(".venv", "modelos", "__pycache__"))
os.makedirs(os.path.join(A, "modelos"), exist_ok=True)
for n in (".venv", "modelos"):
    subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(B, n), os.path.join(A, n)], check=True, stdout=subprocess.DEVNULL)
# --- mudancas da copia B
p = os.path.join(B, "jarvis_voz.py"); s = open(p, encoding="utf-8", newline="").read()
velho = "from faster_whisper import WhisperModel  # noqa: E402"
assert s.count(velho) == 1
s = s.replace(velho, 'def WhisperModel(*a, **k):\n    """So carrega o reconhecimento de fala quando ele e usado (em segundo plano), depois da ilha aparecer."""\n    from faster_whisper import WhisperModel as _W\n    return _W(*a, **k)\n')
s = s.replace("def transcrever(modelo: WhisperModel,", "def transcrever(modelo,")
grava(p, s)
grava(os.path.join(B, "abrir.py"), '''"""Abre o jarvis_voz.py ja traduzido (guardado em __pycache__) em vez de traduzir o arquivo inteiro a cada abertura."""
import os, sys
from importlib.machinery import SourceFileLoader
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_voz.py")
sys.argv[0] = __file__ = P
__cached__ = None
exec(SourceFileLoader("__main__", P).get_code("__main__"), globals())
''')
grava(os.path.join(B, "preparar.py"), '''import hashlib, os, sys
import jarvis_atualizar
jarvis_atualizar.main()
P = os.path.dirname(os.path.abspath(__file__))
try:
    h = hashlib.sha256(open(os.path.join(P, "requirements.txt"), "rb").read()).hexdigest().upper()
    sys.exit(0 if open(os.path.join(P, ".deps_ok"), encoding="utf-8-sig").read().strip().upper() == h else 5)
except OSError:
    sys.exit(5)
''')
class LUID(ctypes.Structure): _fields_ = [("l", ctypes.c_ulong), ("h", ctypes.c_long)]
class TP(ctypes.Structure): _fields_ = [("n", ctypes.c_ulong), ("luid", LUID), ("a", ctypes.c_ulong)]
def esfria():
    """Esvazia o cache de disco do Windows, para ficar como logo depois de ligar o PC."""
    adv, k, nt = ctypes.WinDLL("advapi32"), ctypes.WinDLL("kernel32"), ctypes.WinDLL("ntdll")
    k.GetCurrentProcess.restype = ctypes.c_void_p
    t = ctypes.c_void_p(); adv.OpenProcessToken(ctypes.c_void_p(k.GetCurrentProcess()), 0x28, ctypes.byref(t))
    tp = TP(1, LUID(), 2); adv.LookupPrivilegeValueW(None, "SeProfileSingleProcessPrivilege", ctypes.byref(tp.luid))
    adv.AdjustTokenPrivileges(t, False, ctypes.byref(tp), 0, None, None)
    r = 0
    for c in (2, 3, 4):
        r = nt.NtSetSystemInformation(80, ctypes.byref(ctypes.c_int(c)), 4) & 0xffffffff
    time.sleep(2); return hex(r)
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
def passo(args, d):
    t = time.perf_counter(); r = subprocess.run([PY, *args], cwd=d, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return time.perf_counter() - t, r
def abre(v):
    d = A if v == "A" else B
    m = os.path.join(d, ".ilha_aberta")
    if os.path.exists(m): os.remove(m)
    T = time.perf_counter(); ps = []
    if v == "A":
        a, r = passo([os.path.join(d, "jarvis_atualizar.py")], d); ps.append(a)
        b, r2 = passo(["-c", f"import sys;sys.path.insert(0,r'{d}');import jarvis_setup as s;sys.exit(0 if s.deps_ok() else 5)"], d); ps.append(b)
        if r2.returncode: print("deps", r2.returncode, r2.stderr[-300:])
        alvo = "jarvis_voz.py"
    else:
        a, r = passo([os.path.join(d, "preparar.py")], d); ps += [a, 0]
        if r.returncode: print("prep", r.returncode, r.stderr[-300:])
        alvo = "abrir.py"
    log = open(os.path.join(d, "med.txt"), "w", encoding="utf-8")
    t = time.perf_counter()
    p = subprocess.Popen([PY, "-u", os.path.join(d, alvo), "--ilha", "--sem-setup"], cwd=d, env=ENV, stdout=log, stderr=log)
    while not os.path.exists(m) and time.perf_counter() - t < 120 and p.poll() is None: time.sleep(0.02)
    f = time.perf_counter(); ok = os.path.exists(m)
    time.sleep(6); vivo = p.poll() is None
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True); log.close()
    if not ok or not vivo: print("PROBLEMA", v, ok, vivo, open(log.name, encoding="utf-8").read()[-1500:])
    return ps + [f - t - 0.4, f - T - 0.4], r.stdout.strip()[:80]
print("aquecendo:", abre("A"), abre("B"), flush=True)
RES = {}
for frio in (True, False):
    for n in range(4):
        for v in ("AB" if n % 2 == 0 else "BA"):
            if frio: e = esfria()
            x, _ = abre(v); RES.setdefault((frio, v), []).append(x)
            print("@@", "frio" if frio else "quente", v, " ".join(f"{q:.2f}" for q in x), e if frio else "", flush=True)
for (frio, v), l in RES.items():
    print("## MEDIANA", "frio" if frio else "quente", v, "atualizador/preparo/jarvis/total", " ".join(f"{st.median(c):.2f}" for c in zip(*l)))
r = subprocess.run([PY, "-c", f"import time;s=open(r'{A}\\jarvis_voz.py',encoding='utf-8').read();t=time.perf_counter();compile(s,'x','exec');print('## traduzir jarvis_voz.py', round(time.perf_counter()-t,2))"], capture_output=True, text=True); print(r.stdout, r.stderr[-300:])
r = subprocess.run([PY, "-X", "importtime", "-c", "import jarvis_voz, jarvis_ilha"], cwd=A, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace")
L = [(int(b), n) for b, n in re.findall(r"import time:\s+\d+ \|\s+(\d+) \|(\s+\S+)", r.stderr)]
for b, n in sorted(L, reverse=True)[:45]: print("## import", b // 1000, "ms", n)
print("log B:", open(os.path.join(B, "med.txt"), encoding="utf-8").read()[:1200])

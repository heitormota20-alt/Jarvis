# Estudo (nada muda no app): da para ler e apertar botoes pelo nome, no proprio PC, sem imagem da tela?
import time, subprocess, ctypes, os, traceback
import comtypes, comtypes.client
comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U
a = comtypes.client.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=U.IUIAutomation)
T = {50000:"botao",50002:"caixa",50003:"lista",50004:"campo",50005:"link",50007:"item",50011:"menu",50013:"opcao",50019:"aba",50030:"documento",50031:"botao+"}
req = a.CreateCacheRequest()
for p in (30003,30005,30001,30010,30019,30022): req.AddProperty(p)
u = ctypes.windll.user32
def janela(trecho, espera=25):
    f = time.time()+espera
    while time.time() < f:
        w = a.GetRootElement().FindAll(2, a.CreateTrueCondition())
        for k in range(w.Length):
            e = w.GetElement(k)
            if trecho.lower() in (e.CurrentName or "").lower(): return e
        time.sleep(.5)
def ler(e):
    cond = a.CreateTrueCondition(); t = time.time(); r = e.FindAllBuildCache(4, cond, req); saida = []
    for k in range(r.Length):
        x = r.GetElement(k); tp = x.CachedControlType
        if tp in T and x.CachedName and not x.CachedIsOffscreen and x.CachedIsEnabled: saida.append((T[tp], x.CachedName[:60], x.CachedIsPassword, k))
    return r, saida, time.time()-t
def relato(nome, trecho, espera=25):
    e = janela(trecho, espera)
    if not e: print("##", nome, "JANELA NAO ACHADA"); return None, None, []
    time.sleep(3); ler(e); time.sleep(1.5); r, s, t = ler(e); txt = "\n".join(f"{n} {tp} {nm}" for n,(tp,nm,_,_) in enumerate(s))
    print(f"## {nome}: {r.Length} pecas, {len(s)} uteis, {t:.2f} s, ~{len(txt)//4} tokens"); print("   ", [f"{x[0]}:{x[1]}" for x in s][:14], flush=True); return e, r, s
def apertar(r, s, nome):
    for tp, nm, _, k in s:
        if nome.lower() == nm.lower():
            p = r.GetElement(k).GetCurrentPattern(10000)
            if p: p.QueryInterface(U.IUIAutomationInvokePattern).Invoke(); return True
    return False
edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
def passo(f):
    try: f()
    except Exception: traceback.print_exc()
def web():
    html = '<title>Loja Teste</title><h1>Pedido</h1><label>Nome <input id=n></label><label>Senha <input type=password value=segredo></label><button onclick="document.title=\'Enviado \'+document.getElementById(\'n\').value">Enviar pedido</button>'
    open(r"C:\loja.html","w",encoding="utf-8").write(html)
    subprocess.Popen([edge,"--no-first-run","--user-data-dir=C:\\e1","file:///C:/loja.html"])
    e, r, s = relato("Edge, pagina com formulario", "Loja Teste")
    if not e: return
    for tp, nm, sen, k in s:
        if tp == "campo": print("    campo", nm, "senha" if sen else "")
        if tp == "campo" and nm.startswith("Nome"):
            r.GetElement(k).GetCurrentPattern(10002).QueryInterface(U.IUIAutomationValuePattern).SetValue("Maria")
    print("    apertou:", apertar(r, s, "Enviar pedido")); time.sleep(1.5); print("    titulo depois:", e.CurrentName)
def real():
    subprocess.Popen([edge,"--no-first-run","--user-data-dir=C:\\e2","--new-window","https://github.com/python/cpython"]); relato("Edge, site grande (GitHub)", "cpython", 40)
def notas():
    subprocess.Popen(["notepad.exe"]); relato("Bloco de notas", "Notepad")
def config():
    os.startfile("ms-settings:display"); relato("Configuracoes do Windows", "Settings")
def pasta():
    subprocess.Popen(["explorer.exe","C:\\"]); relato("Explorador de arquivos", "File Explorer")
def pintura():
    subprocess.Popen(["mspaint.exe"]); relato("Paint", "Paint", 12)
def vscode():
    subprocess.Popen(r'code --disable-workspace-trust', shell=True); relato("VS Code (programa tipo Electron)", "Visual Studio Code", 25)
for f in (web, real, notas, config, pasta, pintura, vscode): passo(f)

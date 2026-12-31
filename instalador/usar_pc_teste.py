"""Usar o PC num Windows de verdade: cadastro no Edge e Bloco de notas, pelos mesmos caminhos do pedido por voz."""
import os, subprocess, sys, threading, time, http.server, json, ctypes
D = sys.argv[1]; sys.path.insert(0, D); os.chdir(D)
EDGE = next(p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p))
EV = []
PAG = """<!doctype html><meta charset=utf-8><title>Cadastro</title><body style="font:16px sans-serif;padding:60px">
<h2>Cadastro de cliente</h2><label>Nome <input id=n></label> <label>E-mail <input id=e></label> <label>Senha <input type=password id=s></label>
<label><input type=checkbox id=c> Aceito os termos</label><p><button onclick="r('salvar')">Salvar</button> <button onclick="r('enviar')">Enviar cadastro</button></p>
<p>Ana <button onclick="r('editar1')">Editar</button></p><p>Bia <button onclick="r('editar2')">Editar</button></p>
<script>function r(q){fetch('/ev',{method:'POST',body:JSON.stringify([q,n.value,e.value,s.value,c.checked])})}</script>"""
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): b = PAG.encode(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(b)
    def do_POST(self): EV.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))); self.send_response(200); self.end_headers()
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8766), H).serve_forever, daemon=True).start()
from PySide6.QtWidgets import QApplication
app = QApplication([])
import jarvis_ilha as J, jarvis_voz as V, jarvis_pc as P
marcas = []
class Pt(J.QObject): m = J.Signal(list, float)
pt = Pt(); pt.m.connect(J.MarcaPC.mostrar); P.MARCAR[0] = lambda a, s: (marcas.append(len(a)), pt.m.emit([tuple(x) for x in a], float(s)))
falhas = 0
def diz(f):
    r = V.atalho_direto(f)
    if not r: return "(cerebro)"
    msg, ac = r
    if ac.get("tipo") != "nada": ok, det = V.executar_acao(ac); msg = V.aplicar_resultado(ac, ok, det, msg)
    return msg
def confere(nome, fala, cond):
    global falhas
    t = time.time(); m = diz(fala); dt = time.time() - t; time.sleep(0.5); ok = bool(cond(m)); falhas += not ok
    print("##", "PASSOU" if ok else "FALHOU", f"{dt:.1f}s", nome, "|", fala, "->", m, "| ultimo:", EV[-1:] , "|", P.ESTADO["etapa"], "| marcas", len(J.MarcaPC.ABERTAS), flush=True)
def tudo():
    subprocess.Popen([EDGE, "--no-first-run", "--no-default-browser-check", "--start-maximized", "--user-data-dir=C:\\edge_pc", "--app=http://127.0.0.1:8766/"]); time.sleep(7)
    confere("escrever", "Jarvis, escreve Maria Souza no campo Nome", lambda m: "Escrevi" in m)
    confere("escrever sem 'campo'", "digita maria@exemplo.com no E-mail", lambda m: "Escrevi" in m)
    confere("senha", "escreve abc123 no campo Senha", lambda m: "senha" in m.lower())
    confere("marcar", "marca a caixa Aceito os termos", lambda m: "Marquei" in m)
    confere("salvar", "clica em Salvar", lambda m: EV and EV[-1] == ["salvar", "Maria Souza", "maria@exemplo.com", "", True])
    n = len(EV)
    confere("enviar pergunta", "clica em Enviar cadastro", lambda m: "Posso clicar" in m and len(EV) == n and P.ESTADO["campos"] and len(J.MarcaPC.ABERTAS) == 1)
    confere("nao", "não", lambda m: len(EV) == n and not P.ESTADO["etapa"])
    diz("clica em Enviar cadastro"); time.sleep(.3)
    for _ in range(2): ctypes.windll.user32.keybd_event(27, 0, 0, 0); time.sleep(.1); ctypes.windll.user32.keybd_event(27, 0, 2, 0); time.sleep(.2)
    confere("esc 2x parou", "sim", lambda m: len(EV) == n)
    diz("clica em Enviar cadastro")
    confere("sim envia", "sim", lambda m: len(EV) == n + 1 and EV[-1][0] == "enviar")
    confere("dois iguais", "clica em Editar", lambda m: "Qual deles" in m and len(EV) == n + 1 and len(J.MarcaPC.ABERTAS) == 2)
    confere("o segundo", "o segundo", lambda m: EV[-1][0] == "editar2")
    confere("nao existe", "clica em Imprimir", lambda m: "achei" in m)
    c = dict(V._config()); V._config = lambda: {**c, "usar_pc_mostrar": True}; k = len(EV)
    confere("so mostrar", "clica em Salvar", lambda m: "mostrando" in m and len(EV) == k); V._config = lambda: c
    subprocess.run(["taskkill", "/F", "/IM", "msedge.exe"], capture_output=True)
    subprocess.Popen(["notepad.exe"]); time.sleep(4)
    confere("bloco de notas: menu", "clica em Arquivo" if ctypes.windll.kernel32.GetUserDefaultUILanguage() == 0x416 else "clica em File", lambda m: "Cliquei" in m)
    subprocess.run(["taskkill", "/F", "/IM", "notepad.exe"], capture_output=True)
    sys.stdout.flush(); os._exit(1 if falhas else 0)
threading.Thread(target=tudo, daemon=True).start()
app.exec()

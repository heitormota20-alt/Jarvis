"""Imitacao do WhatsApp para testar o envio do boleto (nada sai do computador de teste). whatsapp://send?phone=&text= abre
uma pagina no Edge com o rascunho; Ctrl+V de arquivo mostra a previa com legenda; Enter 'envia' e grava em envios.txt."""
import html, http.server, json, os, subprocess, sys, threading, time, urllib.parse, winreg
D = sys.argv[1]; AQUI = os.path.dirname(os.path.abspath(__file__)); PY = sys.executable; P = 8765
EDGE = next(p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p))
sys.path.insert(0, D); os.chdir(D)
ENV = []
PAG = """<!doctype html><meta charset=utf-8><title>WhatsApp</title><body style="font:16px sans-serif">
<div id=c><h3>Conversa __F__</h3><div id=lista></div><div id=t contenteditable role=textbox aria-label="Digite uma mensagem" style="border:1px solid;padding:8px;width:700px">__T__</div></div>
<div id=pv style="display:none"><p id=nome></p><div id=l contenteditable role=textbox aria-label="Adicione uma legenda" style="border:1px solid;padding:8px;width:700px"></div></div>
<script>
const M='__M__',t=document.getElementById('t'),l=document.getElementById('l');let arq='';
if(M=='invalido'){document.getElementById('c').innerHTML='<p>O número de telefone compartilhado por url é inválido.</p>'}
else if(M=='outra'){t.textContent='';setTimeout(()=>t.focus(),300)}else setTimeout(()=>t.focus(),300);
document.addEventListener('paste',e=>{const f=e.clipboardData.files[0];if(!f)return;e.preventDefault();if(M=='semprevia')return;arq=f.name+'|'+f.size;
 document.getElementById('nome').textContent=f.name;l.textContent=M=='semlegenda'?'':t.textContent;document.getElementById('c').style.display='none';document.getElementById('pv').style.display='block';l.focus()});
document.addEventListener('keydown',e=>{if(e.key!='Enter')return;e.preventDefault();const tx=arq?l.textContent:t.textContent;
 fetch('/enviado',{method:'POST',body:JSON.stringify({fone:'__F__',arq:arq,texto:tx})});l.textContent='';t.textContent='';document.getElementById('pv').style.display='none';document.getElementById('c').style.display='block'});
</script>"""
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        b = PAG.replace("__T__", html.escape(q.get("text", "")).replace("\n", "<br>")).replace("__F__", html.escape(q.get("phone", ""))).replace("__M__", MODO[0]).encode()
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        ENV.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))); self.send_response(200); self.end_headers()
MODO = ["ok"]
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", P), H).serve_forever, daemon=True).start()
# "whatsapp:" -> abre a pagina
ab = os.path.join(AQUI, "abre_falso.py")
open(ab, "w", encoding="utf-8").write(f"import sys,subprocess\nu=sys.argv[1]\nq=u.split('?',1)[1] if '?' in u else ''\nsubprocess.Popen([r'{EDGE}','--no-first-run','--no-default-browser-check','--force-renderer-accessibility','--user-data-dir=C:\\\\edge_teste','--app=http://127.0.0.1:{P}/?'+q])\n")
for k, v in ((r"Software\Classes\whatsapp", None), (r"Software\Classes\whatsapp\shell\open\command", f'"{PY}" "{ab}" "%1"')):
    h = winreg.CreateKey(winreg.HKEY_CURRENT_USER, k)
    if v is None: winreg.SetValueEx(h, "URL Protocol", 0, winreg.REG_SZ, ""); winreg.SetValueEx(h, "", 0, winreg.REG_SZ, "URL:whatsapp")
    else: winreg.SetValueEx(h, "", 0, winreg.REG_SZ, v)
import jarvis_whatsapp as W
pdf = os.path.join(os.environ["TEMP"], "Boleto João janeiro (1).pdf"); open(pdf, "wb").write(b"%PDF-1.4 teste\n")
TX = "Olá, João! Segue o boleto de R$ 350,00, com vencimento em 10/01/2027.\nCódigo para pagar: 99991.23456 00000.000000 00000.000000 1 00000000035000"
falhas = 0
for modo, envia in (("ok", 1), ("semlegenda", 1), ("invalido", 0), ("outra", 0), ("semprevia", 0)):
    MODO[0] = modo; ENV.clear(); t = time.time()
    try: e = W._enviar_arquivo("João", "5511900000000", TX, pdf)
    except Exception as x: e = "EXCECAO " + repr(x)
    time.sleep(1.0)
    certo = (len(ENV) == 1 and ENV[0]["arq"].startswith("Boleto João janeiro (1).pdf|15") and "350,00" in ENV[0]["texto"] and not e) if envia else (not ENV and bool(e))
    falhas += not certo
    print("##", "PASSOU" if certo else "FALHOU", modo, f"{time.time()-t:.1f}s", "| erro:", e, "| enviado:", ENV, "| foco:", W._titulo_foco(), flush=True)
    subprocess.run(["taskkill", "/F", "/IM", "msedge.exe"], capture_output=True); time.sleep(2)
sys.stdout.flush(); os._exit(1 if falhas else 0)

# Fotos do Jarvis de verdade (nada muda no app). Dados de exemplo do proprio Jarvis (_dados_demo).
import sys, os, time, subprocess, ctypes, base64, traceback
aqui = os.getcwd(); sys.path.insert(0, sys.argv[1]); os.chdir(sys.argv[1])
u = ctypes.windll.user32
os.environ["QT_SCALE_FACTOR"] = "1.5"
import jarvis_ilha as J
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QGuiApplication
from PySide6.QtCore import QBuffer
app = QApplication.instance() or QApplication([])
print("tela", u.GetSystemMetrics(0), u.GetSystemMetrics(1), flush=True)
u.keybd_event(0x5B,0,0,0); u.keybd_event(0x44,0,0,0); u.keybd_event(0x44,0,2,0); u.keybd_event(0x5B,0,2,0)   # Win+D: area de trabalho livre
P = J.Ponte(); i = J.Ilha(P); i.show(); erros = []
def w(s):
    t = time.time()
    while time.time() - t < s: app.processEvents(); time.sleep(.01)
def foto(nome):
    b = QBuffer(); b.open(QBuffer.ReadWrite)
    QGuiApplication.primaryScreen().grabWindow(0).save(b, "JPG", 93); d = base64.b64encode(bytes(b.data())).decode()
    print("medida", nome, round(i.larg), round(i.alt), flush=True)
    for k in range(0, len(d), 4000): print("@@" + nome + "@" + d[k:k+4000])
    print("fim", nome, flush=True)
u.SetCursorPos(200, 900)
d = J._dados_demo(); d["agenda"][0]["titulo"] = "Reunião de equipe"; d["agenda"][1]["titulo"] = "Entrega do projeto"; P.dados.emit(d); w(6); foto("1-livre")
edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
subprocess.Popen([edge, "--start-maximized", "--no-first-run", "--user-data-dir=C:\\edge_t", "https://pt.wikipedia.org/wiki/Assistente_virtual", "https://www.python.org", "https://github.com"]); w(14)
foto("2-tirinha")
i.mudar_estado("ouvindo", ""); w(1.5); foto("3-chamado"); i.mudar_estado("ocioso", ""); w(1)
subprocess.run(["taskkill", "/f", "/im", "msedge.exe"], capture_output=True); w(2)
i.fixa = True; i.ultimo_dentro = time.time() + 60; w(2.5); foto("4-aberta")
os._exit(0)

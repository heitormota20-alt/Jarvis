import sys, os, time, subprocess, ctypes, traceback
aqui = os.getcwd(); sys.path.insert(0, sys.argv[1]); os.chdir(sys.argv[1])
import jarvis_ilha as J
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QGuiApplication
app = QApplication.instance() or QApplication([])
u = ctypes.windll.user32
i = J.Ilha(J.Ponte()); i.show(); erros = []
def w(s):
    t = time.time()
    while time.time() - t < s: app.processEvents(); time.sleep(.01)
def ver(nome, cond):
    print(nome, "->", round(i.larg), round(i.alt), "max:", i._janela_max if hasattr(i, "_janela_max") else None, "ok" if cond else "FALHOU", flush=True)
    if not cond: erros.append(nome)
    QGuiApplication.primaryScreen().grabWindow(0).copy(0, 0, 1024, 240).save(os.path.join(aqui, nome.replace(" ", "_") + ".png"))
u.SetCursorPos(200, 600)
edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
subprocess.Popen([edge, "--start-maximized", "--no-first-run", "--user-data-dir=C:\\edge_t", "about:blank"]); w(8)
ver("edge maximizado", i.alt == 6)
c = i.geometry().center().x(); m = J.MARGEM
u.SetCursorPos(c, 2); w(.12); u.SetCursorPos(c, 60); w(.5); ver("mouse so passou", i.alt == 6)
u.SetCursorPos(c, 2); w(1.5); ver("mouse em cima nao abre", i.alt == 6); u.mouse_event(2,0,0,0,0); w(.1); u.mouse_event(4,0,0,0,0); w(1.5); ver("clique abre", i.alt > 200)
u.SetCursorPos(200, 600); w(7.5); ver("recolheu sozinha", i.alt == 6)
i.mudar_estado("ouvindo", ""); w(1.2); ver("chamado por voz", i.alt > 30); i.mudar_estado("ocioso", ""); w(1.5); ver("depois da voz", i.alt == 6)
u.FindWindowW.restype = ctypes.c_void_p; h = u.FindWindowW("Chrome_WidgetWin_1", None); u.SetForegroundWindow(ctypes.c_void_p(h)); w(1)
h = u.GetForegroundWindow(); u.ShowWindow(ctypes.c_void_p(h), 9); w(2); ver("janela normal", i.alt >= 34)
u.ShowWindow(ctypes.c_void_p(h), 3); w(2); ver("maximizou de novo", i.alt == 6)
u.ShowWindow(ctypes.c_void_p(h), 6); w(2.5); ver("minimizou", i.alt >= 34)
subprocess.run(["taskkill", "/f", "/im", "msedge.exe"], capture_output=True)
print("ERROS:", erros, flush=True); os._exit(bool(erros))

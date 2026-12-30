import sys, time, subprocess, ctypes
sys.path.insert(0, sys.argv[1])
import jarvis_barra as B
u = ctypes.windll.user32
def titulo():
    b = ctypes.create_unicode_buffer(200); c = ctypes.create_unicode_buffer(64); h = u.GetForegroundWindow()
    u.GetWindowTextW(h, b, 200); u.GetClassNameW(h, c, 64); return c.value + " | " + b.value[:50]
def ver(nome, espera):
    time.sleep(1.5); r = B.janela_maximizada_na_frente(); print(nome, "->", r, "|", titulo(), flush=True)
    if r is not espera: erros.append(nome)
erros = []
t = """import tkinter as tk
r=tk.Tk(); r.title('JANELA'); r.geometry('600x400+100+100'); r.after(500,lambda:(r.lift(),r.focus_force()))
r.after(5000,lambda:r.state('zoomed')); r.after(10000,lambda:r.state('normal')); r.after(15000,r.destroy); r.mainloop()"""
print("inicio", B.janela_maximizada_na_frente(), titulo())
p = subprocess.Popen([sys.executable, "-c", t]); time.sleep(1.5)
ver("janela normal", False); time.sleep(3.5); ver("maximizada", True); time.sleep(3.5); ver("voltou ao normal", False); p.wait()
edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
p = subprocess.Popen([edge, "--start-maximized", "--no-first-run", "--user-data-dir=C:\\edge_t", "about:blank"]); time.sleep(6)
ver("Edge maximizado", True)
u.keybd_event(0x7A, 0, 0, 0); u.keybd_event(0x7A, 0, 2, 0); time.sleep(1)
print("Edge em F11 ->", B.janela_maximizada_na_frente(), titulo())
subprocess.run(["taskkill", "/f", "/im", "msedge.exe"], capture_output=True)
print("ERROS:", erros); sys.exit(bool(erros))

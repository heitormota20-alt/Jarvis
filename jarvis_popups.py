"""Janelinhas da barra de baixo do Jarvis: menu Iniciar proprio e mixer de volume.

  MenuIniciar  busca + fixados + todos os apps (lista do proprio Windows) + bloquear/suspender/reiniciar/desligar.
               Nao aperta a tecla Windows, entao a barra original do Windows NAO aparece.
  MixerVolume  volume geral, saida de audio (trocar de onde sai o som) e volume individual de cada app.
               Usa pycaw (volume geral e por app) e o modulo de audio que o Jarvis ja tem (trocar a saida).

Config (jarvis_config.json):  "menu_fixados": ["Google Chrome", "Spotify", ...]   nomes dos apps fixados no menu
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import ctypes
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QFileInfo, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFileIconProvider, QLineEdit, QWidget

WIN = sys.platform == "win32"
PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_APPS = os.path.join(PASTA, "jarvis_apps_cache.json")
PASTA_ICONES = os.path.join(PASTA, "jarvis_icones")
ARQ_PS_ICONES = os.path.join(PASTA, "jarvis_icones.ps1")
_SEM_JANELA = 0x08000000


def _jv():
    return sys.modules.get("jarvis_voz")


def _cfg() -> dict:
    try:
        return _jv()._config()
    except Exception:  # noqa: BLE001
        return {}


def _f(tam, peso=QFont.Normal):
    f = QFont("Segoe UI", 1)
    f.setPointSizeF(tam)
    f.setWeight(peso)
    return f


def _cor_de(nome: str) -> QColor:
    h = sum(ord(c) * (i + 3) for i, c in enumerate(nome)) % 360
    return QColor.fromHsl(h, 120, 92)


def _distintivo(p, rect, nome, cor=None, raio=9):
    p.setPen(Qt.NoPen)
    p.setBrush(cor or _cor_de(nome))
    p.drawRoundedRect(rect, raio, raio)
    p.setPen(QColor(240, 244, 255))
    p.setFont(_f(rect.height() * 0.30, QFont.DemiBold))
    p.drawText(rect, Qt.AlignCenter, (nome[:1] or "?").upper())


class _Base(QWidget):
    """Janela flutuante escura com cantos redondos; fecha ao clicar fora (Qt.Popup)."""

    def __init__(self, ancora_fn, acento_fn, mascote_fn=None, extra_flags=Qt.Popup):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | extra_flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self._ancora, self._acento, self._mascote = ancora_fn, acento_fn, mascote_fn
        self.alvos: list = []                       # (rect, fn)
        self.sobre = None
        self.arrasto = None                         # (rect, setter) do slider sendo arrastado

    def abrir(self, centro_x: float, w: int, h: int) -> None:
        """centro_x: x global onde a janela se alinha; sempre acima da barra."""
        topo_barra = self._ancora()
        tela = QGuiApplication.screenAt(QPoint(int(centro_x), int(topo_barra))) or QGuiApplication.primaryScreen()
        g = tela.availableGeometry()
        x = int(max(g.x() + 8, min(g.x() + g.width() - w - 8, centro_x - w / 2)))
        y = int(max(g.y() + 8, topo_barra - h - 10))
        self.setGeometry(x, y, w, h)
        self.show()
        self.raise_()
        self.activateWindow()

    def _fundo(self, p) -> None:
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 20, 20)
        p.fillPath(cam, QColor(9, 9, 12, 252))
        p.setPen(QPen(QColor(255, 255, 255, 34), 1))
        p.drawPath(cam)

    def _btn(self, p, rect, texto, fn, forte=False, perigo=False, ativo=False):
        sob = self.sobre is not None and self.sobre.toRect() == rect.toRect()
        p.setPen(Qt.NoPen)
        if perigo:
            p.setBrush(QColor(255, 96, 112, 70 if sob else 40))
        elif forte:
            p.setBrush(QColor(255, 255, 255, 235))
        else:
            p.setBrush(QColor(255, 255, 255, 40 if (sob or ativo) else 18))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.setPen(QColor(24, 26, 36) if forte else QColor(255, 200, 205) if perigo else QColor(225, 229, 242))
        p.setFont(_f(8.5, QFont.DemiBold))
        p.drawText(rect, Qt.AlignCenter, texto)
        self.alvos.append((rect, fn))

    def _slider(self, p, rect, frac, cor, setter, mudo=False):
        h = 6.0
        trilho = QRectF(rect.left(), rect.center().y() - h / 2, rect.width(), h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawRoundedRect(trilho, h / 2, h / 2)
        frac = max(0.0, min(1.0, frac))
        p.setBrush(QColor(120, 126, 142) if mudo else cor)
        p.drawRoundedRect(QRectF(trilho.left(), trilho.top(), max(h, trilho.width() * frac), h), h / 2, h / 2)
        p.setBrush(QColor(245, 247, 252))
        p.drawEllipse(QPointF(trilho.left() + trilho.width() * frac, rect.center().y()), 7, 7)
        self.sliders.append((rect, setter))

    # -- mouse
    def _em(self, pos):
        for r, fn in reversed(self.alvos):
            if r.contains(pos):
                return r, fn
        return None

    def mouseMoveEvent(self, e) -> None:
        if self.arrasto is not None:
            r, setter = self.arrasto
            setter(max(0.0, min(1.0, (e.position().x() - r.left()) / max(1.0, r.width()))))
            self.update()
            return
        a = self._em(e.position())
        novo = a[0] if a else None
        if novo != self.sobre:
            self.sobre = novo
            self.update()

    def mouseReleaseEvent(self, _e) -> None:
        self.arrasto = None

    def leaveEvent(self, _e) -> None:
        self.sobre = None
        self.update()


# =================================================================== MENU INICIAR
_APPS = {"lista": [], "t": 0.0, "carregando": False, "icones": False}


_PS_ICONES = r"""
param([string]$Lista, [string]$Pasta, [int]$Tam = 64)
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -ReferencedAssemblies System.Drawing -Language CSharp -TypeDefinition @'
using System; using System.Runtime.InteropServices; using System.Drawing; using System.Drawing.Imaging;
public static class IconeShell {
  [ComImport, Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IShellItemImageFactory { [PreserveSig] int GetImage(SIZE size, int flags, out IntPtr phbm); }
  [StructLayout(LayoutKind.Sequential)] struct SIZE { public int cx, cy; }
  [StructLayout(LayoutKind.Sequential)] struct BITMAP { public int bmType, bmWidth, bmHeight, bmWidthBytes; public short bmPlanes, bmBitsPixel; public IntPtr bmBits; }
  [StructLayout(LayoutKind.Sequential)] struct BIH { public uint biSize; public int biWidth, biHeight; public ushort biPlanes, biBitCount; public uint biCompression, biSizeImage; public int biXPels, biYPels; public uint biClrUsed, biClrImportant; }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHCreateItemFromParsingName(string path, IntPtr pbc, ref Guid riid, [MarshalAs(UnmanagedType.Interface)] out IShellItemImageFactory ppv);
  [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
  [DllImport("gdi32.dll")] static extern int GetObject(IntPtr h, int c, ref BITMAP bm);
  [DllImport("gdi32.dll")] static extern int GetDIBits(IntPtr hdc, IntPtr hbm, uint start, uint lines, byte[] bits, ref BIH bmi, uint usage);
  [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
  [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h, IntPtr dc);
  public static bool Salvar(string appId, string destino, int tam) {
    IntPtr hbm = IntPtr.Zero;
    try {
      Guid iid = new Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b");
      IShellItemImageFactory f;
      SHCreateItemFromParsingName("shell:AppsFolder\\" + appId, IntPtr.Zero, ref iid, out f);
      SIZE s; s.cx = tam; s.cy = tam;
      if (f.GetImage(s, 0, out hbm) != 0 || hbm == IntPtr.Zero) return false;
      BITMAP bm = new BITMAP(); GetObject(hbm, Marshal.SizeOf(typeof(BITMAP)), ref bm);
      int w = bm.bmWidth, h = bm.bmHeight; if (w <= 0 || h <= 0) return false;
      BIH bih = new BIH(); bih.biSize = (uint)Marshal.SizeOf(typeof(BIH)); bih.biWidth = w; bih.biHeight = -h; bih.biPlanes = 1; bih.biBitCount = 32;
      byte[] buf = new byte[w * h * 4];
      IntPtr dc = GetDC(IntPtr.Zero); GetDIBits(dc, hbm, 0, (uint)h, buf, ref bih, 0); ReleaseDC(IntPtr.Zero, dc);
      using (Bitmap pre = new Bitmap(w, h, PixelFormat.Format32bppPArgb)) {
        BitmapData d = pre.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.WriteOnly, PixelFormat.Format32bppPArgb);
        Marshal.Copy(buf, 0, d.Scan0, buf.Length); pre.UnlockBits(d);
        using (Bitmap fim = new Bitmap(w, h, PixelFormat.Format32bppArgb))
        using (Graphics g = Graphics.FromImage(fim)) { g.DrawImage(pre, 0, 0, w, h); fim.Save(destino, ImageFormat.Png); }
      }
      return true;
    } catch { return false; }
    finally { if (hbm != IntPtr.Zero) DeleteObject(hbm); }
  }
}
'@
New-Item -ItemType Directory -Force -Path $Pasta | Out-Null
$dados = Get-Content -Raw -Encoding UTF8 $Lista | ConvertFrom-Json
$sha = [System.Security.Cryptography.SHA1]::Create()
foreach ($a in $dados.apps) {
  $h = ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($a.id)) | ForEach-Object { $_.ToString('x2') }) -join ''
  $dest = Join-Path $Pasta ($h.Substring(0, 12) + '.png')
  if (-not (Test-Path $dest)) { [void][IconeShell]::Salvar($a.id, $dest, $Tam) }
}
"""


def extrair_icones() -> None:
    """Pede ao proprio Windows o icone de cada app (os mesmos do menu Iniciar dele) e guarda em PNG. Segundo plano."""
    if not WIN or _APPS["icones"] or not _APPS["lista"]:
        return
    _APPS["icones"] = True

    def run():
        try:
            with open(ARQ_PS_ICONES, "w", encoding="utf-8-sig") as f:
                f.write(_PS_ICONES)
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", ARQ_PS_ICONES,
                            "-Lista", ARQ_APPS, "-Pasta", PASTA_ICONES], capture_output=True, timeout=240, creationflags=_SEM_JANELA)
        except Exception:  # noqa: BLE001
            pass
        finally:
            _PIX.clear()
            _APPS["icones"] = False
    threading.Thread(target=run, daemon=True).start()


_PIX: dict = {}


def icone_app(app: dict):
    """QPixmap do icone do app (do cache em disco) ou None enquanto nao existir."""
    k = app["id"]
    if k not in _PIX:
        arq = os.path.join(PASTA_ICONES, hashlib.sha1(k.encode("utf-8")).hexdigest()[:12] + ".png")
        pm = QPixmap(arq) if os.path.exists(arq) else QPixmap()
        _PIX[k] = pm if not pm.isNull() else None
        if _PIX[k] is None and not _APPS["icones"]:
            _PIX.pop(k, None)          # ainda nao existe: tenta de novo na proxima vez
            return None
    return _PIX.get(k)


def preparar() -> None:
    """Carrega a lista de apps e os icones em segundo plano (a barra usa para apps da Microsoft Store, como o WhatsApp)."""
    try:
        if not _APPS["lista"]:
            _carregar_cache()
        atualizar_apps()
    except Exception:  # noqa: BLE001
        pass


def icone_por_exe(exe: str):
    """Icone (QPixmap) de um programa pelo nome do exe ou da pasta do pacote da Store, usando os icones do menu Iniciar.
    Serve para apps de WindowsApps, cujo .exe o Windows nao deixa ler o icone direto. None se nao achar."""
    if not _APPS["lista"]:
        _carregar_cache()
    base = os.path.splitext(os.path.basename(exe))[0].lower()
    chaves = {re.sub(r"[^a-z0-9]", "", base)}
    partes = exe.replace("/", "\\").split("\\")
    for parte in partes:
        if "_" in parte and "." in parte.split("_")[0]:                     # 5319275A.WhatsAppDesktop_2.2.. -> whatsappdesktop
            chaves.add(re.sub(r"[^a-z0-9]", "", parte.split("_")[0].split(".", 1)[1].lower()))
    chaves.discard("")
    melhor = None
    for a in _APPS["lista"]:
        n = re.sub(r"[^a-z0-9]", "", a["nome"].lower())
        if len(n) < 3:
            continue
        for k in chaves:
            if n == k:
                pont = 0
            elif n in k or (len(k) >= 4 and k in n):
                pont = 1 + abs(len(n) - len(k))
            else:
                continue
            if melhor is None or pont < melhor[0]:
                melhor = (pont, a)
    return icone_app(melhor[1]) if melhor else None


def achar_app(nomes):
    """Dicionario {"nome","id"} do primeiro app do menu Iniciar cujo nome bate com algum dos nomes dados (ou None)."""
    if not _APPS["lista"]:
        _carregar_cache()
    for nome in nomes:
        k = re.sub(r"[^a-z0-9]", "", _sem_acento(str(nome)))
        if len(k) < 3:
            continue
        exato = [a for a in _APPS["lista"] if re.sub(r"[^a-z0-9]", "", _sem_acento(a["nome"])) == k]
        parcial = [a for a in _APPS["lista"] if k in re.sub(r"[^a-z0-9]", "", _sem_acento(a["nome"]))]
        parcial.sort(key=lambda a: len(a["nome"]))
        for a in (exato + parcial)[:1]:
            return a
    return None


def icone_por_nome(nomes):
    """QPixmap do icone do menu Iniciar do primeiro app que bate com os nomes (ou None)."""
    a = achar_app(nomes)
    return icone_app(a) if a else None


def _icone_ou_distintivo(p, rect, app, raio=9) -> None:
    pm = icone_app(app)
    if pm is not None:
        p.drawPixmap(rect.toRect(), pm)
    else:
        _distintivo(p, rect, app["nome"], raio=raio)


def _carregar_cache() -> None:
    try:
        with open(ARQ_APPS, encoding="utf-8-sig") as f:
            d = json.load(f)
        _APPS["lista"], _APPS["t"] = d.get("apps", []), float(d.get("t", 0))
    except Exception:  # noqa: BLE001
        pass


def atualizar_apps(forcar: bool = False) -> None:
    """Le a lista de apps do proprio Windows (Get-StartApps) em segundo plano e guarda em cache."""
    if not WIN or _APPS["carregando"]:
        return
    if not forcar and _APPS["lista"] and time.time() - _APPS["t"] < 86400:
        extrair_icones()               # lista em dia: so completa os icones que faltam
        return
    _APPS["carregando"] = True

    def run():
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40, creationflags=_SEM_JANELA)
            dados = json.loads(r.stdout or "[]")
            if isinstance(dados, dict):
                dados = [dados]
            apps = sorted(({"nome": d["Name"], "id": d["AppID"]} for d in dados if d.get("Name") and d.get("AppID")),
                          key=lambda a: a["nome"].lower())
            if apps:
                _APPS["lista"], _APPS["t"] = apps, time.time()
                with open(ARQ_APPS, "w", encoding="utf-8") as f:
                    json.dump({"t": _APPS["t"], "apps": apps}, f, ensure_ascii=False)
        except Exception:  # noqa: BLE001
            pass
        finally:
            _APPS["carregando"] = False
        extrair_icones()

    threading.Thread(target=run, daemon=True).start()


def _abrir_app(app: dict) -> None:
    try:
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app["id"]], creationflags=_SEM_JANELA)
    except Exception:  # noqa: BLE001
        pass


def _sistema(cmd: list[str]) -> None:
    try:
        subprocess.Popen(cmd, creationflags=_SEM_JANELA)
    except Exception:  # noqa: BLE001
        pass


_FIXADOS_PADRAO = ["Google Chrome", "Spotify", "Claude", "Figma", "Photoshop", "Word", "Excel", "Discord", "WhatsApp",
                   "Configurações", "Calculadora", "Bloco de Notas"]


def _sem_acento(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _icone_energia(p, c, r, cor, tipo: str) -> None:
    """Icones de linha: bloqueio, suspender (lua), desligar (power) e reiniciar (seta circular)."""
    p.save()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(cor, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    x, y = c.x(), c.y()
    if tipo == "desligar":
        p.drawArc(QRectF(x - r, y - r + 1.5, 2 * r, 2 * r), 125 * 16, 290 * 16)       # circulo aberto em cima
        p.drawLine(QPointF(x, y - r - 1.5), QPointF(x, y + 0.5))
    elif tipo == "reiniciar":
        p.drawArc(QRectF(x - r, y - r, 2 * r, 2 * r), 60 * 16, 270 * 16)
        p.drawPolyline([QPointF(x + r * 0.55, y - r - 2.5), QPointF(x + r * 0.55 + 1, y - r * 0.55), QPointF(x - 2, y - r * 0.55 - 0.5)])
    elif tipo == "suspender":
        lua = QPainterPath()
        lua.addEllipse(QPointF(x, y), r, r)
        corte = QPainterPath()
        corte.addEllipse(QPointF(x + r * 0.55, y - r * 0.35), r * 0.9, r * 0.9)
        p.drawPath(lua.subtracted(corte))
    else:   # bloqueio
        p.drawRoundedRect(QRectF(x - r * 0.9, y - r * 0.15, r * 1.8, r * 1.2), 2, 2)
        p.drawArc(QRectF(x - r * 0.55, y - r * 1.0, r * 1.1, r * 1.2), 0, 180 * 16)
    p.restore()


# ------------------------------------------------------------------ perfil do Windows (foto + nome)
_PERFIL = {"nome": "", "arq": "", "pm": None, "lido": False}


def _carregar_perfil() -> None:
    """Nome de exibicao e foto da conta do Windows (a mesma do menu Iniciar dele). Roda em segundo plano."""
    if _PERFIL["lido"]:
        return
    _PERFIL["lido"] = True
    nome = os.environ.get("USERNAME") or os.environ.get("USER") or "Você"
    arq = ""
    if WIN:
        try:
            buf = ctypes.create_unicode_buffer(256)
            n = ctypes.c_ulong(256)
            if ctypes.windll.secur32.GetUserNameExW(3, buf, ctypes.byref(n)) and buf.value.strip():     # NameDisplay
                nome = buf.value.strip()
        except Exception:  # noqa: BLE001
            pass
        try:
            import winreg
            r = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=8,
                               creationflags=_SEM_JANELA)
            sid = r.stdout.strip().split(",")[-1].strip().strip('"')
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\AccountPicture\\Users\\" + sid) as k:
                for v in ("Image192", "Image96", "Image448", "Image240", "Image40"):
                    try:
                        c = winreg.QueryValueEx(k, v)[0]
                        if c and os.path.exists(c):
                            arq = c
                            break
                    except OSError:
                        pass
        except Exception:  # noqa: BLE001
            pass
    _PERFIL["nome"], _PERFIL["arq"] = nome, arq


def _foto_perfil():
    """QPixmap redondo da foto (criado na thread da interface), ou None."""
    if _PERFIL["pm"] is None and _PERFIL["arq"]:
        pm = QPixmap(_PERFIL["arq"])
        if not pm.isNull():
            d = 96
            pm = pm.scaled(d, d, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            out = QPixmap(d, d)
            out.fill(Qt.transparent)
            q = QPainter(out)
            q.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            cam = QPainterPath()
            cam.addEllipse(0, 0, d, d)
            q.setClipPath(cam)
            q.drawPixmap((d - pm.width()) // 2, (d - pm.height()) // 2, pm)
            q.end()
            _PERFIL["pm"] = out
    return _PERFIL["pm"]


class MenuIniciar(_Base):
    W, H = 560, 540

    def __init__(self, ancora_fn, acento_fn, mascote_fn):
        super().__init__(ancora_fn, acento_fn, mascote_fn)
        self.sliders: list = []
        self.rolagem = 0.0
        self.confirmar = None
        self._r_gaveta = self._r_energia = None
        self.gaveta = False                         # gaveta de energia (Bloqueio, Suspender, Desligar, Reiniciar)
        self.ctx = None                             # menu do botao direito: {"app", "pos", "confirmar"}
        self._r_ctx = None
        self.alvos_app: list = []                   # (rect, app) de cada icone/linha de app, para o botao direito
        self.busca = QLineEdit(self)
        self.busca.setPlaceholderText("Buscar apps, configurações…")
        self.busca.setGeometry(64, 16, self.W - 84, 38)
        self.busca.setStyleSheet(
            "QLineEdit{background:rgba(255,255,255,0.07);border:1px solid rgba(255,255,255,0.12);border-radius:19px;"
            "color:#EEF1FA;padding:0 16px;font-family:'Segoe UI';font-size:10pt;}"
            "QLineEdit:focus{border:1px solid rgba(255,255,255,0.30);}")
        self.busca.textChanged.connect(lambda _t: self._refiltrar())
        self.busca.returnPressed.connect(self._enter)
        self._filtrados: list = []
        self._t_icones = QTimer(self)
        self._t_icones.timeout.connect(self._ver_icones)
        _carregar_cache()
        threading.Thread(target=_carregar_perfil, daemon=True).start()

    def mostrar(self, centro_x: float) -> None:
        self.busca.clear()
        self.rolagem, self.confirmar, self.gaveta, self.ctx = 0.0, None, False, None
        atualizar_apps()
        self._refiltrar()
        self.abrir(centro_x, self.W, self.H)
        self.busca.setFocus()
        self._t_icones.start(1000)

    def _ver_icones(self) -> None:
        if not self.isVisible():
            self._t_icones.stop()
            return
        self.update()
        if not _APPS["icones"] and not _APPS["carregando"]:
            self._t_icones.stop()

    # --- dados
    def _fixados(self) -> list[dict]:
        nomes = _cfg().get("menu_fixados") or _FIXADOS_PADRAO
        saida, usados = [], set()
        for n in nomes:
            alvo = _sem_acento(str(n))
            for a in _APPS["lista"]:
                if a["id"] in usados:
                    continue
                if _sem_acento(a["nome"]).startswith(alvo) or alvo in _sem_acento(a["nome"]):
                    saida.append(a)
                    usados.add(a["id"])
                    break
        return saida[:12]

    def _refiltrar(self) -> None:
        q = _sem_acento(self.busca.text().strip())
        lista = _APPS["lista"]
        if q:
            ini = [a for a in lista if _sem_acento(a["nome"]).startswith(q)]
            meio = [a for a in lista if q in _sem_acento(a["nome"]) and a not in ini]
            lista = ini + meio
        self._filtrados = lista
        self.rolagem = 0.0
        self.update()

    def _enter(self) -> None:
        if self._filtrados:
            self._rodar(self._filtrados[0])

    def _rodar(self, app) -> None:
        _abrir_app(app)
        self.close()

    # --- botao direito num app (como o menu do Windows: abrir, fixar/desafixar, administrador, desinstalar)
    def _e_fixado(self, app) -> bool:
        return any(a["id"] == app["id"] for a in self._fixados())

    def _alternar_fixo(self, app) -> None:
        atuais = [a["nome"] for a in self._fixados()]
        if self._e_fixado(app):
            atuais = [n for n in atuais if n != app["nome"]]
        elif len(atuais) < 12:
            atuais.append(app["nome"])
        try:
            cfg = _jv()._config()
            cfg["menu_fixados"] = atuais or ["__nenhum__"]
            _jv()._salvar_config(cfg)
        except Exception:  # noqa: BLE001
            pass
        self.ctx = None
        self.update()

    def _como_admin(self, app) -> None:
        self.close()
        _sistema(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command",
                  "Start-Process 'shell:AppsFolder\\" + app["id"].replace("'", "''") + "' -Verb RunAs"])

    def _desinstalar(self, app) -> None:
        if self.ctx is not None and not self.ctx.get("confirmar"):
            self.ctx["confirmar"] = True               # primeiro clique so pede confirmacao
            self.update()
            return
        self.ctx = None
        if "!" in app["id"]:                           # app da Microsoft Store: remove o pacote
            pf = app["id"].split("!")[0].replace("'", "''")
            _sistema(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command",
                      "Get-AppxPackage | Where-Object {$_.PackageFamilyName -eq '" + pf + "'} | Remove-AppxPackage"])
            self.update()
        else:                                          # programa comum: abre Programas e Recursos, como o Windows
            self.close()
            try:
                os.startfile("appwiz.cpl")  # noqa: S606
            except Exception:  # noqa: BLE001
                pass

    def _ctx_itens(self, app) -> list:
        fix = self._e_fixado(app)
        loja = "!" in app["id"]
        conf = bool(self.ctx and self.ctx.get("confirmar"))
        return [("Abrir", lambda: self._rodar(app), False),
                ("Desafixar do Iniciar" if fix else "Fixar no Iniciar", lambda: self._alternar_fixo(app), False),
                ("Executar como administrador", lambda: self._como_admin(app), False),
                (("Clique de novo p/ remover" if loja else "Clique de novo p/ continuar") if conf else "Desinstalar",
                 lambda: self._desinstalar(app), True)]

    def _desenhar_ctx(self, p) -> None:
        self._r_ctx = None
        if not self.ctx:
            return
        itens = self._ctx_itens(self.ctx["app"])
        mw, mh = 230.0, 8.0 + len(itens) * 32.0 + 8.0
        pos = self.ctx["pos"]
        g = QRectF(max(8.0, min(self.width() - mw - 8, pos.x())), max(8.0, min(self.height() - mh - 8, pos.y())), mw, mh)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(QColor(22, 22, 28, 252))
        p.drawRoundedRect(g, 12, 12)
        self._r_ctx = g
        self.alvos.append((g, lambda: None))
        for i, (rot, fn, perigo) in enumerate(itens):
            r = QRectF(g.left() + 6, g.top() + 8 + i * 32, mw - 12, 30)
            if self.sobre is not None and self.sobre.toRect() == r.toRect():
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 90, 90, 40) if perigo else QColor(255, 255, 255, 26))
                p.drawRoundedRect(r, 8, 8)
            p.setPen(QColor(255, 140, 140) if perigo else QColor(236, 240, 250))
            p.setFont(_f(9.5))
            p.drawText(QRectF(r.left() + 12, r.top(), r.width() - 16, r.height()), Qt.AlignVCenter | Qt.AlignLeft, rot)
            self.alvos.append((r, fn))

    def _alternar_gaveta(self) -> None:
        self.gaveta = not self.gaveta
        self.update()

    def _acao_sistema(self, nome: str) -> None:
        self.close()
        if nome == "bloquear":
            _sistema(["rundll32.exe", "user32.dll,LockWorkStation"])
        elif nome == "suspender":
            _sistema(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        elif nome == "reiniciar":
            _sistema(["shutdown", "/r", "/t", "0"])
        elif nome == "desligar":
            _sistema(["shutdown", "/s", "/t", "0"])
        elif nome == "perfil":
            try:
                os.startfile("ms-settings:yourinfo")  # noqa: S606
            except Exception:  # noqa: BLE001
                pass
        elif nome == "config":
            try:
                os.startfile("ms-settings:")  # noqa: S606
            except Exception:  # noqa: BLE001
                pass
        elif nome == "windows":
            from jarvis_barra import _tecla, VK_LWIN
            _tecla(VK_LWIN)

    # --- desenho
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.alvos = []
        self.alvos_app = []
        ac = self._acento()
        self._fundo(p)
        W = self.width()
        if self._mascote:
            try:
                self._mascote(p, 38, 35, 34, "ocioso", time.time(), ac)
            except Exception:  # noqa: BLE001
                pass
        y = 72.0
        q = self.busca.text().strip()
        fixos = [] if q else self._fixados()
        if fixos:
            p.setPen(QColor(150, 158, 178))
            p.setFont(_f(8.5, QFont.DemiBold))
            p.drawText(QRectF(24, y, 200, 18), Qt.AlignVCenter, "Fixados")
            y += 24
            cw, ch = (W - 40) / 6.0, 74.0
            for i, a in enumerate(fixos):
                r = QRectF(20 + (i % 6) * cw, y + (i // 6) * ch, cw, ch)
                sob = self.sobre is not None and self.sobre.toRect() == r.toRect()
                if sob:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(255, 255, 255, 22))
                    p.drawRoundedRect(r.adjusted(3, 2, -3, -2), 12, 12)
                _icone_ou_distintivo(p, QRectF(r.center().x() - 17, r.top() + 8, 34, 34), a)
                p.setPen(QColor(220, 224, 238))
                p.setFont(_f(8))
                p.drawText(QRectF(r.left() + 2, r.top() + 46, r.width() - 4, 18), Qt.AlignCenter,
                           QFontMetrics(p.font()).elidedText(a["nome"], Qt.ElideRight, int(r.width() - 6)))
                self.alvos.append((r, lambda a=a: self._rodar(a)))
                self.alvos_app.append((r, a))
            y += ch * ((len(fixos) + 5) // 6) + 8
        topo_lista = y
        p.setPen(QColor(150, 158, 178))
        p.setFont(_f(8.5, QFont.DemiBold))
        titulo = f"Resultados ({len(self._filtrados)})" if q else "Todos os aplicativos"
        p.drawText(QRectF(24, y, 300, 18), Qt.AlignVCenter, titulo)
        y += 24
        rodape = 56.0
        area = QRectF(12, y, W - 24, self.height() - rodape - y)
        p.save()
        p.setClipRect(area)
        lin = 36.0
        if not self._filtrados:
            p.setPen(QColor(150, 158, 178))
            p.setFont(_f(9))
            msg = "Carregando a lista de apps…" if _APPS["carregando"] or not _APPS["lista"] else "Nada encontrado."
            p.drawText(area, Qt.AlignCenter, msg)
        self.rolagem = max(0.0, min(self.rolagem, max(0.0, len(self._filtrados) * lin - area.height())))
        for i, a in enumerate(self._filtrados):
            r = QRectF(area.left(), area.top() + i * lin - self.rolagem, area.width(), lin)
            if r.bottom() < area.top() or r.top() > area.bottom():
                continue
            sob = self.sobre is not None and self.sobre.toRect() == r.toRect()
            if sob or (q and i == 0):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 24 if sob else 14))
                p.drawRoundedRect(r.adjusted(2, 1, -2, -1), 10, 10)
            _icone_ou_distintivo(p, QRectF(r.left() + 10, r.center().y() - 12, 24, 24), a, raio=7)
            p.setPen(QColor(232, 235, 246))
            p.setFont(_f(9.5))
            p.drawText(QRectF(r.left() + 44, r.top(), r.width() - 56, lin), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(a["nome"], Qt.ElideRight, int(r.width() - 60)))
            self.alvos.append((r.intersected(area), lambda a=a: self._rodar(a)))
            self.alvos_app.append((r.intersected(area), a))
        p.restore()
        # rodape: usuario + energia
        ry = self.height() - rodape
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        p.drawLine(QPointF(16, ry), QPointF(W - 16, ry))
        usuario = _PERFIL["nome"] or os.environ.get("USERNAME") or os.environ.get("USER") or "Você"
        rp = QRectF(10, ry + 8, 230, rodape - 16)                      # foto + nome: abre os ajustes de perfil do Windows
        if self.sobre is not None and self.sobre.toRect() == rp.toRect():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 22))
            p.drawRoundedRect(rp, 12, 12)
        av = QRectF(rp.left() + 8, rp.center().y() - 16, 32, 32)
        foto = _foto_perfil()
        if foto is not None:
            p.drawPixmap(av.toRect(), foto)
        else:
            _distintivo(p, av, usuario, raio=16)
        p.setPen(QColor(225, 229, 242))
        p.setFont(_f(9.5, QFont.DemiBold))
        p.drawText(QRectF(av.right() + 12, rp.top(), rp.width() - 60, rp.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(usuario, Qt.ElideRight, int(rp.width() - 60)))
        self.alvos.append((rp, lambda: self._acao_sistema("perfil")))
        # botao de energia (um so, como o do Windows): abre uma gaveta com Bloqueio / Suspender / Desligar / Reiniciar
        ac = self._acento()
        for nome, cx in (("config", W - 16 - 22 - 40), ("energia", W - 16 - 22)):
            r = QRectF(cx - 18, ry + (rodape - 36) / 2, 36, 36)
            sob = self.sobre is not None and self.sobre.toRect() == r.toRect()
            if sob or (nome == "energia" and self.gaveta):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 30 if self.gaveta and nome == "energia" else 20))
                p.drawRoundedRect(r, 11, 11)
            if nome == "energia":
                _icone_energia(p, r.center(), 8.5, QColor(232, 236, 248), "desligar")
                self._r_energia = r
                self.alvos.append((r, self._alternar_gaveta))
            else:
                p.setPen(QColor(232, 236, 248))
                p.setFont(QFont("Segoe UI Symbol", 13))
                p.drawText(r, Qt.AlignCenter, "\u2699")
                self.alvos.append((r, lambda: self._acao_sistema("config")))
        self._r_gaveta = None
        if self.gaveta:
            itens = [("Bloqueio", "bloquear"), ("Suspender", "suspender"), ("Desligar", "desligar"), ("Reiniciar", "reiniciar")]
            gw, gh = 164.0, 8.0 + len(itens) * 34.0 + 8.0
            g = QRectF(W - 16 - gw, ry - gh - 6, gw, gh)
            p.setPen(QPen(QColor(255, 255, 255, 34), 1))
            p.setBrush(QColor(22, 22, 28, 252))
            p.drawRoundedRect(g, 14, 14)
            self._r_gaveta = g
            self.alvos.append((g, lambda: None))                       # clicar no fundo da gaveta nao fecha
            for i, (rot, nome) in enumerate(itens):
                r = QRectF(g.left() + 6, g.top() + 8 + i * 34, gw - 12, 32)
                sob = self.sobre is not None and self.sobre.toRect() == r.toRect()
                if sob:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(255, 255, 255, 26))
                    p.drawRoundedRect(r, 9, 9)
                _icone_energia(p, QPointF(r.left() + 20, r.center().y()), 7.5, QColor(236, 240, 250), nome)
                p.setPen(QColor(236, 240, 250))
                p.setFont(_f(9.5))
                p.drawText(QRectF(r.left() + 40, r.top(), r.width() - 44, r.height()), Qt.AlignVCenter | Qt.AlignLeft, rot)
                self.alvos.append((r, lambda n=nome: self._acao_sistema(n)))
        self._desenhar_ctx(p)
        p.end()

    def wheelEvent(self, e) -> None:
        self.rolagem -= e.angleDelta().y() / 120.0 * 54.0
        self.update()

    def mousePressEvent(self, e) -> None:
        pos = e.position()
        if e.button() == Qt.RightButton:
            self.gaveta = False
            for r, a in reversed(self.alvos_app):
                if r.contains(pos) and not (self._r_ctx is not None and self._r_ctx.contains(pos)):
                    self.ctx = {"app": a, "pos": pos, "confirmar": False}
                    self.update()
                    return
            self.ctx = None
            self.update()
            return
        if e.button() != Qt.LeftButton:
            return
        if self.ctx is not None and not (self._r_ctx is not None and self._r_ctx.contains(pos)):
            self.ctx = None                         # clicou fora do menu de contexto: so fecha ele
            self.update()
            return
        if self.gaveta and not (self._r_gaveta is not None and self._r_gaveta.contains(pos)) \
                and not (self._r_energia is not None and self._r_energia.contains(pos)):
            self.gaveta = False                     # clicou fora da gaveta: so fecha ela
            self.update()
            return
        a = self._em(pos)
        if a:
            a[1]()


# =================================================================== MIXER DE VOLUME
def _endpoint():
    from pycaw.pycaw import AudioUtilities
    d = AudioUtilities.GetSpeakers()
    ev = getattr(d, "EndpointVolume", None)
    if ev is not None:
        return ev
    from ctypes import POINTER, cast

    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume
    return cast(d.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))


def _sessoes() -> list[dict]:
    """Apps que estao com audio: agrupa as sessoes pelo nome do programa."""
    from pycaw.pycaw import AudioUtilities
    grupos: dict = {}
    for s in AudioUtilities.GetAllSessions():
        try:
            if s.State == 2:                      # expirada
                continue
            proc = s.Process
            nome = proc.name() if proc else (s.DisplayName or "Sons do sistema")
            if not nome:
                continue
            exe = ""
            try:
                exe = proc.exe() if proc else ""
            except Exception:  # noqa: BLE001
                pass
            g = grupos.setdefault(nome, {"nome": nome, "exe": exe, "sess": []})
            g["sess"].append(s.SimpleAudioVolume)
        except Exception:  # noqa: BLE001
            continue
    saida = []
    for g in grupos.values():
        try:
            vol = max(v.GetMasterVolume() for v in g["sess"])
            mudo = all(bool(v.GetMute()) for v in g["sess"])
        except Exception:  # noqa: BLE001
            continue
        bonito = os.path.splitext(g["nome"])[0].replace("_", " ").replace("-", " ")
        saida.append({"nome": bonito[:1].upper() + bonito[1:], "exe": g["exe"], "vol": float(vol), "mudo": mudo, "sess": g["sess"]})
    return sorted(saida, key=lambda a: a["nome"].lower())


class MixerVolume(_Base):
    W = 372

    _lido = Signal()

    def __init__(self, ancora_fn, acento_fn, mascote_fn=None):
        super().__init__(ancora_fn, acento_fn, mascote_fn)
        self._lido.connect(self._ler)
        self.sliders: list = []
        self.mestre, self.mudo = 0.0, False
        self.apps: list = []
        self.disp: list = []
        self.erro = ""
        self.ep = None
        self._icones: dict = {}
        self.t = QTimer(self)
        self.t.timeout.connect(self._ler)

    def mostrar(self, centro_x: float) -> None:
        self.ep = None
        self._ler()
        self._listar_saidas()
        self.t.start(1200)
        self._centro = centro_x
        self._reposicionar()

    def _reposicionar(self) -> None:
        h = self._altura()
        self.abrir(self._centro, self.W, h)

    def hideEvent(self, e) -> None:
        self.t.stop()
        super().hideEvent(e)

    def _altura(self) -> int:
        h = 18 + 74 + 30 + (len(self.disp) * 32 if self.disp else 32) + 34
        h += (len(self.apps) * 50 + 8) if self.apps else 40
        return int(h + 58)

    # --- dados
    def _ler(self) -> None:
        if self.arrasto is not None:
            return
        try:
            if self.ep is None:
                self.ep = _endpoint()
            self.mestre = float(self.ep.GetMasterVolumeLevelScalar())
            self.mudo = bool(self.ep.GetMute())
            self.apps = _sessoes()
            self.erro = ""
        except ImportError:
            self.erro = "Volume por app precisa do módulo pycaw. Feche o Jarvis e abra de novo pelo atalho."
        except Exception as e:  # noqa: BLE001
            self.erro = "Não consegui ler o volume: " + str(e)[:60]
            self.ep = None
        if self.isVisible():
            h = self._altura()
            if h != self.height():
                self._reposicionar()
            self.update()

    def _listar_saidas(self) -> None:
        def run():
            try:
                jv = _jv()
                self.disp = [d for d in jv.listar_audio("Playback", forcar=True)]
            except Exception:  # noqa: BLE001
                self.disp = []
            self._lido.emit()
        threading.Thread(target=run, daemon=True).start()

    def _set_mestre(self, v: float) -> None:
        self.mestre = v
        try:
            if self.ep is None:
                self.ep = _endpoint()
            self.ep.SetMasterVolumeLevelScalar(float(v), None)
            if v > 0 and self.mudo:
                self.mudo = False
                self.ep.SetMute(0, None)
        except Exception:  # noqa: BLE001
            pass

    def _alternar_mudo(self) -> None:
        try:
            if self.ep is None:
                self.ep = _endpoint()
            self.mudo = not self.mudo
            self.ep.SetMute(1 if self.mudo else 0, None)
        except Exception:  # noqa: BLE001
            pass
        self.update()

    def _set_app(self, app: dict, v: float) -> None:
        app["vol"] = v
        for s in app["sess"]:
            try:
                s.SetMasterVolume(float(v), None)
                if v > 0 and app["mudo"]:
                    s.SetMute(0, None)
            except Exception:  # noqa: BLE001
                pass
        if v > 0:
            app["mudo"] = False

    def _mudo_app(self, app: dict) -> None:
        app["mudo"] = not app["mudo"]
        for s in app["sess"]:
            try:
                s.SetMute(1 if app["mudo"] else 0, None)
            except Exception:  # noqa: BLE001
                pass
        self.update()

    def _trocar_saida(self, d: dict) -> None:
        for x in self.disp:
            x["padrao"] = x["id"] == d["id"]
        self.update()

        def run():
            try:
                _jv().trocar_audio_id(d["id"])
            except Exception:  # noqa: BLE001
                pass
            self.ep = None
            QTimer.singleShot(600, self._ler)
        threading.Thread(target=run, daemon=True).start()

    def _icone(self, exe: str):
        if exe and exe not in self._icones:
            try:
                from PySide6.QtCore import QFileInfo
                from PySide6.QtWidgets import QFileIconProvider
                self._icones[exe] = QFileIconProvider().icon(QFileInfo(exe))
            except Exception:  # noqa: BLE001
                self._icones[exe] = None
        return self._icones.get(exe)

    # --- desenho
    def _icone_alto_falante(self, p, c, cor, mudo):
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        cam = QPainterPath()
        cam.moveTo(c.x() - 8, c.y() - 3)
        cam.lineTo(c.x() - 4, c.y() - 3)
        cam.lineTo(c.x() + 1, c.y() - 8)
        cam.lineTo(c.x() + 1, c.y() + 8)
        cam.lineTo(c.x() - 4, c.y() + 3)
        cam.lineTo(c.x() - 8, c.y() + 3)
        cam.closeSubpath()
        p.drawPath(cam)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, 1.6, Qt.SolidLine, Qt.RoundCap))
        if mudo:
            p.drawLine(QPointF(c.x() + 5, c.y() - 4), QPointF(c.x() + 11, c.y() + 4))
            p.drawLine(QPointF(c.x() + 11, c.y() - 4), QPointF(c.x() + 5, c.y() + 4))
        else:
            p.drawArc(QRectF(c.x() - 3, c.y() - 4.5, 9, 9), -50 * 16, 100 * 16)
            p.drawArc(QRectF(c.x() - 5, c.y() - 7.5, 15, 15), -50 * 16, 100 * 16)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.alvos, self.sliders = [], []
        ac = self._acento()
        self._fundo(p)
        W = self.width()
        y = 18.0
        # volume geral
        r = QRectF(16, y, 36, 36)
        self.alvos.append((r, self._alternar_mudo))
        self._icone_alto_falante(p, r.center(), QColor(235, 240, 255), self.mudo)
        self._slider(p, QRectF(62, y + 4, W - 62 - 62, 28), self.mestre, ac, self._set_mestre, self.mudo)
        p.setPen(QColor(235, 240, 255))
        p.setFont(_f(10, QFont.DemiBold))
        p.drawText(QRectF(W - 56, y, 44, 36), Qt.AlignCenter, f"{int(round(self.mestre * 100))}")
        y += 52
        p.setPen(QColor(150, 158, 178))
        p.setFont(_f(8))
        p.drawText(QRectF(18, y - 8, W - 36, 16), Qt.AlignVCenter, "Volume geral")
        y += 22
        # saida
        p.setPen(QColor(150, 158, 178))
        p.setFont(_f(8.5, QFont.DemiBold))
        p.drawText(QRectF(18, y, W - 36, 18), Qt.AlignVCenter, "De onde sai o som")
        y += 24
        if not self.disp:
            p.setPen(QColor(130, 138, 158))
            p.setFont(_f(8.5))
            p.drawText(QRectF(18, y, W - 36, 24), Qt.AlignVCenter, "Procurando dispositivos…")
            y += 32
        for d in self.disp:
            r = QRectF(10, y, W - 20, 30)
            sob = self.sobre is not None and self.sobre.toRect() == r.toRect()
            if sob:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 20))
                p.drawRoundedRect(r, 10, 10)
            p.setPen(QPen(QColor(235, 240, 255) if d["padrao"] else QColor(120, 126, 142), 1.6))
            p.setBrush(ac if d["padrao"] else Qt.NoBrush)
            p.drawEllipse(QPointF(r.left() + 16, r.center().y()), 6, 6)
            p.setPen(QColor(235, 238, 248) if d["padrao"] else QColor(185, 191, 208))
            p.setFont(_f(9, QFont.DemiBold if d["padrao"] else QFont.Normal))
            p.drawText(QRectF(r.left() + 32, r.top(), r.width() - 40, r.height()), Qt.AlignVCenter,
                       QFontMetrics(p.font()).elidedText(d["nome"], Qt.ElideRight, int(r.width() - 44)))
            self.alvos.append((r, lambda d=d: self._trocar_saida(d)))
            y += 32
        y += 8
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        p.drawLine(QPointF(16, y), QPointF(W - 16, y))
        y += 10
        p.setPen(QColor(150, 158, 178))
        p.setFont(_f(8.5, QFont.DemiBold))
        p.drawText(QRectF(18, y, W - 36, 18), Qt.AlignVCenter, "Volume de cada app")
        y += 26
        if self.erro:
            p.setPen(QColor(255, 190, 120))
            p.setFont(_f(8.5))
            p.drawText(QRectF(18, y, W - 36, 38), Qt.AlignTop | Qt.TextWordWrap, self.erro)
            y += 40
        elif not self.apps:
            p.setPen(QColor(130, 138, 158))
            p.setFont(_f(8.5))
            p.drawText(QRectF(18, y, W - 36, 24), Qt.AlignVCenter, "Nenhum app tocando som agora.")
            y += 36
        for a in self.apps:
            r = QRectF(14, y, 34, 34)
            self.alvos.append((r, lambda a=a: self._mudo_app(a)))
            ic = self._icone(a["exe"])
            if ic is not None and not ic.isNull():
                p.setOpacity(0.4 if a["mudo"] else 1.0)
                ic.paint(p, int(r.x() + 4), int(r.y() + 4), 26, 26)
                p.setOpacity(1.0)
            else:
                _distintivo(p, QRectF(r.x() + 2, r.y() + 2, 30, 30), a["nome"], raio=8)
            p.setPen(QColor(225, 229, 242))
            p.setFont(_f(9, QFont.DemiBold))
            p.drawText(QRectF(56, y - 2, W - 56 - 60, 18), Qt.AlignVCenter,
                       QFontMetrics(p.font()).elidedText(a["nome"], Qt.ElideRight, int(W - 120)))
            self._slider(p, QRectF(56, y + 18, W - 56 - 60, 18), a["vol"], ac, lambda v, a=a: self._set_app(a, v), a["mudo"])
            p.setPen(QColor(180, 186, 204))
            p.setFont(_f(8.5))
            p.drawText(QRectF(W - 52, y + 14, 40, 26), Qt.AlignCenter, "mudo" if a["mudo"] else f"{int(round(a['vol'] * 100))}")
            y += 50
        y += 4
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        p.drawLine(QPointF(16, y), QPointF(W - 16, y))
        y += 10
        self._btn(p, QRectF(14, y, W - 28, 30), "Abrir configurações de som do Windows", self._abrir_windows)
        p.end()

    def _abrir_windows(self) -> None:
        self.close()
        try:
            os.startfile("ms-settings:sound")  # noqa: S606
        except Exception:  # noqa: BLE001
            pass

    # --- mouse
    def mousePressEvent(self, e) -> None:
        if e.button() != Qt.LeftButton:
            return
        pos = e.position()
        for r, setter in self.sliders:
            if r.adjusted(-4, -6, 4, 6).contains(pos):
                self.arrasto = (r, setter)
                setter(max(0.0, min(1.0, (pos.x() - r.left()) / max(1.0, r.width()))))
                self.update()
                return
        a = self._em(pos)
        if a:
            a[1]()

    def wheelEvent(self, e) -> None:
        passo = 0.04 if e.angleDelta().y() > 0 else -0.04
        self._set_mestre(max(0.0, min(1.0, self.mestre + passo)))
        self.update()


# =================================================================== APPS EM SEGUNDO PLANO (a setinha da barra)
_BLOQUEIO_BG = ("explorer.exe", "dwm.exe", "jarvis.exe", "python.exe", "pythonw.exe", "uv.exe", "uvx.exe", "conhost.exe", "cmd.exe", "powershell.exe",
                "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe", "applicationframehost.exe",
                "msedgewebview2.exe", "ollama.exe", "ollama app.exe")
_TITULOS_IGNORAR = ("default ime", "msctfime ui", "gdi+ window", "ddE server window", "hidden window", "system tray", "broadcastlistenerwindow")


def _exes_de_inicializacao() -> set[str]:
    """Programas que o Windows abre sozinho no login (chaves Run): sao os que costumam ficar na bandeja."""
    out: set[str] = set()
    try:
        import winreg
        for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(raiz, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                    i = 0
                    while True:
                        _n, v, _t = winreg.EnumValue(k, i)
                        i += 1
                        v = str(v).strip()
                        exe = v[1:v.index('"', 1)] if v.startswith('"') and '"' in v[1:] else (v.split(" --")[0].split(" /")[0])
                        if exe:
                            out.add(os.path.normcase(exe.strip()))
            except OSError:
                pass
    except Exception:  # noqa: BLE001
        pass
    return out


def apps_em_segundo_plano(na_barra: set) -> list[dict]:
    """Programas rodando sem janela na barra de tarefas (os que ficam na bandeja do Windows):
    abertos no login (chaves Run) ou com uma janela escondida. Devolve [{exe, nome, hwnd}]."""
    if not WIN:
        return [{"exe": r"C:\\x\\Discord.exe", "nome": "Discord", "hwnd": 0}, {"exe": r"C:\\x\\Steam.exe", "nome": "Steam", "hwnd": 0},
                {"exe": r"C:\\x\\OneDrive.exe", "nome": "OneDrive", "hwnd": 0}]
    import jarvis_barra as B
    u = ctypes.windll.user32
    sis = os.environ.get("SystemRoot", r"C:\Windows").lower()
    run = _exes_de_inicializacao()
    eu = os.getpid()
    achados: dict[str, dict] = {}
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _l):
        try:
            exe, pid = B._exe_da_janela(hwnd)
            if not exe or pid == eu:
                return True
            k = exe.lower()
            nome = os.path.basename(k)
            if k.startswith(sis) or nome in _BLOQUEIO_BG or k in na_barra:
                return True
            n = u.GetWindowTextLengthW(hwnd)
            titulo = ""
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(hwnd, buf, n + 1)
                titulo = buf.value.lower()
            escondida = not u.IsWindowVisible(hwnd)
            if os.path.normcase(exe) in run or (escondida and titulo and not any(t.lower() in titulo for t in _TITULOS_IGNORAR)):
                a = achados.setdefault(k, {"exe": exe, "nome": os.path.splitext(os.path.basename(exe))[0], "hwnd": 0})
                if escondida and titulo and not a["hwnd"]:
                    a["hwnd"] = hwnd
        except Exception:  # noqa: BLE001
            pass
        return True
    u.EnumWindows(CB(cb), 0)
    return sorted(achados.values(), key=lambda a: a["nome"].lower())


class Bandeja(_Base):
    W = 320
    _pronto = Signal()      # a busca termina em outra thread; o sinal volta para a thread da interface

    def __init__(self, ancora_fn, acento_fn, mascote_fn=None, na_barra_fn=None):
        super().__init__(ancora_fn, acento_fn, mascote_fn)
        self._pronto.connect(self._atualizado)
        self.apps: list = []
        self._na_barra = na_barra_fn or (lambda: set())
        self._icones: dict = {}
        self._armado = None
        self._carregando = False

    def mostrar(self, centro_x: float) -> None:
        self._centro = centro_x
        self._armado = None
        self._carregar()
        self._reposicionar()

    def _carregar(self) -> None:
        if self._carregando:
            return
        self._carregando = True

        def run():
            try:
                novos = apps_em_segundo_plano(set(self._na_barra()))
            except Exception:  # noqa: BLE001
                novos = []
            self.apps = novos[:10]
            self._carregando = False
            self._pronto.emit()
        threading.Thread(target=run, daemon=True).start()

    def _atualizado(self) -> None:
        if self.isVisible():
            self._reposicionar()
            self.update()

    def _altura(self) -> int:
        return 18 + 26 + (len(self.apps) * 42 if self.apps else 44) + 14

    def _reposicionar(self) -> None:
        self.abrir(self._centro, self.W, self._altura())

    def _icone(self, exe: str):
        if exe not in self._icones:
            ic = None
            try:
                if "windowsapps" not in exe.lower() and os.path.exists(exe):
                    c = QFileIconProvider().icon(QFileInfo(exe))
                    ic = c if not c.isNull() and not c.pixmap(32, 32).isNull() else None
                if ic is None:
                    pm = icone_por_exe(exe)
                    ic = QIcon(pm) if pm is not None and not pm.isNull() else None
            except Exception:  # noqa: BLE001
                ic = None
            self._icones[exe] = ic
        return self._icones[exe]

    def _abrir(self, a: dict) -> None:
        try:
            if a.get("hwnd"):
                u = ctypes.windll.user32
                u.ShowWindow(a["hwnd"], 9)          # SW_RESTORE
                u.SetForegroundWindow(a["hwnd"])
            elif os.path.exists(a["exe"]):
                os.startfile(a["exe"])             # noqa: S606  (app de instancia unica: ele mesmo mostra a janela)
        except Exception:  # noqa: BLE001
            pass
        self.hide()

    def _encerrar(self, a: dict) -> None:
        if self._armado != a["exe"]:
            self._armado = a["exe"]
            self.update()
            return
        try:
            subprocess.run(["taskkill", "/F", "/IM", os.path.basename(a["exe"])], capture_output=True, timeout=8, creationflags=_SEM_JANELA)
        except Exception:  # noqa: BLE001
            pass
        self._armado = None
        self.apps = [x for x in self.apps if x["exe"] != a["exe"]]
        self._reposicionar()
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.alvos = []
        self._fundo(p)
        W = self.width()
        p.setPen(QColor(150, 158, 178))
        p.setFont(_f(8.5, QFont.DemiBold))
        p.drawText(QRectF(18, 14, W - 36, 20), Qt.AlignVCenter, "APPS EM SEGUNDO PLANO")
        y = 44.0
        if not self.apps:
            p.setPen(QColor(130, 138, 158))
            p.setFont(_f(9))
            p.drawText(QRectF(18, y, W - 36, 30), Qt.AlignVCenter, "Procurando…" if self._carregando else "Nenhum app em segundo plano.")
        for a in self.apps:
            r = QRectF(8, y, W - 16, 38)
            sob = self.sobre is not None and self.sobre.toRect() == r.toRect()
            if sob:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 20))
                p.drawRoundedRect(r, 11, 11)
            ic = self._icone(a["exe"])
            ir = QRectF(r.left() + 8, r.top() + 7, 24, 24)
            if ic is not None:
                ic.paint(p, ir.toRect())
            else:
                _distintivo(p, ir, a["nome"], raio=7)
            p.setPen(QColor(236, 240, 250))
            p.setFont(_f(9.5, QFont.DemiBold))
            p.drawText(QRectF(r.left() + 42, r.top(), r.width() - 42 - 84, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(p.font()).elidedText(a["nome"], Qt.ElideRight, int(r.width() - 42 - 84)))
            armado = self._armado == a["exe"]
            self.alvos.append((r, lambda a=a: self._abrir(a)))          # a linha primeiro: o botao (depois) tem prioridade
            br = QRectF(r.right() - 78, r.top() + 8, 70, 22)
            self._btn(p, br, "Encerrar?" if armado else "Encerrar", lambda a=a: self._encerrar(a), perigo=True)
            y += 42


# =================================================================== SISTEMA (aneis da barra) e CONTROLES RAPIDOS
from collections import deque  # noqa: E402

_HIST = {"cpu": deque(maxlen=90), "gpu": deque(maxlen=90), "t": 0.0}


def alimentar() -> dict:
    """Le CPU/memoria/GPU/bateria (barato, com cache) e guarda o historico dos graficos. Chamada pela barra a cada tique."""
    try:
        import jarvis_paineis as pn
        d = dict(pn.amostra())
        usada, total, gpu = pn.vram()
        d["gpu"], d["vram_usada"], d["vram_total"] = gpu, usada, total
        if time.time() - _HIST["t"] >= 1.0:
            _HIST["t"] = time.time()
            _HIST["cpu"].append(float(d.get("cpu", 0.0)))
            _HIST["gpu"].append(float(gpu) if gpu is not None else 0.0)
        return d
    except Exception:  # noqa: BLE001
        return {}


def _mdl(tam=13):
    f = QFont("Segoe MDL2 Assets", 1)
    f.setPointSizeF(tam)
    return f


class _BaseSliders(_Base):
    """_Base com clique em botoes e sliders arrastaveis."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.sliders: list = []

    def mousePressEvent(self, e) -> None:
        if e.button() != Qt.LeftButton:
            return
        pos = e.position()
        for r, setter in self.sliders:
            if r.adjusted(-4, -8, 4, 8).contains(pos):
                self.arrasto = (r, setter)
                setter(max(0.0, min(1.0, (pos.x() - r.left()) / max(1.0, r.width()))))
                self.update()
                return
        a = self._em(pos)
        if a:
            a[1]()


def _cor_carga(pct: float, ac):
    if pct >= 92:
        return QColor(255, 96, 112)
    if pct >= 80:
        return QColor(255, 196, 92)
    return QColor(ac)


class PainelSistema(_BaseSliders):
    """Clique nos aneis: grafico da CPU, GPU, memoria, disco, bateria e plano de energia."""
    W = 360
    _pronto = Signal()

    def __init__(self, ancora_fn, acento_fn, mascote_fn=None):
        super().__init__(ancora_fn, acento_fn, mascote_fn)
        self.d: dict = {}
        self.plano = ""
        self.gpu_temp = None
        self.msg = ""
        self._pronto.connect(self.update)
        self.t = QTimer(self)
        self.t.timeout.connect(self._tique)

    def mostrar(self, centro_x: float) -> None:
        self._centro = centro_x
        self.d = alimentar()
        self._ler_extra()
        self.t.start(1000)
        self.abrir(centro_x, self.W, self._altura())

    def hideEvent(self, e) -> None:
        self.t.stop()
        super().hideEvent(e)

    def _altura(self) -> int:
        return 18 + 26 + 96 + 64 + 56 + 56 + (56 if self.d.get("bat") is not None else 0) + 20 + 26 + 40 + 20 + (18 if self.msg else 0)

    def _tique(self) -> None:
        self.d = alimentar()
        if int(time.time()) % 4 == 0:
            self._ler_extra()
        self.update()

    def _ler_extra(self) -> None:
        def run():
            try:
                import jarvis_controles as jc
                self.plano = jc.plano_ativo()
                self.gpu_temp = jc.gpu_temperatura()
            except Exception:  # noqa: BLE001
                pass
            self._pronto.emit()
        threading.Thread(target=run, daemon=True).start()

    def _escolher_plano(self, nome: str) -> None:
        self.plano = nome
        self.msg = ""

        def run():
            import jarvis_controles as jc
            if not jc.definir_plano(nome):
                self.msg = "Não consegui trocar o plano de energia."
            self.plano = jc.plano_ativo() or self.plano
            self._pronto.emit()
        threading.Thread(target=run, daemon=True).start()
        self.update()

    def _grafico(self, p, r, serie, cor) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 12))
        p.drawRoundedRect(r, 12, 12)
        pts = list(serie)
        if len(pts) < 2:
            return
        n = _HIST["cpu"].maxlen
        dx = r.width() / (n - 1)
        x0 = r.right() - dx * (len(pts) - 1)
        lin = QPainterPath()
        for i, v in enumerate(pts):
            x = x0 + i * dx
            y = r.bottom() - 6 - (r.height() - 12) * max(0.0, min(100.0, v)) / 100.0
            if i == 0:
                lin.moveTo(x, y)
            else:
                lin.lineTo(x, y)
        area = QPainterPath(lin)
        area.lineTo(r.right(), r.bottom() - 6)
        area.lineTo(x0, r.bottom() - 6)
        area.closeSubpath()
        c = QColor(cor)
        c.setAlpha(46)
        p.fillPath(area, c)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(lin)

    def _linha(self, p, y, titulo, pct, direita, cor) -> None:
        x0, larg = 18.0, self.W - 36.0
        p.setPen(QColor(235, 238, 248))
        p.setFont(_f(9, QFont.DemiBold))
        p.drawText(QRectF(x0, y, 120, 18), Qt.AlignVCenter | Qt.AlignLeft, titulo)
        p.setPen(QColor(160, 168, 188))
        p.setFont(_f(8.5))
        p.drawText(QRectF(x0 + 100, y, larg - 100, 18), Qt.AlignVCenter | Qt.AlignRight, direita)
        tr = QRectF(x0, y + 24, larg, 7)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawRoundedRect(tr, 3.5, 3.5)
        p.setBrush(cor)
        p.drawRoundedRect(QRectF(tr.left(), tr.top(), max(7.0, tr.width() * max(0.0, min(1.0, pct / 100.0))), 7), 3.5, 3.5)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self._fundo(p)
        self.alvos, self.sliders = [], []
        ac = self._acento()
        d = self.d or {}
        y = 18.0
        p.setPen(QColor(150, 158, 178))
        p.setFont(_f(8.5, QFont.DemiBold))
        p.drawText(QRectF(18, y, 200, 18), Qt.AlignVCenter | Qt.AlignLeft, "SISTEMA")
        y += 26
        cpu = float(d.get("cpu", 0.0))
        p.setPen(QColor(235, 238, 248))
        p.setFont(_f(9, QFont.DemiBold))
        p.drawText(QRectF(18, y, 100, 22), Qt.AlignVCenter | Qt.AlignLeft, "Processador")
        p.setPen(_cor_carga(cpu, ac))
        p.setFont(_f(15, QFont.Bold))
        p.drawText(QRectF(self.W - 138, y - 4, 120, 28), Qt.AlignVCenter | Qt.AlignRight, f"{cpu:.0f}%")
        y += 28
        self._grafico(p, QRectF(18, y, self.W - 36, 62), _HIST["cpu"], _cor_carga(cpu, ac))
        y += 74
        gpu = d.get("gpu")
        if gpu is not None:
            extra = f"{d.get('vram_usada', 0):.1f}/{d.get('vram_total', 0):.0f} GB VRAM" + (f"  ·  {self.gpu_temp}°C" if self.gpu_temp is not None else "")
            self._linha(p, y, f"Placa de vídeo  {gpu:.0f}%", gpu, extra, _cor_carga(gpu, ac))
        else:
            self._linha(p, y, "Placa de vídeo", 0, "sem dados da placa NVIDIA", QColor(120, 126, 142))
        y += 54
        self._linha(p, y, f"Memória  {d.get('ram_pct', 0):.0f}%", d.get("ram_pct", 0),
                    f"{d.get('ram_usada', 0):.1f} de {d.get('ram_tot', 0):.0f} GB", _cor_carga(d.get("ram_pct", 0), ac))
        y += 54
        self._linha(p, y, f"Disco  {d.get('disco_pct', 0):.0f}%", d.get("disco_pct", 0), f"{d.get('disco_livre', 0):.0f} GB livres",
                    _cor_carga(d.get("disco_pct", 0), ac))
        y += 54
        if d.get("bat") is not None:
            b = int(d["bat"])
            self._linha(p, y, f"Bateria  {b}%", b, "carregando" if d.get("carregando") else "na bateria",
                        QColor(255, 96, 112) if b <= 15 and not d.get("carregando") else QColor(86, 214, 140))
            y += 54
        y += 4
        p.setPen(QColor(150, 158, 178))
        p.setFont(_f(8.5, QFont.DemiBold))
        p.drawText(QRectF(18, y, 200, 16), Qt.AlignVCenter | Qt.AlignLeft, "MODO DE ENERGIA")
        y += 24
        w3 = (self.W - 36 - 12) / 3
        for i, (nome, rot) in enumerate((("economia", "Economia"), ("equilibrado", "Equilibrado"), ("desempenho", "Desempenho"))):
            self._btn(p, QRectF(18 + i * (w3 + 6), y, w3, 32), rot, (lambda n=nome: self._escolher_plano(n)), ativo=(self.plano == nome))
        y += 40
        if self.msg:
            p.setPen(QColor(255, 180, 180))
            p.setFont(_f(8))
            p.drawText(QRectF(18, y, self.W - 36, 16), Qt.AlignVCenter | Qt.AlignLeft, self.msg)
        p.end()


class ControlesRapidos(_BaseSliders):
    """Painel estilo celular: Wi-Fi, Bluetooth, aviao, tema escuro, voz do Jarvis, musica, brilho e volume."""
    W = 340
    _pronto = Signal()

    def __init__(self, ancora_fn, acento_fn, mascote_fn=None, musica_fn=None, acao_musica_fn=None):
        super().__init__(ancora_fn, acento_fn, mascote_fn)
        self._musica_fn = musica_fn or (lambda: None)
        self._acao_musica = acao_musica_fn or (lambda n: None)
        self.wifi = self.bt = None
        self.wifi_nome = ""
        self.escuro = None
        self.brilho = None           # None = sem suporte
        self.vol, self.mudo = 0.0, False
        self.msg = ""
        self.ep = None
        self._pronto.connect(self.update)
        self._deb = QTimer(self)
        self._deb.setSingleShot(True)
        self._deb.timeout.connect(self._aplicar_brilho)
        self.t = QTimer(self)
        self.t.timeout.connect(self._ler_rapido)

    def mostrar(self, centro_x: float) -> None:
        self._centro = centro_x
        self.msg = ""
        self._ler_rapido()
        self._ler_tudo()
        self.t.start(1500)
        self.abrir(centro_x, self.W, self._altura())

    def hideEvent(self, e) -> None:
        self.t.stop()
        super().hideEvent(e)

    def _altura(self) -> int:
        return 18 + 22 + 3 * 66 + 78 + (46 if self.brilho is not None else 0) + 46 + 20 + (18 if self.msg else 0)

    # --- dados
    def _ler_rapido(self) -> None:
        if self.arrasto is not None:
            return
        try:
            if self.ep is None:
                self.ep = _endpoint()
            self.vol = float(self.ep.GetMasterVolumeLevelScalar())
            self.mudo = bool(self.ep.GetMute())
        except Exception:  # noqa: BLE001
            self.ep = None
        if self.isVisible():
            self.update()

    def _ler_tudo(self) -> None:
        def run():
            try:
                import jarvis_controles as jc
                r = jc.radios()
                self.wifi, self.bt = r.get("wifi"), r.get("bluetooth")
                self.wifi_nome = jc.wifi_nome() if self.wifi else ""
                self.escuro = jc.tema_escuro()
                novo = jc.brilho()
                self.brilho = novo
            except Exception as e:  # noqa: BLE001
                self.msg = "Alguns controles não responderam: " + str(e)[:50]
            self._pronto.emit()
        threading.Thread(target=run, daemon=True).start()

    # --- acoes
    def _bg(self, fn, erro: str) -> None:
        """Roda a acao em segundo plano e recarrega os estados."""
        self.msg = ""

        def run():
            try:
                ok = fn()
                if ok is False:
                    self.msg = erro
            except Exception:  # noqa: BLE001
                self.msg = erro
            self._ler_tudo()
        threading.Thread(target=run, daemon=True).start()

    def _t_wifi(self) -> None:
        import jarvis_controles as jc
        novo = not bool(self.wifi)
        self.wifi = novo
        self._bg(lambda: jc.definir_radio("wifi", novo), "Não consegui mexer no Wi-Fi.")
        self.update()

    def _t_bt(self) -> None:
        import jarvis_controles as jc
        novo = not bool(self.bt)
        self.bt = novo
        self._bg(lambda: jc.definir_radio("bluetooth", novo), "Não consegui mexer no Bluetooth.")
        self.update()

    def _t_aviao(self) -> None:
        import jarvis_controles as jc
        ligar = bool(self.wifi) or bool(self.bt)            # se algo esta ligado, liga o aviao (desliga tudo)
        self.wifi = self.bt = (not ligar)
        self._bg(lambda: jc.modo_aviao(ligar), "Não consegui trocar o modo avião.")
        self.update()

    def _t_escuro(self) -> None:
        import jarvis_controles as jc
        novo = not bool(self.escuro)
        self.escuro = novo
        self._bg(lambda: jc.definir_tema(novo), "Não consegui trocar o tema.")
        self.update()

    def _t_voz(self) -> None:
        try:
            _jv().definir_mudo(not _jv().MUDO[0])
        except Exception:  # noqa: BLE001
            pass
        self.update()

    def _set_vol(self, v: float) -> None:
        self.vol = v
        try:
            if self.ep is None:
                self.ep = _endpoint()
            self.ep.SetMasterVolumeLevelScalar(float(v), None)
            if v > 0 and self.mudo:
                self.mudo = False
                self.ep.SetMute(0, None)
        except Exception:  # noqa: BLE001
            pass

    def _set_brilho(self, v: float) -> None:
        self.brilho = int(round(v * 100))
        self._deb.start(300)

    def _aplicar_brilho(self) -> None:
        alvo = self.brilho
        if alvo is None:
            return

        def run():
            import jarvis_controles as jc
            if not jc.definir_brilho(alvo):
                self.msg = "A tela não aceitou o ajuste de brilho."
                self._pronto.emit()
        threading.Thread(target=run, daemon=True).start()

    # --- desenho
    def _tile(self, p, r, glifo, titulo, sub, ligado, fn) -> None:
        sob = self.sobre is not None and self.sobre.toRect() == r.toRect()
        ac = QColor(self._acento())
        p.setPen(Qt.NoPen)
        if ligado:
            c = QColor(ac)
            c.setAlpha(70 if sob else 55)
            p.setBrush(c)
        else:
            p.setBrush(QColor(255, 255, 255, 30 if sob else 16))
        p.drawRoundedRect(r, 18, 18)
        bola = QRectF(r.left() + 10, r.center().y() - 18, 36, 36)
        p.setBrush(QColor(ac) if ligado else QColor(255, 255, 255, 30))
        p.drawEllipse(bola)
        p.setPen(QColor(12, 14, 20) if ligado else QColor(225, 229, 242))
        p.setFont(_mdl(13))
        p.drawText(bola, Qt.AlignCenter, glifo)
        p.setPen(QColor(240, 243, 252))
        p.setFont(_f(9, QFont.DemiBold))
        p.drawText(QRectF(bola.right() + 8, r.top() + 11, r.width() - 62, 18), Qt.AlignVCenter | Qt.AlignLeft, titulo)
        p.setPen(QColor(160, 168, 188))
        p.setFont(_f(8))
        p.drawText(QRectF(bola.right() + 8, r.top() + 29, r.width() - 62, 16), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(sub, Qt.ElideRight, int(r.width() - 62)))
        self.alvos.append((r, fn))

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self._fundo(p)
        self.alvos, self.sliders = [], []
        ac = self._acento()
        y = 18.0
        p.setPen(QColor(150, 158, 178))
        p.setFont(_f(8.5, QFont.DemiBold))
        p.drawText(QRectF(18, y, 200, 18), Qt.AlignVCenter | Qt.AlignLeft, "CONTROLES")
        y += 26
        w2 = (self.W - 36 - 8) / 2
        aviao = (self.wifi is False and self.bt is False)
        voz_off = False
        try:
            voz_off = bool(_jv().MUDO[0])
        except Exception:  # noqa: BLE001
            pass
        tiles = [
            ("", "Wi-Fi", ("sem placa" if self.wifi is None else (self.wifi_nome or "Ligado") if self.wifi else "Desligado"), bool(self.wifi), self._t_wifi),
            ("", "Bluetooth", ("sem placa" if self.bt is None else "Ligado" if self.bt else "Desligado"), bool(self.bt), self._t_bt),
            ("", "Modo avião", "Ligado" if aviao else "Desligado", aviao, self._t_aviao),
            ("", "Modo escuro", "Ligado" if self.escuro else "Desligado", bool(self.escuro), self._t_escuro),
            ("", "Voz do Jarvis", "Silenciada" if voz_off else "Falando", not voz_off, self._t_voz),
            ("", "Configurações", "Abrir o Windows", False, lambda: os.startfile("ms-settings:")),
        ]
        for i, (g, tt, sub, on, fn) in enumerate(tiles):
            r = QRectF(18 + (i % 2) * (w2 + 8), y + (i // 2) * 66, w2, 58)
            self._tile(p, r, g, tt, sub, on, fn)
        y += 3 * 66 + 4
        # musica
        m = self._musica_fn()
        cart = QRectF(18, y, self.W - 36, 62)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 16))
        p.drawRoundedRect(cart, 18, 18)
        p.setPen(QColor(240, 243, 252))
        p.setFont(_f(9, QFont.DemiBold))
        titulo = (m or {}).get("titulo") or "Nada tocando"
        p.drawText(QRectF(32, y + 10, self.W - 170, 20), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(str(titulo), Qt.ElideRight, int(self.W - 170)))
        p.setPen(QColor(160, 168, 188))
        p.setFont(_f(8))
        p.drawText(QRectF(32, y + 32, self.W - 170, 18), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(str((m or {}).get("artista") or ""), Qt.ElideRight, int(self.W - 170)))
        tocando = bool(m and m.get("tocando"))
        for i, (g, nome) in enumerate((("", "prev"), ("" if tocando else "", "toggle"), ("", "next"))):
            rb = QRectF(self.W - 138 + i * 40, y + 15, 34, 32)
            sob = self.sobre is not None and self.sobre.toRect() == rb.toRect()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 40 if sob else 0))
            p.drawEllipse(rb)
            p.setPen(QColor(240, 243, 252))
            p.setFont(_mdl(12))
            p.drawText(rb, Qt.AlignCenter, g)
            self.alvos.append((rb, (lambda n=nome: self._acao_musica(n))))
        y += 74
        if self.brilho is not None:
            p.setPen(QColor(160, 168, 188))
            p.setFont(_mdl(11))
            p.drawText(QRectF(18, y, 22, 28), Qt.AlignCenter, "")
            self._slider(p, QRectF(50, y + 14 - 3, self.W - 50 - 24, 6), self.brilho / 100.0, QColor(ac), self._set_brilho)
            y += 40
        p.setPen(QColor(160, 168, 188))
        p.setFont(_mdl(11))
        p.drawText(QRectF(18, y, 22, 28), Qt.AlignCenter, "" if (self.mudo or self.vol <= 0.001) else "")
        self.alvos.append((QRectF(14, y, 30, 28), lambda: self._alternar_mudo()))
        self._slider(p, QRectF(50, y + 14 - 3, self.W - 50 - 24, 6), self.vol, QColor(ac), self._set_vol, mudo=self.mudo)
        y += 40
        if self.msg:
            p.setPen(QColor(255, 180, 180))
            p.setFont(_f(8))
            p.drawText(QRectF(18, y, self.W - 36, 16), Qt.AlignVCenter | Qt.AlignLeft, self.msg)
        p.end()

    def _alternar_mudo(self) -> None:
        try:
            if self.ep is None:
                self.ep = _endpoint()
            self.mudo = not self.mudo
            self.ep.SetMute(1 if self.mudo else 0, None)
        except Exception:  # noqa: BLE001
            pass
        self.update()

    def wheelEvent(self, e) -> None:
        self._set_vol(max(0.0, min(1.0, self.vol + (0.04 if e.angleDelta().y() > 0 else -0.04))))
        self.update()

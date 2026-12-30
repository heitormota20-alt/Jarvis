"""Barra de baixo do Jarvis: uma barra de tarefas flutuante, escura e arredondada, no centro da tela.

  Iniciar | apps fixados e abertos | musica | rede, volume | hora e data | notificacoes

Config (jarvis_config.json):
  "barra_tarefas": true            liga/desliga a barra (padrao: ligada)
  "barra_esconder_windows": false  esconde a barra do Windows (modo "ocultar automaticamente"); volta sozinha ao sair
  "barra_apps": ["C:\\\\...\\\\chrome.exe", ...]   apps fixados (padrao: Explorer e Chrome)
"""
from __future__ import annotations

import atexit
import ctypes
import datetime as dt
import os
import sys
import threading
import time

from PySide6.QtCore import QFileInfo, QObject, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFileIconProvider, QMenu, QWidget

WIN = sys.platform == "win32"
H = 52               # altura da barra
ICO = 36             # tamanho de cada botao
GAP = 4
MARGEM = 10          # distancia da borda de baixo
_ICONES = [None]


# ------------------------------------------------------------------ Windows
def _u32():
    return ctypes.windll.user32


def _tecla(*vks):
    """Aperta e solta uma combinacao de teclas (ex.: Win, Win+N)."""
    if not WIN:
        return
    u = _u32()
    for v in vks:
        u.keybd_event(v, 0, 0, 0)
    for v in reversed(vks):
        u.keybd_event(v, 0, 2, 0)


# ------------------------------------------------------------------ tecla Windows
class GanchoWin(QObject):
    """Intercepta a tecla Windows sozinha (sem combinacao): nao deixa o Windows abrir o menu Iniciar dele
    (nem trazer a barra original de volta) e avisa a barra para abrir o menu do Jarvis. Win+E, Win+D etc. continuam
    funcionando. Truque: uma tecla 'fantasma' injetada entre o Win apertado e solto faz o Windows achar que foi
    uma combinacao."""

    apertou = Signal()

    def __init__(self):
        super().__init__()
        self._win = False
        self._combo = False
        self._ref = None
        threading.Thread(target=self._laco, daemon=True).start()

    def _laco(self) -> None:
        if not WIN:
            return
        from ctypes import wintypes
        u = ctypes.windll.user32
        HOOK = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

        class KBD(ctypes.Structure):
            _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        u.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u.CallNextHookEx.restype = ctypes.c_ssize_t
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOK, ctypes.c_void_p, wintypes.DWORD]
        u.SetWindowsHookExW.restype = ctypes.c_void_p

        def cb(n, wp, lp):
            try:
                if n == 0:
                    k = KBD.from_address(lp)
                    if not (k.flags & 0x10):                       # ignora teclas injetadas (as nossas)
                        descendo = wp in (0x100, 0x104)
                        if k.vk in (0x5B, 0x5C):                   # Win esquerda / direita
                            if descendo:
                                if not self._win:
                                    self._win, self._combo = True, False
                            else:
                                if self._win and not self._combo:
                                    u.keybd_event(0xE8, 0, 0, 0)    # tecla fantasma: cancela o menu Iniciar do Windows
                                    u.keybd_event(0xE8, 0, 2, 0)
                                    self.apertou.emit()
                                self._win = False
                        elif self._win and descendo:
                            self._combo = True                      # Win + outra tecla: atalho normal do Windows
            except Exception:  # noqa: BLE001
                pass
            return u.CallNextHookEx(None, n, wp, lp)

        self._ref = HOOK(cb)                                         # precisa continuar vivo
        h = u.SetWindowsHookExW(13, self._ref, ctypes.windll.kernel32.GetModuleHandleW(None), 0)
        if not h:
            print("gancho da tecla Windows indisponivel")
            return
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))


VK_LWIN, VK_N = 0x5B, 0x4E
VK_MUDO, VK_VOL_MENOS, VK_VOL_MAIS = 0xAD, 0xAE, 0xAF


def _exe_da_janela(hwnd) -> tuple[str, int]:
    pid = ctypes.c_ulong()
    _u32().GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid.value)       # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return "", pid.value
    try:
        buf = ctypes.create_unicode_buffer(520)
        n = ctypes.c_ulong(520)
        if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return buf.value, pid.value
    finally:
        k.CloseHandle(h)
    return "", pid.value


def janelas_abertas() -> dict:
    """{exe_em_minusculo: [hwnd, ...]} das janelas de programas (as que aparecem na barra de tarefas)."""
    if not WIN:
        return {}
    u = _u32()
    achadas: dict[str, list[int]] = {}
    eu = os.getpid()
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _l):
        try:
            if not u.IsWindowVisible(hwnd) or u.GetWindow(hwnd, 4):       # GW_OWNER: so janelas principais
                return True
            if u.GetWindowTextLengthW(hwnd) == 0:
                return True
            if u.GetWindowLongW(hwnd, -20) & 0x80:                        # WS_EX_TOOLWINDOW
                return True
            oculta = ctypes.c_int(0)
            ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(oculta), 4)   # DWMWA_CLOAKED
            if oculta.value:
                return True
            exe, pid = _exe_da_janela(hwnd)
            nome = os.path.basename(exe).lower()
            if not exe or pid == eu or nome in ("applicationframehost.exe", "textinputhost.exe", "searchhost.exe",
                                                "startmenuexperiencehost.exe", "shellexperiencehost.exe"):
                return True
            achadas.setdefault(exe.lower(), []).append(hwnd)
        except Exception:  # noqa: BLE001
            pass
        return True

    u.EnumWindows(CB(cb), 0)
    return achadas


def abrir_ou_trazer(exe: str, hwnds: list[int]) -> None:
    if not WIN:
        return
    u = _u32()
    if hwnds:
        frente = u.GetForegroundWindow()
        if frente in hwnds and not u.IsIconic(frente):
            u.ShowWindow(frente, 6)                     # SW_MINIMIZE: clicar de novo minimiza
        else:
            alvo = hwnds[0]
            if u.IsIconic(alvo):
                u.ShowWindow(alvo, 9)                   # SW_RESTORE
            u.keybd_event(0x12, 0, 0, 0)                # Alt solta a trava do foco do Windows
            u.keybd_event(0x12, 0, 2, 0)
            u.SetForegroundWindow(alvo)
        return
    try:
        import jarvis_jumplist as _jl
        if not _jl.abrir_app(exe):
            os.startfile(exe)  # noqa: S606
    except Exception:  # noqa: BLE001
        try:
            os.startfile(exe)  # noqa: S606
        except Exception:  # noqa: BLE001
            pass


class _AppBar(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("hWnd", ctypes.c_void_p), ("uCallbackMessage", ctypes.c_uint),
                ("uEdge", ctypes.c_uint), ("rc", ctypes.c_long * 4), ("lParam", ctypes.c_long)]


_ORIGINAL = [None]      # estado da barra do Windows antes de mexermos (para devolver igual)


def _estado_barra_windows(novo=None) -> int:
    d = _AppBar()
    d.cbSize = ctypes.sizeof(d)
    sh = ctypes.windll.shell32
    atual = int(sh.SHAppBarMessage(4, ctypes.byref(d)))        # ABM_GETSTATE
    if novo is not None:
        d.lParam = novo
        sh.SHAppBarMessage(10, ctypes.byref(d))                 # ABM_SETSTATE
    return atual


def esconder_barra_windows(esconder: bool) -> None:
    """Liga/desliga o 'ocultar automaticamente' da barra do Windows. Guarda o estado original e devolve ao sair."""
    if not WIN:
        return
    try:
        if esconder:
            if _ORIGINAL[0] is None:
                _ORIGINAL[0] = _estado_barra_windows()
                atexit.register(restaurar_barra_windows)
            _estado_barra_windows((_ORIGINAL[0] | 1))           # ABS_AUTOHIDE
        else:
            restaurar_barra_windows()
    except Exception:  # noqa: BLE001
        pass


def restaurar_barra_windows() -> None:
    if not WIN or _ORIGINAL[0] is None:
        return
    try:
        _estado_barra_windows(_ORIGINAL[0])
    except Exception:  # noqa: BLE001
        pass
    _ORIGINAL[0] = None


_SHELL = ("startmenuexperiencehost.exe", "searchhost.exe", "searchapp.exe", "shellexperiencehost.exe", "textinputhost.exe")


def _menu_iniciar_aberto() -> bool:
    """Menu Iniciar / pesquisa / central de notificacoes na frente: a barra sai da frente para nao brigar com eles."""
    if not WIN:
        return False
    try:
        h = _u32().GetForegroundWindow()
        if not h:
            return False
        exe, _pid = _exe_da_janela(h)
        return os.path.basename(exe).lower() in _SHELL
    except Exception:  # noqa: BLE001
        return False


_IGNORAR_TELA_CHEIA = ("wallpaper32.exe", "wallpaper64.exe", "wallpaperengine.exe", "webwallpaper32.exe", "webwallpaper64.exe",
                       "ui32.exe", "ui64.exe")


class _InfoMonitor(ctypes.Structure):
    _fields_ = [("tam", ctypes.c_ulong), ("monitor", ctypes.c_long * 4), ("util", ctypes.c_long * 4), ("marcas", ctypes.c_ulong)]


def janela_maximizada_na_frente():
    """True se a janela em uso esta maximizada no monitor principal (onde fica a ilha); False se nao; None = sem mudanca
    (a janela em uso e do proprio Jarvis ou esta em outro monitor: quem decide e o que ficou no principal)."""
    if not WIN:
        return False
    try:
        u = _u32()
        h = u.GetForegroundWindow()
        if not h:
            return None
        h = ctypes.c_void_p(h)
        pid = ctypes.c_ulong()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None
        classe = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, classe, 64)
        if classe.value in ("WorkerW", "Progman"):          # area de trabalho
            return False
        if classe.value in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow"):
            return None                                       # barra do Windows, menu Iniciar, Alt+Tab
        u.MonitorFromWindow.restype = ctypes.c_void_p
        info = _InfoMonitor()
        info.tam = ctypes.sizeof(info)
        if not u.GetMonitorInfoW(ctypes.c_void_p(u.MonitorFromWindow(h, 2)), ctypes.byref(info)) or not info.marcas & 1:
            return None
        return bool(u.IsZoomed(h))
    except Exception:  # noqa: BLE001
        return False


def _tela_cheia_na_frente(tela) -> bool:
    """Jogo ou video em tela cheia: a barra se esconde."""
    if not WIN:
        return False
    try:
        u = _u32()
        h = u.GetForegroundWindow()
        if not h or h == u.GetDesktopWindow() or h == u.GetShellWindow():
            return False
        classe = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, classe, 64)
        if classe.value in ("WorkerW", "Progman", "Shell_TrayWnd", "Windows.UI.Core.CoreWindow"):
            return False
        # programas que ocupam a tela toda mas a barra/ilha PODEM ficar por cima (ex.: Wallpaper Engine, que o Windows ve como jogo)
        exe_f = os.path.basename(_exe_da_janela(h)[0]).lower()
        if exe_f in _IGNORAR_TELA_CHEIA or exe_f.startswith(("wallpaper32", "wallpaper64", "webwallpaper")):
            return False
        try:
            extra = sys.modules["jarvis_voz"]._config().get("tela_cheia_ignorar") or []
            if exe_f in [str(x).lower() for x in extra]:
                return False
        except Exception:  # noqa: BLE001
            pass
        # jogo em tela cheia exclusiva (Direct3D) ou modo apresentacao: o proprio Windows avisa
        try:
            estado = ctypes.c_int(0)
            if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(estado)) == 0 and estado.value in (3, 4):
                return True
        except Exception:  # noqa: BLE001
            pass
        # tela cheia de verdade: a janela cobre o monitor EXATAMENTE e nao e uma janela normal. Janela maximizada
        # (tem barra de titulo, ou passa um pouco das bordas) NAO conta, mesmo com a barra do Windows escondida.
        r = (ctypes.c_long * 4)()
        u.GetWindowRect(h, r)
        g, d = tela.geometry(), tela.devicePixelRatio()
        esq, topo, dir_, base = g.x() * d, g.y() * d, (g.x() + g.width()) * d, (g.y() + g.height()) * d
        exato = (abs(r[0] - esq) <= 2 and abs(r[1] - topo) <= 2 and abs(r[2] - dir_) <= 2 and abs(r[3] - base) <= 2)
        if not exato:
            return False
        estilo = u.GetWindowLongW(h, -16) & 0xFFFFFFFF
        if estilo & 0x00C00000:                                    # WS_CAPTION: janela normal
            return False
        if u.IsZoomed(h) and (estilo & 0x00040000):                # maximizada e redimensionavel (sem moldura propria)
            return False
        return True
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ a barra
def _achar_chrome() -> str:
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""), os.environ.get("LOCALAPPDATA", "")):
        c = os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
        if base and os.path.exists(c):
            return c
    return ""


class Barra(QWidget):
    def __init__(self, ilha, cfg_fn, acento_fn, mascote_fn):
        super().__init__()
        self.ilha, self._cfg, self._acento, self._mascote = ilha, cfg_fn, acento_fn, mascote_fn
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.alvos: list[tuple[QRectF, str, object]] = []      # (area, acao, dado)
        self.sobre = None
        self.abertas: dict[str, list[int]] = {}
        self.fixos = self._ler_fixos()
        self._icones: dict[str, object] = {}
        self._escondida_por_tela_cheia = False
        self._largura = 420
        self._w = 420.0                                  # largura animada da pilula (desliza como a do Windows 11)
        self._xs: dict = {}                              # x animado de cada item
        self._al: dict = {}                              # opacidade animada de cada item
        self._escondida_por_menu = False
        self._pop_menu = None
        self._pop_vol = None
        self._pop_sis = None
        self._pop_ctl = None
        self._sis: dict = {}
        self._gpu_ok = False
        self._tem_bateria = False
        self._pop_bandeja = None
        self.dica = ""
        self.resize(self._largura, H + 40)               # 40 px extras em cima para a dica ("Iniciar")
        self.t = QTimer(self)
        self.t.timeout.connect(self._tick)
        self.t.start(600)
        self.anim = QTimer(self)
        self.anim.timeout.connect(self._passo)
        self._lento = 0
        self._tick()
        self._ajustar_largura()
        self._w = self._alvo_larg                        # primeira vez: sem animar
        self._al = {k: 1.0 for k in self._al}
        self.setFixedWidth(int(self._w))
        self._posicionar()

    # --- dados
    def _ler_fixos(self) -> list[str]:
        lista = self._cfg().get("barra_apps")
        if isinstance(lista, list):                    # lista vazia = o usuario desafixou tudo
            return [str(x) for x in lista]
        padrao = [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe"), _achar_chrome()]
        return [x for x in padrao if x]

    def _icone(self, exe: str):
        """Icone do programa. Apps da Microsoft Store (WhatsApp...) ficam em WindowsApps, onde o Windows nao deixa ler
        o icone do .exe (vira um quadro quebrado): esses usam o icone do menu Iniciar."""
        c = self._icones.get(exe)
        if isinstance(c, tuple):                       # (quando tentar de novo,): ainda sem icone
            if time.time() < c[0]:
                return None
        elif c is not None:
            return c
        ic = None
        try:
            loja = "windowsapps" in exe.lower()
            if not loja or not os.path.exists(exe):
                if _ICONES[0] is None:
                    _ICONES[0] = QFileIconProvider()
                cand = _ICONES[0].icon(QFileInfo(exe)) if os.path.exists(exe) else None
                if cand is not None and not cand.isNull() and not cand.pixmap(32, 32).isNull() and not loja:
                    ic = cand
            if ic is None:
                import jarvis_popups as pop
                pm = pop.icone_por_exe(exe)
                if pm is not None and not pm.isNull():
                    from PySide6.QtGui import QIcon
                    ic = QIcon(pm)
        except Exception:  # noqa: BLE001
            ic = None
        # sem icone ainda (os PNGs do menu Iniciar sao gerados em segundo plano): tenta de novo em 5 s
        self._icones[exe] = ic if ic is not None else (time.time() + 5.0,)
        return ic

    def _tick(self) -> None:
        try:
            self._lento += 1
            novo = janelas_abertas() if (self._lento % 2 == 0 or not self.abertas) else self.abertas
            tc = _tela_cheia_na_frente(self.screen() or QGuiApplication.primaryScreen())
            menu = _menu_iniciar_aberto()
            if tc != self._escondida_por_tela_cheia or menu != self._escondida_por_menu:
                self._escondida_por_tela_cheia, self._escondida_por_menu = tc, menu
                self.setVisible(not (tc or menu))
            self.abertas = novo
            self._ajustar_largura()
            self._posicionar()
            self.update()
        except Exception:  # noqa: BLE001
            pass

    def _itens_apps(self) -> list[tuple[str, list[int]]]:
        itens = [(e, self.abertas.get(e.lower(), [])) for e in self.fixos]
        pin = {e.lower() for e in self.fixos}
        itens += [(e, h) for e, h in self.abertas.items() if e not in pin]
        return itens

    def _musica(self):
        try:
            m = self.ilha.dados.get("musica")
            if m and m.get("titulo"):
                return m
            return {"titulo": "Nada tocando", "tocando": False, "vazio": True}      # o player fica sempre na barra
        except Exception:  # noqa: BLE001
            return {"titulo": "Nada tocando", "tocando": False, "vazio": True}

    # --- geometria
    def _posicionar(self) -> None:
        tela = self.screen() or QGuiApplication.primaryScreen()
        g = tela.availableGeometry()       # acima da barra do Windows quando ela esta visivel
        x = g.x() + (g.width() - self.width()) // 2
        self.move(x, g.y() + g.height() - MARGEM - (H + 40))

    def _medir(self):
        fm_h = QFont("Segoe UI", 9, QFont.DemiBold)
        fm_d = QFont("Segoe UI", 8)
        itens = self._itens_apps()
        mus = self._musica()
        hora = dt.datetime.now()
        txt_h, txt_d = hora.strftime("%H:%M"), hora.strftime("%d/%m/%Y")
        titulo, adv = "", 0
        if mus:
            titulo = QFontMetrics(fm_d).elidedText(str(mus.get("titulo", "")), Qt.ElideRight, 120)
            adv = QFontMetrics(fm_d).horizontalAdvance(titulo)
        w_rel = max(QFontMetrics(fm_h).horizontalAdvance(txt_h), QFontMetrics(fm_d).horizontalAdvance(txt_d)) + 14
        # posicoes-alvo de cada item (o desenho desliza ate elas)
        alvo: dict = {}
        x = 12.0
        alvo["iniciar"] = x
        x += ICO + GAP
        for exe, _h in itens:
            alvo[("app", exe)] = x
            x += ICO + GAP
        x += 4
        alvo["sep"] = x
        x += 8
        if mus and mus.get("vazio"):                  # nada tocando: so o botao de play
            alvo["toggle"] = x
            x += ICO + 10
        elif mus:
            alvo["musica"] = x
            x += ICO + 6
            alvo["titulo"] = x
            x += adv + 12
            alvo["toggle"] = x
            x += ICO + 10
        alvo["seta"] = x
        x += ICO - 12
        alvo["rede"] = x
        x += ICO - 6
        alvo["volume"] = x
        x += ICO - 6 + 8
        alvo["relogio"] = x
        x += w_rel + GAP
        alvo["notif"] = x
        total = int(x + ICO + 12)
        return itens, mus, titulo, txt_h, txt_d, w_rel, total, alvo

    def _ajustar_largura(self) -> None:
        m = self._medir()
        total, alvo = m[6], m[7]
        self._alvo_larg, self._alvo_xs = float(total), alvo
        for k in alvo:                                     # item novo nasce no lugar, com fade-in
            if k not in self._xs:
                self._xs[k] = alvo[k]
                self._al[k] = 0.0 if isinstance(k, tuple) else 1.0
        for k in list(self._xs):                           # item que saiu some
            if k not in alvo:
                self._xs.pop(k, None)
                self._al.pop(k, None)
        if not self.anim.isActive():
            self.anim.start(16)

    def _passo(self) -> None:
        """Um quadro da animacao: tudo escorrega para o lugar certo (largura, posicoes, fade)."""
        mexeu = False
        k = 0.28
        d = self._alvo_larg - self._w
        if abs(d) > 0.4:
            self._w += d * k
            mexeu = True
        else:
            self._w = self._alvo_larg
        for ch, tx in self._alvo_xs.items():
            dx = tx - self._xs.get(ch, tx)
            if abs(dx) > 0.3:
                self._xs[ch] = self._xs.get(ch, tx) + dx * k
                mexeu = True
            else:
                self._xs[ch] = tx
            a = self._al.get(ch, 1.0)
            if a < 1.0:
                self._al[ch] = min(1.0, a + 0.12)
                mexeu = True
        lw = int(round(self._w))
        if lw != self.width():
            self.setFixedWidth(lw)
        self._posicionar()
        self.update()
        if not mexeu:
            self.anim.stop()

    # --- desenho
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        ac = self._acento()
        self.alvos = []
        fm_h = QFont("Segoe UI", 9, QFont.DemiBold)
        fm_d = QFont("Segoe UI", 8)
        itens, mus, titulo, txt_h, txt_d, w_rel, _total, alvo = self._medir()
        X = lambda ch: self._xs.get(ch, alvo[ch])          # noqa: E731  x animado do item
        W = self.width()
        topo = 40
        corpo = QRectF(0.5, topo + 0.5, W - 1, H - 1)
        # fundo
        cam = QPainterPath()
        cam.addRoundedRect(corpo, 20, 20)
        p.fillPath(cam, QColor(9, 9, 12, 250))
        p.setPen(QPen(QColor(255, 255, 255, 34), 1))
        p.drawPath(cam)
        p.save()
        p.setClipPath(cam)
        cy = topo + H / 2

        def botao(rect, acao, dado=None, destaque=False):
            self.alvos.append((rect, acao, dado))
            if self.sobre and self.sobre[1] == acao and self.sobre[2] == dado or destaque:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 30 if destaque else 22))
                p.drawRoundedRect(rect, 10, 10)

        # Iniciar
        r = QRectF(X("iniciar"), cy - ICO / 2, ICO, ICO)
        botao(r, "iniciar", None, destaque=True)
        # logo do Iniciar (os 4 quadradinhos do Windows), pintado com a cor do robozinho
        sq = 7
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ac))
        c0x, c0y = r.center().x() - sq - 1.5, r.center().y() - sq - 1.5
        for i in range(2):
            for j in range(2):
                p.drawRoundedRect(QRectF(c0x + i * (sq + 3), c0y + j * (sq + 3), sq, sq), 1.6, 1.6)

        # apps
        for exe, hw in itens:
            r = QRectF(X(("app", exe)), cy - ICO / 2, ICO, ICO)
            p.setOpacity(self._al.get(("app", exe), 1.0))
            botao(r, "app", exe)
            ic = self._icone(exe)
            if ic is not None and not ic.isNull():
                ic.paint(p, int(r.x() + 6), int(r.y() + 6), ICO - 12, ICO - 12)
            else:
                p.setPen(QColor(220, 225, 240))
                p.setFont(fm_h)
                p.drawText(r, Qt.AlignCenter, os.path.basename(exe)[:1].upper())
            if hw:       # marca de "aberto": pontinho, alongado no que esta na frente
                p.setPen(Qt.NoPen)
                p.setBrush(ac)
                frente = _u32().GetForegroundWindow() if WIN else 0
                larg = 12 if frente in hw else 5
                p.drawRoundedRect(QRectF(r.center().x() - larg / 2, r.bottom() - 2.5, larg, 3), 1.5, 1.5)
        p.setOpacity(1.0)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.drawLine(QPointF(X("sep"), cy - 12), QPointF(X("sep"), cy + 12))

        # musica
        if mus and not mus.get("vazio"):
            r = QRectF(X("musica"), cy - ICO / 2, ICO, ICO)
            botao(r, "musica_abrir")
            capa = getattr(self.ilha, "capa", None)
            if capa is not None and not capa.isNull():
                # miniatura da capa do album que esta tocando (no lugar do robozinho)
                lado = 30.0
                rc = QRectF(r.center().x() - lado / 2, r.center().y() - lado / 2, lado, lado)
                caminho = QPainterPath()
                caminho.addRoundedRect(rc, 7, 7)
                p.save()
                p.setClipPath(caminho)
                p.drawPixmap(rc, capa, QRectF(capa.rect()))
                p.restore()
                p.setPen(QPen(QColor(255, 255, 255, 40), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rc, 7, 7)
            else:
                self._mascote(p, r.center().x(), r.center().y(), 26, "ocioso", time.time(), ac)
            p.setPen(QColor(205, 210, 225))
            p.setFont(fm_d)
            p.drawText(QRectF(X("titulo"), cy - 10, 125, 20), Qt.AlignVCenter | Qt.AlignLeft, titulo)
        if mus:
            r = QRectF(X("toggle"), cy - ICO / 2 + 2, ICO - 4, ICO - 4)
            botao(r, "musica_toggle")
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(235, 240, 255))
            if mus.get("tocando"):
                p.drawRoundedRect(QRectF(r.center().x() - 5, r.center().y() - 6, 3.6, 12), 1, 1)
                p.drawRoundedRect(QRectF(r.center().x() + 1.4, r.center().y() - 6, 3.6, 12), 1, 1)
            else:
                tri = QPainterPath()
                tri.moveTo(r.center().x() - 4, r.center().y() - 7)
                tri.lineTo(r.center().x() + 6, r.center().y())
                tri.lineTo(r.center().x() - 4, r.center().y() + 7)
                tri.closeSubpath()
                p.fillPath(tri, QColor(235, 240, 255))

        # setinha: apps em segundo plano (a bandeja do Windows)
        r = QRectF(X("seta"), cy - (ICO - 12) / 2, ICO - 12, ICO - 12)
        botao(r, "seta")
        p.setPen(QPen(QColor(225, 230, 245), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        cxs, cys = r.center().x(), r.center().y() + 1.5
        p.drawPolyline([QPointF(cxs - 5, cys + 2), QPointF(cxs, cys - 3), QPointF(cxs + 5, cys + 2)])

        # rede (controles rapidos) e volume
        r = QRectF(X("rede"), cy - (ICO - 6) / 2, ICO - 6, ICO - 6)
        botao(r, "rede")
        self._icone_rede(p, r, QColor(225, 230, 245))
        r = QRectF(X("volume"), cy - (ICO - 6) / 2, ICO - 6, ICO - 6)
        botao(r, "volume")
        self._icone_volume(p, r, QColor(225, 230, 245))

        # hora e data
        r = QRectF(X("relogio"), cy - ICO / 2, w_rel, ICO)
        botao(r, "relogio")
        p.setPen(QColor(240, 243, 252))
        p.setFont(fm_h)
        p.drawText(QRectF(r.x(), r.y() + 1, r.width(), 17), Qt.AlignCenter, txt_h)
        p.setPen(QColor(150, 158, 178))
        p.setFont(fm_d)
        p.drawText(QRectF(r.x(), r.y() + 17, r.width(), 15), Qt.AlignCenter, txt_d)

        # notificacoes
        r = QRectF(X("notif"), cy - ICO / 2, ICO, ICO)
        botao(r, "notif")
        self._icone_sino(p, r, QColor(225, 230, 245))
        p.restore()

        # dica (tooltip) sobre o botao
        if self.sobre and self.dica:
            f = QFont("Segoe UI", 9)
            p.setFont(f)
            tw = QFontMetrics(f).horizontalAdvance(self.dica) + 20
            a = self.sobre[0]
            bx = max(2.0, min(W - tw - 2, a.center().x() - tw / 2))
            cx = QRectF(bx, 4, tw, 26)
            p.setPen(QPen(QColor(255, 255, 255, 34), 1))
            p.setBrush(QColor(20, 20, 26, 245))
            p.drawRoundedRect(cx, 9, 9)
            p.setPen(QColor(235, 238, 248))
            p.drawText(cx, Qt.AlignCenter, self.dica)
        p.end()

    def _anel(self, p, r, val, carregando, ac, bateria=False) -> None:
        """Anel de progresso pequeno com o numero no meio (estilo widget de barra)."""
        c = r.center()
        raio = r.width() / 2 - 2.5
        caixa = QRectF(c.x() - raio, c.y() - raio, raio * 2, raio * 2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 38), 3))
        p.drawEllipse(caixa)
        if val is None:
            return
        v = max(0.0, min(100.0, float(val)))
        if bateria:
            cor = QColor(86, 214, 140) if (carregando or v > 20) else QColor(255, 96, 112)
        else:
            cor = QColor(255, 96, 112) if v >= 92 else QColor(255, 196, 92) if v >= 80 else QColor(ac)
        p.setPen(QPen(cor, 3, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(caixa, 90 * 16, -int(360 * 16 * v / 100.0))
        p.setPen(QColor(240, 243, 252))
        f = QFont("Segoe UI", 1)
        f.setPointSizeF(7.5)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.drawText(r, Qt.AlignCenter, f"{v:.0f}")

    @staticmethod
    def _icone_volume(p, r, cor):
        c = r.center()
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
        p.drawArc(QRectF(c.x() - 3, c.y() - 4.5, 9, 9), -50 * 16, 100 * 16)
        p.drawArc(QRectF(c.x() - 5, c.y() - 7.5, 15, 15), -50 * 16, 100 * 16)

    @staticmethod
    def _icone_rede(p, r, cor):
        """Icone de controles rapidos: duas linhas com botoes deslizantes."""
        c = r.center()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(c.x() - 8, c.y() - 4), QPointF(c.x() + 8, c.y() - 4))
        p.drawLine(QPointF(c.x() - 8, c.y() + 4), QPointF(c.x() + 8, c.y() + 4))
        p.setBrush(QColor(9, 9, 12))
        p.drawEllipse(QPointF(c.x() + 3, c.y() - 4), 2.8, 2.8)
        p.drawEllipse(QPointF(c.x() - 3, c.y() + 4), 2.8, 2.8)

    @staticmethod
    def _icone_sino(p, r, cor):
        c = r.center()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cor, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        cam = QPainterPath()
        cam.moveTo(c.x() - 6, c.y() + 5)
        cam.lineTo(c.x() + 6, c.y() + 5)
        cam.cubicTo(c.x() + 3.5, c.y() + 3, c.x() + 5, c.y() - 7, c.x(), c.y() - 7)
        cam.cubicTo(c.x() - 5, c.y() - 7, c.x() - 3.5, c.y() + 3, c.x() - 6, c.y() + 5)
        p.drawPath(cam)
        p.drawArc(QRectF(c.x() - 2.2, c.y() + 5.5, 4.4, 4), 180 * 16, 180 * 16)

    # --- mouse
    def _alvo_em(self, pos):
        for a, acao, dado in reversed(self.alvos):
            if a.contains(pos):
                return (a, acao, dado)
        return None

    def mouseMoveEvent(self, e) -> None:
        novo = self._alvo_em(e.position())
        if novo != self.sobre:
            self.sobre = novo
            nomes = {"iniciar": "Iniciar", "rede": "Controles rapidos (Wi-Fi, Bluetooth, brilho...)", "anel_cpu": "Processador", "anel_ram": "Memoria",
                     "anel_gpu": "Placa de video", "anel_bat": "Bateria e energia", "volume": "Volume e mixer (role para ajustar)", "relogio": "Calendario",
                     "notif": "Notificacoes", "seta": "Apps em segundo plano", "musica_toggle": "Tocar / pausar", "musica_abrir": "Musica"}
            self.dica = nomes.get(novo[1], "") if novo else ""
            if novo and novo[1] == "app":
                self.dica = os.path.splitext(os.path.basename(novo[2]))[0].capitalize()
            self.update()

    def leaveEvent(self, _e) -> None:
        self.sobre, self.dica = None, ""
        self.update()

    def wheelEvent(self, e) -> None:
        if self.sobre and self.sobre[1] == "volume":
            _tecla(VK_VOL_MAIS if e.angleDelta().y() > 0 else VK_VOL_MENOS)

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.RightButton:
            al = self._alvo_em(e.position())
            if al and al[1] == "app":
                try:
                    return self._menu_app(al[2], al[0])
                except Exception as ex:  # noqa: BLE001
                    print("menu do app falhou:", str(ex)[:100])
            return self._menu(e.globalPosition().toPoint())
        al = self._alvo_em(e.position())
        if not al or e.button() != Qt.LeftButton:
            return
        _a, acao, dado = al
        try:
            if acao == "iniciar":
                self._abrir_popup("menu", _a)
            elif acao == "volume":
                self._abrir_popup("volume", _a)
            elif acao == "seta":
                self._abrir_popup("bandeja", _a)
            elif acao == "app":
                abrir_ou_trazer(dado, self.abertas.get(dado.lower(), []))
                QTimer.singleShot(400, self._tick)
            elif acao == "rede":
                self._abrir_popup("controles", _a)
            elif acao in ("anel_cpu", "anel_ram", "anel_gpu", "anel_bat"):
                self._abrir_popup("sistema", _a)
            elif acao == "notif":
                _tecla(VK_LWIN, VK_N)
            elif acao == "relogio":
                os.startfile("ms-settings:dateandtime")  # noqa: S606
            elif acao == "musica_toggle":
                self.ilha._musica_acao("toggle")
            elif acao == "musica_abrir":
                self.ilha._musica_acao("next")
        except Exception:  # noqa: BLE001
            pass

    def _topo_global(self) -> float:
        return float(self.mapToGlobal(QPoint(0, 40)).y())

    def alternar_menu(self) -> None:
        """Tecla Windows: abre o menu Iniciar do Jarvis (ou fecha, se ja estiver aberto)."""
        if self._pop_menu is not None and self._pop_menu.isVisible():
            self._pop_menu.hide()
        else:
            self._abrir_popup("menu", None)

    def _abrir_popup(self, qual: str, area) -> None:
        """Menu Iniciar proprio e mixer de volume (janelinhas acima da barra)."""
        try:
            import jarvis_popups as pop
            if qual == "menu":
                if self._pop_menu is None:
                    self._pop_menu = pop.MenuIniciar(self._topo_global, self._acento, self._mascote)
                self._pop_menu.mostrar(float(self.mapToGlobal(QPoint(self.width() // 2, 0)).x()))
            elif qual == "bandeja":
                if self._pop_bandeja is None:
                    self._pop_bandeja = pop.Bandeja(self._topo_global, self._acento, self._mascote, lambda: set(self.abertas))
                self._pop_bandeja.mostrar(float(self.mapToGlobal(QPoint(int(area.center().x()), 0)).x()))
            elif qual == "sistema":
                if self._pop_sis is None:
                    self._pop_sis = pop.PainelSistema(self._topo_global, self._acento)
                self._pop_sis.mostrar(float(self.mapToGlobal(QPoint(int(area.center().x()), 0)).x()))
            elif qual == "controles":
                if self._pop_ctl is None:
                    self._pop_ctl = pop.ControlesRapidos(self._topo_global, self._acento, None, self._musica,
                                                         lambda n: self.ilha._musica_acao(n))
                self._pop_ctl.mostrar(float(self.mapToGlobal(QPoint(int(area.center().x()), 0)).x()))
            else:
                if self._pop_vol is None:
                    self._pop_vol = pop.MixerVolume(self._topo_global, self._acento)
                self._pop_vol.mostrar(float(self.mapToGlobal(QPoint(int(area.center().x()), 0)).x()))
        except Exception as e:  # noqa: BLE001
            print("popup da barra indisponivel:", str(e)[:100])
            if qual == "menu":
                _tecla(VK_LWIN)

    # --- menu do botao direito de um icone (igual ao do Windows: Jump List + fixar + fechar)
    _ESTILO_MENU = (
        "QMenu{background:#1e1f24;color:#eceef2;border:1px solid #34363e;border-radius:12px;padding:6px;font-size:13px;}"
        "QMenu::item{padding:8px 16px 8px 10px;border-radius:7px;margin:1px 0;}"
        "QMenu::item:selected{background:#32343c;}"
        "QMenu::item:disabled{color:#8b90a0;font-size:12px;background:transparent;padding:6px 10px 3px 10px;}"
        "QMenu::separator{height:1px;background:#34363e;margin:5px 8px;}"
        "QMenu::icon{padding-left:6px;}")

    def _menu_app(self, exe: str, area) -> None:
        import jarvis_jumplist as jl
        hwnds = list(self.abertas.get(exe.lower(), []))
        icone = self._icone(exe)
        import ntpath
        nome = ntpath.splitext(ntpath.basename(exe))[0]
        nome = (nome[:1].upper() + nome[1:]) if nome.islower() else nome
        m = QMenu()
        m.setWindowFlags(m.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        m.setAttribute(Qt.WA_TranslucentBackground)
        m.setStyleSheet(self._ESTILO_MENU)
        acoes: dict = {}

        def add(texto, fn, ic=None):
            txt = texto if len(texto) <= 42 else texto[:41] + "…"
            a = m.addAction(ic, txt) if ic is not None else m.addAction(txt)
            acoes[a] = fn
            return a
        try:
            grupos = jl.menus_do_app(exe)
        except Exception as ex:  # noqa: BLE001
            print("jump list indisponivel:", str(ex)[:100])
            grupos = []
        for g in grupos:
            if g["titulo"]:
                cab = m.addAction(g["titulo"])
                cab.setEnabled(False)
            for it in g["itens"]:
                add(it["titulo"], (lambda it=it: jl.abrir_item(it)), icone)
            m.addSeparator()
        if hwnds:
            add(nome, lambda: abrir_ou_trazer(exe, hwnds), icone)
        else:
            add(nome, lambda: abrir_ou_trazer(exe, []), icone)
        fixado = exe.lower() in {x.lower() for x in self.fixos}
        add("Desafixar da barra de tarefas" if fixado else "Fixar na barra de tarefas", lambda: self._fixar(exe, not fixado))
        if hwnds:
            add("Fechar janela" if len(hwnds) == 1 else "Fechar todas as janelas", lambda: self._fechar_janelas(hwnds))
        m.adjustSize()
        centro = self.mapToGlobal(QPoint(int(area.center().x()), 0))
        topo = self.mapToGlobal(QPoint(0, 40)).y()
        pos = QPoint(int(centro.x() - m.sizeHint().width() / 2), int(topo - m.sizeHint().height() - 10))
        tela = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        pos.setX(max(tela.left() + 6, min(pos.x(), tela.right() - m.sizeHint().width() - 6)))
        r = m.exec(pos)
        if r is not None and r in acoes:
            try:
                acoes[r]()
            except Exception as ex:  # noqa: BLE001
                print("acao do menu falhou:", str(ex)[:100])
            QTimer.singleShot(500, self._tick)

    def _fixar(self, exe: str, fixar: bool) -> None:
        atual = [x for x in self.fixos if x.lower() != exe.lower()]
        if fixar:
            atual.append(exe)
        self.fixos = atual
        self._salvar("barra_apps", atual)
        self._tick()

    def _fechar_janelas(self, hwnds) -> None:
        u = _u32()
        for h in hwnds:
            u.PostMessageW(h, 0x0010, 0, 0)       # WM_CLOSE: igual ao "Fechar janela" do Windows

    def _menu(self, pos) -> None:
        m = QMenu()
        esc = bool(self._cfg().get("barra_esconder_windows", False))
        a1 = m.addAction("Mostrar a barra do Windows" if esc else "Esconder a barra do Windows")
        a3 = m.addAction("Abrir o menu Iniciar do Windows")
        a2 = m.addAction("Desligar esta barra")
        r = m.exec(pos)
        if r is a3:
            _tecla(VK_LWIN)
        elif r is a1:
            self._salvar("barra_esconder_windows", not esc)
            esconder_barra_windows(not esc)
        elif r is a2:
            self._salvar("barra_tarefas", False)
            esconder_barra_windows(False)
            self.hide()

    def _salvar(self, k, v) -> None:
        try:
            import jarvis_voz as jv
            cfg = jv._config()
            cfg[k] = v
            jv._salvar_config(cfg)
        except Exception:  # noqa: BLE001
            pass


def iniciar(ilha, cfg_fn, acento_fn, mascote_fn):
    """Cria a barra (se ligada). Devolve o widget ou None."""
    cfg = cfg_fn()
    if not cfg.get("barra_tarefas", True):
        return None
    if cfg.get("barra_esconder_windows", False):
        esconder_barra_windows(True)
    b = Barra(ilha, cfg_fn, acento_fn, mascote_fn)
    b.show()
    try:
        import jarvis_popups as _pop
        threading.Thread(target=_pop.preparar, daemon=True).start()
    except Exception:  # noqa: BLE001
        pass
    if WIN and cfg.get("tecla_win_jarvis", True):     # Ajustes/config: "tecla_win_jarvis": false devolve a tecla ao Windows
        try:
            b._gancho_win = GanchoWin()
            b._gancho_win.apertou.connect(b.alternar_menu)
        except Exception as e:  # noqa: BLE001
            print("tecla Windows nao interceptada:", str(e)[:80])
    return b

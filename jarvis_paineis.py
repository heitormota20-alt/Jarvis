"""Paineis novos da ilha expandida: Sistema, Foco com tarefas, Copiados com busca, Atalhos rapidos e o novo Inicio em blocos.

Tudo desenhado com os helpers da propria ilha (cartoes, botoes, fontes). Sem dependencias novas (so ctypes no Windows).
"""
from __future__ import annotations

import ctypes
import datetime as dt
import json
import math
import os
import re
import sys
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainterPath, QPen, QPixmap

WIN = sys.platform == "win32"
PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_TAREFAS = os.path.join(PASTA, "jarvis_foco_tarefas.json")
ARQ_FIXADOS = os.path.join(PASTA, "jarvis_copiados_fixados.json")


def _m():
    return sys.modules.get("jarvis_ilha") or sys.modules.get("__main__")


def _jv():
    return sys.modules.get("jarvis_voz")


def _cfg() -> dict:
    try:
        return _jv()._config()
    except Exception:  # noqa: BLE001
        return {}


def _salvar(chave, valor) -> None:
    try:
        jv = _jv()
        c = jv._config()
        c[chave] = valor
        jv._salvar_config(c)
    except Exception:  # noqa: BLE001
        pass


# =============================================================== sistema (ctypes, sem psutil)
_AM = {"t": 0.0, "dado": {}, "cpu_ant": None, "rede_ant": None}


class _FT(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_ulong), ("hi", ctypes.c_ulong)]


class _MEM(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ulong), ("carga", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("livre", ctypes.c_ulonglong),
                ("pf_t", ctypes.c_ulonglong), ("pf_l", ctypes.c_ulonglong), ("v_t", ctypes.c_ulonglong), ("v_l", ctypes.c_ulonglong),
                ("ext", ctypes.c_ulonglong)]


class _PWR(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte), ("res", ctypes.c_ubyte),
                ("vida", ctypes.c_ulong), ("vida_total", ctypes.c_ulong)]


def _ft(x) -> int:
    return (x.hi << 32) | x.lo


def _cpu_pct() -> float:
    if not WIN:
        return 23.0
    i, k, u = _FT(), _FT(), _FT()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
    ocioso, total = _ft(i), _ft(k) + _ft(u)
    ant = _AM["cpu_ant"]
    _AM["cpu_ant"] = (ocioso, total)
    if not ant or total <= ant[1]:
        return _AM["dado"].get("cpu", 0.0)
    dt_, di = total - ant[1], ocioso - ant[0]
    return max(0.0, min(100.0, 100.0 * (1 - di / dt_)))


def _rede_bytes() -> tuple[int, int]:
    """Soma de bytes recebidos/enviados das interfaces ativas (GetIfTable)."""
    if not WIN:
        return (0, 0)
    try:
        ip = ctypes.windll.iphlpapi
        tam = ctypes.c_ulong(0)
        ip.GetIfTable(None, ctypes.byref(tam), False)
        buf = ctypes.create_string_buffer(tam.value)
        if ip.GetIfTable(buf, ctypes.byref(tam), False) != 0:
            return (0, 0)
        n = int.from_bytes(buf.raw[0:4], "little")
        rx = tx = 0
        for k in range(n):
            o = 4 + k * 860
            tipo = int.from_bytes(buf.raw[o + 516:o + 520], "little")
            oper = int.from_bytes(buf.raw[o + 544:o + 548], "little")
            if tipo == 24 or oper not in (4, 5):            # loopback / desligada
                continue
            rx += int.from_bytes(buf.raw[o + 552:o + 556], "little")
            tx += int.from_bytes(buf.raw[o + 576:o + 580], "little")
        return (rx, tx)
    except Exception:  # noqa: BLE001
        return (0, 0)


_VRAM = {"t": 0.0, "busy": False, "usada": None, "total": None, "gpu": None}


def _ler_vram() -> None:
    try:
        import subprocess
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=6, creationflags=0x08000000)
        u, t, g = [float(x) for x in r.stdout.strip().splitlines()[0].split(",")]
        _VRAM.update(usada=u / 1024.0, total=t / 1024.0, gpu=g)
    except Exception:  # noqa: BLE001
        _VRAM.update(usada=None, total=None, gpu=None)
    _VRAM["busy"] = False


def vram() -> tuple[float | None, float | None, float | None]:
    """(usada GB, total GB, uso % da GPU) da placa NVIDIA; None sem placa/nvidia-smi. Atualiza a cada 4 s em segundo plano."""
    if not WIN:
        return 5.2, 12.0, 31.0
    if time.time() - _VRAM["t"] > 4.0 and not _VRAM["busy"]:
        _VRAM["t"], _VRAM["busy"] = time.time(), True
        threading.Thread(target=_ler_vram, daemon=True).start()
    return _VRAM["usada"], _VRAM["total"], _VRAM["gpu"]


def amostra() -> dict:
    """CPU, memoria, rede, disco, bateria e tempo ligado. Cache de 1,5 s (barato de chamar a cada quadro)."""
    agora = time.time()
    if agora - _AM["t"] < 1.5 and _AM["dado"]:
        return _AM["dado"]
    d = dict(_AM["dado"])
    try:
        d["cpu"] = _cpu_pct()
        if WIN:
            m = _MEM()
            m.len = ctypes.sizeof(m)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            d["ram_pct"], d["ram_tot"], d["ram_usada"] = float(m.carga), m.total / 2**30, (m.total - m.livre) / 2**30
            pw = _PWR()
            ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(pw))
            d["bat"] = None if pw.pct > 100 else int(pw.pct)
            d["carregando"] = bool(pw.ac)
            d["ligado_s"] = ctypes.windll.kernel32.GetTickCount64() / 1000.0
            import shutil
            du = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
            d["disco_pct"], d["disco_livre"] = 100.0 * du.used / du.total, du.free / 2**30
        else:
            d.update(ram_pct=58.0, ram_tot=15.9, ram_usada=9.2, bat=82, carregando=True, ligado_s=3600.0, disco_pct=64.0, disco_livre=210.0)
        rx, tx = _rede_bytes() if WIN else (0, 0)
        ant = _AM["rede_ant"]
        _AM["rede_ant"] = (agora, rx, tx)
        if ant and agora > ant[0]:
            dtm = agora - ant[0]
            d["baixa"] = max(0, (rx - ant[1]) % 2**32) / dtm
            d["sobe"] = max(0, (tx - ant[2]) % 2**32) / dtm
        else:
            d.setdefault("baixa", 2.5 * 2**20 if not WIN else 0.0)
            d.setdefault("sobe", 360 * 1024.0 if not WIN else 0.0)
    except Exception:  # noqa: BLE001
        pass
    _AM["t"], _AM["dado"] = agora, d
    return d


def _vel(b: float) -> str:
    if b >= 2**20:
        return f"{b / 2**20:.1f} MB/s"
    return f"{b / 1024:.0f} KB/s"


class _PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("falhas", ctypes.c_ulong), ("pico", ctypes.c_size_t), ("ws", ctypes.c_size_t),
                ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                ("e", ctypes.c_size_t), ("f", ctypes.c_size_t)]


_TOP = {"t": 0.0, "dados": [], "busy": False}


def _nome_bonito(exe: str, pid: int) -> str:
    n = os.path.splitext(os.path.basename(exe))[0]
    baixo = n.lower()
    if pid == os.getpid():
        return "Jarvis"
    if baixo.startswith("ollama"):
        return "Ollama (Gemma)"
    return (n[:1].upper() + n[1:]).replace("_", " ")


def top_processos(n: int = 5) -> list:
    """Quem mais usa memoria agora: [(nome, MB)], somando os processos de cada programa. Cache de 5 s, lido em segundo plano."""
    if time.time() - _TOP["t"] > 5.0 and not _TOP["busy"]:
        _TOP["busy"] = True

        def run():
            try:
                if not WIN:
                    _TOP["dados"] = [("Chrome", 1800.0), ("Ollama (Gemma)", 1200.0), ("Jarvis", 420.0), ("Spotify", 310.0), ("Discord", 260.0)]
                else:
                    ps, k = ctypes.windll.psapi, ctypes.windll.kernel32
                    pids = (ctypes.c_ulong * 4096)()
                    cnt = ctypes.c_ulong(0)
                    ps.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(cnt))
                    soma: dict = {}
                    for i in range(cnt.value // 4):
                        pid = pids[i]
                        h = k.OpenProcess(0x1000, False, pid)           # QUERY_LIMITED_INFORMATION
                        if not h:
                            continue
                        try:
                            pm = _PMC()
                            pm.cb = ctypes.sizeof(pm)
                            if not ps.GetProcessMemoryInfo(h, ctypes.byref(pm), pm.cb):
                                continue
                            buf = ctypes.create_unicode_buffer(520)
                            tam = ctypes.c_ulong(520)
                            if not k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(tam)):
                                continue
                            nome = _nome_bonito(buf.value, pid)
                            soma[nome] = soma.get(nome, 0.0) + pm.ws / 2**20
                        finally:
                            k.CloseHandle(h)
                    _TOP["dados"] = sorted(soma.items(), key=lambda kv: -kv[1])[:8]
            except Exception:  # noqa: BLE001
                pass
            _TOP["t"], _TOP["busy"] = time.time(), False
        threading.Thread(target=run, daemon=True).start()
    return _TOP["dados"][:n]


def _descarregar_gemma() -> bool:
    """Pede ao Ollama para tirar o Gemma da memoria (ele volta sozinho no proximo pedido, com 1-2 s a mais)."""
    try:
        jv = _jv()
        import urllib.request
        url = str(jv.OLLAMA_URL).replace("/api/chat", "/api/generate")
        req = urllib.request.Request(url, data=json.dumps({"model": jv.MODELO_LLM, "keep_alive": 0}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=8).read()
        return True
    except Exception:  # noqa: BLE001
        return False


_PESADOS = ("photoshop.exe", "afterfx.exe", "adobe premiere pro.exe", "illustrator.exe", "indesign.exe", "blender.exe",
            "davinciresolve.exe", "resolve.exe", "cinema 4d.exe", "figma.exe")


def _gemma_carregado() -> bool:
    try:
        jv = _jv()
        import urllib.request
        url = str(jv.OLLAMA_URL).replace("/api/chat", "/api/ps")
        with urllib.request.urlopen(url, timeout=2) as r:
            ms = json.load(r).get("models", [])
        return any(str(m.get("name", "")).startswith(jv.MODELO_LLM.split(":")[0]) for m in ms)
    except Exception:  # noqa: BLE001
        return False


def liberar_gemma_se_app_pesado() -> bool:
    """Se o app em primeiro plano e pesado (Photoshop, After, Premiere, Blender...), tira o Gemma da memoria
    para sobrar RAM/VRAM para ele. O Gemma volta sozinho no proximo comando de voz."""
    if not WIN:
        return False
    try:
        import jarvis_barra as _b
        h = ctypes.windll.user32.GetForegroundWindow()
        exe, _pid = _b._exe_da_janela(h) if h else ("", 0)
        if os.path.basename(exe).lower() in _PESADOS and _gemma_carregado():
            return _descarregar_gemma()
    except Exception:  # noqa: BLE001
        pass
    return False


class _Luid(ctypes.Structure):
    _fields_ = [("baixo", ctypes.c_ulong), ("alto", ctypes.c_long)]


class _TokPriv(ctypes.Structure):
    _fields_ = [("n", ctypes.c_ulong), ("luid", _Luid), ("attr", ctypes.c_ulong)]


def _purgar_standby() -> None:
    """Esvazia a lista de espera de memoria (so funciona com o Jarvis aberto como administrador; sem isso, nao faz nada)."""
    try:
        adv, k = ctypes.windll.advapi32, ctypes.windll.kernel32
        tok = ctypes.c_void_p()
        if not adv.OpenProcessToken(k.GetCurrentProcess(), 0x28, ctypes.byref(tok)):
            return
        luid = _Luid()
        adv.LookupPrivilegeValueW(None, "SeProfileSingleProcessPrivilege", ctypes.byref(luid))
        tp = _TokPriv(1, luid, 2)
        adv.AdjustTokenPrivileges(tok, False, ctypes.byref(tp), 0, None, None)
        cmd = ctypes.c_int(4)                                              # MemoryPurgeStandbyList
        ctypes.windll.ntdll.NtSetSystemInformation(80, ctypes.byref(cmd), 4)
        k.CloseHandle(tok)
    except Exception:  # noqa: BLE001
        pass


def _esvaziar_todos() -> None:
    ps, k = ctypes.windll.psapi, ctypes.windll.kernel32
    pids = (ctypes.c_ulong * 4096)()
    n = ctypes.c_ulong(0)
    ps.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(n))
    for i in range(n.value // 4):
        h = k.OpenProcess(0x0100 | 0x0400, False, pids[i])      # SET_QUOTA | QUERY_INFORMATION
        if h:
            ps.EmptyWorkingSet(h)
            k.CloseHandle(h)


def liberar_memoria(retorno, descarregar_ia: bool = True) -> None:
    """Otimiza a memoria: tira o Gemma da RAM, enxuga o Jarvis e todos os programas e limpa a lista de espera.
    Chama retorno(MB liberados)."""
    def run():
        import gc
        if not WIN:
            return retorno(0)
        antes = amostra().get("ram_usada", 0)
        try:
            if descarregar_ia:
                _descarregar_gemma()
            gc.collect()
            _esvaziar_todos()
            time.sleep(0.7)
            _esvaziar_todos()                                   # segunda passada pega o que a primeira soltou
            _purgar_standby()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1.0)
        _AM["t"] = 0
        depois = amostra().get("ram_usada", antes)
        retorno(max(0, int((antes - depois) * 1024)))
    threading.Thread(target=run, daemon=True).start()


def aparar_memoria() -> None:
    """Devolve ao Windows a memoria ociosa do Jarvis e do Ollama (o Gemma na GPU nao e afetado). Silencioso."""
    if not WIN:
        return
    import gc
    gc.collect()
    try:
        ps, k = ctypes.windll.psapi, ctypes.windll.kernel32
        eu = os.getpid()
        pids = (ctypes.c_ulong * 4096)()
        n = ctypes.c_ulong(0)
        ps.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(n))
        for i in range(n.value // 4):
            pid = pids[i]
            h = k.OpenProcess(0x0100 | 0x0400 | 0x1000, False, pid)
            if not h:
                continue
            try:
                alvo = pid == eu
                if not alvo:
                    buf = ctypes.create_unicode_buffer(520)
                    tam = ctypes.c_ulong(520)
                    if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(tam)):
                        alvo = os.path.basename(buf.value).lower().startswith("ollama")
                if alvo:
                    ps.EmptyWorkingSet(h)
            finally:
                k.CloseHandle(h)
    except Exception:  # noqa: BLE001
        pass


# =============================================================== utilitarios de desenho
def _barra(p, rect, frac, cor, alt=6.0):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 36) if _tema_claro() else QColor(255, 255, 255, 28))
    p.drawRoundedRect(QRectF(rect.left(), rect.center().y() - alt / 2, rect.width(), alt), alt / 2, alt / 2)
    p.setBrush(cor)
    p.drawRoundedRect(QRectF(rect.left(), rect.center().y() - alt / 2, max(alt, rect.width() * max(0.0, min(1.0, frac))), alt), alt / 2, alt / 2)


def _texto(p, il, rect, txt, tam, cor, peso=QFont.Normal, alin=Qt.AlignLeft | Qt.AlignVCenter, elide=True):
    f = _m().fonte(tam, peso)
    p.setFont(f)
    p.setPen(cor)
    if elide:
        txt = QFontMetrics(f).elidedText(str(txt), Qt.ElideRight, int(rect.width()))
    p.drawText(rect, alin, txt)


BRANCO, CINZA, CINZA2 = QColor(245, 247, 255), QColor(150, 158, 182), QColor(120, 128, 150)


# =============================================================== atalhos rapidos
PRESETS = [("Explorador", "app", "explorer"), ("Chrome", "app", "Chrome"), ("Claude", "site", "claude.ai"), ("Figma", "site", "figma.com"),
           ("Photoshop", "app", "Photoshop"), ("Illustrator", "app", "Illustrator"), ("Spotify", "app", "Spotify"),
           ("VS Code", "app", "Visual Studio Code"), ("Obsidian", "app", "Obsidian"), ("ClickUp", "app", "ClickUp"),
           ("WhatsApp", "site", "web.whatsapp.com"), ("Gmail", "site", "mail.google.com"), ("YouTube", "site", "youtube.com"),
           ("Trello", "site", "trello.com"), ("ChatGPT", "site", "chatgpt.com"), ("Configurações", "app", "Configurações")]
PADRAO = ["Explorador", "Chrome", "Claude", "Figma", "Photoshop", "Spotify"]
CORES = [(88, 190, 255), (255, 170, 80), (177, 130, 255), (61, 220, 151), (255, 120, 150), (255, 205, 80)]


_ALIAS_ICONE = {"Explorador": ["Explorador de Arquivos", "File Explorer"], "Chrome": ["Google Chrome"], "Claude": ["Claude"],
                "Figma": ["Figma"], "Photoshop": ["Adobe Photoshop", "Photoshop"], "Illustrator": ["Adobe Illustrator", "Illustrator"],
                "Spotify": ["Spotify"], "VS Code": ["Visual Studio Code"], "Configurações": ["Configurações", "Settings"]}
_ICO_ATALHO: dict = {}
_FAV_BUSCANDO: set = set()


def _pm_favicon(dominio):
    """Favicon do site (baixado uma vez para jarvis_icones/). None enquanto nao existir."""
    import os
    pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_icones")
    arq = os.path.join(pasta, "fav_" + dominio.replace("/", "_") + ".png")
    if os.path.exists(arq):
        pm = QPixmap(arq)
        return None if pm.isNull() else pm
    if dominio not in _FAV_BUSCANDO:
        _FAV_BUSCANDO.add(dominio)

        def run():
            try:
                os.makedirs(pasta, exist_ok=True)
                dados = _jv()._baixar("https://www.google.com/s2/favicons?domain=" + dominio + "&sz=64")
                if dados:
                    with open(arq, "wb") as f:
                        f.write(dados)
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=run, daemon=True).start()
    return None


def icone_atalho(nome, tipo, alvo):
    """Icone real do atalho: o do menu Iniciar do Windows (mesmo dos apps), ou o favicon se for so um site."""
    nome_k = nome if tipo != "appid" else "id:" + alvo
    c = _ICO_ATALHO.get(nome_k)
    if c is not None and not isinstance(c, float):
        return c
    if isinstance(c, float) and time.time() < c:
        return None
    pm = None
    try:
        pop = _pop()
        if pop is not None and tipo == "appid":
            pm = pop.icone_app({"id": alvo, "nome": nome})
        elif pop is not None:
            pm = pop.icone_por_nome(_nomes_app(nome, tipo, alvo))
        if pm is None and nome == "Explorador":
            from PySide6.QtWidgets import QFileIconProvider
            from PySide6.QtCore import QFileInfo
            ex = __import__("os").path.join(__import__("os").environ.get("SystemRoot", r"C:\\Windows"), "explorer.exe")
            ic = QFileIconProvider().icon(QFileInfo(ex))
            if not ic.isNull():
                pm = ic.pixmap(64, 64)
        if pm is None and tipo == "site":
            pm = _pm_favicon(alvo)
    except Exception:  # noqa: BLE001
        pm = None
    _ICO_ATALHO[nome_k] = pm if (pm is not None and not pm.isNull()) else time.time() + 4
    return _ICO_ATALHO[nome_k] if not isinstance(_ICO_ATALHO[nome_k], float) else None


_POP_PRONTO = [False]


def _pop():
    """Modulo dos icones do menu Iniciar. Carrega na primeira vez e pede ao Windows a lista de apps e os icones
    (antes so carregava se a barra de apps tivesse sido aberta, e os atalhos ficavam com a letra no lugar do icone)."""
    m = sys.modules.get("jarvis_popups")
    if m is None:
        try:
            import jarvis_popups as m
        except Exception:  # noqa: BLE001
            return None
    if not _POP_PRONTO[0]:
        _POP_PRONTO[0] = True
        try:
            m.preparar()
        except Exception:  # noqa: BLE001
            pass
    return m


def _nomes_app(nome, tipo, alvo) -> list:
    return _ALIAS_ICONE.get(nome, []) + ([alvo] if tipo == "app" else []) + [nome]


def atalhos_ativos() -> list:
    """Lista (nome, tipo, alvo). Entradas: nome de um preset (texto) ou um app escolhido na Central ({"nome","id"})."""
    brutos = _cfg().get("atalhos_rapidos")
    if not isinstance(brutos, list):
        brutos = PADRAO
    por_nome = {n: (n, t, a) for n, t, a in PRESETS}
    saida = []
    for it in brutos:
        if isinstance(it, dict) and it.get("id"):
            saida.append((str(it.get("nome", "App")), "appid", str(it["id"])))
        elif it in por_nome:
            saida.append(por_nome[it])
    return saida


def abrir_atalho(nome, tipo, alvo) -> None:
    """Abre o APLICATIVO instalado (do menu Iniciar do Windows) sempre que existir; so cai no site se nao houver app."""
    def run():
        try:
            pop = _pop()
            if tipo == "appid":
                pop._abrir_app({"id": alvo})
                return
            app = pop.achar_app(_nomes_app(nome, tipo, alvo)) if pop is not None else None
            if app is not None:
                pop._abrir_app(app)
                return
            _jv().executar_acao({"tipo": "abrir_site" if tipo == "site" else "abrir_app", "alvo": alvo})
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=run, daemon=True).start()


def alternar_atalho(nome) -> None:
    cur = _cfg().get("atalhos_rapidos")
    cur = list(cur) if isinstance(cur, list) else list(PADRAO)
    if nome in cur:
        cur.remove(nome)
    elif len(cur) < 6:
        cur.append(nome)
    _salvar("atalhos_rapidos", cur)


def faixa_atalhos(il, p, rect) -> None:
    """Fileira 'Atalhos rapidos' (usada no Inicio)."""
    _texto(p, il, QRectF(rect.left() + 2, rect.top(), 200, 16), "Atalhos rápidos", 8.5, QColor(200, 206, 224), QFont.DemiBold)
    _texto(p, il, QRectF(rect.left() + 104, rect.top(), 120, 16), "· 1 clique", 8, CINZA2)
    pers = QRectF(rect.right() - 92, rect.top() - 2, 92, 20)
    _texto(p, il, pers, "Personalizar", 8, CINZA, QFont.DemiBold, Qt.AlignRight | Qt.AlignVCenter)
    il.alvos.append((pers, lambda: il.abrir_central("atalhos")))
    itens = atalhos_ativos()[:6]
    if not itens:
        return
    gap = 8.0
    w = (rect.width() - gap * (len(itens) - 1)) / len(itens)
    y = rect.top() + 22
    h = rect.height() - 22
    for i, (nome, tipo, alvo) in enumerate(itens):
        r = QRectF(rect.left() + i * (w + gap), y, w, h)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(QColor(255, 255, 255, 12))
        p.drawRoundedRect(r, 12, 12)
        cor = QColor(*CORES[i % len(CORES)])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(cor.red(), cor.green(), cor.blue(), 60))
        bad = QRectF(r.left() + 10, r.center().y() - 11, 22, 22)
        pm = icone_atalho(nome, tipo, alvo)
        if pm is not None:
            p.drawPixmap(bad.toRect(), pm.scaled(44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            p.drawRoundedRect(bad, 7, 7)
            _texto(p, il, bad, nome[:1].upper(), 9, cor.lighter(130), QFont.Bold, Qt.AlignCenter)
        _texto(p, il, QRectF(bad.right() + 7, r.top(), r.width() - 48, r.height()), nome, 9, QColor(235, 238, 248), QFont.DemiBold)
        il.alvos.append((r, lambda n=nome, t=tipo, a=alvo: abrir_atalho(n, t, a)))


def pagina_atalhos(il, p, area) -> None:
    _texto(p, il, QRectF(area.left() + 16, area.top() + 10, 300, 22), "Atalhos rápidos", 12, BRANCO, QFont.DemiBold)
    _texto(p, il, QRectF(area.left() + 16, area.top() + 32, area.width() - 32, 16),
           "Toque para ligar ou desligar. Os escolhidos aparecem no Início (até 8; os 6 primeiros ficam visíveis).", 8.5, CINZA)
    ativos = [n for n, _, _ in atalhos_ativos()]
    fm = QFontMetrics(_m().fonte(9, QFont.DemiBold))
    x, y = area.left() + 16, area.top() + 64
    for nome, tipo, alvo in PRESETS:
        w = fm.horizontalAdvance(nome) + 34
        if x + w > area.right() - 16:
            x, y = area.left() + 16, y + 38
        r = QRectF(x, y, w, 30)
        on = nome in ativos
        p.setPen(QPen(_m()._ac2(170) if on else QColor(255, 255, 255, 30), 1))
        p.setBrush(_m()._ac(110) if on else QColor(255, 255, 255, 12))
        p.drawRoundedRect(r, 15, 15)
        if on:
            p.setPen(QPen(QColor(255, 255, 255), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(QPointF(r.left() + 11, r.center().y()), QPointF(r.left() + 15, r.center().y() + 4))
            p.drawLine(QPointF(r.left() + 15, r.center().y() + 4), QPointF(r.left() + 21, r.center().y() - 4))
        _texto(p, il, QRectF(r.left() + 25, r.top(), r.width() - 28, r.height()), nome, 9, BRANCO if on else QColor(185, 191, 210), QFont.DemiBold)
        il.alvos.append((r, lambda n=nome: alternar_atalho(n)))
        x += w + 8
    _texto(p, il, QRectF(area.left() + 16, area.bottom() - 28, area.width() - 32, 16),
           "Para outro programa, diga: \"Jarvis, abre o ...\"  ·  os apps abrem pelo nome instalado no Windows", 8, CINZA2)


# =============================================================== sistema
def _cartao_metrica(il, p, rect, icone, titulo, valor, sub, frac, cor):
    il._cartao(p, rect)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(cor.red(), cor.green(), cor.blue(), 55))
    p.drawRoundedRect(QRectF(rect.left() + 14, rect.top() + 13, 18, 18), 6, 6)
    _m().desenhar_icone(p, icone, rect.left() + 23, rect.top() + 22, 4.6, cor.lighter(140))
    _texto(p, il, QRectF(rect.left() + 38, rect.top() + 10, rect.width() - 50, 24), titulo, 8.5, CINZA, QFont.DemiBold)
    _texto(p, il, QRectF(rect.left() + 16, rect.top() + 36, rect.width() - 30, 32), valor, 19, BRANCO, QFont.Bold)
    if frac is not None:
        _barra(p, QRectF(rect.left() + 16, rect.bottom() - 30, rect.width() - 32, 8), frac, cor, 6)
    _texto(p, il, QRectF(rect.left() + 16, rect.bottom() - 22, rect.width() - 30, 16), sub, 8, CINZA2)


def _cartao_vram(cor) -> tuple:
    u, t, g = vram()
    if not t:
        return ("atalhos", "VRAM", "—", "sem placa NVIDIA detectada", None, cor)
    return ("atalhos", "VRAM", f"{100 * u / t:.0f}%", f"{u:.1f} de {t:.1f} GB · GPU {g:.0f}%", u / t, cor)


def _metrica_compacta(il, p, r, icone, titulo, valor, sub, frac, cor) -> None:
    """Cartao de metrica baixinho (quadro do Inicio): icone + titulo, numero grande, barra e detalhe."""
    il._cartao(p, r)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(cor.red(), cor.green(), cor.blue(), 55))
    p.drawRoundedRect(QRectF(r.left() + 12, r.top() + 11, 16, 16), 5, 5)
    _m().desenhar_icone(p, icone, r.left() + 20, r.top() + 19, 4.1, cor.lighter(140))
    _texto(p, il, QRectF(r.left() + 34, r.top() + 9, r.width() - 42, 20), titulo, 7.8, CINZA, QFont.DemiBold)
    _texto(p, il, QRectF(r.left() + 12, r.top() + 28, r.width() - 20, 26), valor, 16, BRANCO, QFont.Bold)
    if frac is not None:
        _barra(p, QRectF(r.left() + 12, r.bottom() - 27, r.width() - 24, 6), max(0.0, min(1.0, frac)), cor, 4)
    _texto(p, il, QRectF(r.left() + 12, r.bottom() - 19, r.width() - 20, 14), sub, 7.3, CINZA2)


def pagina_sistema(il, p, area) -> None:
    """Saude do PC no quadro do Inicio: 6 metricas numa fileira; embaixo, quem mais usa memoria e o Otimizar."""
    a = amostra()
    gap = 8.0
    azul, roxo, verde, ambar, rosa = QColor(88, 190, 255), QColor(177, 130, 255), QColor(61, 220, 151), QColor(255, 190, 80), QColor(255, 120, 150)
    bat = a.get("bat")
    h = int(a.get("ligado_s", 0) // 3600)
    m = int(a.get("ligado_s", 0) % 3600 // 60)
    lig = f"{h}h {m}min" if h else f"{m}m"
    cartoes = [
        ("sistema", "CPU", f"{a.get('cpu', 0):.0f}%", f"ligado há {lig}", a.get("cpu", 0) / 100, azul),
        ("memoria", "MEMÓRIA", f"{a.get('ram_pct', 0):.0f}%", f"{a.get('ram_usada', 0):.1f} de {a.get('ram_tot', 0):.1f} GB", a.get("ram_pct", 0) / 100, roxo),
        ("dispositivos", "REDE", "↓ " + _vel(a.get("baixa", 0)), "↑ " + _vel(a.get("sobe", 0)), None, verde),
        ("shelf", "DISCO", "—" if not a.get("disco_pct") else f"{a.get('disco_pct', 0):.0f}%", f"{a.get('disco_livre', 0):.0f} GB livres", a.get("disco_pct", 0) / 100, ambar),
        ("habitos", "BATERIA", "—" if bat is None else f"{bat}%", "PC de mesa" if bat is None else ("carregando" if a.get("carregando") else "na bateria"),
         None if bat is None else bat / 100, verde),
        _cartao_vram(rosa),
    ]
    larg = (area.width() - 5 * gap) / 6
    alt = 86.0 if area.height() < 220 else 98.0
    for i, (ic, tit, val, sub, fr, cor) in enumerate(cartoes):
        _metrica_compacta(il, p, QRectF(area.left() + i * (larg + gap), area.top(), larg, alt), ic, tit, val, sub, fr, cor)
    y = area.top() + alt + gap
    baixo_h = max(60.0, area.bottom() - y)
    larg_bt = 2 * larg + gap
    # quem mais usa memoria (lista de 5, numa coluna)
    lista = QRectF(area.left(), y, area.width() - larg_bt - gap, baixo_h)
    il._cartao(p, lista)
    _texto(p, il, QRectF(lista.left() + 14, lista.top() + 8, 260, 18), "MAIS USAM MEMÓRIA", 7.8, CINZA, QFont.DemiBold)
    top = top_processos(5)
    if top:
        mx = max(v for _, v in top) or 1.0
        lin = min(20.0, (lista.height() - 30) / max(1, len(top)))
        for i, (nome, mb) in enumerate(top):
            yy = lista.top() + 26 + i * lin
            _texto(p, il, QRectF(lista.left() + 14, yy, 150, lin), nome, 8.5, BRANCO, QFont.DemiBold)
            _barra(p, QRectF(lista.left() + 172, yy + lin / 2 - 3, lista.width() - 172 - 92, 6), mb / mx, rosa if i == 0 else roxo, 4)
            _texto(p, il, QRectF(lista.right() - 84, yy, 70, lin), f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb:.0f} MB",
                   8, CINZA2, alin=Qt.AlignRight | Qt.AlignVCenter)
    else:
        _texto(p, il, QRectF(lista.left() + 14, lista.top() + 32, 300, 18), "Lendo os processos…", 9, CINZA2)
    # Otimizar memoria: cartao inteiro clicavel
    botao = QRectF(lista.right() + gap, y, larg_bt, baixo_h)
    liberando = getattr(il, "_liberando", None)
    msg = getattr(il, "_liberou", "")
    p.setPen(QPen(QColor(177, 130, 255, 90), 1))
    p.setBrush(QColor(177, 130, 255, 26 if not liberando else 10))
    p.drawRoundedRect(botao, 14, 14)
    c = QPointF(botao.left() + 30, botao.top() + 34)
    raio = QPainterPath()                                          # raio: icone de "otimizar"
    raio.moveTo(c.x() + 3, c.y() - 11)
    raio.lineTo(c.x() - 7, c.y() + 2)
    raio.lineTo(c.x() - 1, c.y() + 2)
    raio.lineTo(c.x() - 3, c.y() + 11)
    raio.lineTo(c.x() + 7, c.y() - 2)
    raio.lineTo(c.x() + 1, c.y() - 2)
    raio.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(roxo.lighter(130) if not liberando else QColor(150, 150, 170))
    p.drawPath(raio)
    _texto(p, il, QRectF(botao.left() + 50, botao.top() + 20, botao.width() - 60, 28),
           "Otimizando…" if liberando else "Otimizar memória", 11, BRANCO, QFont.DemiBold)
    _texto(p, il, QRectF(botao.left() + 18, botao.top() + 56, botao.width() - 32, botao.height() - 66),
           msg or "Libera a memória que os programas parados estão segurando. Nada é fechado.", 8, CINZA,
           alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)

    def _clicou():
        if getattr(il, "_liberando", None):
            return
        il._liberando, il._liberou = True, ""
        livre_ia = getattr(il, "estado", "ocioso") == "ocioso"          # nao tira o Gemma no meio de uma resposta

        def fim(mb):
            il._liberando = None
            now = amostra().get("ram_pct", 0)
            il._liberou = (f"Liberei {mb} MB  ·  memória em {now:.0f}%" if mb > 50 else "Já estava enxuto")
        liberar_memoria(fim, descarregar_ia=livre_ia)
    il.alvos.append((botao, _clicou))


# =============================================================== foco com tarefas
def _ler(arq, padrao):
    try:
        with open(arq, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return padrao


def _gravar(arq, dado) -> None:
    try:
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(dado, f, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        pass


def tarefas() -> list:
    return _ler(ARQ_TAREFAS, [])


def tarefa_add(txt: str) -> None:
    txt = txt.strip()
    if txt:
        t = tarefas()
        t.append({"t": txt[:120], "ok": False})
        _gravar(ARQ_TAREFAS, t[-40:])


def tarefa_alternar(i: int) -> None:
    t = tarefas()
    if 0 <= i < len(t):
        t[i]["ok"] = not t[i]["ok"]
        _gravar(ARQ_TAREFAS, t)


def tarefa_apagar(i: int) -> None:
    t = tarefas()
    if 0 <= i < len(t):
        t.pop(i)
        _gravar(ARQ_TAREFAS, t)


def pagina_foco(il, p, area) -> None:
    d = il._hab()
    esq = QRectF(area.left(), area.top(), 330, area.height())
    dir_ = QRectF(esq.right() + 12, area.top(), area.right() - esq.right() - 12, area.height())
    il._cartao(p, esq)
    il._cartao(p, dir_)
    if not d:
        il._vazio(p, esq, "Modo foco indisponível.")
    else:
        f = d["foco"]
        azul, verde = _m()._ac(), QColor(61, 220, 151)
        ativo = bool(f["fase"])
        cor = verde if f["fase"] == "pausa" else azul
        # abas Foco / Pausa (em cima, a esquerda) + play (em cima, a direita)
        for k, (rot, fase) in enumerate((("Foco", "foco"), ("Pausa", "pausa"))):
            r = QRectF(esq.left() + 16 + k * 76, esq.top() + 14, 70, 24)
            on = (f["fase"] == fase) or (not ativo and fase == "foco")
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(245, 247, 255) if on else QColor(255, 255, 255, 14))
            p.drawRoundedRect(r, 12, 12)
            _texto(p, il, r, rot, 8.5, QColor(18, 22, 40) if on else CINZA, QFont.DemiBold, Qt.AlignCenter)
        m, s_ = divmod(int(f["restante"]) if ativo else 25 * 60, 60)
        _texto(p, il, QRectF(esq.left() + 16, esq.top() + 44, 200, 48), f"{m:02d}:{s_:02d}", 30, BRANCO if ativo else CINZA, QFont.Bold)
        pb = QRectF(esq.right() - 16 - 40, esq.top() + 48, 40, 40)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(245, 247, 255))
        p.drawEllipse(pb)
        _m().desenhar_icone(p, "pause" if ativo else "play", pb.center().x() + (0 if ativo else 1.5), pb.center().y(), 5.6, QColor(18, 22, 40))
        il.alvos.append((pb, (lambda: il._hab_acao("foco_parar")) if ativo else (lambda: il._hab_acao("foco_iniciar", 25))))
        frac = f["restante"] / max(1, f["dur"]) if ativo else 1.0
        _barra(p, QRectF(esq.left() + 16, esq.top() + 98, esq.width() - 32, 5), frac, cor, 5)
        if not ativo:
            for k, mins in enumerate((15, 25, 50)):
                il._botao_painel(p, QRectF(esq.left() + 16 + k * 62, esq.top() + 114, 56, 22), f"{mins} min", mins == 25,
                                 lambda mm=mins: il._hab_acao("foco_iniciar", mm))
        # hoje: texto + bolinhas na mesma linha
        _texto(p, il, QRectF(esq.right() - 16 - 150, esq.top() + 14, 150, 24),
               f"Hoje: {f['blocos']} bloco{'s' if f['blocos'] != 1 else ''} · {f['min']} min",
               8, QColor(200, 206, 224), QFont.DemiBold, Qt.AlignRight | Qt.AlignVCenter)
        # semana (barrinhas baixas no rodape)
        sem = f["semana"]
        topo = max([v for _, v in sem] + [60])
        by, bh = esq.bottom() - 18, max(16.0, esq.bottom() - 18 - (esq.top() + 146))
        passo = (esq.width() - 32) / 7
        for i, (lab, v) in enumerate(sem):
            hh = bh * v / topo
            p.setPen(Qt.NoPen)
            p.setBrush(azul if i == len(sem) - 1 else _m()._ac(110))
            p.drawRoundedRect(QRectF(esq.left() + 16 + i * passo + (passo - 18) / 2, by - max(3, hh), 18, max(3, hh)), 4, 4)
            _texto(p, il, QRectF(esq.left() + 16 + i * passo, by + 2, passo, 12), lab, 7, CINZA, QFont.Normal, Qt.AlignCenter)
    # tarefas
    ts = tarefas()
    feitas = sum(1 for t in ts if t["ok"])
    _texto(p, il, QRectF(dir_.left() + 18, dir_.top() + 14, 120, 22), "Tarefas", 11.5, BRANCO, QFont.DemiBold)
    _texto(p, il, QRectF(dir_.left() + 90, dir_.top() + 16, 120, 18), f"{feitas}/{len(ts)} feitas", 8.5, CINZA)
    y = dir_.top() + 48
    cab = dir_.bottom() - 52
    if not ts:
        _texto(p, il, QRectF(dir_.left() + 18, y + 6, dir_.width() - 36, 40), "Nenhuma tarefa ainda. Escreva abaixo e aperte Enter.", 9, CINZA, QFont.Normal,
               Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, False)
    for i, t in enumerate(ts):
        if y + 30 > cab:
            break
        circ = QRectF(dir_.left() + 18, y + 6, 18, 18)
        p.setPen(QPen(QColor(255, 255, 255, 90) if not t["ok"] else QColor(61, 220, 151), 1.6))
        p.setBrush(QColor(61, 220, 151) if t["ok"] else Qt.NoBrush)
        p.drawEllipse(circ)
        if t["ok"]:
            p.setPen(QPen(QColor(10, 30, 20), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(QPointF(circ.left() + 4.5, circ.center().y()), QPointF(circ.left() + 8, circ.center().y() + 3.2))
            p.drawLine(QPointF(circ.left() + 8, circ.center().y() + 3.2), QPointF(circ.left() + 13.5, circ.center().y() - 3.5))
        linha = QRectF(dir_.left() + 44, y, dir_.width() - 44 - 40, 30)
        _texto(p, il, linha, t["t"], 9.5, CINZA2 if t["ok"] else QColor(235, 238, 248))
        if t["ok"]:
            fm = QFontMetrics(_m().fonte(9.5))
            w = min(linha.width(), fm.horizontalAdvance(t["t"]))
            p.setPen(QPen(CINZA2, 1))
            p.drawLine(QPointF(linha.left(), linha.center().y()), QPointF(linha.left() + w, linha.center().y()))
        x = QRectF(dir_.right() - 36, y + 5, 20, 20)
        _texto(p, il, x, "×", 12, QColor(120, 128, 150), QFont.Normal, Qt.AlignCenter)
        il.alvos.append((QRectF(dir_.left() + 12, y, dir_.width() - 56, 30), lambda ii=i: tarefa_alternar(ii)))
        il.alvos.append((x.adjusted(-3, -3, 3, 3), lambda ii=i: tarefa_apagar(ii)))
        y += 32
    il._campo_em(il.foco_campo, QRectF(dir_.left() + 14, dir_.bottom() - 42, dir_.width() - 28 - 44, 30))
    plus = QRectF(dir_.right() - 14 - 34, dir_.bottom() - 44, 34, 34)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 26))
    p.drawEllipse(plus)
    _texto(p, il, plus, "+", 15, BRANCO, QFont.Normal, Qt.AlignCenter)
    il.alvos.append((plus, il._foco_enviar))


# =============================================================== copiados com busca
def _fixados() -> list:
    return _ler(ARQ_FIXADOS, [])


def _fixar(txt: str) -> None:
    f = _fixados()
    if txt in f:
        f.remove(txt)
    else:
        f.insert(0, txt)
    _gravar(ARQ_FIXADOS, f[:30])


def _tipo(txt: str) -> str:
    t = txt.strip()
    if re.match(r"^(https?://|www\.)\S+$", t):
        return "Link"
    if re.match(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$", t):
        return "Cor"
    return "Texto"


def pagina_copiados(il, p, area) -> None:
    filtro = getattr(il, "_cop_filtro", "Todos")
    fixados = _fixados()
    todos = list(il.copiados) + [f for f in fixados if f not in il.copiados]
    busca = il.cop_busca.text().strip().lower()
    il._campo_em(il.cop_busca, QRectF(area.left() + 8, area.top() + 8, area.width() - 16, 30))
    fm = QFontMetrics(_m().fonte(8.5, QFont.DemiBold))
    contagem = {"Todos": len(todos), "Fixados": len(fixados), "Links": sum(1 for t in todos if _tipo(t) == "Link"),
                "Cores": sum(1 for t in todos if _tipo(t) == "Cor"), "Texto": sum(1 for t in todos if _tipo(t) == "Texto")}
    x = area.left() + 8
    for nome, n in contagem.items():
        rot = f"{nome} {n}"
        w = fm.horizontalAdvance(rot) + 22
        r = QRectF(x, area.top() + 46, w, 24)
        on = filtro == nome
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(QColor(245, 247, 255) if on else QColor(255, 255, 255, 12))
        p.drawRoundedRect(r, 12, 12)
        _texto(p, il, r, rot, 8.5, QColor(18, 22, 40) if on else QColor(185, 191, 210), QFont.DemiBold, Qt.AlignCenter)
        il.alvos.append((r, lambda nn=nome: setattr(il, "_cop_filtro", nn)))
        x += w + 6

    def passa(t):
        if filtro == "Fixados" and t not in fixados:
            return False
        if filtro == "Links" and _tipo(t) != "Link":
            return False
        if filtro == "Cores" and _tipo(t) != "Cor":
            return False
        if filtro == "Texto" and _tipo(t) != "Texto":
            return False
        return not busca or busca in t.lower()
    itens = [t for t in todos if passa(t)]
    itens.sort(key=lambda t: t not in fixados)
    y = area.top() + 80
    if not itens:
        _texto(p, il, QRectF(area.left() + 16, y + 6, area.width() - 32, 40),
               "Nada por aqui. Copie um texto, link ou cor e ele aparece." if not busca else "Nada encontrado nessa busca.", 9, CINZA, QFont.Normal,
               Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, False)
    col_w = (area.width() - 16 - 8) / 2           # duas colunas: cabe o dobro numa tela so
    linhas = max(1, int((area.bottom() - 18 - y + 4) // 38))
    cabem = linhas * 2
    if len(itens) > cabem:
        _texto(p, il, QRectF(area.right() - 130, area.top() + 46, 122, 24), f"+{len(itens) - cabem} mais · busque acima",
               7.5, CINZA2, QFont.Normal, Qt.AlignRight | Qt.AlignVCenter)
    y0 = y
    for n_i, t in enumerate(itens):
        if n_i >= cabem:
            break
        col, lin = divmod(n_i, linhas)
        y = y0 + lin * 38
        r = QRectF(area.left() + 8 + col * (col_w + 8), y, col_w, 34)
        fix = t in fixados
        p.setPen(QPen(_m()._ac2(120) if fix else QColor(255, 255, 255, 22), 1))
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawRoundedRect(r, 11, 11)
        tipo = _tipo(t)
        tag = QRectF(r.left() + 10, r.top() + 8, 40, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 22))
        p.drawRoundedRect(tag, 6, 6)
        _texto(p, il, tag, tipo, 7.5, QColor(200, 206, 224), QFont.DemiBold, Qt.AlignCenter)
        if tipo == "Cor":
            p.setBrush(QColor(t.strip()))
            p.drawEllipse(QRectF(r.right() - 84, r.center().y() - 7, 14, 14))
        _texto(p, il, QRectF(tag.right() + 10, r.top(), r.width() - 160 - 20, r.height()), " ".join(t.split()), 9, QColor(235, 238, 248))
        pin = QRectF(r.right() - 64, r.top() + 5, 24, 24)
        _m().desenhar_icone(p, "foco", pin.center().x(), pin.center().y(), 4.6, _m()._ac2() if fix else QColor(130, 138, 160))
        cp = QRectF(r.right() - 34, r.top() + 5, 24, 24)
        _m().desenhar_icone(p, "copiados", cp.center().x(), cp.center().y(), 4.6, QColor(170, 178, 200))
        il.alvos.append((pin, lambda tt=t: _fixar(tt)))
        il.alvos.append((r, lambda tt=t: __import__("PySide6.QtWidgets", fromlist=["QApplication"]).QApplication.clipboard().setText(tt)))
    _texto(p, il, QRectF(area.left() + 14, area.bottom() - 18, area.width() - 28, 12),
           "Clique para copiar de novo. Fixados ficam salvos; o resto só na memória. Senhas de gerenciadores são ignoradas.", 7.5, CINZA2)


# =============================================================== inicio em blocos
def _tema_claro() -> bool:
    return bool(_cfg().get("tema_claro"))


def _cores():
    """(texto, texto2, cartao_borda) conforme tema_claro; padrao escuro."""
    if _tema_claro():   # contraste de verdade: cinza-claro sumia sobre o fundo claro
        return QColor(12, 16, 24), QColor(50, 58, 74), QColor(0, 0, 0, 46)
    return BRANCO, CINZA, QColor(255, 255, 255, 22)


_VOL_SIS = {"pct": None, "t": 0.0}


def volume_sistema() -> float | None:
    """Volume geral do Windows (0-100) via pycaw; None se indisponivel. Cache de 2 s."""
    if time.time() - _VOL_SIS["t"] < 2.0:
        return _VOL_SIS["pct"]
    _VOL_SIS["t"] = time.time()
    try:
        import jarvis_popups
        _VOL_SIS["pct"] = float(jarvis_popups._endpoint().GetMasterVolumeLevelScalar()) * 100.0
    except Exception:  # noqa: BLE001
        _VOL_SIS["pct"] = None
    return _VOL_SIS["pct"]


def definir_volume_sistema(pct: float) -> None:
    _VOL_SIS.update(pct=max(0.0, min(100.0, pct)), t=time.time())
    def run():
        try:
            import jarvis_popups
            jarvis_popups._endpoint().SetMasterVolumeLevelScalar(_VOL_SIS["pct"] / 100.0, None)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=run, daemon=True).start()


TOPO_FIXO_H = 32.0      # faixa de cima (hora, Wi-Fi, volume, lua, sino, engrenagem): fica parada em todas as paginas


def topo_inicio(il, p, area) -> None:
    """Faixa de cima do painel (modelo Kobi): hora data Wi-Fi Bluetooth volume bateria | lua sino engrenagem.
    Desenhada uma vez, fora do deslize das paginas."""
    m = _m()
    acento = m.cor_estado("ocioso")
    txt, txt2, borda = _cores()
    claro = _tema_claro()
    agora = dt.datetime.now()
    dias = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
    meses_curto = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
    cy = area.top() + 12
    x = area.left()

    def _item(texto, tam=9, cor=None, peso=QFont.Normal, folga=14):
        nonlocal x
        w = QFontMetrics(m.fonte(tam, peso)).horizontalAdvance(texto)
        _texto(p, il, QRectF(x, area.top(), w + 2, 24), texto, tam, cor or txt2, peso, elide=False)
        x += w + folga
        return w

    _item(agora.strftime("%H:%M"), 13, txt, QFont.DemiBold, 10)
    _item(f"{dias[agora.weekday()]}, {agora.day} de {meses_curto[agora.month - 1]}", 9, txt2, folga=16)
    # Wi-Fi: sem SSID coletado no repo; mostra estado pela velocidade de rede ja amostrada (amostra)
    try:
        am = amostra()
    except Exception:  # noqa: BLE001
        am = {}
    m.desenhar_icone_svg(p, "wifi", x + 9, cy, 19, txt2)
    x += 24
    wifi_x = x
    _item("Wi-Fi" + (f"  ↓ {_vel(am.get('baixa', 0))}" if am.get("baixa") else ""), 9, txt2, folga=16)
    il.alvos.append((QRectF(wifi_x - 18, area.top(), x - wifi_x, 24), lambda: il._ir_para(17)))
    # Bluetooth: dispositivos ja coletados em il.dados["bluetooth"]
    bt = [d for d in (il.dados.get("bluetooth") or []) if d.get("conectado")]
    m.desenhar_icone_svg(p, "bluetooth", x + 8, cy, 18, acento if bt else txt2)
    x += 22
    bt_x = x
    bats = [d["bateria"] for d in bt if d.get("bateria") is not None]
    _item(f"{len(bt)}" + (f" · {min(bats)}%" if bats else "") if bt else "—", 9, txt2, folga=16)
    il.alvos.append((QRectF(bt_x - 16, area.top(), x - bt_x, 24), lambda: il._ir_para(16)))
    # volume compacto junto das infos (slider pequeno clicavel, nao gigante a direita)
    vol = volume_sistema()
    m.desenhar_icone_svg(p, "audio", x + 9, cy, 19, txt2)
    x += 24
    vr = QRectF(x, cy - 2.5, 64, 5)
    il.vol_sis_rect = vr
    _barra(p, vr, (vol or 0) / 100.0, acento, 5)
    if vol is not None:
        p.setPen(Qt.NoPen); p.setBrush(acento)
        p.drawEllipse(QPointF(vr.left() + vr.width() * vol / 100.0, vr.center().y()), 4.5, 4.5)
    x = vr.right() + 8
    _item(f"{vol:.0f}%" if vol is not None else "—", 9, txt, QFont.DemiBold, folga=16)
    # bateria do PC (amostra/GetSystemPowerStatus); some em PC de mesa
    if am.get("bat") is not None:
        m.desenhar_icone_svg(p, "bateria", x + 10, cy, 20, txt2)
        x += 26
        _item(f"{am['bat']}%", 9, txt2, folga=8)
    # direita: tema claro/escuro, sino (lembretes), engrenagem (Central)
    def _alternar_tema():
        _salvar("tema_claro", not _tema_claro())
        try:
            m._CFG["t"] = 0.0          # ilha relê a config na hora
        except Exception:  # noqa: BLE001
            pass
        il.update()

    botoes = [("sol" if claro else "lua", _alternar_tema),
              ("lembretes", lambda: il._ir_para(9)),
              ("engrenagem", lambda: il.abrir_central("inicio"))]
    bx = area.right() - len(botoes) * 40
    for nome_ic, fn in botoes:
        rect = QRectF(bx, area.top(), 36, 24)
        m.desenhar_icone_svg(p, nome_ic, rect.center().x(), cy, 20, txt2)
        il.alvos.append((rect, fn))
        bx += 40


_GOOGLE_AGENDA = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"><path fill="#fff" d="M152.637 47.363H47.363v105.273h105.273z"/>'
    '<path fill="#EA4335" d="M152.637 200L200 152.637h-47.363z"/><path fill="#FBBC04" d="M200 47.363h-47.363v105.273H200z"/>'
    '<path fill="#34A853" d="M152.637 152.637H47.363V200h105.273z"/>'
    '<path fill="#188038" d="M0 152.637v31.576C0 192.937 7.063 200 15.788 200h31.576v-47.363z"/>'
    '<path fill="#1967D2" d="M200 47.363V15.788C200 7.063 192.937 0 184.212 0h-31.576v47.363z"/>'
    '<path fill="#4285F4" d="M15.788 0C7.063 0 0 7.063 0 15.788v136.85h47.363V47.363h105.273V0z"/>'
    '<path fill="none" stroke="#4285F4" stroke-width="11" d="M68 82c3-10 12-13 19-13 10 0 17 6 17 14 0 9-8 14-18 14 11 0 20 5 20 15 '
    '0 9-8 16-19 16-9 0-18-4-21-15M118 80l16-11v60"/></svg>')
_REND_GAGENDA: list = []


def _icone_google_agenda(p, r) -> None:
    try:
        if not _REND_GAGENDA:                   # monta o desenho uma vez so (a ilha redesenha o tempo todo)
            from PySide6.QtCore import QByteArray
            from PySide6.QtSvg import QSvgRenderer
            _REND_GAGENDA.append(QSvgRenderer(QByteArray(_GOOGLE_AGENDA.encode())))
        _REND_GAGENDA[0].render(_m()._qp(p), r)
    except Exception:  # noqa: BLE001 - sem o icone, o texto ja diz a origem
        pass


def pagina_inicio(il, p, area, t, com_topo=True) -> None:
    """Inicio tudo-junto compacto (rascunho aprovado 24/12): musica | tarefas | calendario | WhatsApp.
    com_topo=False: a faixa de cima ja foi desenhada parada pela ilha (area comeca embaixo dela)."""
    m = _m()
    acento = m.cor_estado("ocioso")
    txt, txt2, borda = _cores()
    claro = _tema_claro()
    gap = 10.0
    agora = dt.datetime.now()
    if com_topo:
        topo_inicio(il, p, area)
    # --- 4 colunas inteiras dentro da largura
    topo = area.top() + (TOPO_FIXO_H if com_topo else 0)
    alt = max(60.0, area.bottom() - topo)
    larguras = [0.305, 0.255, 0.22, 0.22]
    xs, x = [], area.left()
    for f in larguras:
        w = (area.width() - 3 * gap) * f
        xs.append(QRectF(x, topo, w, alt)); x += w + gap
    for c in xs:
        il._cartao(p, c)
    # musica: tocando = cartao compacto + busca logo abaixo; vazia = estado compacto + busca + a seguir
    c = xs[0]
    tocando = bool(il.dados.get("musica"))
    alt_mus = min(alt - 42, 148) if tocando else 82
    il._cartao_musica(p, QRectF(c.left(), c.top(), c.width(), alt_mus), t)
    busca = QRectF(c.left() + 14, c.top() + alt_mus + 8, c.width() - 28, 30)
    p.setPen(QPen(borda, 1)); p.setBrush(QColor(0, 0, 0, 10) if claro else QColor(255, 255, 255, 14))
    p.drawRoundedRect(busca, 15, 15)
    _texto(p, il, busca.adjusted(14, 0, -8, 0), "Clica e digita pra buscar…", 8.5, txt2)
    il.alvos.append((busca, il.abrir_chat))
    if not tocando:
        resto = QRectF(c.left() + 14, busca.bottom() + 12, c.width() - 28, c.bottom() - busca.bottom() - 22)
        if resto.height() > 34:
            prox = None
            for ev in (il.dados.get("agenda") or []):
                try:
                    ini_ev = dt.datetime.fromisoformat(ev["inicio"])
                except (ValueError, KeyError, TypeError):
                    continue
                if ev.get("dia_inteiro") or ini_ev > dt.datetime.now(ini_ev.tzinfo):
                    prox = (ini_ev, ev)
                    break
            if prox:
                ini_ev, ev = prox
                quando = "Dia todo" if ev.get("dia_inteiro") else ini_ev.strftime("%H:%M")
                _texto(p, il, QRectF(resto.left(), resto.top(), resto.width(), 14), "A SEGUIR", 7.5, txt2, QFont.DemiBold)
                google = bool(ev.get("google"))         # icone so quando o evento veio mesmo do Google Agenda
                if resto.height() >= 44:                # titulo em cima, origem e horario embaixo
                    x_t = resto.left() + (33 if google else 0)
                    if google:
                        _icone_google_agenda(p, QRectF(resto.left(), resto.top() + 19, 24, 24))
                    _texto(p, il, QRectF(x_t, resto.top() + 15, resto.right() - x_t, 16), ev.get("titulo", ""), 9, txt)
                    _texto(p, il, QRectF(x_t, resto.top() + 31, resto.right() - x_t, 14),
                           f"{'Google Agenda' if google else 'Agenda'} · {quando}", 7.5, txt2)
                else:                                   # tela baixa: uma linha so
                    x_t = resto.left() + (23 if google else 0)
                    if google:
                        _icone_google_agenda(p, QRectF(resto.left(), resto.top() + 17, 16, 16))
                    _texto(p, il, QRectF(x_t, resto.top() + 16, resto.right() - x_t, 18),
                           f"{quando} · {ev.get('titulo', '')}", 9, txt)
            elif il.dados.get("clima"):
                cl = il.dados["clima"]
                _texto(p, il, QRectF(resto.left(), resto.top(), resto.width(), 14), "CLIMA", 7.5, txt2, QFont.DemiBold)
                _texto(p, il, QRectF(resto.left(), resto.top() + 16, resto.width(), 18),
                       f"{cl.get('temp', '')}° · {str(cl.get('desc', '')).capitalize()}", 9, txt)
            else:
                m.desenhar_robo_jarvis(p, resto.left() + 22, resto.top() + 24, 40, t, (0.0, 0.0),
                                       getattr(il, "estado", "ocioso"), None, acento)
                _texto(p, il, QRectF(resto.left() + 52, resto.top() + 6, resto.width() - 52, 40),
                       "Peça uma música ou pergunte qualquer coisa.", 8.5, txt2,
                       alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
    # tarefas do dia (Todoist ja coletado em il.dados)
    c = xs[1]; il._rotulo(p, c, "Tarefas", acento)
    T = il.dados.get("todoist") or {}
    ts = [q for q in (T.get("tarefas") or []) if q.get("dia", "") <= (T.get("hoje") or dt.date.today().isoformat())]
    if not T.get("conectado"):
        _texto(p, il, c.adjusted(14, 34, -12, -8), "Conecte o Todoist para ver as tarefas do dia.", 8.5, txt2,
               alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
    elif not ts:
        _texto(p, il, c.adjusted(14, 34, -12, -8), "Nada para hoje. 🎉", 9, txt)
    else:
        y = c.top() + 34
        for q in ts[:max(1, int((alt - 54) // 24) + 1)]:
            bola = QRectF(c.left() + 14, y + 3, 13, 13)
            p.setPen(QPen(acento, 1.5)); p.setBrush(Qt.NoBrush); p.drawEllipse(bola)
            _texto(p, il, QRectF(c.left() + 34, y, c.width() - 76, 20), q.get("nome", ""), 8.5, txt)
            rot = q.get("hora") or ("hoje" if q.get("dia") == T.get("hoje") else "atrasada")
            _texto(p, il, QRectF(c.right() - 58, y, 46, 20), rot, 7.5, txt2, QFont.DemiBold, Qt.AlignRight | Qt.AlignVCenter)
            if q.get("id") and not T.get("somente_leitura"):
                il.alvos.append((bola.adjusted(-5, -5, 5, 5), lambda q=q: il._todoist_concluir(q)))
            y += 24
    il.alvos.append((QRectF(c.left(), c.top(), c.width(), 28), lambda: setattr(il, "pagina", 19)))
    # calendario do mes (linhas cabem na altura da coluna)
    c = xs[2]
    meses = ("Janeiro","Fevereiro","Março","Abril","Maio","Junho","Julho","Agosto","Setembro","Outubro","Novembro","Dezembro")
    il._rotulo(p, c, meses[agora.month - 1], acento)
    import calendar as _cal
    cel = (c.width() - 20) / 7
    y0 = c.top() + 34
    for i, d in enumerate("DSTQQSS"):
        _texto(p, il, QRectF(c.left() + 10 + i * cel, y0, cel, 14), d, 7.5, txt2, QFont.DemiBold, Qt.AlignCenter)
    primeiro = dt.date(agora.year, agora.month, 1)
    desloc = (primeiro.weekday() + 1) % 7
    rh = min(22.0, max(15.0, (alt - 62) / 6))
    for dia in range(1, _cal.monthrange(agora.year, agora.month)[1] + 1):
        pos = desloc + dia - 1
        cx, cy = c.left() + 10 + (pos % 7) * cel + cel / 2, y0 + 22 + (pos // 7) * rh
        if dia == agora.day:
            p.setPen(Qt.NoPen); p.setBrush(acento); p.drawEllipse(QPointF(cx, cy), min(10.0, rh / 2), min(10.0, rh / 2))
            _texto(p, il, QRectF(cx - cel / 2, cy - 9, cel, 18), str(dia), 8.5, QColor(10, 14, 8), QFont.Bold, Qt.AlignCenter)
        else:
            _texto(p, il, QRectF(cx - cel / 2, cy - 9, cel, 18), str(dia), 8.5, txt, QFont.Normal, Qt.AlignCenter)
    # WhatsApp: ultimas mensagens das notificacoes (jarvis_whatsapp.CAIXA)
    c = xs[3]; il._rotulo(p, c, "WhatsApp", acento)
    try:
        import jarvis_whatsapp as zap
        caixa = list(getattr(zap, "CAIXA", []) or [])
    except Exception:  # noqa: BLE001
        caixa = []
    por_contato: dict = {}
    ultimas: dict = {}
    for msg in caixa:
        por_contato[msg.get("contato", "")] = por_contato.get(msg.get("contato", ""), 0) + 1
        ultimas[msg.get("contato", "")] = msg
    if not ultimas:
        _texto(p, il, c.adjusted(14, 34, -12, -8),
               "Nenhuma conversa recente. Conecte o WhatsApp e as mensagens aparecem aqui.", 8.5, txt2,
               alin=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, elide=False)
    else:
        # "Limpar" no cabecalho: tira todas as conversas do cartao (as respondidas por aqui ja saem sozinhas)
        fm_l = QFontMetrics(m.fonte(8, QFont.DemiBold))
        rl = QRectF(c.right() - 14 - fm_l.horizontalAdvance("Limpar") - 4, c.top() + 8, fm_l.horizontalAdvance("Limpar") + 8, 18)
        _texto(p, il, rl, "Limpar", 8, txt2, QFont.DemiBold, Qt.AlignRight | Qt.AlignVCenter)
        il.alvos.append((rl, lambda: (zap.limpar_caixa(), il.update())))
        y = c.top() + 34
        for contato, msg in list(reversed(list(ultimas.items())))[:max(1, int((alt - 70) // 40) + 1)]:
            _texto(p, il, QRectF(c.left() + 14, y, c.width() - 52, 18), contato or "WhatsApp", 9, txt, QFont.DemiBold)
            n = por_contato.get(contato, 0)
            if n:
                p.setPen(Qt.NoPen); p.setBrush(acento)
                p.drawEllipse(QPointF(c.right() - 22, y + 9), 9, 9)
                _texto(p, il, QRectF(c.right() - 31, y, 18, 18), str(n), 8, QColor(10, 14, 8), QFont.Bold, Qt.AlignCenter)
            _texto(p, il, QRectF(c.left() + 14, y + 17, c.width() - 28, 16), msg.get("texto", ""), 8, txt2)
            il.alvos.append((QRectF(c.left() + 8, y, c.width() - 16, 36),
                             lambda contato=contato: il._zap_responder(contato)))
            y += 40


# ------------------------------------------------------------------ saude da maquina: alerta de RAM e limpeza
_T_INICIO = time.time()
_SAUDE = {"acima": 0, "ult_ram": 0.0, "medindo": False, "limpeza": None}


def _pastas_limpaveis() -> list[str]:
    e = os.environ
    cand = [e.get("TEMP", ""), os.path.join(e.get("LOCALAPPDATA", ""), "Temp"), os.path.join(e.get("SystemRoot", "C:\\Windows"), "Temp"),
            os.path.join(e.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "INetCache"),
            os.path.join(e.get("LOCALAPPDATA", ""), "D3DSCache"), os.path.join(e.get("LOCALAPPDATA", ""), "CrashDumps")]
    vistos, out = set(), []
    for c in cand:
        k = os.path.normcase(os.path.abspath(c)) if c else ""
        if k and k not in vistos and os.path.isdir(c):
            vistos.add(k)
            out.append(c)
    return out


def _tamanho_pasta(raiz: str, idade_min_s: float = 0.0) -> int:
    total, agora = 0, time.time()
    for d, _ds, fs in os.walk(raiz, onerror=lambda _e: None):
        for f in fs:
            try:
                fp = os.path.join(d, f)
                st = os.stat(fp)
                if agora - st.st_mtime >= idade_min_s:
                    total += st.st_size
            except OSError:
                pass
    return total


class _RBINFO(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("tam", ctypes.c_longlong), ("n", ctypes.c_longlong)]


def _tamanho_lixeira() -> int:
    if not WIN:
        return 0
    try:
        i = _RBINFO()
        i.cb = ctypes.sizeof(i)
        if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(i)) == 0:
            return int(i.tam)
    except Exception:  # noqa: BLE001
        pass
    return 0


def medir_limpeza() -> dict:
    """Quanto da pra liberar: temporarios e cache (so arquivos com mais de 1 dia) e lixeira, em bytes."""
    tmp = sum(_tamanho_pasta(p, 86400.0) for p in _pastas_limpaveis())
    return {"temp": tmp, "lixeira": _tamanho_lixeira()}


def limpar_temporarios(retorno) -> None:
    """Apaga temporarios e cache com mais de 1 dia (arquivos em uso sao pulados). Devolve os bytes liberados."""
    def run():
        antes = sum(_tamanho_pasta(p, 86400.0) for p in _pastas_limpaveis())
        agora = time.time()
        for raiz in _pastas_limpaveis():
            for d, _ds, fs in os.walk(raiz, topdown=False, onerror=lambda _e: None):
                for f in fs:
                    fp = os.path.join(d, f)
                    try:
                        if agora - os.stat(fp).st_mtime >= 86400.0:
                            os.remove(fp)
                    except OSError:
                        pass
                if d != raiz:
                    try:
                        os.rmdir(d)                       # so remove pasta vazia
                    except OSError:
                        pass
        depois = sum(_tamanho_pasta(p, 86400.0) for p in _pastas_limpaveis())
        retorno(max(0, antes - depois))
    threading.Thread(target=run, daemon=True).start()


def esvaziar_lixeira(retorno) -> None:
    def run():
        antes = _tamanho_lixeira()
        try:
            ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7)      # sem confirmacao, sem barra, sem som
        except Exception:  # noqa: BLE001
            pass
        retorno(max(0, antes - _tamanho_lixeira()))
    threading.Thread(target=run, daemon=True).start()


def _fmt_bytes(b: float) -> str:
    return f"{b / 2**30:.1f} GB" if b >= 2**30 else f"{b / 2**20:.0f} MB"


def checar_saude(il, cfg: dict) -> None:
    """Chamado ~a cada 30 s pela ilha. Empurra avisos: memoria alta e limpeza disponivel (cada um com botao)."""
    if not WIN or not cfg.get("alertas_saude", True):
        return
    agora = time.time()
    if agora - _T_INICIO < float(cfg.get("alerta_espera_min", 10) or 10) * 60:
        return                      # logo que o Jarvis abre a memoria sobe (carrega o Gemma, o PC acabou de ligar): nao alerta
    if il._na_tirinha():
        return                      # ilha recolhida: sugestao de limpeza espera a pessoa sair da janela maximizada
    a = amostra()
    limite = float(cfg.get("alerta_ram", 85) or 85)
    if a.get("ram_pct", 0) >= limite:
        _SAUDE["acima"] += 1
    else:
        _SAUDE["acima"] = 0
    if _SAUDE["acima"] >= 3 and agora - _SAUDE["ult_ram"] > 1800:        # 3 leituras seguidas (~1,5 min) e no maximo 1 aviso / 30 min
        _SAUDE["ult_ram"] = agora
        top = top_processos(3)
        quem = ", ".join(n for n, _ in top[:3]) if top else ""

        def otimizar():
            il.aviso = None

            def fim(mb):
                il.empurrar_aviso({"app": "Sistema", "titulo": "Memória otimizada",
                                   "texto": f"Liberei {mb} MB · agora em {amostra().get('ram_pct', 0):.0f}%", "tipo": "notif", "dur": 5.0})
            liberar_memoria(fim, descarregar_ia=getattr(il, "estado", "ocioso") == "ocioso")
        il.empurrar_aviso({"app": "Sistema", "titulo": f"Memória em {a.get('ram_pct', 0):.0f}%",
                           "texto": ("Mais usam: " + quem) if quem else "O PC está no limite da memória.", "tipo": "saude", "dur": 15.0,
                           "botoes": [("Otimizar", True, otimizar)]})
        return
    # limpeza: mede em segundo plano e avisa no maximo a cada 3 dias, so se passar do minimo
    try:
        ult = float(cfg.get("limpeza_ultimo_aviso", 0) or 0)
    except (TypeError, ValueError):
        ult = 0.0
    if agora - ult < 3 * 86400 or _SAUDE["medindo"] or getattr(il, "estado", "ocioso") != "ocioso":
        return
    _SAUDE["medindo"] = True

    def medir():
        try:
            m = medir_limpeza()
            minimo = float(cfg.get("limpeza_min_mb", 1024) or 1024) * 2**20
            if m["temp"] + m["lixeira"] < minimo:
                return
            jv = _jv()
            c = jv._config()
            c["limpeza_ultimo_aviso"] = time.time()
            jv._salvar_config(c)

            def feito(b, o="Liberei"):
                il.empurrar_aviso({"app": "Sistema", "titulo": "Limpeza concluída", "texto": f"{o} {_fmt_bytes(b)}", "tipo": "notif", "dur": 5.0})

            def lim():
                il.aviso = None
                limpar_temporarios(feito)

            def lix():
                il.aviso = None
                esvaziar_lixeira(feito)
            botoes = [("Limpar temp e cache", True, lim)]
            if m["lixeira"] > 50 * 2**20:
                botoes.insert(0, ("Esvaziar lixeira", False, lix))
            il.empurrar_aviso({"app": "Sistema", "titulo": f"{_fmt_bytes(m['temp'] + m['lixeira'])} para limpar",
                               "texto": f"Temporários e cache {_fmt_bytes(m['temp'])} · lixeira {_fmt_bytes(m['lixeira'])}",
                               "tipo": "saude", "dur": 20.0, "botoes": botoes})
        finally:
            _SAUDE["medindo"] = False
    threading.Thread(target=medir, daemon=True).start()

"""Presenca do Jarvis: rede neural de impulsos (LIF) que da humor ao robozinho e aprende com carinho.

Base: presence_net.py (MVP estilo DeskBuddy). Aqui ela ganha sensores reais, memoria em disco e a ponte com o robo.

Privacidade: so numeros agregados — velocidade do mouse, quantas teclas por minuto (SEM saber quais), tempo parado e a
categoria do app na frente (codigo, chat, video, outro). Nada do que voce digita e lido ou guardado.

Config (jarvis_config.json):  "presenca": true   liga/desliga (padrao: ligada)
Arquivo de pesos: jarvis_presenca.json (a "personalidade" que sobrevive entre sessoes; apague para recomecar)
"""
from __future__ import annotations

import atexit
import ctypes
import json
import os
import random
import sys
import threading
import time
from dataclasses import dataclass, field

WIN = sys.platform == "win32"
MOODS = ("foco", "sono", "alegria", "susto")
PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ = os.path.join(PASTA, "jarvis_presenca.json")


@dataclass
class DesktopSignals:
    mouse_speed: float = 0.0      # px/s
    keys_per_min: float = 0.0     # ritmo, sem conteudo
    idle_seconds: float = 0.0     # tempo sem input
    app_category: str = "other"   # "code" | "chat" | "video" | "other"


@dataclass
class PresenceLayer:
    n_in: int = 16
    n_hidden: int = 48
    n_out: int = 4
    leak: float = 0.85
    threshold: float = 1.0
    refractory_steps: int = 2
    _v_hid: list = field(default_factory=list)
    _v_out: list = field(default_factory=list)
    _refr: list = field(default_factory=list)
    _w_in_hid: list = field(default_factory=list)
    _w_hid_out: list = field(default_factory=list)
    _last_pre: list = field(default_factory=list)
    _last_post: list = field(default_factory=list)
    _reward_trace: float = 0.0
    mood: str = "foco"
    _mood_counts: list = field(default_factory=list)

    def __post_init__(self):
        rng = random.Random(42)
        self._v_hid = [0.0] * self.n_hidden
        self._v_out = [0.0] * self.n_out
        self._refr = [0] * (self.n_hidden + self.n_out)
        self._w_in_hid = [[rng.uniform(-0.3, 0.3) for _ in range(self.n_in)] for _ in range(self.n_hidden)]
        self._w_hid_out = [[rng.uniform(-0.3, 0.3) for _ in range(self.n_hidden)] for _ in range(self.n_out)]
        self._last_pre = [False] * self.n_hidden
        self._last_post = [False] * self.n_out
        self._mood_counts = [0] * self.n_out

    def _encode(self, s: DesktopSignals) -> list:
        x = [0.0] * self.n_in
        x[0] = min(s.mouse_speed / 800.0, 1.0)
        x[1] = min(s.keys_per_min / 300.0, 1.0)
        x[2] = min(s.idle_seconds / 120.0, 1.0)
        x[3] = 1.0 if s.app_category == "code" else 0.0
        x[4] = 1.0 if s.app_category == "video" else 0.0
        x[5] = 1.0 if s.app_category == "chat" else 0.0
        x[6] = max(0.0, x[0] - x[2]) * (1.0 if s.keys_per_min > 200 else 0.0)
        for i in range(7, self.n_in):
            x[i] = x[i % 7] * 0.5
        return x

    def _lif_step(self, v, current, idx, offset=0):
        if self._refr[idx + offset] > 0:
            self._refr[idx + offset] -= 1
            return False, v[idx] * self.leak
        nv = v[idx] * self.leak + current
        if nv >= self.threshold:
            self._refr[idx + offset] = self.refractory_steps
            return True, 0.0
        return False, nv

    def observe(self, signals: DesktopSignals) -> str:
        inp = self._encode(signals)
        self._reward_trace *= 0.9
        hid = []
        for h in range(self.n_hidden):
            cur = sum(inp[i] * self._w_in_hid[h][i] for i in range(self.n_in)) * 0.4
            sp, self._v_hid[h] = self._lif_step(self._v_hid, cur, h)
            hid.append(sp)
        prior = [0.0] * self.n_out
        prior[MOODS.index("sono")] += inp[2] * 0.9
        prior[MOODS.index("foco")] += (inp[1] + inp[3]) * 0.45
        prior[MOODS.index("susto")] += inp[6] * 0.9
        prior[MOODS.index("alegria")] += abs(self._reward_trace) * 0.5 + inp[5] * 0.25
        out = []
        for o in range(self.n_out):
            cur = sum(hid[h] * self._w_hid_out[o][h] for h in range(self.n_hidden)) * 0.6 + prior[o] * 0.35
            sp, self._v_out[o] = self._lif_step(self._v_out, cur, o, offset=self.n_hidden)
            out.append(sp)
            self._mood_counts[o] = self._mood_counts[o] * 0.95 + (1 if sp else 0)
        self._learn(hid, out)
        self._last_pre, self._last_post = hid, out
        self.mood = MOODS[max(range(self.n_out), key=lambda o: self._mood_counts[o])]
        return self.mood

    def _learn(self, pre, post):
        lr = 0.02 * (0.2 + abs(self._reward_trace))
        for o in range(self.n_out):
            if post[o]:
                for h in range(self.n_hidden):
                    if pre[h]:
                        self._w_hid_out[o][h] = max(-1.5, min(1.5, self._w_hid_out[o][h] + lr))

    def reward(self, amount: float = 1.0):
        self._reward_trace = max(-1.0, min(1.5, self._reward_trace + amount))
        lr = 0.05 * amount
        for o in range(self.n_out):
            if self._last_post[o]:
                for h in range(self.n_hidden):
                    if self._last_pre[h]:
                        self._w_hid_out[o][h] = max(-1.5, min(1.5, self._w_hid_out[o][h] + lr))

    def pet(self):
        self.reward(1.0)

    # -- memoria
    def salvar(self, caminho: str) -> None:
        d = {"v": 1, "w_in_hid": self._w_in_hid, "w_hid_out": self._w_hid_out}
        tmp = caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, caminho)

    def carregar(self, caminho: str) -> bool:
        try:
            with open(caminho, encoding="utf-8-sig") as f:
                d = json.load(f)
            a, b = d["w_in_hid"], d["w_hid_out"]
            if len(a) == self.n_hidden and len(a[0]) == self.n_in and len(b) == self.n_out and len(b[0]) == self.n_hidden:
                self._w_in_hid, self._w_hid_out = a, b
                return True
        except Exception:  # noqa: BLE001
            pass
        return False


# ------------------------------------------------------------------ sensores (so numeros agregados)
class _Pt(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _Lii(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_ulong)]


_CODIGO = ("code.exe", "cursor.exe", "pycharm64.exe", "devenv.exe", "windowsterminal.exe", "cmd.exe", "powershell.exe",
           "pwsh.exe", "sublime_text.exe", "notepad++.exe", "idea64.exe", "webstorm64.exe")
_CHAT = ("whatsapp.exe", "discord.exe", "telegram.exe", "slack.exe", "teams.exe", "ms-teams.exe", "signal.exe")
_VIDEO = ("vlc.exe", "mpv.exe", "potplayermini64.exe", "netflix.exe", "primevideo.exe", "wmplayer.exe", "movies.exe")


def _categoria_app() -> str:
    if not WIN:
        return "other"
    try:
        import jarvis_barra as _b
        h = ctypes.windll.user32.GetForegroundWindow()
        exe, _pid = _b._exe_da_janela(h) if h else ("", 0)
        n = os.path.basename(exe).lower()
        return "code" if n in _CODIGO else "chat" if n in _CHAT else "video" if n in _VIDEO else "other"
    except Exception:  # noqa: BLE001
        return "other"


class Presenca:
    """Roda a rede em segundo plano (1 passo por segundo) e expoe o humor para o robozinho."""

    def __init__(self, arquivo: str = ARQ):
        self.rede = PresenceLayer()
        self.arquivo = arquivo
        self.carregou = self.rede.carregar(arquivo)
        self.ativo = True
        self._teclas = 0
        self._ult_salvo = time.time()
        self._ult_mouse: tuple[int, int] | None = None
        self.sinais = DesktopSignals()
        self._trava = threading.Lock()
        threading.Thread(target=self._teclado, daemon=True).start()
        threading.Thread(target=self._laco, daemon=True).start()
        atexit.register(self.salvar)

    def _teclado(self) -> None:
        """Conta quantas teclas foram apertadas (so a contagem; qual tecla nunca e lida nem guardada)."""
        if not WIN:
            return
        gk = ctypes.windll.user32.GetAsyncKeyState
        antes = [False] * 256
        li = _Lii(ctypes.sizeof(_Lii), 0)
        ult_entrada = -1
        while self.ativo:
            try:
                # ninguem mexeu no teclado nem no mouse desde a ultima olhada: nada a contar. Assim nao percorre
                # as 247 teclas 12x por segundo com o PC parado (era um custo fixo de CPU o dia todo).
                ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li))
                if li.dwTime == ult_entrada and not any(antes):
                    time.sleep(0.08)
                    continue
                ult_entrada = li.dwTime
                n = 0
                for vk in range(8, 255):
                    if vk in (1, 2, 4):
                        continue
                    d = bool(gk(vk) & 0x8000)
                    if d and not antes[vk]:
                        n += 1
                    antes[vk] = d
                if n:
                    with self._trava:
                        self._teclas += n
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.08)

    def _ler_sinais(self, dt: float, teclas: int) -> DesktopSignals:
        vel, ocioso = 0.0, 0.0
        if WIN:
            try:
                pt = _Pt()
                ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                if self._ult_mouse is not None:
                    d = ((pt.x - self._ult_mouse[0]) ** 2 + (pt.y - self._ult_mouse[1]) ** 2) ** 0.5
                    vel = d / max(dt, 0.2)
                self._ult_mouse = (pt.x, pt.y)
                li = _Lii(ctypes.sizeof(_Lii), 0)
                ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li))
                ocioso = max(0.0, (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0)
            except Exception:  # noqa: BLE001
                pass
        return DesktopSignals(vel, teclas * 60.0 / max(dt, 0.2), ocioso, _categoria_app())

    def _laco(self) -> None:
        t0 = time.time()
        while self.ativo:
            time.sleep(1.0)
            try:
                agora = time.time()
                with self._trava:
                    teclas, self._teclas = self._teclas, 0
                self.sinais = self._ler_sinais(agora - t0, teclas)
                t0 = agora
                self.rede.observe(self.sinais)
                if agora - self._ult_salvo > 300:
                    self.salvar()
            except Exception:  # noqa: BLE001
                pass

    # -- ponte com o robo
    def humor(self) -> str | None:
        """Humor para o robozinho: so os estados que aparecem no rosto (foco = rosto normal)."""
        return {"alegria": "feliz", "susto": "surpreso", "sono": "dormindo"}.get(self.rede.mood)

    def carinho(self, quanto: float = 1.0) -> None:
        self.rede.reward(quanto)

    def salvar(self) -> None:
        try:
            self.rede.salvar(self.arquivo)
            self._ult_salvo = time.time()
        except Exception:  # noqa: BLE001
            pass


def iniciar(cfg: dict | None = None) -> Presenca | None:
    if cfg is not None and not cfg.get("presenca", True):
        return None
    return Presenca()


if __name__ == "__main__":
    camada = PresenceLayer()
    for nome, sin in [("codando concentrado", DesktopSignals(120, 220, 2, "code")), ("parado ha minutos", DesktopSignals(0, 0, 180)),
                      ("video", DesktopSignals(30, 0, 20, "video")), ("chat animado", DesktopSignals(400, 260, 1, "chat"))]:
        for _ in range(30):
            m = camada.observe(sin)
        camada.pet()
        print(f"{nome:24s} -> humor: {m}")

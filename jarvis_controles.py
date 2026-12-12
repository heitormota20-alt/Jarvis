"""Controles rapidos do Windows para o painel da barra: Wi-Fi, Bluetooth, modo aviao, tema escuro, plano de energia, brilho.

Tudo usa recursos do proprio Windows (PowerShell/WinRT, netsh, powercfg, registro), sem programa extra e sem pedir administrador.
Cada funcao devolve o resultado ou levanta/retorna None quando o PC nao suporta (ex.: brilho em PC de mesa).
Rode em segundo plano: chamam processos e podem levar 1 a 3 segundos.
"""
from __future__ import annotations

import re
import subprocess
import sys

WIN = sys.platform == "win32"
_SEM_JANELA = 0x08000000

# plano de energia conhecidos do Windows
PLANOS = {"economia": "a1841308-3541-4fab-bc81-f71556f20b4a",
          "equilibrado": "381b4222-f694-41f0-9685-ff5bb260df2e",
          "desempenho": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"}


def _rodar(args: list, timeout: int = 15) -> str:
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=_SEM_JANELA if WIN else 0,
                       encoding="utf-8", errors="ignore")
    return (r.stdout or "") + (r.stderr or "")


def _ps(script: str, timeout: int = 20) -> str:
    return _rodar(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script], timeout)


# ------------------------------------------------------------------ radios (Wi-Fi, Bluetooth, aviao) via WinRT
_PS_RADIOS = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $tipo) { $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
[Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioAccessStatus, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
Await ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
"""


def radios() -> dict:
    """{'wifi': True/False/None, 'bluetooth': ...}  (None = o PC nao tem)."""
    out = {"wifi": None, "bluetooth": None}
    if not WIN:
        return {"wifi": True, "bluetooth": False}
    txt = _ps(_PS_RADIOS + r"$radios | ForEach-Object { 'R|' + $_.Kind + '|' + $_.State }")
    for kind, estado in re.findall(r"R\|(\w+)\|(\w+)", txt):
        k = {"WiFi": "wifi", "Bluetooth": "bluetooth"}.get(kind)
        if k:
            out[k] = (estado == "On")
    return out


def definir_radio(tipo: str, ligado: bool) -> bool:
    """tipo: 'wifi' | 'bluetooth'."""
    if not WIN:
        return True
    kind = {"wifi": "WiFi", "bluetooth": "Bluetooth"}[tipo]
    estado = "On" if ligado else "Off"
    txt = _ps(_PS_RADIOS + rf"""
$r = $radios | Where-Object {{ $_.Kind -eq '{kind}' }}
if ($r) {{ $x = Await ($r.SetStateAsync('{estado}')) ([Windows.Devices.Radios.RadioAccessStatus]); 'OK|' + $x }} else {{ 'SEM' }}""")
    return "OK|Allowed" in txt


def modo_aviao(ligar: bool) -> bool:
    """Liga/desliga todos os radios (Wi-Fi e Bluetooth)."""
    ok1 = definir_radio("wifi", not ligar)
    ok2 = definir_radio("bluetooth", not ligar)
    return ok1 or ok2


def wifi_nome() -> str:
    """Nome da rede Wi-Fi conectada ('' se nenhuma)."""
    if not WIN:
        return "Casa"
    try:
        m = re.search(r"^\s*SSID\s*:\s*(.+?)\s*$", _rodar(["netsh", "wlan", "show", "interfaces"], 6), re.M)
        return m.group(1) if m else ""
    except Exception:  # noqa: BLE001
        return ""


# ------------------------------------------------------------------ tema
_CHAVE_TEMA = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def tema_escuro() -> bool | None:
    if not WIN:
        return True
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _CHAVE_TEMA) as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except Exception:  # noqa: BLE001
        return None


def definir_tema(escuro: bool) -> bool:
    if not WIN:
        return True
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _CHAVE_TEMA, 0, winreg.KEY_SET_VALUE) as k:
            for nome in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                winreg.SetValueEx(k, nome, 0, winreg.REG_DWORD, 0 if escuro else 1)
        # avisa o Windows para repintar (sem isso alguns apps so mudam depois)
        import ctypes
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 2, 1500, None)
        return True
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ energia
def plano_ativo() -> str:
    """'economia' | 'equilibrado' | 'desempenho' | '' (outro)."""
    if not WIN:
        return "equilibrado"
    try:
        m = re.search(r"([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})", _rodar(["powercfg", "/getactivescheme"], 6))
        g = m.group(1).lower() if m else ""
        for nome, guid in PLANOS.items():
            if guid == g:
                return nome
    except Exception:  # noqa: BLE001
        pass
    return ""


def definir_plano(nome: str) -> bool:
    if not WIN:
        return True
    guid = PLANOS.get(nome)
    if not guid:
        return False
    try:
        _rodar(["powercfg", "/setactive", guid], 8)
        if plano_ativo() == nome:
            return True
        if nome == "desempenho":                      # muitos PCs escondem esse plano: cria uma copia e ativa
            _rodar(["powercfg", "/duplicatescheme", guid, guid], 8)
            _rodar(["powercfg", "/setactive", guid], 8)
        return plano_ativo() == nome
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ brilho (notebook / telas internas)
def brilho() -> int | None:
    """0-100 ou None se a tela nao aceita (PC de mesa com monitor externo)."""
    if not WIN:
        return 60
    try:
        txt = _ps("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop | Select-Object -First 1).CurrentBrightness", 8).strip()
        return int(txt.splitlines()[-1]) if re.fullmatch(r"\d{1,3}", txt.splitlines()[-1] if txt else "") else None
    except Exception:  # noqa: BLE001
        return None


def definir_brilho(pct: int) -> bool:
    if not WIN:
        return True
    pct = max(0, min(100, int(pct)))
    txt = _ps(f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop | Select-Object -First 1)"
              f" | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={pct}}} | Out-Null; 'OK'", 10)
    return "OK" in txt


# ------------------------------------------------------------------ GPU NVIDIA (temperatura)
def gpu_temperatura() -> int | None:
    if not WIN:
        return 54
    try:
        txt = _rodar(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"], 6).strip().splitlines()[0]
        return int(float(txt))
    except Exception:  # noqa: BLE001
        return None

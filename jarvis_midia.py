"""Midia do Windows: o que esta tocando no PC, de qualquer app (YouTube no Chrome/Edge, Spotify, VLC, Netflix...).

Usa o controle de midia do proprio Windows (o mesmo da tela de bloqueio e do painel de volume), lido por um unico
PowerShell escondido que fica vivo e imprime uma linha JSON por segundo e meio. Sem instalar nada.

    atual()        -> dict {app, titulo, artista, tocando, pos_ms, duracao, quando, capa} ou None se nada esta tocando
    funcionando()  -> True se a leitura do Windows esta respondendo
    tecla(nome)    -> 'toggle' | 'next' | 'prev' usando as teclas de midia (vale para o app que esta tocando)
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

_PS = r'''
$ErrorActionPreference = "SilentlyContinue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $t) { $m = $asTask.MakeGenericMethod($t); $k = $m.Invoke($null, @($op)); $k.Wait(-1) | Out-Null; $k.Result }
$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType = WindowsRuntime]
$mgr = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
$ultimaChave = ""; $capaArq = ""; $n = 0
while ($true) {
    $saida = @{ ok = $true; sessao = $false }
    try {
        $sessoes = @($mgr.GetSessions())
        $s = $null
        foreach ($x in $sessoes) { if ($x.GetPlaybackInfo().PlaybackStatus.ToString() -eq "Playing") { $s = $x; break } }
        if (-not $s) { $s = $mgr.GetCurrentSession() }
        if (-not $s -and $sessoes.Count -gt 0) { $s = $sessoes[0] }
        if ($s) {
            $p = Await ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
            $tl = $s.GetTimelineProperties()
            $chave = $s.SourceAppUserModelId + "|" + $p.Title + "|" + $p.Artist
            if ($chave -ne $ultimaChave) {
                $ultimaChave = $chave; $capaArq = ""
                try {
                    if ($p.Thumbnail) {
                        $st = Await ($p.Thumbnail.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
                        $net = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($st)
                        $n++
                        $arq = Join-Path $env:TEMP ("jarvis_capa_" + ($n % 4) + ".img")
                        $fs = [System.IO.File]::Create($arq); $net.CopyTo($fs); $fs.Close(); $net.Close()
                        $capaArq = $arq
                    }
                } catch { $capaArq = "" }
            }
            $saida = @{
                ok = $true; sessao = $true
                app = [string]$s.SourceAppUserModelId
                titulo = [string]$p.Title
                artista = [string]$p.Artist
                status = $s.GetPlaybackInfo().PlaybackStatus.ToString()
                pos = [int64]$tl.Position.TotalMilliseconds
                fim = [int64]($tl.EndTime.TotalMilliseconds - $tl.StartTime.TotalMilliseconds)
                capa = $capaArq
            }
        }
    } catch { $saida = @{ ok = $true; sessao = $false } }
    [Console]::Out.WriteLine(($saida | ConvertTo-Json -Compress))
    [Console]::Out.Flush()
    # nada tocando: olha com metade da frequencia (o Jarvis considera o dado valido por 10 s)
    if ($saida.sessao) { Start-Sleep -Milliseconds 1500 } else { Start-Sleep -Milliseconds 3000 }
}
'''

_estado = {"dado": None, "quando": 0.0, "proc": None, "falhas": 0}
_trava = threading.Lock()


def _iniciar() -> None:
    if sys.platform != "win32":
        return
    cod = base64.b64encode(_PS.encode("utf-16-le")).decode()
    while True:
        try:
            p = subprocess.Popen(
                ["powershell", "-NoProfile", "-NoLogo", "-ExecutionPolicy", "Bypass", "-EncodedCommand", cod],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                creationflags=0x08000000, text=True, encoding="utf-8", errors="replace")
            _estado["proc"] = p
            for linha in p.stdout:
                linha = linha.strip()
                if not linha.startswith("{"):
                    continue
                try:
                    d = json.loads(linha)
                except ValueError:
                    continue
                with _trava:
                    _estado["dado"], _estado["quando"], _estado["falhas"] = d, time.time(), 0
            p.wait()
        except Exception:  # noqa: BLE001
            pass
        _estado["falhas"] += 1
        if _estado["falhas"] >= 5:      # nao esta dando certo neste PC: desiste e o Spotify (API) segue funcionando
            return
        time.sleep(5)


def iniciar() -> None:
    if _estado.get("thread") or sys.platform != "win32":
        return
    t = threading.Thread(target=_iniciar, daemon=True, name="midia-windows")
    _estado["thread"] = t
    t.start()


def encerrar() -> None:
    p = _estado.get("proc")
    try:
        if p and p.poll() is None:
            p.kill()
    except Exception:  # noqa: BLE001
        pass


def funcionando() -> bool:
    with _trava:
        return _estado["dado"] is not None and time.time() - _estado["quando"] < 10


def atual():
    """Midia em reproducao agora (ou pausada ha pouco), de qualquer app. None se nao ha nada."""
    with _trava:
        d, q = _estado["dado"], _estado["quando"]
    if not d or time.time() - q > 10 or not d.get("sessao") or not (d.get("titulo") or "").strip():
        return None
    app = d.get("app") or ""
    tocando = d.get("status") == "Playing"
    capa = b""
    arq = d.get("capa") or ""
    if arq and os.path.exists(arq):
        try:
            with open(arq, "rb") as f:
                capa = f.read()
        except OSError:
            capa = b""
    return {"app": app, "fonte": _nome_app(app), "titulo": d.get("titulo", "").strip(),
            "artista": (d.get("artista") or "").strip(), "tocando": tocando,
            "pos_ms": max(0, int(d.get("pos") or 0)), "duracao": max(0, int(d.get("fim") or 0)),
            "quando": q, "capa": capa}


def _nome_app(aumid: str) -> str:
    a = (aumid or "").lower()
    for chave, nome in (("spotify", "Spotify"), ("chrome", "Chrome"), ("msedge", "Edge"), ("firefox", "Firefox"),
                        ("brave", "Brave"), ("opera", "Opera"), ("vlc", "VLC"), ("zunemusic", "Media Player"),
                        ("mediaplayer", "Media Player"), ("music.ui", "Media Player"), ("netflix", "Netflix"),
                        ("youtube", "YouTube"), ("deezer", "Deezer")):
        if chave in a:
            return nome
    return (aumid or "").split("!")[-1].split(".")[0].capitalize()


def tecla(nome: str) -> bool:
    try:
        import ctypes
        vk = {"toggle": 0xB3, "next": 0xB0, "prev": 0xB1}[nome]
        u = ctypes.windll.user32
        u.keybd_event(vk, 0, 1, 0)
        u.keybd_event(vk, 0, 1 | 2, 0)
        return True
    except Exception:  # noqa: BLE001
        return False

"""OCR do Jarvis: le texto da tela ou de uma imagem, offline, sem instalar nada.

Usa o OCR nativo do Windows (Windows.Media.Ocr) via PowerShell. Se o idioma
pt-BR nao estiver instalado no Windows, tenta o idioma padrao do sistema.
"Jarvis, le a tela" -> captura a tela, extrai o texto e copia para a area de
transferencia. Tambem le imagem solta na Shelf ("le esse arquivo").
Autoteste: python jarvis_ocr.py --autoteste
"""
import os
import subprocess
import sys
import tempfile

_SCRIPT = r"""
param([string]$Imagem)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Foundation, ContentType=WindowsRuntime]
function Esperar($tarefa, $tipo) {
    $m = [System.WindowsRuntimeSystemExtensions].GetMethods() |
        Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
                       $_.GetParameters()[0].ParameterType.Name -like 'IAsyncOperation*' } |
        Select-Object -First 1
    $t = $m.MakeGenericMethod($tipo).Invoke($null, @($tarefa))
    $t.Wait(-1) | Out-Null
    return $t.Result
}
$arquivo = Esperar ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Imagem)) ([Windows.Storage.StorageFile])
$fluxo = Esperar ($arquivo.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Esperar ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($fluxo)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Esperar ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$motor = $null
try {
    $idioma = [Windows.Globalization.Language]::new('pt-BR')
    if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($idioma)) {
        $motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($idioma)
    }
} catch {}
if (-not $motor) { $motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $motor) { Write-Error 'OCR do Windows indisponivel'; exit 1 }
$resultado = Esperar ($motor.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$resultado.Lines | ForEach-Object { $_.Text }
"""


def ocr_imagem(caminho: str) -> str:
    """Texto de uma imagem (png/jpg/...). Vazio se nao achou texto ou nao e Windows."""
    if sys.platform != "win32" or not os.path.isfile(caminho):
        return ""
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False, encoding="utf-8") as f:
        f.write(_SCRIPT)
        script = f.name
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script,
             "-Imagem", os.path.abspath(caminho)],
            capture_output=True, text=True, timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            print("[ocr] erro:", (r.stderr or r.stdout)[:300])
            return ""
        return r.stdout.strip()
    except Exception:  # noqa: BLE001
        return ""
    finally:
        try:
            os.remove(script)
        except OSError:
            pass


def capturar_tela() -> str:
    """Print da tela inteira num arquivo temporario. Devolve o caminho ou ''."""
    try:
        from PySide6.QtGui import QGuiApplication
        app = QGuiApplication.instance()
        if app is None:
            return ""
        tela = app.primaryScreen()
        caminho = os.path.join(tempfile.gettempdir(), "jarvis_ocr_tela.png")
        return caminho if tela.grabWindow(0).save(caminho) else ""
    except Exception:  # noqa: BLE001
        return ""


def ocr_tela() -> str:
    caminho = capturar_tela()
    return ocr_imagem(caminho) if caminho else ""


def _autoteste():
    assert ocr_imagem("/nao/existe.png") == ""
    assert "OcrEngine" in _SCRIPT and "pt-BR" in _SCRIPT
    print("autoteste ocr OK (leitura real so no Windows)")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()

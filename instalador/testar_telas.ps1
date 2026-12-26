# Roda no GitHub Actions: instala como um PC novo, abre a tela de boas-vindas e a ilha e tira fotos.
$ErrorActionPreference = "Continue"
$diag = Join-Path $env:GITHUB_WORKSPACE "instalador\diag"
New-Item -ItemType Directory -Force -Path $diag | Out-Null
Start-Transcript -Path (Join-Path $diag "telas.txt") -Force | Out-Null
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$setup = (Get-ChildItem "instalador\saida\JarvisSetup-*.exe" | Select-Object -First 1).FullName
$app = Join-Path $env:LOCALAPPDATA "Programs\Jarvis"
$falhas = @()

function Conferir($nome, $ok) {
    if ($ok) { Write-Host "  OK    $nome" } else { Write-Host "  FALHA $nome"; $script:falhas += $nome }
}
function Foto($nome) {
    try {
        $t = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
        $b = New-Object System.Drawing.Bitmap $t.Width, $t.Height
        $g = [System.Drawing.Graphics]::FromImage($b)
        $g.CopyFromScreen($t.Location, [System.Drawing.Point]::Empty, $t.Size)
        $b.Save((Join-Path $diag "$nome.png")); $g.Dispose(); $b.Dispose()
        Write-Host "  foto $nome ($($t.Width)x$($t.Height))"
    } catch { Write-Host "  sem foto de ${nome}: $($_.Exception.Message)" }
}
function Janelas {
    Get-Process | Where-Object { $_.MainWindowTitle } | Select-Object Id, ProcessName, MainWindowTitle | Format-Table -AutoSize | Out-String | Write-Host
}
function Fechar { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $app "fechar_jarvis.ps1") -Pasta $app; Start-Sleep -Seconds 2 }

Write-Host "== Assinatura do instalador"
$a = Get-AuthenticodeSignature $setup
Write-Host "   $(Split-Path -Leaf $setup): $($a.Status)"

Write-Host "== Instalando num PC sem Jarvis"
$t0 = Get-Date
$p = Start-Process -FilePath $setup -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS=""atalho""" -PassThru
$null = $p.Handle
if (-not $p.WaitForExit(1200000)) { $p.Kill() }
Write-Host ("   codigo {0} em {1:n0} s" -f $p.ExitCode, ((Get-Date) - $t0).TotalSeconds)
Conferir "instalou" ($p.ExitCode -eq 0)
$py = Join-Path $app ".venv\Scripts\python.exe"
Conferir "Python do Jarvis" (Test-Path $py)

Write-Host "== Tela de boas-vindas"
$saida = Join-Path $diag "boas_vindas.txt"; $erro = Join-Path $diag "boas_vindas_erro.txt"
$b = Start-Process -FilePath $py -ArgumentList """$app\jarvis_setup.py"" --instalacao" -WorkingDirectory $app -PassThru -RedirectStandardOutput $saida -RedirectStandardError $erro
$null = $b.Handle
Start-Sleep -Seconds 20
Conferir "tela de boas-vindas continua aberta" (-not $b.HasExited)
Conferir "tela de boas-vindas sem erro" (-not (Select-String -Path $saida, $erro -Pattern "Traceback" -Quiet))
Janelas; Foto "1_boas_vindas"
Fechar

Write-Host "== Ilha, pelo mesmo caminho do atalho"
$j = Start-Process -FilePath "cmd.exe" -ArgumentList "/c ""$app\jarvis_silencioso.cmd"" --ilha --sem-setup" -WorkingDirectory $app -PassThru -WindowStyle Hidden
Start-Sleep -Seconds 60
Janelas; Foto "2_ilha"
[System.Windows.Forms.Cursor]::Position = New-Object System.Drawing.Point ([int]([System.Windows.Forms.Screen]::PrimaryScreen.Bounds.Width / 2)), 12
Start-Sleep -Seconds 2; Foto "3_ilha_mouse"
Start-Sleep -Seconds 60
Conferir "Jarvis continua aberto depois de 2 minutos" (-not $j.HasExited)
$jl = Join-Path $app "jarvis_log.txt"
$txt = ""; if (Test-Path $jl) { $txt = Get-Content $jl -Raw; Copy-Item $jl (Join-Path $diag "ilha_log.txt") -Force }
Write-Host $txt
Conferir "log sem erro" ($txt -and $txt -notmatch "ERRO FATAL|Traceback \(most recent")
Fechar

Write-Host "== Desinstalando"
$u = Start-Process -FilePath (Join-Path $app "unins000.exe") -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" -PassThru
$null = $u.WaitForExit(300000)
for ($k = 0; $k -lt 30 -and (Test-Path $app); $k++) { Start-Sleep -Seconds 2 }
Conferir "pasta removida" (-not (Test-Path $app))

if ($falhas.Count) { Write-Host ("{0} falha(s): {1}" -f $falhas.Count, ($falhas -join "; ")) } else { Write-Host "Tudo certo." }
Stop-Transcript | Out-Null
exit ([int]($falhas.Count -gt 0))

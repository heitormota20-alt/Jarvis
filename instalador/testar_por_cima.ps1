# Roda no GitHub Actions: instala a versao publicada, usa, e instala a nova por cima. Confere que nada se perde.
$ErrorActionPreference = "Continue"
$diag = Join-Path $env:GITHUB_WORKSPACE "instalador\diag"
New-Item -ItemType Directory -Force -Path $diag | Out-Null
Start-Transcript -Path (Join-Path $diag "por_cima.txt") -Force | Out-Null
$app = Join-Path $env:LOCALAPPDATA "Programs\Jarvis"
$velho = (Get-ChildItem "instalador\publicado\JarvisSetup-*.exe" | Select-Object -First 1).FullName
$novo = (Get-ChildItem "instalador\saida\JarvisSetup-*.exe" | Select-Object -First 1).FullName
$falhas = @()

function Conferir($nome, $ok) {
    if ($ok) { Write-Host "  OK    $nome" } else { Write-Host "  FALHA $nome"; $script:falhas += $nome }
}
function Instalar($exe) {
    $t0 = Get-Date
    $p = Start-Process -FilePath $exe -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS=""atalho""" -PassThru
    $null = $p.Handle
    if (-not $p.WaitForExit(1200000)) { $p.Kill() }
    Write-Host ("   {0}: codigo {1} em {2:n0} s" -f (Split-Path -Leaf $exe), $p.ExitCode, ((Get-Date) - $t0).TotalSeconds)
    return ($p.ExitCode -eq 0)
}
function Abrir {
    return Start-Process -FilePath "cmd.exe" -ArgumentList "/c ""$app\jarvis_silencioso.cmd"" --ilha --sem-setup" -WorkingDirectory $app -PassThru -WindowStyle Hidden
}

Write-Host "== 1) Versao publicada, com dados de quem ja usa"
Conferir "instalou a publicada" (Instalar $velho)
$cfg = Join-Path $app "jarvis_config.json"
$hab = Join-Path $app "jarvis_habitos.json"
$semBom = New-Object Text.UTF8Encoding $false
[IO.File]::WriteAllText($cfg, '{"usuario_nome": "Teste", "setup_ok": true, "tom": "amigo", "marca_teste": "fica"}', $semBom)
[IO.File]::WriteAllText($hab, '{"agua": {"meta_ml": 2345}}', $semBom)
$null = Abrir
Start-Sleep -Seconds 40

Write-Host "== 2) Nova por cima, com o Jarvis aberto"
Conferir "instalou a nova por cima" (Instalar $novo)
Conferir "configuracoes mantidas" ((Get-Content $cfg -Raw) -match '"marca_teste":\s*"fica"')
Conferir "habitos mantidos" ((Get-Content $hab -Raw) -match "2345")
$igual = (Get-FileHash (Join-Path $app "jarvis_atualizar.py")).Hash -eq (Get-FileHash "jarvis_atualizar.py").Hash
Conferir "atualizador novo no lugar" $igual
& (Join-Path $app ".venv\Scripts\python.exe") (Join-Path $app "jarvis_atualizar.py") --autoteste
Conferir "autoteste do atualizador" ($LASTEXITCODE -eq 0)

Write-Host "== 3) Abre depois da troca"
$j = Abrir
Start-Sleep -Seconds 60
Conferir "Jarvis continua aberto" (-not $j.HasExited)
$jl = Join-Path $app "jarvis_log.txt"
$txt = ""; if (Test-Path $jl) { $txt = Get-Content $jl -Raw; Copy-Item $jl (Join-Path $diag "por_cima_log.txt") -Force }
Write-Host $txt
Conferir "log sem erro" ($txt -and $txt -notmatch "ERRO FATAL|Traceback \(most recent")
Conferir "configuracoes mantidas depois de abrir" ((Get-Content $cfg -Raw) -match '"marca_teste":\s*"fica"')
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $app "fechar_jarvis.ps1") -Pasta $app

if ($falhas.Count) { Write-Host ("{0} falha(s): {1}" -f $falhas.Count, ($falhas -join "; ")) } else { Write-Host "Tudo certo." }
Stop-Transcript | Out-Null
exit ([int]($falhas.Count -gt 0))

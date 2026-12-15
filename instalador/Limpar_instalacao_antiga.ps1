# Remove a instalacao ANTIGA do Jarvis (Documentos\jarvis-voz + OpenJarvis) e tambem Ollama, modelos e Python,
# para testar o JarvisSetup.exe como um usuario novo. Tudo vai para a LIXEIRA (da para restaurar), nada e apagado direto.
# Pastas grandes demais para a Lixeira: o proprio Windows pergunta antes. Nao mexe no registro do Windows.

# Uso pelo instalador: -Automatico -SoJarvis [-LevarPara "<pasta nova>"]
#   -Automatico: sem perguntas.  -SoJarvis: so o Jarvis antigo (mantem Python, Ollama, modelos e caches).
#   -LevarPara: antes de remover, copia as configuracoes e dados (chaves, habitos, rotinas, voz offline) para a pasta nova.
param([switch]$Automatico, [switch]$SoJarvis, [string]$LevarPara = "")

$ErrorActionPreference = "Continue"
Set-Location $env:TEMP
Add-Type -AssemblyName Microsoft.VisualBasic
$Host.UI.RawUI.WindowTitle = "Desinstalar o Jarvis antigo"

function Tamanho($p) {
    try { (Get-ChildItem -LiteralPath $p -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum } catch { 0 }
}

function ParaLixeira($p) {
    if (-not (Test-Path -LiteralPath $p)) { return }
    try {
        $item = Get-Item -LiteralPath $p -Force
        if ($item.PSIsContainer) {
            # acima de 1 GB: mostra as janelas do Windows (se nao couber na Lixeira, ele pergunta antes de apagar)
            $ui = if ((Tamanho $p) -gt 1GB) { "AllDialogs" } else { "OnlyErrorDialogs" }
            [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($p, $ui, "SendToRecycleBin")
        } else {
            [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($p, "OnlyErrorDialogs", "SendToRecycleBin")
        }
        Write-Host "   Lixeira: $p"
    } catch {
        Write-Host "   Nao consegui: $p ($($_.Exception.Message))" -ForegroundColor Yellow
    }
}

$docs = [Environment]::GetFolderPath("MyDocuments")
$antigas = @((Join-Path $docs "jarvis-voz"), (Join-Path $HOME "Documents\jarvis-voz")) | Select-Object -Unique
$pastas = @(
    (Join-Path $docs "jarvis-voz"),
    (Join-Path $HOME "Documents\jarvis-voz"),
    (Join-Path $env:LOCALAPPDATA "OpenJarvis"),
    (Join-Path $HOME ".openjarvis"),
    (Join-Path $HOME "Downloads\Jarvis-main"),
    (Join-Path $env:LOCALAPPDATA "uv"),
    (Join-Path $env:APPDATA "uv"),
    (Join-Path $HOME ".ollama"),
    (Join-Path $env:LOCALAPPDATA "Ollama"),
    (Join-Path $env:APPDATA "Python")
) | Select-Object -Unique
if ($SoJarvis) {
    $pastas = @($antigas + @((Join-Path $env:LOCALAPPDATA "OpenJarvis"), (Join-Path $HOME ".openjarvis"), (Join-Path $HOME "Downloads\Jarvis-main")))
}
$hf = Join-Path $HOME ".cache\huggingface\hub"
if ($SoJarvis) { $hf = "" }
if ($hf -and (Test-Path $hf)) { $pastas += @(Get-ChildItem $hf -Directory -Filter "models--Systran--faster-whisper-*" | ForEach-Object FullName) }
$pastas = @($pastas | Where-Object { Test-Path -LiteralPath $_ })

Write-Host ""
Write-Host "  Vou remover o Jarvis antigo e o que ele usa. Tudo vai para a LIXEIRA." -ForegroundColor White
Write-Host ""
Write-Host "  - Fechar o Jarvis e o Ollama"
Write-Host "  - Tirar o Jarvis do Claude Code (os ganchos em .claude\settings.json; guardo uma copia .bak)"
Write-Host "  - Tarefas agendadas e atalhos do Jarvis (Area de Trabalho, Iniciar, inicializacao, barra de tarefas)"
Write-Host "  - Desinstalar: Ollama e Python (todas as versoes 3.x e o Python Launcher)"
Write-Host "  - Pastas:"
$pastas | ForEach-Object { Write-Host "      $_" }
Write-Host ""
Write-Host "  ATENCAO: suas chaves (Gemini, Trello, Gmail, Todoist), habitos, rotinas e historico vao junto." -ForegroundColor Yellow
Write-Host "  ATENCAO: outros programas seus que usam Python vao parar de funcionar ate reinstalar o Python." -ForegroundColor Yellow
Write-Host ""
$r = "SIM"
if (-not $Automatico) { $r = Read-Host "  Digite SIM para continuar (qualquer outra coisa cancela)" }
if ($r -ne "SIM") { Write-Host "  Cancelado. Nada foi mudado."; Read-Host "  Enter para fechar"; exit 0 }

$padrao = "jarvis"
if ($SoJarvis) { $padrao = "jarvis-voz|OpenJarvis|Jarvis-main" }
Write-Host ""
Write-Host " [1/6] Fechando o Jarvis e o Ollama..." -ForegroundColor Green
Get-CimInstance Win32_Process | Where-Object {
    (($_.Name -in @("python.exe", "pythonw.exe", "wscript.exe", "cmd.exe", "uv.exe")) -and ($_.CommandLine -match $padrao) -and
     ($_.CommandLine -notmatch "Limpar_instalacao_antiga")) -or
    ((-not $SoJarvis) -and ($_.Name -like "ollama*"))
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2

Write-Host " [2/6] Tirando o Jarvis do Claude Code..." -ForegroundColor Green
$sj = Join-Path $HOME ".claude\settings.json"
if ((Test-Path $sj) -and ((Get-Content $sj -Raw -Encoding UTF8) -match "jarvis_hook")) {
    try {
        Copy-Item $sj "$sj.antes-de-tirar-jarvis.bak" -Force
        $cfg = Get-Content $sj -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($ev in @($cfg.hooks.PSObject.Properties)) {
            $grupos = @($ev.Value | ForEach-Object {
                $_.hooks = @($_.hooks | Where-Object { $_.command -notmatch "jarvis_hook" }); $_
            } | Where-Object { $_.hooks.Count -gt 0 })
            if ($grupos.Count -eq 0) { $cfg.hooks.PSObject.Properties.Remove($ev.Name) } else { $ev.Value = $grupos }
        }
        $json = $cfg | ConvertTo-Json -Depth 50
        [IO.File]::WriteAllText($sj, $json, (New-Object Text.UTF8Encoding $false))
        Write-Host "   Ganchos do Jarvis removidos (copia em settings.json.antes-de-tirar-jarvis.bak)."
    } catch {
        Write-Host "   Nao consegui editar $sj ($($_.Exception.Message)). A copia .bak ficou la." -ForegroundColor Yellow
    }
} else { Write-Host "   Nada do Jarvis la." }

Write-Host " [3/6] Tarefas agendadas e atalhos..." -ForegroundColor Green
Get-ScheduledTask -TaskName "*Jarvis*" -ErrorAction SilentlyContinue | ForEach-Object {
    Unregister-ScheduledTask -TaskName $_.TaskName -TaskPath $_.TaskPath -Confirm:$false; Write-Host "   Tarefa removida: $($_.TaskName)"
}
$ws = New-Object -ComObject WScript.Shell
$lugares = @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Startup"), [Environment]::GetFolderPath("Programs"),
             (Join-Path $env:APPDATA "Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar"),
             (Join-Path $env:APPDATA "Microsoft\Internet Explorer\Quick Launch"))
foreach ($l in $lugares) {
    if (-not (Test-Path $l)) { continue }
    Get-ChildItem $l -Filter "*.lnk" -ErrorAction SilentlyContinue | ForEach-Object {
        $a = $ws.CreateShortcut($_.FullName)
        if (($a.TargetPath + " " + $a.Arguments + " " + $a.WorkingDirectory) -match $padrao) { ParaLixeira $_.FullName }
    }
}

Write-Host " [4/6] Desinstalando o Ollama e o Python..." -ForegroundColor Green
if ($SoJarvis) {
    Write-Host "   Pulado (mantidos)."
} elseif (Get-Command winget -ErrorAction SilentlyContinue) {
    $ids = @("Ollama.Ollama", "Python.Python.3.14", "Python.Python.3.13", "Python.Python.3.12", "Python.Python.3.11", "Python.Python.3.10", "Python.Launcher")
    foreach ($id in $ids) {
        $lista = winget list --id $id -e --accept-source-agreements 2>$null | Out-String
        if ($lista -match [regex]::Escape($id)) {
            Write-Host "   Removendo $id ..."
            winget uninstall --id $id -e --silent --accept-source-agreements
        }
    }
} else {
    Write-Host "   Sem o winget: desinstale Ollama e Python em Configuracoes > Aplicativos." -ForegroundColor Yellow
}
if (-not $SoJarvis) { Get-AppxPackage -Name "*PythonSoftwareFoundation.Python*" -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Host "   Removendo $($_.Name) (Microsoft Store)..."; Remove-AppxPackage $_.PackageFullName
} }

if ($LevarPara) {
    $velha = $antigas | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if ($velha) {
        Write-Host "   Levando suas configuracoes para $LevarPara ..."
        New-Item -ItemType Directory -Force -Path $LevarPara | Out-Null
        Get-ChildItem -LiteralPath $velha -File -Force | Where-Object {
            ($_.Extension -eq ".json" -and $_.Name -ne "jarvis_config.exemplo.json") -or $_.Name -like ".cache*" -or $_.Name -like "*.token*"
        } | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $LevarPara -Force }
        $mod = Join-Path $velha "modelos"
        if (Test-Path $mod) { Copy-Item -LiteralPath $mod -Destination $LevarPara -Recurse -Force }
    }
}
Write-Host " [5/6] Pastas para a Lixeira..." -ForegroundColor Green
foreach ($p in $pastas) { ParaLixeira $p }

Write-Host " [6/6] Conferindo..." -ForegroundColor Green
$sobrou = @($pastas | Where-Object { Test-Path -LiteralPath $_ })
if ($sobrou.Count) { Write-Host "   Ainda existem (feche o que estiver aberto e rode de novo):" -ForegroundColor Yellow; $sobrou | ForEach-Object { Write-Host "     $_" } }
if (Get-Command py -ErrorAction SilentlyContinue) { Write-Host "   O 'py' ainda responde: veja Configuracoes > Aplicativos > Python." -ForegroundColor Yellow }
if (Get-Command ollama -ErrorAction SilentlyContinue) { Write-Host "   O Ollama ainda aparece: veja Configuracoes > Aplicativos > Ollama." -ForegroundColor Yellow }

Write-Host ""
Write-Host "  Pronto. Agora rode o JarvisSetup.exe (Releases do GitHub) como um usuario novo." -ForegroundColor Green
Write-Host "  Para recuperar algo, abra a Lixeira e use 'Restaurar'."
if (-not $Automatico) { Read-Host "  Enter para fechar" }
exit 0

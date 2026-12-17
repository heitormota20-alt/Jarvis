# Fecha o Jarvis e tudo que ele abriu (filhos, netos), para a pasta poder ser apagada ou atualizada.
param([Parameter(Mandatory = $true)][string]$Pasta)
$Pasta = $Pasta.TrimEnd('\')
$todos = @(Get-CimInstance Win32_Process)
$alvo = @{}
foreach ($p in $todos) {
    if ($p.ProcessId -eq $PID) { continue }
    $exe = [string]$p.ExecutablePath
    $cmd = [string]$p.CommandLine
    if ($exe -like "$Pasta\*" -or ($cmd -like "*$Pasta*" -and $cmd -notlike "*fechar_jarvis.ps1*")) { $alvo[[int]$p.ProcessId] = $true }
}
do {     # filhos de quem ja vai ser fechado (ex.: PowerShell que o Jarvis abriu)
    $novo = $false
    foreach ($p in $todos) {
        if ($p.ProcessId -ne $PID -and $alvo.ContainsKey([int]$p.ParentProcessId) -and -not $alvo.ContainsKey([int]$p.ProcessId)) {
            $alvo[[int]$p.ProcessId] = $true; $novo = $true
        }
    }
} while ($novo)
foreach ($id in $alvo.Keys) { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 800
"fechados: $($alvo.Count)"

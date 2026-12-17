# Fecha o Jarvis e tudo que ele abriu (filhos, netos), para a pasta poder ser apagada ou atualizada.
param([Parameter(Mandatory = $true)][string]$Pasta)
$Pasta = $Pasta.TrimEnd('\')
$todos = @(Get-CimInstance Win32_Process)
$alvo = @{}
$poupar = @{}     # quem chamou este script (o desinstalador e seus pais) nunca e fechado
$porId = @{}; foreach ($p in $todos) { $porId[[int]$p.ProcessId] = $p }
$atual = [int]$PID
while ($atual -and -not $poupar.ContainsKey($atual)) {
    $poupar[$atual] = $true
    if ($porId.ContainsKey($atual)) { $atual = [int]$porId[$atual].ParentProcessId } else { break }
}
foreach ($p in $todos) {
    if ($poupar.ContainsKey([int]$p.ProcessId) -or $p.Name -like "unins*" -or $p.Name -like "_iu*") { continue }
    $exe = [string]$p.ExecutablePath
    $cmd = [string]$p.CommandLine
    if ($exe -like "$Pasta\*" -or ($cmd -like "*$Pasta*" -and $cmd -notlike "*fechar_jarvis.ps1*")) { $alvo[[int]$p.ProcessId] = $true }
}
do {     # filhos de quem ja vai ser fechado (ex.: PowerShell que o Jarvis abriu)
    $novo = $false
    foreach ($p in $todos) {
        if (-not $poupar.ContainsKey([int]$p.ProcessId) -and $alvo.ContainsKey([int]$p.ParentProcessId) -and -not $alvo.ContainsKey([int]$p.ProcessId)) {
            $alvo[[int]$p.ProcessId] = $true; $novo = $true
        }
    }
} while ($novo)
foreach ($id in $alvo.Keys) { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 800
"fechados: $($alvo.Count)"

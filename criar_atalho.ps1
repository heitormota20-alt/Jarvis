$pasta = Split-Path -Parent $MyInvocation.MyCommand.Path
$vbs = Join-Path $pasta "Jarvis.vbs"
$ico = Join-Path $pasta "jarvis.ico"
$ws = New-Object -ComObject WScript.Shell

function Novo-Atalho($destino) {
    $lnk = $ws.CreateShortcut($destino)
    $lnk.TargetPath = "$env:WINDIR\System32\wscript.exe"
    $lnk.Arguments = '"' + $vbs + '"'
    $lnk.WorkingDirectory = $pasta
    if (Test-Path $ico) { $lnk.IconLocation = $ico }
    $lnk.Description = "Jarvis"
    $lnk.Save()
}

$area = [Environment]::GetFolderPath("Desktop")
Novo-Atalho (Join-Path $area "Jarvis.lnk")
Write-Host "Atalho 'Jarvis' criado na area de trabalho."

$r = Read-Host "Abrir o Jarvis junto com o Windows? (S/N)"
if ($r -match '^[sSyY]') {
    $ini = [Environment]::GetFolderPath("Startup")
    Novo-Atalho (Join-Path $ini "Jarvis.lnk")
    Write-Host "Pronto: ele vai abrir sozinho quando voce ligar o PC."
}
Write-Host ""
Write-Host "Use o atalho Jarvis. Para atualizar, nao precisa fazer nada: ele se reinicia sozinho."

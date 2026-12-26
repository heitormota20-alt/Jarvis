# Compara os jarvis_*.py instalados com os da versao publicada.
param([string]$Versao)
$app = Join-Path $env:LOCALAPPDATA "Programs\Jarvis"
$certo = Join-Path $env:RUNNER_TEMP "jarvis_publicado"
git worktree add $certo $Versao
if ($LASTEXITCODE -ne 0) { "FALHOU  nao achei $Versao"; exit 1 }
$lista = @(Get-ChildItem "$certo\jarvis_*.py")
$ruins = @()
foreach ($f in $lista) {
  $i = Join-Path $app $f.Name
  if (-not (Test-Path $i)) { $ruins += "$($f.Name) (faltou)"; continue }
  $a = [IO.File]::ReadAllText($i).Replace("`r`n", "`n"); $b = [IO.File]::ReadAllText($f.FullName).Replace("`r`n", "`n")
  if ($a -ne $b) { $ruins += "$($f.Name) (diferente)" }
}
if ($lista.Count -gt 30 -and $ruins.Count -eq 0) { "PASSOU  $($lista.Count) arquivos instalados iguais aos da $Versao"; exit 0 }
"FALHOU  $($ruins -join '; ')"; exit 1

# Simula um PC com a 1.0.30 instalada (do release) abrindo hoje: o atualizador antigo tem que trazer a main inteira.
param([string]$De = "v1.0.30")
$ErrorActionPreference = "Stop"
$t = Join-Path $env:RUNNER_TEMP "jarvis_1030"
git worktree add $t $De
if ($LASTEXITCODE -ne 0) { "FALHOU  nao achei a tag $De"; exit 1 }
$ErrorActionPreference = "Continue"
$certo = Join-Path $env:RUNNER_TEMP "jarvis_certo"      # o commit que o atualizador baixou, para comparar com ele (e nao com este ramo)
[IO.File]::WriteAllText("$t\.jarvis_versao", "velho")
$antes = (Get-FileHash "$t\jarvis_atualizar.py").Hash
python "$t\jarvis_atualizar.py" 2>&1 | ForEach-Object { "$_" }
$versao = [IO.File]::ReadAllText("$t\.jarvis_versao").Trim()
"versao gravada: $versao"
git worktree add $certo $versao
$ruins = @()
$lista = git ls-tree --name-only $versao | Where-Object { $_ -match '^jarvis_.*\.py$' -and $_ -ne "jarvis_atualizar.py" }
foreach ($f in $lista) {
  if (-not (Test-Path "$t\$f")) { $ruins += "$f (faltou)"; continue }
  $a = [IO.File]::ReadAllText("$t\$f").Replace("`r`n", "`n"); $b = [IO.File]::ReadAllText("$certo\$f").Replace("`r`n", "`n")
  if ($a -ne $b) { $ruins += "$f (diferente)" }
}
if ($versao -match '^[0-9a-f]{40}$' -and $lista.Count -gt 30 -and $ruins.Count -eq 0) { "PASSOU  $De atualizou os $($lista.Count) arquivos para a main" }
else { "FALHOU  $De para a main: $($ruins -join '; ')"; exit 1 }
if ((Get-FileHash "$t\jarvis_atualizar.py").Hash -eq $antes) { "AVISO   o proprio atualizador continuou o antigo (esperado ate a 1.0.31)" }
Push-Location $t
python -m py_compile (Get-ChildItem jarvis_*.py).FullName
if ($LASTEXITCODE -ne 0) { "FALHOU  codigo atualizado nao compila"; exit 1 }
"PASSOU  codigo atualizado compila"
Pop-Location

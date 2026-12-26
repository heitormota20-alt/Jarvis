# Mesmo bloco do teste 28 do roteiro do QA.
& {
  $inst = "$env:LOCALAPPDATA\Programs\Jarvis"
  $py = "$inst\.venv\Scripts\python.exe"
  if (-not (Test-Path $py)) { $py = (py -3.13 -c "import sys;print(sys.executable)") }
  $t = Join-Path ([IO.Path]::GetTempPath()) ("jarvis_teste_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
  New-Item -ItemType Directory $t | Out-Null
  $url = "https://raw.githubusercontent.com/heitormota20-alt/Jarvis/main/jarvis_atualizar.py"
  Invoke-WebRequest $url -OutFile "$t\jarvis_atualizar.py" -UseBasicParsing
  if (-not (Select-String -Path "$t\jarvis_atualizar.py" -Pattern "_trocar_tudo" -Quiet)) { "PAROU: veio o atualizador antigo. Tente de novo em 5 minutos."; return }
  function Mostra($nome, $ok) { if ($ok) { "PASSOU  $nome" } else { "FALHOU  $nome" } }
  function Versao { [IO.File]::ReadAllText("$t\.jarvis_versao").Trim() }
  function Sobras { @(Get-ChildItem $t -Filter "*.novo").Count }
  function Total { @(Get-ChildItem $t -Filter "jarvis_*.py").Count }

  & $py "$t\jarvis_atualizar.py" --autoteste
  Mostra "1. autoteste" ($LASTEXITCODE -eq 0)

  [IO.File]::WriteAllText("$t\jarvis_ilha.py", "x = 1")
  [IO.File]::WriteAllText("$t\jarvis_voz.py", "x = 1")
  [IO.File]::WriteAllText("$t\.jarvis_versao", "velho")
  $preso = [IO.File]::Open("$t\jarvis_voz.py", "Open", "Read", "Read")
  try { $saida = (& $py "$t\jarvis_atualizar.py" | Out-String) } finally { $preso.Close() }
  $saida
  $ilha = [IO.File]::ReadAllText("$t\jarvis_ilha.py")
  $voz = [IO.File]::ReadAllText("$t\jarvis_voz.py")
  Mostra "2. arquivo bloqueado: nada mudou" (($saida -match "nao consegui trocar") -and ((Versao) -eq "velho") -and ($ilha -eq "x = 1") -and ($voz -eq "x = 1") -and ((Total) -eq 3) -and ((Sobras) -eq 0))

  & $py "$t\jarvis_atualizar.py"
  $voz = [IO.File]::ReadAllText("$t\jarvis_voz.py")
  Mostra "3. liberado: atualizou tudo" (((Versao) -match "^[0-9a-f]{40}$") -and ($voz -ne "x = 1") -and ((Total) -gt 30) -and ((Sobras) -eq 0))
  "Pasta do teste: $t"
}

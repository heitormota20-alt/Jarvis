# Abre o Jarvis ja instalado com um microfone de mentira e confere que ele continua aberto e chega no "Pronto".
param([string]$Cenario)
$app = Join-Path $env:LOCALAPPDATA "Programs\Jarvis"
$semBom = New-Object Text.UTF8Encoding $false
[IO.File]::WriteAllText((Join-Path $app "jarvis_config.json"), '{"usuario_nome": "Teste", "setup_ok": true, "tom": "amigo", "atualizar_sozinho": false' + $(if ($Cenario -eq "dois_microfones") { ', "microfone": "Webcam de teste"' }) + '}', $semBom)
if ($Cenario -eq "sem_whisper") {        # nem o nosso endereco nem o Hugging Face respondem
  Add-Content "$env:SystemRoot\System32\drivers\etc\hosts" "`n127.0.0.1 github.com"
}
if ($Cenario -in "sem_whisper", "sem_hf") {
  Add-Content "$env:SystemRoot\System32\drivers\etc\hosts" "`n127.0.0.1 huggingface.co`n127.0.0.1 hf.co"
  ipconfig /flushdns | Out-Null
}
$env:PYTHONIOENCODING = "utf-8"
$log = Join-Path $env:RUNNER_TEMP "mic.txt"; $erro = Join-Path $env:RUNNER_TEMP "mic_erro.txt"
$p = Start-Process (Join-Path $app ".venv\Scripts\python.exe") -ArgumentList "-u ""$PWD\qa\com_microfone.py"" ""$app"" $Cenario" -PassThru -RedirectStandardOutput $log -RedirectStandardError $erro
$null = $p.Handle
$t0 = Get-Date; $pronto = 0
$depois = 90; if ($Cenario -in "pedido", "novidades") { $depois = 230 } elseif ($Cenario -in "despedida", "erro", "dois_microfones") { $depois = 140 }
while (((Get-Date) - $t0).TotalSeconds -lt 420 -and -not $p.HasExited) {
  Start-Sleep -Seconds 2
  if (-not $pronto -and (Select-String -Path $log -Pattern "^Pronto\." -Quiet)) { $pronto = [int]((Get-Date) - $t0).TotalSeconds }
  if ($pronto -and ((Get-Date) - $t0).TotalSeconds -gt $pronto + $depois) { break }
}
"--- log"; Get-Content $log -Encoding UTF8; "--- erros"; Get-Content $erro -Encoding UTF8 | Select-Object -Last 60; "---"
$seg = [int]((Get-Date) - $t0).TotalSeconds
if ($Cenario -eq "despedida") {
  if ($p.HasExited -and $p.ExitCode -eq 0 -and $pronto) { "PASSOU  despedida: fechou com 'Jarvis, tchau'"; exit 0 }
  "FALHOU  despedida: nao fechou com 'Jarvis, tchau'"; if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }; exit 1
}
if ($p.HasExited) { "FALHOU  ${Cenario}: o Jarvis fechou sozinho em $seg s, codigo $($p.ExitCode)"; exit 1 }
Stop-Process -Id $p.Id -Force
if (-not $pronto -and $Cenario -ne "sem_whisper") { "FALHOU  ${Cenario}: aberto, mas nao chegou no Pronto em $seg s"; exit 1 }
if ($Cenario -eq "sem_hf" -and -not (Select-String -Path $log -Pattern "modelo de voz '.*' baixado" -Quiet)) { "FALHOU  o modelo nao veio do nosso endereco"; exit 1 }
"PASSOU  ${Cenario}: continua aberto depois de $seg s (Pronto em $pronto s)"

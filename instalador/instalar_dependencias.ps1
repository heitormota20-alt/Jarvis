# Chamado pelo JarvisSetup.exe depois de copiar os arquivos.
# Mostra a janela "Preparando o Jarvis" e baixa o Python 3.13 e as bibliotecas para DENTRO da pasta do Jarvis.
# Sai com 0 quando deu tudo certo e 1 quando a pessoa desistiu depois de um erro.
# -SoBase: so o Python e a tela de boas-vindas (rapido), para a pessoa escolher tudo ANTES do download grande.
# -Resto: chamado pela tela "Preparando seu espaco" (sem janela; o progresso vai para o arquivo -Progresso).
param([switch]$Ollama, [switch]$Silencioso, [switch]$SoBase, [switch]$Resto, [string]$Progresso = "")
if ($Resto) { $Silencioso = $true }      # quem pergunta "tentar de novo" e a tela do Jarvis

$ErrorActionPreference = "Continue"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$app = Split-Path -Parent $MyInvocation.MyCommand.Path
$uv = Join-Path $app "uv.exe"
$env:UV_PYTHON_INSTALL_DIR = Join-Path $app "python"
$env:UV_CACHE_DIR = Join-Path $app "cache"
$env:UV_PYTHON_PREFERENCE = "only-managed"
$venv = Join-Path $app ".venv"
$py = Join-Path $venv "Scripts\python.exe"
$req = Join-Path $app "requirements.txt"
$log = Join-Path $app "instalacao_log.txt"
$modo = "completa"; if ($SoBase) { $modo = "base" } elseif ($Resto) { $modo = "resto" }
"[$(Get-Date)] instalacao iniciada ($modo)" | Out-File $log -Append -Encoding utf8

$script:ultProg = [datetime]::MinValue
$script:passoNome = ""
function Progresso($pct, $det, $fim = $false, $erro = "") {
    # a tela de boas-vindas le este arquivo para mostrar a barra de "Preparando seu espaco"
    if (-not $Progresso) { return }
    if (-not $fim -and -not $erro -and ((Get-Date) - $script:ultProg).TotalMilliseconds -lt 400) { return }
    $script:ultProg = Get-Date
    $o = @{ pct = [int]$pct; passo = [string]$script:passoNome; det = [string]$det; fim = [bool]$fim; erro = [string]$erro } | ConvertTo-Json -Compress
    try { [IO.File]::WriteAllText($Progresso, $o, (New-Object Text.UTF8Encoding $false)) } catch { }
}

$LIMA = [System.Drawing.Color]::FromArgb(197, 248, 50)
$ESCURO = [System.Drawing.Color]::FromArgb(17, 24, 18)
$CINZA = [System.Drawing.Color]::FromArgb(110, 116, 106)
$VERMELHO = [System.Drawing.Color]::FromArgb(190, 40, 40)

# ------------------------------------------------------------------ janela
$f = New-Object System.Windows.Forms.Form
$f.Text = "Preparando o Jarvis"
$f.ClientSize = New-Object System.Drawing.Size(540, 420)
$f.StartPosition = "CenterScreen"
$f.FormBorderStyle = "FixedDialog"
$f.MaximizeBox = $false
$f.BackColor = [System.Drawing.Color]::FromArgb(250, 250, 248)
$f.Font = New-Object System.Drawing.Font("Segoe UI", 10)
$f.TopMost = $true
$ico = Join-Path $app "jarvis.ico"
if (Test-Path $ico) { $f.Icon = New-Object System.Drawing.Icon($ico) }

$topo = New-Object System.Windows.Forms.Panel
$topo.BackColor = $LIMA
$topo.SetBounds(0, 0, 540, 92)
$f.Controls.Add($topo)
$tit = New-Object System.Windows.Forms.Label
$tit.Text = "Preparando o Jarvis"
$tit.Font = New-Object System.Drawing.Font("Segoe UI", 16, [System.Drawing.FontStyle]::Bold)
$tit.ForeColor = $ESCURO
$tit.BackColor = $LIMA
$tit.SetBounds(28, 16, 480, 34)
$topo.Controls.Add($tit)
$sub = New-Object System.Windows.Forms.Label
$sub.Text = "Leva de 3 a 10 minutos, conforme a sua internet. Pode usar o PC enquanto isso."
$sub.ForeColor = $ESCURO
$sub.BackColor = $LIMA
$sub.SetBounds(30, 54, 490, 22)
$topo.Controls.Add($sub)
if ($SoBase) { $sub.Text = "Leva cerca de 1 minuto. Depois você escolhe tudo e o resto baixa em seguida." }

$nomes = @("Baixar o Python (só para o Jarvis)", "Criar o espaço do Jarvis", "Baixar voz, ilha e reconhecimento de fala")
if ($SoBase) { $nomes = @("Baixar o Python (só para o Jarvis)", "Criar o espaço do Jarvis", "Preparar a tela de boas-vindas"); $Ollama = $false }
if ($Ollama) { $nomes += "Baixar o cérebro local (Ollama + Gemma)" }
$itens = @()
for ($i = 0; $i -lt $nomes.Count; $i++) {
    $l = New-Object System.Windows.Forms.Label
    $l.Text = [string][char]0x25CB + "   " + $nomes[$i]
    $l.ForeColor = $CINZA
    $l.SetBounds(30, (112 + $i * 32), 480, 26)
    $f.Controls.Add($l)
    $itens += $l
}
$yBarra = 112 + $nomes.Count * 32 + 14
$barra = New-Object System.Windows.Forms.ProgressBar
$barra.SetBounds(30, $yBarra, 480, 14)
$barra.Maximum = 1000
$f.Controls.Add($barra)
$det = New-Object System.Windows.Forms.Label
$det.ForeColor = $CINZA
$det.Font = New-Object System.Drawing.Font("Segoe UI", 8.5)
$det.SetBounds(30, ($yBarra + 22), 480, 40)
$f.Controls.Add($det)

function Novo-Botao($texto, $x, $forte) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $texto
    $b.SetBounds($x, 360, 150, 38)
    $b.FlatStyle = "Flat"
    if ($forte) { $b.FlatAppearance.BorderSize = 0; $b.BackColor = $LIMA } else { $b.FlatAppearance.BorderSize = 1; $b.BackColor = [System.Drawing.Color]::White }
    $b.ForeColor = $ESCURO
    $b.Font = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Bold)
    $b.Visible = $false
    $f.Controls.Add($b)
    return $b
}
$bDetalhes = Novo-Botao "Ver detalhes" 30 $false
$bDesistir = Novo-Botao "Fechar" 200 $false
$bDeNovo = Novo-Botao "Tentar de novo" 360 $true
$script:acao = ""
$bDetalhes.Add_Click({ Start-Process notepad.exe $log })
$bDesistir.Add_Click({ $script:acao = "desistir" })
$bDeNovo.Add_Click({ $script:acao = "denovo" })
$f.Add_FormClosing({ if ($script:acao -ne "fim") { $script:acao = "desistir" } })

if (-not $Resto) { $f.Show() }
if (-not $Resto) { $f.Activate() }
[System.Windows.Forms.Application]::DoEvents()
$f.TopMost = $false

function Pump { [System.Windows.Forms.Application]::DoEvents() }

function Marcar($i, $estado) {
    $simb = @{ "fila" = 0x25CB; "fazendo" = 0x25D0; "ok" = 0x2713; "erro" = 0x2715 }[$estado]
    $itens[$i].Text = [string][char]$simb + "   " + $nomes[$i]
    if ($estado -eq "fazendo") { $script:passoNome = $nomes[$i]; Progresso ($barra.Value / 10) "" }
    if ($estado -eq "ok") { $itens[$i].ForeColor = [System.Drawing.Color]::FromArgb(70, 110, 20) }
    elseif ($estado -eq "erro") { $itens[$i].ForeColor = $VERMELHO }
    elseif ($estado -eq "fazendo") { $itens[$i].ForeColor = $ESCURO }
    else { $itens[$i].ForeColor = $CINZA }
    $estilo = [System.Drawing.FontStyle]::Regular
    if ($estado -eq "fazendo") { $estilo = [System.Drawing.FontStyle]::Bold }
    $itens[$i].Font = New-Object System.Drawing.Font("Segoe UI", 10, $estilo)
    Pump
}

function Rodar($exe, $argumentos, $ini, $fim, $minutos) {
    # roda escondido; a barra anda de $ini ate $fim pelo tempo esperado (ou pela % que o programa mostrar)
    $out = Join-Path $env:TEMP "jarvis_inst_out.txt"
    $err = Join-Path $env:TEMP "jarvis_inst_err.txt"
    Remove-Item $out, $err -ErrorAction SilentlyContinue
    "`r`n> $exe $argumentos" | Out-File $log -Append -Encoding utf8
    try {
        $p = Start-Process -FilePath $exe -ArgumentList $argumentos -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
    } catch {
        $det.Text = "Não consegui iniciar: " + $_.Exception.Message
        ("falha ao iniciar: " + $_.Exception.Message) | Out-File $log -Append -Encoding utf8
        return 1
    }
    $null = $p.Handle
    $t0 = Get-Date
    while (-not $p.HasExited) {
        Start-Sleep -Milliseconds 150
        $seg = ((Get-Date) - $t0).TotalSeconds
        $frac = 1 - [Math]::Exp(-$seg / ($minutos * 60 / 2.5))
        $ultima = $null
        try { $ultima = Get-Content $err -Tail 1 -ErrorAction SilentlyContinue } catch { }
        if (-not $ultima) { try { $ultima = Get-Content $out -Tail 1 -ErrorAction SilentlyContinue } catch { } }
        if ($ultima) {
            $limpa = ([string]$ultima -replace '\x1b\[[0-9;?]*[A-Za-z]', '').Trim()
            if ($limpa -match '(\d{1,3})%') { $frac = [Math]::Max($frac, [Math]::Min(1.0, [int]$Matches[1] / 100.0)) }
            if ($limpa.Length -gt 90) { $limpa = $limpa.Substring(0, 90) + "..." }
            if ($limpa) { $det.Text = $limpa }
        }
        $barra.Value = [int]([Math]::Min($fim - 2, $ini + ($fim - $ini) * $frac))
        Progresso ($barra.Value / 10) $det.Text
        Pump
        if ($script:acao -eq "desistir") { try { $p.Kill() } catch { }; return 1 }
    }
    foreach ($a in @($out, $err)) { if (Test-Path $a) { Get-Content $a | Out-File $log -Append -Encoding utf8 } }
    $barra.Value = $fim
    Pump
    return [int]$p.ExitCode
}

function Python-Baixado {
    # o python.exe que o uv baixou para dentro da pasta do Jarvis (sem depender do atalho de versao que o uv cria)
    $pasta = Join-Path $app "python"
    if (-not (Test-Path $pasta)) { return "" }
    $achado = Get-ChildItem $pasta -Directory -Filter "cpython-3.13*" -ErrorAction SilentlyContinue |
        Where-Object { -not ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) } |
        Sort-Object Name -Descending |
        ForEach-Object { Join-Path $_.FullName "python.exe" } |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($achado) { return $achado }
    return ""
}

function Tirar-Atalhos-De-Versao {
    # o uv cria um atalho de pasta (cpython-3.13-...) que alguns Windows bloqueiam (erro 448); o Jarvis nao precisa dele
    $pasta = Join-Path $app "python"
    Get-ChildItem $pasta -Force -ErrorAction SilentlyContinue | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint } | ForEach-Object {
        cmd.exe /c rmdir "$($_.FullName)" 2>&1 | Out-Null       # rmdir sem /s tira so o atalho, nunca o conteudo
        "atalho de versao removido: $($_.Name)" | Out-File $log -Append -Encoding utf8
    }
}

function Corrigir-Venv($base) {
    # aponta o .venv direto para a pasta real do Python (e nao para o atalho de versao)
    $cfg = Join-Path $venv "pyvenv.cfg"
    if (-not (Test-Path $cfg)) { return }
    $real = Split-Path -Parent $base
    $linhas = @(Get-Content $cfg -Encoding UTF8 | ForEach-Object { if ($_ -match '^\s*home\s*=') { "home = $real" } else { $_ } })
    [IO.File]::WriteAllLines($cfg, [string[]]$linhas, (New-Object Text.UTF8Encoding $false))
    "pyvenv.cfg: home = $real" | Out-File $log -Append -Encoding utf8
}

function Python-Responde {
    if (-not (Test-Path $py)) { return $false }
    $r = & $py -c "import sys; print(sys.version)" 2>&1
    ("teste do python do Jarvis: " + ($r | Out-String).Trim()) | Out-File $log -Append -Encoding utf8
    return ($LASTEXITCODE -eq 0)
}

function Passo($i, $ini, $fim, $minutos, $exe, $argumentos, $verifica = $null) {
    # tenta 3 vezes sozinho; depois pergunta (Tentar de novo / Fechar)
    while ($true) {
        for ($t = 1; $t -le 3; $t++) {
            Marcar $i "fazendo"
            # da 2a tentativa em diante, o uv confere os certificados pelo Windows (antivirus que inspeciona a internet)
            if ($t -gt 1) { $env:UV_NATIVE_TLS = "1"; $env:UV_SYSTEM_CERTS = "1" }
            $r = Rodar $exe $argumentos $ini $fim $minutos
            if ($script:acao -eq "desistir") { return $false }
            if (($r -ne 0) -and $verifica -and (& $verifica)) {
                "codigo $r, mas o resultado esta no lugar: segue" | Out-File $log -Append -Encoding utf8
                $r = 0
            }
            if ($r -eq 0) { Marcar $i "ok"; return $true }
            $det.Text = "A conexão falhou. Tentando de novo ($t de 3)..."
            for ($k = 0; $k -lt 30; $k++) { Start-Sleep -Milliseconds 100; Pump }
        }
        Marcar $i "erro"
        if ($Silencioso) { "falhou sem ninguem para clicar (instalacao silenciosa)" | Out-File $log -Append -Encoding utf8; return $false }
        $det.ForeColor = $VERMELHO
        $det.Text = "Não deu certo. Confira a internet e clique em Tentar de novo. Se continuar, clique em Ver detalhes."
        $bDetalhes.Visible = $true; $bDesistir.Visible = $true; $bDeNovo.Visible = $true
        $script:acao = ""
        while ($script:acao -eq "") { Start-Sleep -Milliseconds 100; Pump }
        $bDetalhes.Visible = $false; $bDesistir.Visible = $false; $bDeNovo.Visible = $false
        $det.ForeColor = $CINZA
        if ($script:acao -eq "desistir") { return $false }
        $script:acao = ""
    }
}

$q = [string][char]34
$fatia = [int](1000 / $nomes.Count)
# --no-bin: sem copiar python.exe para outra pasta do PC (tudo fica dentro da pasta do Jarvis)
$ok = Passo 0 0 $fatia 1.5 $uv "python install 3.13 --no-bin --no-registry" { [bool](Python-Baixado) }
if ($ok) {
    $base = Python-Baixado
    "python do Jarvis: $base" | Out-File $log -Append -Encoding utf8
    Tirar-Atalhos-De-Versao
    if (-not (Test-Path $py)) {
        $ok = Passo 1 $fatia (2 * $fatia) 0.3 $uv ("venv --python " + $q + $base + $q + " " + $q + $venv + $q) { Test-Path $py }
    }
    if ($ok) {
        Corrigir-Venv $base
        if (-not (Python-Responde)) {
            # .venv quebrado: recria do zero e confere de novo
            Remove-Item $venv -Recurse -Force -ErrorAction SilentlyContinue
            $ok = Passo 1 $fatia (2 * $fatia) 0.3 $uv ("venv --python " + $q + $base + $q + " " + $q + $venv + $q) { Test-Path $py }
            if ($ok) { Corrigir-Venv $base; $ok = Python-Responde }
            if (-not $ok) { Marcar 1 "erro"; $det.ForeColor = $VERMELHO; $det.Text = "Não consegui preparar o Python do Jarvis. Clique em Ver detalhes." }
        }
        if ($ok) { Marcar 1 "ok" }
    }
}
if ($ok) {
    if ($SoBase) {
        $ok = Passo 2 (2 * $fatia) 1000 1.5 $uv ("pip install --python " + $q + $py + $q + " -c " + $q + $req + $q + " PySide6-Essentials spotipy truststore")
        if ($ok) {
            "[$(Get-Date)] base pronta (tela de boas-vindas)" | Out-File $log -Append -Encoding utf8
            $barra.Value = 1000; $tit.Text = "Pronto!"; $sub.Text = "Agora é com você: escolha como o Jarvis vai funcionar."
            for ($k = 0; $k -lt 15; $k++) { Start-Sleep -Milliseconds 100; Pump }
            $script:acao = "fim"; $f.Close(); exit 0
        }
    } else {
    $ok = Passo 2 (2 * $fatia) (3 * $fatia) 5 $uv ("pip install --python " + $q + $py + $q + " -r " + $q + $req + $q)
    }
    if ($ok -and -not $SoBase -and (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
        $det.Text = "Placa NVIDIA encontrada: instalando a aceleração de voz..."
        $r = Rodar $uv ("pip install --python " + $q + $py + $q + " nvidia-cublas-cu12 nvidia-cudnn-cu12") (3 * $fatia - 40) (3 * $fatia) 3
        if ($r -ne 0) { "aceleracao NVIDIA nao instalada (segue no processador)" | Out-File $log -Append -Encoding utf8 }
    }
}
# memoria do PC: o cerebro local (Gemma) precisa de bastante RAM; em PC com pouca memoria ele trava tudo
$ramGB = 0
try { $ramGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1) } catch { }
"memoria do PC: $ramGB GB" | Out-File $log -Append -Encoding utf8
$pulouOllama = $false
if ($ok -and $Ollama -and $ramGB -gt 0 -and $ramGB -lt 12) {
    $pulouOllama = $true
    Marcar 3 "erro"
    $det.Text = "Este PC tem $ramGB GB de memória; o cérebro local precisa de pelo menos 12 GB. Na primeira abertura, escolha o Gemini (grátis)."
    "cerebro local pulado: pouca memoria ($ramGB GB)" | Out-File $log -Append -Encoding utf8
    for ($k = 0; $k -lt 50; $k++) { Start-Sleep -Milliseconds 100; Pump }
}

function Ollama-Responde {
    # pergunta direto ao servidor, sem rodar "ollama list": com o servidor desligado, o ollama.exe abre o
    # "ollama app.exe" sozinho, e o app herda a saida capturada (2>&1): o PowerShell esperava para sempre
    try { $null = Invoke-WebRequest "http://127.0.0.1:11434/api/version" -UseBasicParsing -TimeoutSec 2; return $true } catch { return $false }
}

function Ligar-Ollama($exe) {
    # o download do modelo so funciona com o servidor do Ollama ligado
    if (Ollama-Responde) { "servidor do Ollama ligado (ja estava)" | Out-File $log -Append -Encoding utf8; return $true }
    $app = Join-Path (Split-Path -Parent $exe) "ollama app.exe"
    if (Test-Path $app) { Start-Process -FilePath $app -WindowStyle Hidden } else { Start-Process -FilePath $exe -ArgumentList "serve" -WindowStyle Hidden }
    $limite = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $limite) {
        for ($j = 0; $j -lt 5; $j++) { Start-Sleep -Milliseconds 100; Pump }
        if (Ollama-Responde) { "servidor do Ollama ligado" | Out-File $log -Append -Encoding utf8; return $true }
    }
    "servidor do Ollama nao ligou em 30 s" | Out-File $log -Append -Encoding utf8
    return $false
}

if ($ok -and $Ollama -and -not $pulouOllama) {
    $oll = ""
    $c = Get-Command ollama -ErrorAction SilentlyContinue
    if ($c) { $oll = $c.Source }
    $cand = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
    $pastaOll = Join-Path $app "ollama"
    $port = Join-Path $pastaOll "ollama.exe"
    $ok3 = $true
    if (-not $oll -and -not (Test-Path $cand) -and -not (Test-Path $port)) {
        # Ollama portatil (zip oficial) dentro da pasta do Jarvis: sem instalar, sem icone na bandeja, sem iniciar com o
        # Windows. O Jarvis liga o "ollama serve" so quando o cerebro local e usado; desinstalar o Jarvis apaga tudo.
        $zip = Join-Path $env:TEMP "ollama-jarvis.zip"
        $ok3 = Passo 3 (3 * $fatia) (3 * $fatia + 40) 4 "curl.exe" ("-L --fail --retry 3 -o " + $q + $zip + $q + " https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip")
        if ($ok3) {
            New-Item -ItemType Directory -Force $pastaOll | Out-Null
            $ok3 = Passo 3 (3 * $fatia + 40) (3 * $fatia + 60) 2 "tar.exe" ("-xf " + $q + $zip + $q + " -C " + $q + $pastaOll + $q) { Test-Path $port }
        }
        Remove-Item $zip -ErrorAction SilentlyContinue
    }
    if (-not $oll -and (Test-Path $cand)) { $oll = $cand }
    if (-not $oll -and (Test-Path $port)) {
        $oll = $port
        $env:OLLAMA_MODELS = Join-Path $pastaOll "models"     # o Gemma do portatil tambem fica na pasta do Jarvis
    }
    if ($ok3 -and $oll) {
        $det.Text = "Ligando o Ollama..."
        if (-not (Ligar-Ollama $oll)) { $ok3 = $false; $det.Text = "O Ollama não ligou. O Jarvis funciona com o Gemini até lá." }
    }
    if ($ok3 -and $oll -and $env:JARVIS_TESTE_SEM_MODELO) { $ok3 = Passo 3 (3 * $fatia + 60) 1000 0.2 $oll "--version" }
    elseif ($ok3 -and $oll) { $ok3 = Passo 3 (3 * $fatia + 60) 1000 12 $oll "pull gemma4:e4b" }
    if (-not $ok3) {
        "cerebro local nao instalado" | Out-File $log -Append -Encoding utf8
        $script:acao = ""           # o Jarvis funciona sem o cerebro local (Gemini); nao trava a instalacao
    }
}

if ($ok) {
    # confere se o Jarvis consegue abrir neste PC (microfone, tela, voz) e deixa tudo no log
    $det.Text = "Conferindo se o Jarvis abre neste PC..."
    Pump
    $diag = & $py (Join-Path $app "jarvis_voz.py") --diagnostico 2>&1 | Out-String
    $diag | Out-File $log -Append -Encoding utf8
    if ($diag -match "microfone") {
        if ($diag -match "Microfone: NAO") {
            $sub.Text = "Tudo instalado. Não achei microfone: libere em Configurações › Privacidade › Microfone."
        }
    }
    try { Start-Process -FilePath $uv -ArgumentList "cache clean" -WindowStyle Hidden -Wait } catch { }
    $barra.Value = 1000
    $tit.Text = "Tudo pronto!"
    if ($sub.Text -notmatch "microfone") { $sub.Text = "O Jarvis vai abrir com a tela de boas-vindas." }
    $det.Text = ""
    try { [IO.File]::WriteAllText((Join-Path $app ".deps_ok"), (Get-FileHash $req -Algorithm SHA256).Hash) } catch { }
    if ($Ollama -and -not $pulouOllama -and $ok3) { "cerebro local pronto" | Out-File $log -Append -Encoding utf8 }
    "[$(Get-Date)] instalacao concluida" | Out-File $log -Append -Encoding utf8
    Progresso 100 "Tudo pronto" $true
    for ($k = 0; $k -lt 40; $k++) { Start-Sleep -Milliseconds 100; Pump }
    $script:acao = "fim"
    $f.Close()
    exit 0
}
"[$(Get-Date)] instalacao interrompida" | Out-File $log -Append -Encoding utf8
Progresso ($barra.Value / 10) $det.Text $false ("Não terminou: " + $script:passoNome)
if (-not $Silencioso -and $script:acao -ne "desistir") {
    # deixa a pessoa ver o erro e abrir os detalhes antes de fechar
    $bDetalhes.Visible = $true; $bDesistir.Visible = $true
    $script:acao = ""
    while ($script:acao -eq "") { Start-Sleep -Milliseconds 100; Pump }
}
$script:acao = "fim"
$f.Close()
exit 1

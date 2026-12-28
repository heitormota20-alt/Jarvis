# So para descobrir: o que o Deezer do PC aceita (links, acessibilidade) sem conta.
New-Item -ItemType Directory fotos -Force | Out-Null
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
function Foto($n) { $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object Drawing.Bitmap $b.Width,$b.Height
  [Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size); $i.Save("$PWD\fotos\$n.png") }
function Arvore($rot) { "### $rot"
 foreach ($p in Get-Process deezer* -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 }) {
  $w=[Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle); "JANELA $($p.MainWindowTitle)"
  for ($t=0; $t -lt 2; $t++) { $all=$w.FindAll('Descendants',[Windows.Automation.Condition]::TrueCondition); Start-Sleep 3 }
  "ELEMENTOS $($all.Count)"
  $all | Where-Object { $_.Current.Name } | Select-Object -First 90 | ForEach-Object { "$($_.Current.ControlType.ProgrammaticName -replace 'ControlType.','') | $($_.Current.Name) | $($_.Current.AutomationId)" } } }
choco install deezer -y --no-progress | Select-Object -Last 3
$exe = "$env:LOCALAPPDATA\Programs\deezer-desktop\Deezer.exe"
Start-Process $exe -ArgumentList '--force-renderer-accessibility'
Start-Sleep 25; Foto 1_aberto; Arvore 'aberto'
$n=2
foreach ($l in 'deezer://www.deezer.com/search/angra','deezer://www.deezer.com/artist/27?autoplay=true','deezer://www.deezer.com/track/3135556?autoplay=true') {
  Start-Process $l; Start-Sleep 12; Foto "$n"; Arvore $l; $n++ }
$asar = Join-Path (Split-Path $exe) 'resources\app.asar'; "ASAR $((Get-Item $asar).Length)"
npx --yes @electron/asar extract $asar asar 2>&1 | Select-Object -Last 2
Get-ChildItem asar -Recurse -Depth 2 | Select-Object -First 60 | ForEach-Object { $_.FullName.Substring($PWD.Path.Length) }
python instalador\asar_ver.py asar
exit 0

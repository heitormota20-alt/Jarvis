# So para descobrir: o Deezer abre pelo link? pede conta? os botoes aparecem para a acessibilidade do Windows?
New-Item -ItemType Directory fotos -Force | Out-Null
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
function Foto($n) { $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object Drawing.Bitmap $b.Width,$b.Height
  [Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size); $i.Save("$PWD\fotos\$n.png") }
choco install deezer -y --no-progress | Select-Object -Last 6
$exe = Get-ChildItem "$env:LOCALAPPDATA\Programs","$env:ProgramFiles","${env:ProgramFiles(x86)}" -Recurse -Filter Deezer.exe -ErrorAction SilentlyContinue | Select-Object -First 1
"EXE: $($exe.FullName)  versao $($exe.VersionInfo.FileVersion)"
"PROTOCOLO: " + (Get-ItemProperty 'HKCU:\Software\Classes\deezer\shell\open\command','Registry::HKEY_CLASSES_ROOT\deezer\shell\open\command' -ErrorAction SilentlyContinue | ForEach-Object '(default)')
if ($exe) { Start-Process $exe.FullName }
Start-Sleep 25; Foto 1_aberto
foreach ($l in 'deezer://www.deezer.com/search/angra','deezer://www.deezer.com/artist/27?autoplay=true') {
  try { Start-Process $l } catch { "FALHOU $l $_" }
  Start-Sleep 12; Foto ("2_" + ($l -replace '\W+','_')) }
Get-Process | Where-Object { $_.MainWindowTitle } | Select-Object ProcessName, MainWindowTitle | Format-Table -AutoSize
foreach ($p in Get-Process deezer* -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 }) {
  $w=[Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
  for ($t=0; $t -lt 2; $t++) { $all=$w.FindAll('Descendants',[Windows.Automation.Condition]::TrueCondition); Start-Sleep 3 }
  "ELEMENTOS $($all.Count)"
  $all | Select-Object -First 80 | ForEach-Object { "$($_.Current.ControlType.ProgrammaticName) | $($_.Current.Name) | $($_.Current.AutomationId)" } }
exit 0

New-Item -ItemType Directory fotos -Force | Out-Null
"x" > fotos\x.txt
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type @'
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public class J { delegate bool CB(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr p, CB c, IntPtr l);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, IntPtr l);
 [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr h, uint id, ref Guid g, [MarshalAs(UnmanagedType.Interface)] out object o);
 public static List<string> Filhas(IntPtr p){ var r=new List<string>(); EnumChildWindows(p,(h,l)=>{var s=new StringBuilder(200);GetClassName(h,s,200);r.Add(h.ToInt64()+"|"+s);return true;},IntPtr.Zero); return r;}
 public static int Acorda(IntPtr h){ var g=new Guid("618736E0-3C3D-11CF-810C-00AA00389B71"); object o; return AccessibleObjectFromWindow(h,0xFFFFFFFC,ref g,out o);} }
'@
choco install deezer -y --no-progress | Select-Object -Last 1
$exe = "$env:LOCALAPPDATA\Programs\deezer-desktop\Deezer.exe"
Start-Process $exe
Start-Sleep 25
foreach ($p in Get-Process deezer* | Where-Object { $_.MainWindowHandle -ne 0 }) {
  $fs=[J]::Filhas($p.MainWindowHandle); $fs
  foreach ($f in $fs) { $h=[IntPtr][long]($f.Split('|')[0]); "acorda $f -> " + [J]::Acorda($h) + " / " + [J]::SendMessage($h,0x3D,[IntPtr]0,[IntPtr]1) }
  Start-Sleep 4
  foreach ($h in @($p.MainWindowHandle) + @($fs | ForEach-Object { [IntPtr][long]($_.Split('|')[0]) })) {
    $all=[Windows.Automation.AutomationElement]::FromHandle($h).FindAll('Subtree',[Windows.Automation.Condition]::TrueCondition)
    "### $h ELEMENTOS $($all.Count)"
    $all | Select-Object -First 40 | ForEach-Object { "$($_.Current.ControlType.ProgrammaticName) | $($_.Current.Name) | $($_.Current.ClassName)" } } }
npx --yes @electron/asar extract (Join-Path (Split-Path $exe) 'resources\app.asar') asar 2>&1 | Select-Object -Last 1
python instalador\asar_ver.py asar
exit 0

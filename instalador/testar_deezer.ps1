Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, Accessibility
Add-Type -ReferencedAssemblies Accessibility @'
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices; using Accessibility;
public class J { delegate bool CB(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr p, CB c, IntPtr l);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
 [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr h, uint id, ref Guid g, [MarshalAs(UnmanagedType.Interface)] out object o);
 [DllImport("oleacc.dll")] static extern int AccessibleChildren(IAccessible a, int i, int n, [Out,MarshalAs(UnmanagedType.LPArray,SizeParamIndex=2)] object[] r, out int c);
 public static List<IntPtr> Filhas(IntPtr p){ var r=new List<IntPtr>(); EnumChildWindows(p,(h,l)=>{var s=new StringBuilder(200);GetClassName(h,s,200);if(s.ToString().StartsWith("Chrome_Render"))r.Add(h);return true;},IntPtr.Zero); return r;}
 static void Anda(IAccessible a,int n,List<string> r){ if(r.Count>200||n>25)return; string nome="",papel="",acao=""; try{nome=a.get_accName(0);}catch{} try{papel=""+a.get_accRole(0);}catch{} try{acao=a.get_accDefaultAction(0);}catch{}
  if(!string.IsNullOrEmpty(nome)) r.Add(new string(' ',n)+papel+" | "+nome+" | "+acao); int q=0; try{q=a.accChildCount;}catch{} if(q<=0)return; var f=new object[q]; int c; AccessibleChildren(a,0,q,f,out c); for(int i=0;i<c;i++){var b=f[i] as IAccessible; if(b!=null)Anda(b,n+1,r);} }
 public static List<string> Ler(IntPtr h){ var g=new Guid("618736E0-3C3D-11CF-810C-00AA00389B71"); object o; AccessibleObjectFromWindow(h,0xFFFFFFFC,ref g,out o); var r=new List<string>(); if(o is IAccessible)Anda((IAccessible)o,0,r); return r;} }
'@
function Ver($rot) { "### $rot"
 foreach ($p in Get-Process deezer* | Where-Object { $_.MainWindowHandle -ne 0 }) {
  foreach ($h in [J]::Filhas($p.MainWindowHandle)) { foreach ($v in 1..3) { $r=[J]::Ler($h); Start-Sleep 3 }; "MSAA $h : $($r.Count)"; $r | Select-Object -First 40 }
  $all=[Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle).FindAll('Descendants',[Windows.Automation.Condition]::TrueCondition); "UIA $($all.Count)"
  $all | Where-Object { $_.Current.Name } | Select-Object -First 30 | ForEach-Object { "$($_.Current.ControlType.ProgrammaticName) | $($_.Current.Name) | $($_.Current.AutomationId)" } } }
choco install deezer -y --no-progress | Select-Object -Last 1
$exe = "$env:LOCALAPPDATA\Programs\deezer-desktop\Deezer.exe"
"ja aberto depois de instalar: $((Get-Process deezer* -ErrorAction SilentlyContinue).Count)"
Get-Process deezer* -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 3
Start-Process $exe; Start-Sleep 25; Ver 'normal'
Get-Process deezer* | Stop-Process -Force; Start-Sleep 3
Start-Process $exe -ArgumentList '--force-renderer-accessibility'; Start-Sleep 25; Ver 'com a opcao'
exit 0

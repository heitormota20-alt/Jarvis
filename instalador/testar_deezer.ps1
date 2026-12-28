Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, Accessibility
Add-Type -ReferencedAssemblies Accessibility @'
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices; using Accessibility;
public class J { delegate bool CB(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr p, CB c, IntPtr l);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
 [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr h, uint id, ref Guid g, [MarshalAs(UnmanagedType.Interface)] out object o);
 [DllImport("oleacc.dll")] static extern int AccessibleChildren(IAccessible a, int i, int n, [Out,MarshalAs(UnmanagedType.LPArray,SizeParamIndex=2)] object[] r, out int c);
 public static List<IntPtr> Filhas(IntPtr p){ var r=new List<IntPtr>(); EnumChildWindows(p,(h,l)=>{var s=new StringBuilder(200);GetClassName(h,s,200);if(s.ToString().StartsWith("Chrome_Render"))r.Add(h);return true;},IntPtr.Zero); return r;}
 static void Anda(IAccessible a,int n,List<string> r){ if(r.Count>900||n>60)return; string nome="",papel="",acao="",pos=""; try{int x,y,w,z;a.accLocation(out x,out y,out w,out z,0);pos=x+","+y+","+w+","+z;}catch{} try{nome=a.get_accName(0);}catch{} try{papel=""+a.get_accRole(0);}catch{} try{acao=a.get_accDefaultAction(0);}catch{}
  if(!string.IsNullOrEmpty(nome)) r.Add(new string(' ',n)+papel+" | "+nome+" | "+acao+" | "+pos); int q=0; try{q=a.accChildCount;}catch{} if(q<=0)return; var f=new object[q]; int c; AccessibleChildren(a,0,q,f,out c); for(int i=0;i<c;i++){var b=f[i] as IAccessible; if(b!=null)Anda(b,n+1,r);} }
 public static List<string> Ler(IntPtr h){ var g=new Guid("618736E0-3C3D-11CF-810C-00AA00389B71"); object o; AccessibleObjectFromWindow(h,0xFFFFFFFC,ref g,out o); var r=new List<string>(); if(o is IAccessible)Anda((IAccessible)o,0,r); return r;} }
'@

$edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
foreach ($l in 'https://www.deezer.com/br/search/angra','https://www.deezer.com/br/search/rebirth%20angra/track','https://www.deezer.com/br/artist/27') {
  Start-Process $edge -ArgumentList '--force-renderer-accessibility','--no-first-run','--lang=pt-BR',"--user-data-dir=$PWD\perfil",'--window-size=1000,740',$l
  Start-Sleep 25; "### $l"
  foreach ($p in Get-Process msedge | Where-Object { $_.MainWindowHandle -ne 0 }) { $p.MainWindowTitle
    foreach ($h in [J]::Filhas($p.MainWindowHandle)) { $r=[J]::Ler($h); "MSAA $h : $($r.Count)"; $r | Where-Object { $_ -notmatch '^ *41 ' -or $l -match 'track' } | Select-Object -First 170 } }
  Get-Process msedge -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 3 }
exit 0

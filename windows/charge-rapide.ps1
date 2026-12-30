# Interface photo de l'iPad (MI_00) : pilote WinUSB de Microsoft. -Restore remet le pilote d'origine.
# Permet au dashboard de demander la charge rapide (dashboard/ipad_power.py). Contrepartie : plus de photos dans l'Explorateur.
param([switch]$Restore)
if(-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){
  $a = @('-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$PSCommandPath`""); if($Restore){ $a += '-Restore' }
  try { $p = Start-Process powershell -Verb RunAs -ArgumentList $a -PassThru -Wait -ErrorAction Stop } catch { Write-Host 'Droits administrateur refuses : rien n''a change.'; exit 1 }
  if($p.ExitCode){ Write-Host "Echec, pilote d'origine garde. Detail : $env:windir\Temp\ipad-charge.log" } else { Write-Host 'Fait.' }
  exit $p.ExitCode
}
$log = "$env:windir\Temp\ipad-charge.log"; function Say($t){ Add-Content $log $t -Encoding utf8 }
Set-Content $log "debut $(Get-Date)" -Encoding utf8
$guid = '{5E2C8F0A-7B1D-4C52-9A46-1F0D2B9C7E31}'
$dev = (Get-PnpDevice | Where-Object InstanceId -match '^USB\\VID_05AC&PID_129F&MI_00\\').InstanceId
if(@($dev).Count -ne 1){ Say "iPad introuvable"; exit 2 }
function Undo { Say (pnputil /remove-device "$dev" | Out-String); Say (pnputil /scan-devices | Out-String); Start-Sleep 5; Say ("service : " + (Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Enum\$dev" -ErrorAction SilentlyContinue).Service) }
if($Restore){ Undo; Say 'fin'; exit 0 }
try {
Add-Type -TypeDefinition @'
using System; using System.Text; using System.Runtime.InteropServices; using System.ComponentModel;
public static class Drv {
 [StructLayout(LayoutKind.Sequential)] struct DEV { public int cb; public Guid g; public uint inst; public IntPtr r; }
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct DRV { public int cb; public int type; public IntPtr r; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=256)] public string desc; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=256)] public string mfg; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=256)] public string prov; public System.Runtime.InteropServices.ComTypes.FILETIME date; public ulong ver; }
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct PAR { public int cb; public uint flags; public uint flagsEx; public IntPtr hwnd, h, ctx, q, c; public uint r; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=260)] public string path; }
 const string S="setupapi.dll";
 [DllImport(S,SetLastError=true)] static extern IntPtr SetupDiCreateDeviceInfoList(IntPtr g, IntPtr h);
 [DllImport(S,SetLastError=true,CharSet=CharSet.Unicode)] static extern bool SetupDiOpenDeviceInfoW(IntPtr s,string id,IntPtr h,uint f,ref DEV d);
 [DllImport(S,SetLastError=true,CharSet=CharSet.Unicode)] static extern bool SetupDiSetDeviceRegistryPropertyW(IntPtr s,ref DEV d,uint p,byte[] b,int n);
 [DllImport(S,SetLastError=true,CharSet=CharSet.Unicode)] static extern bool SetupDiGetDeviceInstallParamsW(IntPtr s,ref DEV d,ref PAR p);
 [DllImport(S,SetLastError=true,CharSet=CharSet.Unicode)] static extern bool SetupDiSetDeviceInstallParamsW(IntPtr s,ref DEV d,ref PAR p);
 [DllImport(S,SetLastError=true)] static extern bool SetupDiBuildDriverInfoList(IntPtr s,ref DEV d,int t);
 [DllImport(S,SetLastError=true,CharSet=CharSet.Unicode)] static extern bool SetupDiEnumDriverInfoW(IntPtr s,ref DEV d,int t,int i,ref DRV r);
 [DllImport(S,SetLastError=true,CharSet=CharSet.Unicode)] static extern bool SetupDiSetSelectedDriverW(IntPtr s,ref DEV d,ref DRV r);
 [DllImport("newdev.dll",SetLastError=true)] static extern bool DiInstallDevice(IntPtr h,IntPtr s,ref DEV d,ref DRV r,uint f,out bool reboot);
 static void Ok(bool b,string w){ if(!b){ int e=Marshal.GetLastWin32Error(); throw new Exception(w+" : 0x"+e.ToString("X")+" "+new Win32Exception(e).Message); } }
 static void Cls(IntPtr s,ref DEV d,string g){ byte[] b=Encoding.Unicode.GetBytes(g+"\0"); Ok(SetupDiSetDeviceRegistryPropertyW(s,ref d,8,b,b.Length),"classe"); }
 public static string Go(string id,string inf,string cls,string old){
  var o=new StringBuilder(); IntPtr s=SetupDiCreateDeviceInfoList(IntPtr.Zero,IntPtr.Zero); var d=new DEV(); d.cb=Marshal.SizeOf(typeof(DEV));
  Ok(SetupDiOpenDeviceInfoW(s,id,IntPtr.Zero,0,ref d),"ouverture"); Cls(s,ref d,cls);
  try {
   d=new DEV(); d.cb=Marshal.SizeOf(typeof(DEV)); s=SetupDiCreateDeviceInfoList(IntPtr.Zero,IntPtr.Zero); Ok(SetupDiOpenDeviceInfoW(s,id,IntPtr.Zero,0,ref d),"ouverture 2");
   var p=new PAR(); p.cb=Marshal.SizeOf(typeof(PAR)); Ok(SetupDiGetDeviceInstallParamsW(s,ref d,ref p),"lecture"); p.flags|=0x10000; p.flagsEx|=0x800; p.path=inf; Ok(SetupDiSetDeviceInstallParamsW(s,ref d,ref p),"parametres");
   Ok(SetupDiBuildDriverInfoList(s,ref d,1),"liste"); bool found=false; var pick=new DRV();
   for(int i=0;;i++){ var r=new DRV(); r.cb=Marshal.SizeOf(typeof(DRV)); if(!SetupDiEnumDriverInfoW(s,ref d,1,i,ref r)) break; o.AppendLine("  propose : "+r.desc); if(!found && r.desc.IndexOf("winusb",StringComparison.OrdinalIgnoreCase)>=0){ pick=r; found=true; } }
   if(!found) throw new Exception("WinUSB absent de la liste\n"+o);
   Ok(SetupDiSetSelectedDriverW(s,ref d,ref pick),"choix"); bool rb; Ok(DiInstallDevice(IntPtr.Zero,s,ref d,ref pick,0,out rb),"installation"); o.AppendLine("installe : "+pick.desc+" ; redemarrage : "+rb);
  } catch { Cls(s,ref d,old); throw; }
  return o.ToString(); } }
'@
Say ([Drv]::Go($dev, "$env:windir\INF\winusb.inf", '{88BAE032-5A81-49f0-BC3D-A4FF138216D6}', '{eec5ad98-8080-425f-922a-dabf3de3f69a}'))
$k = "HKLM:\SYSTEM\CurrentControlSet\Enum\$dev"
New-ItemProperty "$k\Device Parameters" -Name DeviceInterfaceGUIDs -PropertyType MultiString -Value $guid -Force | Out-Null
Say (pnputil /restart-device "$dev" | Out-String); Start-Sleep 3
$p = Get-ItemProperty $k; Say "service : $($p.Service) ; filtres bas : $($p.LowerFilters) ; haut : $($p.UpperFilters)"
if($p.Service -ne 'WINUSB'){ throw 'WinUSB pas en place' }
} catch { Say "ECHEC : $($_.Exception.Message)"; Undo; exit 1 }
Say 'fin'

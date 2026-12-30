<#
Drive the real app on the Windows desktop with fake data and save cropped jpg
screenshots (window only). Needs an interactive, unlocked desktop and the screen
lock (_claude/tools/screenlock.ps1 acquire). Uses a temp DATA_ROOT, stub tools and
its own settings file: nothing real is touched.
  powershell -File tools\screenshots.ps1 -OutDir docs\screenshots
#>
param([Parameter(Mandatory)][string]$OutDir, [int]$Quality = 80)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$py = Join-Path $repo '.venv\Scripts\python.exe'
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type @'
using System; using System.Runtime.InteropServices; using System.Text;
public class W32 {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc p, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  public static IntPtr Find(uint pid, string prefix) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => { uint w; GetWindowThreadProcessId(h, out w);
      if (w == pid && IsWindowVisible(h)) { var sb = new StringBuilder(256); GetWindowText(h, sb, 256);
        if (sb.ToString().StartsWith(prefix)) found = h; } return true; }, IntPtr.Zero);
    return found;
  }
}
'@
[void][W32]::SetProcessDPIAware()

$work = Join-Path $env:TEMP ('apapp-shot-' + [guid]::NewGuid().ToString('N'))
$data = Join-Path $work 'Data'
foreach ($d in 'C8H@f1.9+AP26CC', 'C9E@f10.0+ZWO ASI2600MM Pro', 'SQA55@f5.3+ATR585M', '_Rejects') { New-Item -ItemType Directory -Force (Join-Path $data $d) | Out-Null }
foreach ($d in 'RAW\LIGHT', 'RAW\BIAS', 'RAW\DARK', 'RAW\FLAT', 'lib', 'calout', 'stubs') { New-Item -ItemType Directory -Force (Join-Path $work $d) | Out-Null }
$tools = 'ap_preserve_header', 'ap_move_raw_light_to_blink', 'ap_cull_light', 'ap_create_master', 'ap_move_master_to_library', 'ap_copy_master_to_blink', 'ap_move_light_to_data', 'ap_empty_directory', 'ap_discover_targetname'
foreach ($t in $tools) { Copy-Item (Join-Path $PSScriptRoot 'stub_tool.py') (Join-Path $work "stubs\$t.py") }
$j = { param($p) ($p -replace '\\', '\\') }
$settings = @{
  version = 1
  raw_light = Join-Path $work 'RAW\LIGHT'; raw_bias = Join-Path $work 'RAW\BIAS'
  raw_dark = Join-Path $work 'RAW\DARK'; raw_flat = Join-Path $work 'RAW\FLAT'
  data_root = $data; reject_dir = '%DATA_ROOT%\_Rejects\00_Reject_ap-cull-light'
  cal_library = Join-Path $work 'lib'; cal_output = Join-Path $work 'calout'
  pixinsight = 'C:\Program Files\PixInsight\bin\PixInsight.exe'
  done = @('2a', '2b')
  rigs = @{
    'C8H@f1.9+AP26CC' = @{ enabled = $true; max_rms = 2.0; rms_accept_percent = 100.0; max_hfr = 4.0; hfr_accept_percent = 10.0 }
    'C9E@f10.0+ZWO ASI2600MM Pro' = @{ enabled = $true; max_rms = 0.8; rms_accept_percent = 100.0; max_hfr = 6.3; hfr_accept_percent = 10.0 }
  }
}
$cfg = Join-Path $work 'settings.json'
[IO.File]::WriteAllText($cfg, ($settings | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding($false)))

New-Item -ItemType Directory -Force $OutDir | Out-Null
$env:PYTHONPATH = Join-Path $work 'stubs'
$p = Start-Process -FilePath $py -ArgumentList @('-m', 'ap_app', '--config', $cfg) -WorkingDirectory $repo -PassThru
$null = $p.Handle

function Get-AppWindow([string]$prefix, [int]$timeout = 30) {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($sw.Elapsed.TotalSeconds -lt $timeout) {
    # a venv launcher starts the real interpreter as a child: look at both
    $ids = @($p.Id) + @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id)" | ForEach-Object { $_.ProcessId })
    foreach ($i in $ids) {
      $h = [W32]::Find([uint32]$i, $prefix)
      if ($h -ne [IntPtr]::Zero) { return $h }
    }
    Start-Sleep -Milliseconds 300
  }
  throw "no window '$prefix'"
}
function Send-Keys([IntPtr]$h, [string]$keys, [int]$wait = 800) {
  [void][W32]::SetForegroundWindow($h); Start-Sleep -Milliseconds 200
  [Windows.Forms.SendKeys]::SendWait($keys); Start-Sleep -Milliseconds $wait
}
function Save-Shot([IntPtr]$h, [string]$name) {
  [void][W32]::SetForegroundWindow($h); Start-Sleep -Milliseconds 500
  $r = New-Object W32+RECT; [void][W32]::GetWindowRect($h, [ref]$r)
  $bmp = New-Object Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
  $g = [Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
  [void][W32]::PrintWindow($h, $hdc, 2); $g.ReleaseHdc($hdc)
  $codec = [Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
  $ep = New-Object Drawing.Imaging.EncoderParameters 1
  $ep.Param[0] = New-Object Drawing.Imaging.EncoderParameter ([Drawing.Imaging.Encoder]::Quality), ([long]$Quality)
  $bmp.Save((Join-Path $OutDir "$name.jpg"), $codec, $ep); $g.Dispose(); $bmp.Dispose()
  Write-Output "saved $name ($($r.R - $r.L)x$($r.B - $r.T))"
}
try {
  $main = Get-AppWindow 'ap-app'
  Start-Sleep -Seconds 2
  Send-Keys $main '{DOWN}{DOWN}'
  Save-Shot $main 'checklist'
  Send-Keys $main '^2'; Save-Shot $main 'rigs'
  Send-Keys $main '{F5}' 1500
  $dlg = Get-AppWindow 'Sync rigs'; Save-Shot $dlg 'sync'
  Send-Keys $dlg '{ESC}'
  Send-Keys $main '^3'; Save-Shot $main 'config'
  Send-Keys $main '^4'; Save-Shot $main 'layout'
  Send-Keys $main '^1'; Send-Keys $main '{UP}{UP}'
  Send-Keys $main '^r' 6000
  Save-Shot $main 'running'
} finally {
  if (-not $p.HasExited) { & taskkill.exe /PID $p.Id /T /F | Out-Null }
  Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}

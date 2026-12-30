<#
Drive the blank-start app (stub tools only, nothing real runs) and save cropped jpg
screenshots of its progression. Needs an interactive desktop and the screen lock
(_claude/tools/screenlock.ps1 acquire). Also copies the jpgs to -ShareDir when given.
  powershell -File tools\blank_screenshots.ps1 -OutDir <folder> [-ShareDir <folder>]
#>
param([Parameter(Mandatory)][string]$OutDir, [string]$ShareDir = '', [int]$Quality = 55)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$py = (Get-Command python).Source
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
  public static string Text(IntPtr h) { var sb = new StringBuilder(256); GetWindowText(h, sb, 256); return sb.ToString(); }
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, uint d, IntPtr e);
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

New-Item -ItemType Directory -Force $OutDir | Out-Null
$script:p = $null

function Start-Poc([string]$module, [hashtable]$vars, [string[]]$Extra = @()) {
  foreach ($k in $vars.Keys) { Set-Item "env:$k" $vars[$k] }
  $script:p = Start-Process -FilePath $py -ArgumentList (@('-m', $module) + $Extra) -WorkingDirectory $repo -PassThru
  $null = $script:p.Handle
}
function Stop-Poc {
  if ($script:p -and -not $script:p.HasExited) { & taskkill.exe /PID $script:p.Id /T /F | Out-Null }
  Remove-Item env:AP_STUB_FAIL -ErrorAction SilentlyContinue; Remove-Item env:AP_STUB_DELAY -ErrorAction SilentlyContinue
}
function Get-AppWindow([string]$prefix, [int]$timeout = 30) {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($sw.Elapsed.TotalSeconds -lt $timeout) {
    $ids = @($script:p.Id) + @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($script:p.Id)" | ForEach-Object { $_.ProcessId })
    foreach ($i in $ids) {
      $h = [W32]::Find([uint32]$i, $prefix)
      if ($h -ne [IntPtr]::Zero) { return $h }
    }
    Start-Sleep -Milliseconds 300
  }
  throw "no window '$prefix'"
}
function Wait-Title([IntPtr]$h, [string]$pattern, [int]$timeout = 90) {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($sw.Elapsed.TotalSeconds -lt $timeout) {
    if ([W32]::Text($h) -match $pattern) { return }
    Start-Sleep -Milliseconds 100
  }
  throw "title never matched '$pattern', is '$([W32]::Text($h))'"
}
function Focus-Window([IntPtr]$h) {
  # a click on the title bar makes the window really take the keyboard focus
  $r = New-Object W32+RECT; [void][W32]::GetWindowRect($h, [ref]$r)
  [void][W32]::SetForegroundWindow($h)
  [void][W32]::SetCursorPos($r.L + 70, $r.T + 15)
  [W32]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); [W32]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero)
  Start-Sleep -Milliseconds 300
}
function Send-Keys([IntPtr]$h, [string]$keys, [int]$wait = 600) {
  Focus-Window $h
  [Windows.Forms.SendKeys]::SendWait($keys); Start-Sleep -Milliseconds $wait
}
function Save-Shot([IntPtr]$h, [string]$name) {
  [void][W32]::SetForegroundWindow($h); Start-Sleep -Milliseconds 1000
  $r = New-Object W32+RECT; [void][W32]::GetWindowRect($h, [ref]$r)
  $full = New-Object Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
  # CopyFromScreen, not PrintWindow: PrintWindow keeps stale paint when a card grows
  $g = [Drawing.Graphics]::FromImage($full)
  $g.CopyFromScreen($r.L, $r.T, 0, 0, $full.Size); $g.Dispose()
  # crop the invisible resize frame on the left, right and bottom
  $m = 8
  $bmp = $full.Clone((New-Object Drawing.Rectangle $m, 0, ($full.Width - 2 * $m), ($full.Height - $m)), $full.PixelFormat); $full.Dispose()
  $codec = [Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
  $ep = New-Object Drawing.Imaging.EncoderParameters 1
  $ep.Param[0] = New-Object Drawing.Imaging.EncoderParameter ([Drawing.Imaging.Encoder]::Quality), ([long]$Quality)
  $bmp.Save((Join-Path $OutDir "$name.jpg"), $codec, $ep); $bmp.Dispose()
  Write-Output "saved $name ($($r.R - $r.L)x$($r.B - $r.T))"
}


$work = Join-Path ([IO.Path]::GetTempPath()) "ap-blank-shots-$PID"
New-Item -ItemType Directory -Force $work | Out-Null
$env_ = @{
  RAW_LIGHT = 'D:\Astro\RAW\LIGHT'; RAW_CAL = 'D:\Astro\RAW\FLAT'; CAL_OUTPUT = 'D:\WBPP\_calibration'
  PIXINSIGHT = 'C:\Program Files\PixInsightin\PixInsight.exe'
  BLINK_DIR = 'F:\Astro\Data\C8H@f1.9\10_Blink'; REJECT_DIR = 'F:\Astro\Data\_Rejects'
}
$passes = @(@{ metric = 'rms'; max = 99; accept = 100 }, @{ metric = 'rms'; max = 2; accept = 10 })
$preserve = @{ tool = 'ap_preserve_header' }
$masters = @{ tool = 'ap_create_master' }
$cull = @{ tool = 'ap_cull_light'; passes = $passes }
$manual = @{ tool = 'manual'; text = 'Blink all the FLATS' }
function New-Pipeline([string]$name, $steps) {
  $f = Join-Path $work "$name.json"
  @{ env = $env_; steps = @($steps) } | ConvertTo-Json -Depth 6 | Set-Content $f -Encoding utf8
  return $f
}
$one = New-Pipeline 'one' @($preserve)
$three = New-Pipeline 'three' @($preserve, $cull, $manual)
$four = New-Pipeline 'four' @($preserve, $masters, $cull, $manual)
$blank = Join-Path $work 'blank.json'   # never created: the app starts empty

function Start-Blank([string]$file, [string[]]$extra = @(), [hashtable]$vars = @{}) {
  $v = @{ AP_STUB_DELAY = '0.1' }
  foreach ($k in $vars.Keys) { $v[$k] = $vars[$k] }
  Start-Poc 'ap_app.blank' $v -Extra (@('--pipeline', $file) + $extra)
  $script:w = Get-AppWindow 'ap-app'
  Start-Sleep -Milliseconds 1200
}

try {
  Start-Blank $blank;                                   Save-Shot $w '01-empty'; Stop-Poc
  Start-Blank $blank @('--open', 'picker');             Save-Shot $w '02-picker'; Stop-Poc
  Start-Blank $blank @('--open', 'inputs:ap_preserve_header'); Save-Shot $w '03-inputs'; Stop-Poc
  Start-Blank $one;                                     Save-Shot $w '04-one-card'; Stop-Poc
  Start-Blank $three;                                   Save-Shot $w '05-pipeline'; Stop-Poc
  Start-Blank $four
  Send-Keys $w '^r' 5500;                               Save-Shot $w '06-running'
  Wait-Title $w 'waiting' 60;                           Save-Shot $w '07-manual-paused'; Stop-Poc
  Start-Blank $four @('--expand-errors') @{ AP_STUB_DELAY = '0.02'; AP_STUB_FAIL = 'ap_cull_light' }
  Send-Keys $w '^r' 300
  Wait-Title $w 'error' 60; Start-Sleep -Milliseconds 500; Save-Shot $w '08-error'; Stop-Poc
  Start-Blank $three @('--open', 'gear:1');             Save-Shot $w '09-cull-passes'; Stop-Poc
  Start-Blank $three @('--theme', 'dark');              Save-Shot $w '10-dark'; Stop-Poc
} finally {
  Stop-Poc
  Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
if ($ShareDir) {
  New-Item -ItemType Directory -Force $ShareDir | Out-Null
  Copy-Item (Join-Path $OutDir '*.jpg') $ShareDir -Force
}

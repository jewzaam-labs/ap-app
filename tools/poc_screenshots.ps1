<#
Drive both POC windows (stub tools only, nothing real runs) and save cropped jpg
screenshots of the window. Needs an interactive desktop and the screen lock
(_claude/tools/screenlock.ps1 acquire).
  powershell -File tools\poc_screenshots.ps1 -OutDir <folder>
#>
param([Parameter(Mandatory)][string]$OutDir, [int]$Quality = 55)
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

function Start-Poc([string]$module, [hashtable]$vars) {
  foreach ($k in $vars.Keys) { Set-Item "env:$k" $vars[$k] }
  $script:p = Start-Process -FilePath $py -ArgumentList @('-m', $module) -WorkingDirectory $repo -PassThru
  $null = $script:p.Handle
}
function Stop-Poc {
  if ($script:p -and -not $script:p.HasExited) { & taskkill.exe /PID $script:p.Id /T /F | Out-Null }
  Remove-Item env:AP_STUB_FAIL -ErrorAction SilentlyContinue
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
  [void][W32]::SetForegroundWindow($h); Start-Sleep -Milliseconds 300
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

# ---- POC 1: mono ----
try {
  Start-Poc 'ap_app.poc.mono' @{ AP_STUB_DELAY = '0.05' }
  $w = Get-AppWindow 'ap-app POC 1'
  Start-Sleep -Seconds 1
  Save-Shot $w 'mono-1-idle'
  Send-Keys $w '^r' 2500
  Save-Shot $w 'mono-2-running'
  Wait-Title $w 'waiting: Blink all the FLATS'
  Save-Shot $w 'mono-3-paused-manual'
  Send-Keys $w '{ENTER}'
  Wait-Title $w 'waiting: Blink all the LIGHTS'
  Send-Keys $w '{ENTER}'
  Wait-Title $w '\[finished\]'
  Save-Shot $w 'mono-4-finished'
} finally { Stop-Poc }
try {
  Start-Poc 'ap_app.poc.mono' @{ AP_STUB_DELAY = '0.02'; AP_STUB_FAIL = 'ap_create_master' }
  $w = Get-AppWindow 'ap-app POC 1'
  Send-Keys $w '^r'
  Wait-Title $w 'waiting: Blink all the FLATS'
  Send-Keys $w '{ENTER}'
  Wait-Title $w '\[error\]'
  Save-Shot $w 'mono-5-error'
} finally { Stop-Poc }

# ---- POC 2: grouped ----
try {
  Start-Poc 'ap_app.poc.grouped' @{ AP_STUB_DELAY = '0.12' }
  $w = Get-AppWindow 'ap-app POC 2'
  Start-Sleep -Seconds 1
  Save-Shot $w 'grouped-1-idle'
  Send-Keys $w '^,' 1000
  $d = Get-AppWindow 'Configure'
  Save-Shot $d 'grouped-2-config-dialog'
  Send-Keys $d '{ESC}'
  Send-Keys $w '^r'
  Wait-Title $w 'running: Cull C8H'
  Start-Sleep -Milliseconds 2600
  Save-Shot $w 'grouped-3-running-collapsed'
  Send-Keys $w '^e' 300
  Save-Shot $w 'grouped-4-running-expanded'
  Send-Keys $w '^e' 300
  Wait-Title $w 'waiting: Blink all the FLATS'
  Save-Shot $w 'grouped-5-paused-manual'
} finally { Stop-Poc }
try {
  Start-Poc 'ap_app.poc.grouped' @{ AP_STUB_DELAY = '0.02'; AP_STUB_FAIL = 'ap_cull_light:--max-hfr' }
  $w = Get-AppWindow 'ap-app POC 2'
  Send-Keys $w '^r'
  Wait-Title $w '\[error\]'
  Send-Keys $w '^e' 400
  Save-Shot $w 'grouped-6-error-expanded'
} finally { Stop-Poc }

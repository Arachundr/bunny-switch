param([string]$Out = "D:\Programs\BunnySwitch\_audit\ui-shot.png", [string]$Filter = "BunnySwitch_test")

Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
public class Win32 {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
}
"@
[Win32]::SetProcessDPIAware() | Out-Null

$proc = Get-Process BunnySwitch -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like "*$Filter*" } | Select-Object -First 1
if (-not $proc) { Write-Output "NO_PROCESS"; exit 1 }
$hwnd = $proc.MainWindowHandle
Write-Output ("pid={0} hwnd={1} visible={2}" -f $proc.Id, $hwnd, [Win32]::IsWindowVisible($hwnd))
if ($hwnd -eq [IntPtr]::Zero) { Write-Output "NO_WINDOW"; exit 2 }
[Win32]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Milliseconds 400

$r = New-Object RECT
[Win32]::GetWindowRect($hwnd, [ref]$r) | Out-Null
$w = $r.Right - $r.Left
$h = $r.Bottom - $r.Top
Write-Output ("rect={0},{1} {2}x{3}" -f $r.Left, $r.Top, $w, $h)

$bmp = New-Object System.Drawing.Bitmap $w, $h
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size)
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output ("saved=" + $Out)

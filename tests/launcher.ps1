# Launch only the supplied local build. Close only its own WPF window.
param([string]$Root = (Split-Path $PSScriptRoot))
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$exe=Join-Path $Root 'BP-L4D2-Studio.exe'
$pe=[IO.File]::ReadAllBytes($exe)
$header=[BitConverter]::ToInt32($pe,60)
if ([BitConverter]::ToUInt16($pe,$header+24+68) -ne 2) { throw 'Expected a Windows GUI executable' }
Add-Type @'
using System;
using System.Text;
using System.Runtime.InteropServices;
using System.Collections.Generic;
public static class VisibleWindows {
    delegate bool Callback(IntPtr h, IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumWindows(Callback callback, IntPtr data);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int pid);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder name, int size);
    public static string[] Owned(int launcher) {
        var classes = new List<string>();
        EnumWindows((h, ctx) => {
            int pid;
            GetWindowThreadProcessId(h, out pid);
            if (pid==launcher && IsWindowVisible(h)) {
                var name=new StringBuilder(512);
                GetClassName(h,name,512);
                classes.Add(name.ToString());
            }
            return true;
        }, IntPtr.Zero);
        return classes.ToArray();
    }
}
'@
$launcher=Start-Process -FilePath $exe -WorkingDirectory $env:TEMP -PassThru
try {
    $limit=(Get-Date).AddSeconds(15)
    do {
        Start-Sleep -Milliseconds 150
        $launcher.Refresh()
        if ($launcher.HasExited) { throw 'Launcher exited before showing WPF' }
    } until ($launcher.MainWindowTitle -like 'BP L4D2 Studio*' -or (Get-Date) -gt $limit)
    if ($launcher.MainWindowTitle -notlike 'BP L4D2 Studio*') { throw 'WPF startup failed' }
    Start-Sleep -Milliseconds 450
    $visible=[VisibleWindows]::Owned($launcher.Id)
    Write-Output "$($launcher.MainWindowTitle) - $($visible.Length) visible window(s), $visible"
    if ($visible.Length -ne 1 -or $visible[0] -notlike 'HwndWrapper*') { throw 'Unexpected GUI windows' }
    $children=@(Get-CimInstance Win32_Process -Filter "ParentProcessId = $($launcher.Id)")
    if ($children.Count) { throw "Extra processes: $($children.Name)" }
} finally {
    if (!$launcher.HasExited) { [void]$launcher.CloseMainWindow() }
    if (!$launcher.WaitForExit(4000)) {
        $launcher.Kill()
        throw 'Launcher did not close normally'
    }
}
if ($launcher.ExitCode -ne 0) { throw 'Nonzero exit code' }
Write-Output 'WinExe startup and shutdown passed. No child processes.'

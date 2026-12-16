param([Parameter(Mandatory=$true)][string]$Model)
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$root = Split-Path $PSScriptRoot
. (Join-Path $root 'studio.ps1') -CheckUI
Select-Blend $Model
if (!$RunButton.IsEnabled) { throw 'No model selected' }
$Quality.SelectedIndex=0
$Survivor.SelectedIndex=4
$Voice.SelectedIndex=1
$RunButton.RaiseEvent((New-Object Windows.RoutedEventArgs ([Windows.Controls.Button]::ClickEvent)))
if (!$timer.IsEnabled) { throw $Status.Text }
$limit = (Get-Date).AddMinutes(6)
while ($timer.IsEnabled -and (Get-Date) -lt $limit) {
    $frame = New-Object Windows.Threading.DispatcherFrame
    [void]$window.Dispatcher.BeginInvoke([Windows.Threading.DispatcherPriority]::Background,[Action]{$frame.Continue=$false})
    [Windows.Threading.Dispatcher]::PushFrame($frame)
    Start-Sleep -Milliseconds 300
    if ($last -ne $Status.Text) { $last=$Status.Text; Write-Output $last }
}
if (!$HudPic.Source -or !$LobbyPic.Source -or !$IncapPic.Source -or !$Portrait.Source -or !$RunButton.IsEnabled -or !$script:result) { throw $Status.Text }
if ($SwapPreview.Visibility -ne 'Visible') { throw 'No arms preview' }
$SwapPreview.RaiseEvent((New-Object Windows.RoutedEventArgs ([Windows.Controls.Button]::ClickEvent)))
if (!$Portrait.Source -or $Portrait.Source.PixelWidth -ne 960) { throw 'Arms switch failed' }
$SwapPreview.RaiseEvent((New-Object Windows.RoutedEventArgs ([Windows.Controls.Button]::ClickEvent)))
if ($Portrait.Source.PixelHeight -ne 930) { throw 'Body switch failed' }
if (!$PoseButton.IsEnabled) { throw 'Pose button unavailable' }
$panel = Show-PoseCheck -CheckOnly
if ($panel.FindName('PoseImage').Source.PixelWidth -ne 2160 -or !$panel.FindName('Usage').Text -or !$panel.FindName('PoseAdvice').Text) { throw 'Missing pose render or metrics' }
Write-Output "GUI completed $script:result"

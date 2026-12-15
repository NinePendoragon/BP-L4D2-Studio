# Exercise the actual WPF templates without opening a visible window.
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
. (Join-Path (Split-Path $PSScriptRoot) 'studio.ps1') -CheckUI
$window.WindowStartupLocation='Manual'
$window.Left=-6000
$window.Top=-6000
$window.ShowActivated=$false
$window.ShowInTaskbar=$false
try {
    $window.Show()
    foreach ($w in 890,1080) {
        $window.Width=$w
        $window.Height=if ($w -eq 890) {605} else {752}
        $window.UpdateLayout()
        foreach ($item in $Browse,$Quality,$Shading,$RunButton,$Voice,$Actions,$Progress) {
            if ($item.ActualWidth -lt 10 -or $item.ActualHeight -lt 4) {throw $item.Name}
        }
        foreach ($item in $Quality,$Shading,$Voice,$Survivor) {
            $item.IsDropDownOpen=$true
            $window.UpdateLayout()
            $popup=$item.Template.FindName('PART_Popup',$item)
            if (!$popup.IsOpen -or !$popup.Child) { throw "Dropdown $($item.Name) failed" }
            $item.IsDropDownOpen=$false
        }
        foreach ($i in 0,1,2) {
            $Quality.SelectedIndex=$i
            if (!$QualityNote.Text.Contains(@('1024','2048','4096')[$i])) { throw 'Quality hint failed' }
        }
        $Voice.SelectedIndex=1
        if ($Actions.IsEnabled -or $VoiceGain.IsEnabled) {throw 'Voice options should be disabled'}
        $Voice.SelectedIndex=0
        if (!$Actions.IsEnabled -or !$VoiceGain.IsEnabled) {throw 'Voice options should be enabled'}
    }
    $Portrait.Source = [Windows.Media.Imaging.BitmapSource]::Create(4,4,96,96,[Windows.Media.PixelFormats]::Bgra32,$null,(New-Object byte[] 64),16)
    $panel=Show-StudioDetail -CheckOnly
    $panel.FindName('Scale').Value=2
    if ($panel.FindName('Detail').Width -ne 8) { throw 'Zoom did not resize image' }
    $panel.Close()
    Write-Output 'WPF zoom passed.'
    Write-Output 'WPF layout, dropdowns, quality hints and voice controls passed.'
} finally { $window.Close() }

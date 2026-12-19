# Exercise the actual WPF templates without opening a visible window.
param([string]$ResultPath)
$ErrorActionPreference='Stop'
if ($ResultPath) { $ResultPath=(Resolve-Path -LiteralPath $ResultPath).Path }
[Console]::OutputEncoding=[Text.Encoding]::UTF8
. (Join-Path (Split-Path $PSScriptRoot) 'studio.ps1') -CheckUI
$window.WindowStartupLocation='Manual'
$window.Left=-6000
$window.Top=-6000
$window.ShowActivated=$false
$window.ShowInTaskbar=$false
try {
    $window.Show()
    foreach ($w in 860,890,1080) {
        $window.Width=$w
        $window.Height=if ($w -eq 890) {605} elseif ($w -eq 860) {724} else {752}
        $window.UpdateLayout()
        if (!$ImportArea.IsVisible -or $window.Icon -or $Portrait.Source -or !$Browse.IsVisible -or $ResultView.IsVisible) { throw 'Initial preview state' }
        if ($OptionsScroll.ScrollableHeight -gt 0) { throw "Options overflow at $w" }
        foreach ($item in $Browse,$Quality,$Shading,$RunButton,$Voice,$Actions,$Progress) {
            if ($item.ActualWidth -lt 10 -or $item.ActualHeight -lt 4) {throw $item.Name}
        }
        $Voice.SelectedIndex=0
        foreach ($item in $Quality,$Shading,$Voice,$Survivor,$VoiceGain,$CharacterNumber) {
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
        $withHands=$QualityNote.Text
        $Arms.IsChecked=$false
        if ($QualityNote.Text -eq $withHands) {throw 'High hand setting should change the quality hint'}
        $Arms.IsChecked=$true
        $Voice.SelectedIndex=1
        if ($Actions.IsEnabled -or $VoiceGain.IsEnabled) {throw 'Voice options should be disabled'}
        $Voice.SelectedIndex=0
        if (!$Actions.IsEnabled -or !$VoiceGain.IsEnabled) {throw 'Voice options should be enabled'}
        $CharacterNumber.SelectedIndex=9
        $CharacterName.Text='BP 09'
        if ($EnglishRow.IsVisible) {throw 'English override should be opt-in'}
        $UseEnglishName.IsChecked=$true
        $window.UpdateLayout()
        if (!$EnglishName.IsVisible -or !$EnglishName.IsEnabled) {throw 'English name field missing'}
        $EnglishName.Text='QingLan'
        Toggle-Controls $false
        if ($UseEnglishName.IsEnabled -or $EnglishName.IsEnabled) {throw 'Editable filename during export'}
        Toggle-Controls $true
        $UseEnglishName.IsChecked=$false
        if ($EnglishRow.IsVisible -or $CharacterName.Text -ne 'BP 09') {throw 'English override changed game name'}
        $CharacterName.Text='BP 10'
        if ($EnglishName.Text) {throw 'New character inherited an old English filename'}
        if ($Icons.IsChecked -or !$Arms.IsChecked -or $FriendlyFire.IsEnabled -or $Actions.IsEnabled -or !$Actions.IsChecked) {throw 'Independent mode shares stock assets'}
        Toggle-Controls $false
        Toggle-Controls $true
        $CharacterNumber.SelectedIndex=32
        if ($Icons.IsEnabled -or !$Arms.IsEnabled -or !$CharacterName.IsEnabled) {throw 'Mode changed during build'}
        $CharacterNumber.SelectedIndex=0
        $CharacterName.Clear()
        if (!$Icons.IsChecked -or !$Icons.IsEnabled -or $Arms.IsChecked -ne $true) {throw 'Replacement options lost'}
    }
    $window.Width=$window.MinWidth
    $window.Height=$window.MinHeight
    $window.UpdateLayout()
    if ($OptionsScroll.ScrollableHeight -le 0) { throw 'Expected scrolling at minimum height' }
    $fixed=$RunButton.TranslatePoint([Windows.Point]::new(0,0),$window).Y
    $OptionsScroll.ScrollToEnd()
    $window.UpdateLayout()
    if ($OptionsScroll.VerticalOffset -le 0 -or $RunButton.TranslatePoint([Windows.Point]::new(0,0),$window).Y -ne $fixed) { throw 'Footer moved with form' }
    foreach ($field in $Survivor,$Quality,$Shading,$Actions,$FriendlyFire,$Icons,$UseEnglishName,$CharacterName) {
        if ([Windows.Controls.Primitives.LayoutInformation]::GetLayoutClip($field)) {throw "Clipped $($field.Name)"}
    }
    $paths=Show-StudioPaths -CheckOnly
    if ($paths.FindName('GamePath').Style -ne $window.FindResource([Windows.Controls.TextBox])) {throw 'Path theme not applied'}
    $paths.Close()
    $sample=Join-Path ([IO.Path]::GetTempPath()) ("studio test " + [Guid]::NewGuid() + '.blend')
    try {
        [IO.File]::WriteAllText($sample,'')
        Select-Blend $sample
        if (!$RunButton.IsEnabled -or $Blend.Text -ne [IO.Path]::GetFileName($sample) -or $Blend.ToolTip -ne $sample) { throw 'File selection' }
        $window.UpdateLayout()
        if ($OptionsScroll.VerticalOffset -ne 0 -or $BackButton.IsVisible) { throw 'File selection did not reset the view' }
        Toggle-Controls $false
        if ($PathsButton.IsEnabled -or $Browse.IsEnabled -or $RunButton.IsEnabled) { throw 'Busy controls' }
        Toggle-Controls $true
    } finally { [IO.File]::Delete($sample) }
    $Portrait.Source = [Windows.Media.Imaging.BitmapSource]::Create(4,4,96,96,[Windows.Media.PixelFormats]::Bgra32,$null,(New-Object byte[] 64),16)
    $panel=Show-StudioDetail -CheckOnly
    $panel.FindName('Scale').Value=2
    if ($panel.FindName('Detail').Width -ne 8) { throw 'Zoom did not resize image' }
    $panel.Close()
    Write-Output 'WPF zoom passed.'
    if ($ResultPath) {
        $window.Width=860
        $window.Height=724
        $window.UpdateLayout()
        Show-Result $ResultPath
        $info=Get-Content -LiteralPath "$ResultPath\report.json" -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($info.reused -contains 'result' -and $Hint.Text -notmatch '复用完整成品') {throw 'Missing cache status'}
        if ($info.filename -and !$Status.Text.Contains($info.filename)) {throw 'Wrong VPK name in result'}
        $window.UpdateLayout()
        if (!$ResultView.IsVisible -or !$BackButton.IsVisible -or !$Portrait.Source -or
            $OptionsScroll.VerticalOffset -le 0 -or $OptionsScroll.VerticalOffset -ne $OptionsScroll.ScrollableHeight) {
            throw 'Result section did not scroll into view'
        }
        $click=[Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent)
        if ($SwapPreview.IsVisible) {
            $before=$Stats.Text
            $SwapPreview.RaiseEvent($click)
            if ($Stats.Text -eq $before -or $IconStrip.IsVisible -or $Portrait.Source -ne $script:handsPic) {throw 'Hand preview'}
            $SwapPreview.RaiseEvent($click)
            if ($Stats.Text -ne $before -or $Portrait.Source -ne $script:fullPic) {throw 'Character preview'}
        }
        if ($PoseButton.IsEnabled) {
            $pose=Show-PoseCheck -CheckOnly
            if (!$pose.FindName('PoseImage').Source) {throw 'Pose preview'}
            $pose.Close()
        }
        $BackButton.RaiseEvent($click)
        $window.UpdateLayout()
        if ($OptionsScroll.VerticalOffset -ne 0 -or !$ResultView.IsVisible) { throw 'Return to options lost result' }
        Write-Output 'WPF result navigation and previews passed.'
    }
    Write-Output 'WPF layout, dropdowns, quality hints and voice controls passed.'
} finally { $window.Close() }

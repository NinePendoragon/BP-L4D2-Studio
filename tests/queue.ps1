# Exercise the real slot parser, WPF selection events, and batch error handling.
[Console]::OutputEncoding=[Text.Encoding]::UTF8
. (Join-Path (Split-Path $PSScriptRoot) 'studio.ps1') -CheckUI
$dir=Join-Path $env:TEMP ('workshop-' + [guid]::NewGuid())
[void][IO.Directory]::CreateDirectory($dir)
try {
    $one=Join-Path $dir '多个 角色.json'
    $two=Join-Path $dir 'single.json'
    $bad=Join-Path $dir 'bad.json'
    [IO.File]::WriteAllText($one,'{"characters":[{"name":"阿葱","characreate":{}},null,{"name":"测试二","characreate":{}}]}')
    [IO.File]::WriteAllText($two,'{"gender":1,"face_type":1,"name":"三个"}')
    [IO.File]::WriteAllText($bad,'{}')
    Add-StudioFiles @($one,$bad,$two,$two)
    if ($Queue.Items.Count -ne 3 -or $CharacterName.Text -ne '阿葱' -or $Status.Text -notmatch 'bad.json') {throw $Status.Text}
    $Survivor.SelectedIndex=4
    $Arms.IsChecked=$false
    $CharacterName.Text='One'
    $UseEnglishName.IsChecked=$true
    $EnglishName.Text='A1'
    if ($VoiceGain.SelectedIndex -ne 2) {throw 'Expected +12 dB'}
    $Voice.SelectedIndex=6
    $VoiceGain.SelectedIndex=1
    $Queue.SelectedIndex=1
    $CharacterNumber.SelectedIndex=12
    $Survivor.SelectedIndex=6
    $CharacterName.Text='Two'
    $Quality.SelectedIndex=2
    $Voice.SelectedIndex=1
    $Queue.SelectedIndex=0
    if ($Arms.IsChecked -or !$Icons.IsChecked -or $EnglishName.Text -ne 'A1' -or $Voice.SelectedIndex -ne 6) { throw 'Lost stock options' }
    $Queue.SelectedIndex=1
    if (!$Arms.IsChecked -or $Icons.IsChecked -or $EnglishName.Text -or $Quality.SelectedIndex -ne 2) { throw 'Lost independent options' }
    if (!$ReuseBuild.IsChecked) {throw 'Reuse should be enabled by default'}
    $ReuseBuild.IsChecked=$false
    if ((Get-ExportArguments $Queue.Items[0].Tag) -notmatch '--rebuild') {throw 'Missing forced rebuild'}
    $ReuseBuild.IsChecked=$true
    $a=Get-ExportArguments $Queue.Items[0].Tag
    if ($a -match '--rebuild') {throw 'Unexpected forced rebuild'}
    $b=Get-ExportArguments $Queue.Items[1].Tag
    foreach ($part in '--role Coach','--name="One"','--english-name=A1','--character 1','--no-arms','--voice AVF05','--voice-gain 8') { if (!$a.Contains($part)) { throw $a } }
    foreach ($part in '--role Francis','--name="Two"','--character 2','--number 12','--no-icons','--quality high','--voice off','--voice-gain 12') { if (!$b.Contains($part)) { throw $b } }
    $CharacterNumber.SelectedIndex=0
    if (!$Icons.IsChecked -or !$Arms.IsChecked) { throw 'Restore stock options' }
    $Queue.SelectedIndex=2
    $CharacterName.Text='123'
    $Queue.SelectedIndex=0
    Start-StudioBuild
    if ($timer.IsEnabled -or $Queue.SelectedIndex -ne 2) {throw 'Wrong invalid row'}
    $Queue.Items[2].Tag.Check.IsChecked=$false
    [IO.File]::WriteAllText($one,'{}')
    Start-StudioBuild
    $limit=(Get-Date).AddSeconds(30)
    while ($timer.IsEnabled -and (Get-Date) -lt $limit) {
        $frame=New-Object Windows.Threading.DispatcherFrame
        [void]$window.Dispatcher.BeginInvoke([Windows.Threading.DispatcherPriority]::Background,[Action]{$frame.Continue=$false})
        [Windows.Threading.Dispatcher]::PushFrame($frame)
        Start-Sleep -Milliseconds 100
    }
    if ($timer.IsEnabled -or $Queue.Items[2].Tag.Status -ne '待生成' -or !$RunButton.IsEnabled) { throw $Status.Text }
    foreach ($index in 0,1) {
        if ($Queue.Items[$index].Tag.Message -notmatch '存档内容已更改') { throw $Queue.Items[$index].Tag.Message }
    }
    $click=[Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent)
    $Queue.Items[1].Tag.Status='待测试'
    Start-StudioBuild
    if (!$StopAfter.IsEnabled) {throw 'Missing stop button'}
    $StopAfter.RaiseEvent($click)
    if ($script:batch.Count -ne 1 -or $Queue.Items[1].Tag.Status -ne '待测试') {throw 'Stop queue lost state'}
    while ($timer.IsEnabled -and (Get-Date) -lt $limit) {
        $frame=New-Object Windows.Threading.DispatcherFrame
        [void]$window.Dispatcher.BeginInvoke([Windows.Threading.DispatcherPriority]::Background,[Action]{$frame.Continue=$false})
        [Windows.Threading.Dispatcher]::PushFrame($frame)
        Start-Sleep -Milliseconds 100
    }
    if ($timer.IsEnabled -or $Queue.Items[1].Tag.Status -ne '待测试') {throw 'Stopped queue resumed'}
    $RemoveItem.RaiseEvent($click)
    if ($Queue.Items.Count -ne 2 -or ![IO.File]::Exists($one)) { throw 'Remove item' }
    Write-Output 'Queue OK: multi-file, roster, naming, custom/stock, per-card options, selection, stale saves and failure continuation.'
} finally { [IO.Directory]::Delete($dir,$true) }

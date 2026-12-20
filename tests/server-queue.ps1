# Exercise the real WPF queue and address validator without opening a server connection.
[Console]::OutputEncoding=[Text.Encoding]::UTF8
. (Join-Path (Split-Path $PSScriptRoot) 'studio.ps1') -CheckUI
$dir=Join-Path $env:TEMP ('delivery-' + [guid]::NewGuid())
[void][IO.Directory]::CreateDirectory($dir)
try {
    $one=Join-Path $dir '一.json'
    $two=Join-Path $dir '二.json'
    [IO.File]::WriteAllText($one,'{"characters":[{"name":"晴岚","characreate":{}},{"name":"阿葱","characreate":{}}]}')
    [IO.File]::WriteAllText($two,'{"name":"小花","gender":1,"face_type":1}')
    if ($ServerButton.IsEnabled) {throw 'Empty selection'}
    Add-StudioFiles @($one,$two)
    if (!$ServerButton.IsEnabled -or $Queue.Items.Count -ne 3) {throw $Status.Text}
    $Queue.SelectedIndex=1
    $CharacterNumber.SelectedIndex=1
    $Survivor.SelectedIndex=6
    $VoiceGain.SelectedIndex=0
    $Queue.SelectedIndex=0
    $Arms.IsChecked=$false
    $Survivor.SelectedIndex=3
    $Queue.SelectedIndex=2
    $plan=New-DeliveryPlan @($Queue.Items)
    if (($plan.Rows.Opt.VoiceGain -join ',') -ne '2,0,2') {throw 'Lost volume selection'}
    if (($plan.Rows.Opt.CharacterNumber -join ',') -ne '2,1,3' -or ($plan.Rows.Opt.Survivor -join ',') -ne '3,6,0') {throw 'Number or skeleton allocation'}
    if ($plan.Rows[0].Opt.Arms -or $plan.Rows[0].Opt.Icons -or !$plan.Rows[0].Opt.Actions) {throw 'Incorrect independent options'}
    Show-FastDL -Plan $plan -OnReady {
        if ($PackList.Items.Count -ne 3 -or $AddPacks.Visibility -ne 'Collapsed') {throw 'Queue preview'}
        $WebRoot.Text='203.0.113.10:8080'
        $ExportDelivery.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent))
        if ($Plan.Command -or $DeliveryStatus.Text -notmatch '端口') {throw $DeliveryStatus.Text}
    }
    if ($Queue.Items[0].Tag.Opt.CharacterNumber -or !$Queue.Items[0].Tag.Opt.Icons) {throw 'Preview changed card'}
    Show-FastDL -OnReady {
        if ($PackList.Items.Count -or $AddPacks.Visibility -ne 'Visible') {throw 'Manual VPK picker'}
    }
    Show-FastDL -Plan $plan -OnReady {
        if ($CompactFire.IsChecked) {throw 'Compact fire must be opt-in'}
        $WebRoot.Text='203.0.113.10'
        $CompactFire.IsChecked=$true
        $ExportDelivery.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent))
        if ($Plan.Command -notmatch '--compact-fire') {throw $DeliveryStatus.Text}
    }
    $CharacterNumber.SelectedIndex=1
    Start-StudioBuild -Server
    if ($Status.Text -notmatch '重复' -or $timer.IsEnabled) {throw $Status.Text}
    $Queue.Items[2].Tag.Check.IsChecked=$false
    Copy-Item Function:Show-FastDL Function:Original-FastDL
    function Show-FastDL($Plan) {
        Original-FastDL -Plan $Plan -OnReady {
            if ($PackList.Items.Count -ne 2) {throw 'Unchecked character included'}
            $WebRoot.Text='203.0.113.10'
            $SendSounds.IsChecked=$false
            $ExportDelivery.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent))
            if ($Plan.Command -notmatch '--no-audio' -or $Plan.Command -match '--compact-fire') {throw $DeliveryStatus.Text}
        }
    }
    [IO.File]::WriteAllText($one,'{}')
    function Wait-Queue {
        $limit=(Get-Date).AddSeconds(30)
        while ($timer.IsEnabled -and (Get-Date) -lt $limit) {
            $frame=New-Object Windows.Threading.DispatcherFrame
            [void]$window.Dispatcher.BeginInvoke([Windows.Threading.DispatcherPriority]::Background,[Action]{$frame.Continue=$false})
            [Windows.Threading.Dispatcher]::PushFrame($frame)
            Start-Sleep -Milliseconds 100
        }
        if ($timer.IsEnabled -or $script:busy -or $script:delivery -or $script:packing -or $script:serverDir) {throw $Status.Text}
    }
    Start-StudioBuild -Server
    if (!$timer.IsEnabled -or $ServerButton.IsEnabled -or $Queue.Items[0].Tag.Command -notmatch '--number 2 .*--voice off') {throw $Status.Text}
    Wait-Queue
    if ($Status.Text -notmatch '未生成专服包' -or $Queue.Items[2].Tag.Status -ne '待生成') {throw $Status.Text}
    Start-StudioBuild -Server
    $StopAfter.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent))
    Wait-Queue
    if ($script:batch.Count -ne 1 -or $Queue.Items[1].Tag.Status -ne '失败') {throw 'Stopped queue did not restore pending row'}
    $Queue.SelectedIndex=0
    $CharacterNumber.SelectedIndex=0
    if (!$Icons.IsChecked -or $Arms.IsChecked) {throw 'Stock options lost'}
    Write-Output 'Server queue OK: plans, defaults, reserved numbers, selection, address, silent export, failure, stop, VPK picker.'
} finally { [IO.Directory]::Delete($dir,$true) }

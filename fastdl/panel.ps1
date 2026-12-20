function Show-FastDL([scriptblock]$OnReady, [hashtable]$Plan) {
    [xml]$markup = Get-Content -LiteralPath "$PSScriptRoot\panel.xaml" -Raw -Encoding UTF8
    $dialog = [Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $markup))
    foreach ($node in $markup.SelectNodes('//*[@Name]')) {
        Set-Variable -Name $node.Name -Value $dialog.FindName($node.Name)
    }
    foreach ($type in [Windows.Controls.Button],[Windows.Controls.TextBox]) {
        $dialog.Resources.Add($type,$window.FindResource($type))
    }
    if ($window.IsVisible) { $dialog.Owner=$window }
    $root=Split-Path $PSScriptRoot
    $tick=New-Object Windows.Threading.DispatcherTimer
    $tick.Interval=[TimeSpan]::FromMilliseconds(200)
    $jobState=@{ process=$null; dir=$null }
    function Update-ModeHint {
        $ModeHint.Text=@(
            '服主上传 BP 文件夹，玩家解压一次 BP-Players.zip。进服前自选同步或原版。',
            '不下载的玩家直接进服看原版。愿意使用的玩家先从网页装包，进图发 !bpsync 开启。',
            '连接时按客户端下载设置预下载。进图后发 !bpsync 只切换显示，不能撤销下载。',
            '全服共享选角。所有玩家都需下载缺失资源。该模式无需 SafeProxy。'
        )[$DeliveryMode.SelectedIndex]
    }
    function Update-HostHint {
        $SameHost.Visibility=if ($DeliveryMode.SelectedIndex -eq 0) {'Collapsed'} else {'Visible'}
        if ($DeliveryMode.SelectedIndex -eq 0) {
            $HostLabel.Text='3   Linux 云服公网 IPv4'
            $HostHint.Text='可只填公网 IPv4。自定义格式为 IP:游戏端口:同步端口。请勿公开连接信息。'
        } elseif ($SameHost.IsChecked) {
            $HostLabel.Text='3   云服公网 IPv4'
            $HostHint.Text='填公网 IPv4 或 IP:网页端口。请勿公开连接信息。'
        } else {
            $HostLabel.Text='3   已有下载网址'
            $HostHint.Text='例如 https://cdn.example.com/bp/，填玩家可直接下载文件的目录网址。'
        }
    }
    $DeliveryMode.Add_SelectionChanged({ Update-ModeHint; Update-HostHint })
    $SameHost.Add_Checked({ Update-HostHint })
    $SameHost.Add_Unchecked({ Update-HostHint })
    Update-ModeHint
    Update-HostHint
    $PackList.Items.Add_CollectionChanged({
        $DeliveryStatus.Text="已选 $($PackList.Items.Count) 份 VPK。请核对名单和地址，再生成分发包。"
    })
    if ($Plan) {
        $PackTitle.Text="1   本次生成的独立角色（$($Plan.Rows.Count) 个）"
        $PackHint.Text='自动补空号，未指定的替换骨架默认用 Zoey。确认后切换到独立模式。'
        $AddPacks.Visibility=$RemovePacks.Visibility=$RevealDelivery.Visibility='Collapsed'
        $ExportDelivery.Content='开始导出并打包'
        $SendSounds.Content='按各角色设置生成动作语音（取消勾选可跳过语音处理）'
        foreach ($entry in $Plan.Rows) { [void]$PackList.Items.Add($entry) }
        $DeliveryStatus.Text='全部角色成功后自动合并。仅在本机生成文件，不连接服务器。'
        if ($script:lastDelivery) {
            $DeliveryMode.SelectedIndex=$script:lastDelivery.Mode
            $SameHost.IsChecked=$script:lastDelivery.SameHost
            $WebRoot.Text=$script:lastDelivery.Address
            $SendSounds.IsChecked=$script:lastDelivery.Audio
            $CompactFire.IsChecked=[bool]$script:lastDelivery.CompactFire
        }
    }
    function Set-DeliveryBusy([bool]$busy) {
        foreach ($control in $AddPacks,$RemovePacks,$SendSounds,$WebRoot,$DeliveryMode,$SameHost,$ExportDelivery) { $control.IsEnabled=!$busy }
        $CompactFire.IsHitTestVisible=!$busy
        $CompactFire.Focusable=!$busy
        $DeliveryProgress.IsIndeterminate=$busy
        $RevealDelivery.IsEnabled=(!$busy -and [bool]$jobState.dir)
    }
    $AddPacks.Add_Click({
        $picker=New-Object Microsoft.Win32.OpenFileDialog
        $picker.Multiselect=$true
        $picker.Filter='独立角色 VPK|*.vpk'
        if ($picker.ShowDialog($dialog)) {
            foreach ($file in $picker.FileNames) {
                if ($PackList.Items.FullName -notcontains $file) {
                    [void]$PackList.Items.Add([IO.FileInfo]::new($file))
                }
            }
        }
    })
    $RemovePacks.Add_Click({
        foreach ($item in @($PackList.SelectedItems)) { $PackList.Items.Remove($item) }
    })
    $RevealDelivery.Add_Click({
        if ($jobState.dir) { Start-Process explorer.exe -ArgumentList ('"'+$jobState.dir+'"') }
    })
    $dialog.Add_Closing({param($sender,$e)
        if ($tick.IsEnabled) { $e.Cancel=$true; $DeliveryStatus.Text='正在生成，请等待处理完成后再关闭。' }
    })
    $tick.Add_Tick({
        if (!$jobState.process.HasExited) { return }
        $tick.Stop()
        try {
            $errors=$jobState.stderr.GetAwaiter().GetResult().Trim()
            $lines=$jobState.stdout.GetAwaiter().GetResult().Trim() -split '\r?\n'
            if ($jobState.process.ExitCode -ne 0) { throw $errors }
            if ($lines[-1] -notmatch '^OK (.+)$') { throw '没有找到分发包输出路径。' }
            $jobState.dir=$Matches[1]
            $info=Get-Content -LiteralPath "$($jobState.dir)\manifest.json" -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($info.mode -eq 'sync') {
                $DeliveryStatus.Text='已生成 {0} 个角色。服主保管 BP，只把 BP-Players.zip 发给玩家。请看「部署步骤.txt」。' -f $info.roles.Count
                if ($info.hands) { $DeliveryStatus.Text="已生成 BP Sync 和 $($info.hands) 套手臂。玩家助手会合成一个 VPK。" }
                if ($info.hands_error) { $DeliveryStatus.Text="已生成 BP Sync。手臂未生成，$($info.hands_error)" }
                $DeliveryProgress.Value=100
                return
            }
            $size=if ($info.client) { $info.client.bytes } else { $info.compressed }
            $DeliveryStatus.Text='已生成 {0} 个角色，下载约 {1:N1} MiB。请打开输出目录，按「部署步骤.txt」上传。' -f $info.roles.Count,($size / 1MB)
            $DeliveryProgress.Value=100
        } catch { $DeliveryStatus.Text=$_.Exception.Message }
        finally {
            $jobState.process.Dispose()
            Set-DeliveryBusy $false
        }
    })
    $ExportDelivery.Add_Click({
        $jobState.dir=$null
        $DeliveryProgress.Value=0
        try {
            if (!$PackList.Items.Count) {throw '请添加至少一个独立角色 VPK。'}
            if (!$env:BP_BLENDER -or ![IO.File]::Exists((Get-StudioPython $env:BP_BLENDER))) {
                throw '先返回工坊，在「路径设置」中选择 Blender。'
            }
            if ($DeliveryMode.SelectedIndex -ne 0 -and !$env:L4D2_ROOT) {
                throw '先返回工坊，在「路径设置」中配置 Blender 和游戏根目录。'
            }
            $url=$WebRoot.Text.Trim()
            $mode=@('sync','manual','preload','global')[$DeliveryMode.SelectedIndex]
            $addressFlag='--url'
            if ($mode -eq 'sync') {
                $addressFlag='--cloud'
                if ($url -cnotmatch '^[0-9.]+(:[0-9]+){0,2}$') {throw '请填公网 IPv4，可指定游戏和同步端口。'}
            } elseif ($SameHost.IsChecked) {
                $addressFlag='--cloud'
                if ($url -cnotmatch '^[0-9.]+(:[0-9]+)?$') {throw '请只填公网 IPv4 或 IP:网页端口，不能填游戏端口。'}
            } elseif ($url -cnotmatch '^https?://[A-Za-z0-9.:_~/-]+$') { throw '请填写静态网站目录网址，例如 https://cdn.example.com/bp/' }
            $p=New-Object Diagnostics.ProcessStartInfo
            $p.FileName=Get-StudioPython $env:BP_BLENDER
            $p.Arguments='-B "'+$root+'\src\fastdl.py" --mode '+$mode+' '+$addressFlag+' "'+$url+'"'
            if (!$SendSounds.IsChecked) { $p.Arguments+=' --no-audio' }
            elseif ($CompactFire.IsChecked) { $p.Arguments+=' --compact-fire' }
            if ($Plan) {
                # Validate with the same address parser as the publisher before running Blender.
                $probe=New-StudioWorker ($p.Arguments+' --check-address')
                try {
                    $errors=$probe.StandardError.ReadToEndAsync()
                    [void]$probe.StandardOutput.ReadToEnd()
                    $probe.WaitForExit()
                    if ($probe.ExitCode) { throw $errors.GetAwaiter().GetResult().Trim() }
                } finally { $probe.Dispose() }
                $Plan.Command=$p.Arguments
                $Plan.Audio=$SendSounds.IsChecked
                $script:lastDelivery=@{Mode=$DeliveryMode.SelectedIndex; SameHost=$SameHost.IsChecked; Address=$url; Audio=$Plan.Audio; CompactFire=$CompactFire.IsChecked}
                $dialog.Close()
                return
            }
            $p.Arguments='-u '+$p.Arguments
            foreach ($file in $PackList.Items) { $p.Arguments+=' "'+$file.FullName+'"' }
            $p.WorkingDirectory=$root
            $p.UseShellExecute=$false
            $p.CreateNoWindow=$true
            $p.RedirectStandardOutput=$p.RedirectStandardError=$true
            $p.StandardOutputEncoding=$p.StandardErrorEncoding=[Text.Encoding]::UTF8
            $p.EnvironmentVariables['BP_STUDIO_GUI']='1'
            $p.EnvironmentVariables['PYTHONUTF8']='1'
            $p.EnvironmentVariables['PYTHONIOENCODING']='utf-8'
            $jobState.process=[Diagnostics.Process]::Start($p)
            $jobState.stdout=$jobState.process.StandardOutput.ReadToEndAsync()
            $jobState.stderr=$jobState.process.StandardError.ReadToEndAsync()
            Set-DeliveryBusy $true
            $DeliveryStatus.Text="正在检查、压缩并打包 $($PackList.Items.Count) 份角色资源…"
            $tick.Start()
        } catch { $DeliveryStatus.Text=$_.Exception.Message; Set-DeliveryBusy $false }
    })
    if ($OnReady) { & $OnReady } else { [void]$dialog.ShowDialog() }
}

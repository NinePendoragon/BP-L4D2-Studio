# Each card owns its options and result. The form edits one card at a time.
$script:activeCard = $null
$script:loading = $false
$script:busy = $false
$script:pickers = @($CharacterNumber,$Survivor,$Quality,$Shading,$Voice,$VoiceGain)
$script:switches = @($UseEnglishName,$ClothFit,$Arms,$Icons,$Actions,$FriendlyFire)

function New-StudioWorker([string]$command) {
    if (!$env:BP_BLENDER -or ![IO.File]::Exists((Get-StudioPython $env:BP_BLENDER))) {
        throw '请先在路径设置中选择 Blender 4.4。'
    }
    $p = New-Object Diagnostics.ProcessStartInfo
    $p.FileName = Get-StudioPython $env:BP_BLENDER
    $p.EnvironmentVariables['BP_STUDIO_GUI'] = '1'
    $p.EnvironmentVariables['PYTHONUTF8'] = '1'
    $p.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
    $p.EnvironmentVariables['PYTHONDONTWRITEBYTECODE'] = '1'
    $p.Arguments = '-u ' + $command
    $p.WorkingDirectory = $PSScriptRoot
    $p.UseShellExecute = $false
    $p.CreateNoWindow = $true
    $p.RedirectStandardOutput = $true
    $p.RedirectStandardError = $true
    $p.StandardOutputEncoding = [Text.Encoding]::UTF8
    $p.StandardErrorEncoding = [Text.Encoding]::UTF8
    return [Diagnostics.Process]::Start($p)
}

function Update-Queue {
    $total = $Queue.Items.Count
    $chosen = @($Queue.Items | Where-Object { $_.Tag.Check.IsChecked })
    $count = $chosen.Count
    $CountLabel.Text = "已选 $count / $total"
    $SelectAll.IsChecked = $total -gt 0 -and $count -eq $total
    $SelectAll.IsEnabled = !$script:busy -and $total -gt 0
    $RemoveItem.IsEnabled = !$script:busy -and $null -ne $Queue.SelectedItem
    $RunButton.IsEnabled = !$script:busy -and $count -gt 0
    $ServerButton.IsEnabled = $RunButton.IsEnabled
    $RunButton.Content = if ($count) { "生成所选  ($count)" } else { '生成所选' }
    $targets = @{}
    $QueueNote.Text = '勾选角色后，可分别导出或合成一个专服分发包。'
    $QueueNote.Foreground = '#536885'
    foreach ($card in $chosen) {
        $opt = $card.Tag.Opt
        $key = if ($opt.CharacterNumber) { "BP$($opt.CharacterNumber)" } else { @($roles.Keys)[$opt.Survivor] }
        if ($targets[$key]) {
            $QueueNote.Text = "多个角色使用 $key。可分别生成，请勿同时安装。"
            $QueueNote.Foreground = '#A05012'
            break
        }
        $targets[$key] = $true
    }
}

function Update-Card($card) {
    $row = $card.Tag
    $opt = $row.Opt
    $row.Title.Text = if ($opt.CharacterName.Trim()) { $opt.CharacterName } else { $row.Label }
    $roleKey = @($roles.Keys)[$opt.Survivor]
    $mode = if ($opt.CharacterNumber) { 'BP{0:00}' -f $opt.CharacterNumber } else { '替换' }
    $row.Detail.Text = "$mode  ·  $roleKey  ·  " + @(1024,2048,4096)[$opt.Quality]
    $row.State.Text = $row.Status
    $row.State.Foreground = switch ($row.Status) {
        '已生成' { '#05715B' }
        '失败' { '#B53930' }
        '有提示' { '#A05012' }
        default { '#265ADC' }
    }
    $card.ToolTip = if ($row.Message) { $row.Message } else { $row.Path }
}

function Save-Card {
    $card = $script:activeCard
    if (!$card -or $script:loading -or $script:busy) { return }
    $opt = $card.Tag.Opt
    $previous = $opt.Clone()
    foreach ($field in $script:pickers) { $opt[$field.Name] = $field.SelectedIndex }
    foreach ($field in $script:switches) { $opt[$field.Name] = $field.IsChecked }
    $opt.CharacterName = $CharacterName.Text
    $opt.EnglishName = $EnglishName.Text
    $opt.Stock = $script:stockOptions
    if ($previous.Survivor -ne $opt.Survivor) { $card.Tag.RoleEdited = $true }
    if ($card.Tag.Result -or $card.Tag.Message) {
        foreach ($key in $opt.Keys) {
            if ($key -ne 'Stock' -and $previous[$key] -cne $opt[$key]) {
                $card.Tag.Status = '已修改'
                $card.Tag.Result = $card.Tag.Message = ''
                Reset-Preview
                $script:outDir = Join-Path $PSScriptRoot 'output'
                $Progress.Value = 0
                $Status.ToolTip = $null
                $Status.Text = '设置已更改，请重新生成。原文件保留在输出目录。'
                break
            }
        }
    }
    Update-Card $card
    Update-Queue
}

function Show-Card($card) {
    $script:activeCard = $card
    $script:loading = $true
    try {
        Reset-Preview
        $script:outDir = Join-Path $PSScriptRoot 'output'
        $Progress.Value = 0
        $Status.ToolTip = $null
        if (!$card) {
            $Blend.Text = '从左侧添加存档，直接生成 VPK'
            $Blend.ToolTip = $null
            $Hint.Text = '等待选择'
            $Status.Text = '添加蓝色协议存档，勾选要生成的角色。'
            $CharacterNumber.SelectedIndex = 0
            $CharacterName.Clear()
            $EnglishName.Clear()
            $UseEnglishName.IsChecked = $false
            return
        }
        $row = $card.Tag
        $opt = $row.Opt
        foreach ($field in $script:pickers) { $field.SelectedIndex = $opt[$field.Name] }
        foreach ($field in $script:switches) { $field.IsChecked = $opt[$field.Name] }
        $script:stockOptions = $opt.Stock
        $CharacterName.Text = $opt.CharacterName
        $EnglishName.Text = $opt.EnglishName
        $Blend.Text = $row.Label
        $Blend.ToolTip = $row.Path
        $Hint.Text = if ($row.Slot) { '存档直出' } else { 'Blender 模型' }
        $Status.Text = '正在编辑当前角色。切换角色会保留各自的设置。'
        if ($row.Result) {
            try { Show-Result $row.Result } catch { $Status.Text = "无法载入上次预览，$($_.Exception.Message)" }
        } elseif ($row.Message) { $Status.Text = $Status.ToolTip = $row.Message }
    } finally {
        $script:loading = $false
        Update-Queue
    }
}

function Add-Card([string]$path, [int]$slot, [string]$digest, [string]$title) {
    $existing = $Queue.Items | Where-Object { $_.Tag.Path -eq $path -and $_.Tag.Slot -eq $slot }
    if ($existing) {
        return
    }
    $used = @($Queue.Items | Where-Object { !$_.Tag.Opt.CharacterNumber } | ForEach-Object { $_.Tag.Opt.Survivor })
    $roleIndex = 0
    while ($roleIndex -lt 7 -and $used -contains $roleIndex) { $roleIndex++ }
    if ($used -contains $roleIndex) { $roleIndex = $used.Count % $roles.Count }
    $label = [IO.Path]::GetFileName($path)
    if ($slot) { $label = "#$slot  $label" }
    $opt = @{
        CharacterName=$title; EnglishName=''; CharacterNumber=0; Survivor=$roleIndex; Quality=1; Shading=0
        Voice=[int](!$env:BP_PAK_DIR); VoiceGain=1; UseEnglishName=$false; ClothFit=$true; Arms=$true
        Icons=$true; Actions=$true; FriendlyFire=$false; Stock=$null
    }
    $card = New-Object Windows.Controls.ListBoxItem
    $panel = New-Object Windows.Controls.DockPanel
    $check = New-Object Windows.Controls.CheckBox
    $check.IsChecked = $true
    $check.VerticalAlignment = 'Center'
    $check.Margin = '0,0,6,0'
    $check.Padding = '0'
    $check.ToolTip = '加入本次生成'
    $check.Add_Click({ Update-Queue })
    [void]$panel.Children.Add($check)
    $body = New-Object Windows.Controls.StackPanel
    $line = New-Object Windows.Controls.DockPanel
    $state = New-Object Windows.Controls.TextBlock
    $state.FontSize = 12
    $state.VerticalAlignment = 'Center'
    $state.Margin = '4,0,0,0'
    [Windows.Controls.DockPanel]::SetDock($state,'Right')
    [void]$line.Children.Add($state)
    $caption = New-Object Windows.Controls.TextBlock
    $caption.FontWeight = 'SemiBold'
    $caption.TextTrimming = 'CharacterEllipsis'
    [void]$line.Children.Add($caption)
    [void]$body.Children.Add($line)
    $detail = New-Object Windows.Controls.TextBlock
    $sourceLine = New-Object Windows.Controls.TextBlock
    $sourceLine.Text = $label
    foreach ($block in $detail,$sourceLine) {
        $block.TextTrimming = 'CharacterEllipsis'
        $block.Foreground = '#536885'
        $block.Margin = '0,3,0,0'
        $block.FontSize = 12
        [void]$body.Children.Add($block)
    }
    [void]$panel.Children.Add($body)
    $card.Content = $panel
    $card.Tag = @{Path=$path; Slot=$slot; Digest=$digest; Label=$label; Opt=$opt; Check=$check
        Title=$caption; Detail=$detail; State=$state; Status='待生成'; Result=''; Message=''}
    Update-Card $card
    [void]$Queue.Items.Add($card)
}

function Add-StudioFiles([string[]]$paths) {
    if ($script:busy) { return }
    $start = $Queue.Items.Count
    $issues = @()
    $jsonFiles = @()
    foreach ($path in $paths) {
        if (![IO.File]::Exists($path)) { $issues += "找不到 $path"; continue }
        switch ([IO.Path]::GetExtension($path)) {
            '.blend' { Add-Card $path 0 '' '' }
            '.json' { $jsonFiles += $path }
            default { $issues += '请选择 JSON 存档或 .blend 模型。' }
        }
    }
    if ($jsonFiles.Count) {
        try {
            $reader = New-StudioWorker ('"' + $PSScriptRoot + '\src\save_bridge.py" "' + ($jsonFiles -join '" "') + '"')
            try {
                $errText = $reader.StandardError.ReadToEndAsync()
                $raw = $reader.StandardOutput.ReadToEnd()
                $reader.WaitForExit()
                if ($reader.ExitCode) { throw $errText.GetAwaiter().GetResult() }
                foreach ($file in ($raw | ConvertFrom-Json)) {
                    if ($file.error) { $issues += ([IO.Path]::GetFileName($file.path) + '  ' + $file.error); continue }
                    if ($Queue.Items | Where-Object { $_.Tag.Path -eq $file.path -and $_.Tag.Digest -ne $file.digest }) {
                        $issues += ([IO.Path]::GetFileName($file.path) + ' 已更新，请移除该存档的旧角色后再添加。')
                        continue
                    }
                    foreach ($slot in $file.slots) { Add-Card $file.path $slot.index $file.digest $slot.name }
                }
            } finally { $reader.Dispose() }
        } catch { $issues += $_.Exception.Message }
    }
    if ($Queue.Items.Count -gt $start) {
        $Queue.SelectedIndex = $start
        $Queue.ScrollIntoView($Queue.SelectedItem)
        $Status.Text = "已添加 $($Queue.Items.Count - $start) 个角色。点击左侧角色分别设置导出参数。"
    } elseif (!$issues) { $Status.Text = '所选角色已在队列中。' }
    if ($issues) { $Status.Text = $Status.ToolTip = $issues -join [Environment]::NewLine }
    Update-Queue
}

$Queue.Add_SelectionChanged({ Save-Card; Show-Card $Queue.SelectedItem })
$SelectAll.Add_Click({
    foreach ($card in $Queue.Items) { $card.Tag.Check.IsChecked = $SelectAll.IsChecked }
    Update-Queue
})
$RemoveItem.Add_Click({
    $i = $Queue.SelectedIndex
    if ($i -lt 0) { return }
    $Queue.Items.RemoveAt($i)
    if ($Queue.Items.Count) { $Queue.SelectedIndex = [Math]::Min($i,$Queue.Items.Count-1) }
    Update-Queue
})
foreach ($field in $script:pickers) { $field.Add_SelectionChanged({ Save-Card }) }
foreach ($field in $script:switches) { $field.Add_Click({ Save-Card }) }
$CharacterName.Add_TextChanged({ Save-Card })
$EnglishName.Add_TextChanged({ Save-Card })

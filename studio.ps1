param([switch]$CheckUI)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase
Set-Location -LiteralPath $PSScriptRoot
. (Join-Path $PSScriptRoot 'settings.ps1')
try { Import-StudioPaths } catch { $pathWarning = $_.Exception.Message }
[xml]$layout = Get-Content -LiteralPath "$PSScriptRoot\studio.xaml" -Raw -Encoding UTF8
$window = [Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $layout))
foreach ($node in $layout.SelectNodes('//*[@Name]')) {
    Set-Variable -Name $node.Name -Value $window.FindName($node.Name)
}
$roles = [ordered]@{ Zoey='佐伊'; Rochelle='罗雪儿'; Nick='尼克'; Ellis='艾利斯'; Coach='教练'; Bill='比尔'; Francis='弗朗西斯'; Louis='路易斯' }
foreach ($key in $roles.Keys) { [void]$Survivor.Items.Add("$($roles[$key])   /   $key") }
$Survivor.SelectedIndex = 0
[void]$CharacterNumber.Items.Add('原版替换')
foreach ($n in 1..32) { [void]$CharacterNumber.Items.Add(('独立角色 {0:00} 号' -f $n)) }
$CharacterNumber.SelectedIndex = 0
$UseEnglishName.Add_Checked({ $EnglishRow.Visibility = 'Visible'; Update-StudioLayout })
$UseEnglishName.Add_Unchecked({ $EnglishRow.Visibility = 'Collapsed'; Update-StudioLayout })
$CharacterName.Add_TextChanged({ $EnglishName.Clear() })
$voices = @('auto','off')
[void]$Voice.Items.Add('跟随存档音色')
[void]$Voice.Items.Add('仅生成模型包')
foreach ($gender in 'F','M') {
    $label = if ($gender -eq 'F') {'女性'} else {'男性'}
    foreach ($index in 1..6) {
        $voices += "AV${gender}0${index}"
        [void]$Voice.Items.Add("$label $index 号")
    }
}
function Update-VoiceNote {
    $VoiceNote.Text = if ($CharacterNumber.SelectedIndex -gt 0) { '玩家与专服共用同一个 VPK' }
        elseif ($Voice.SelectedIndex -eq 1) { '仅导出模型，不替换语音' }
        elseif ($Actions.IsChecked) { '玩家完整包 + 自建专服语音包' }
        else { '与模型合并为一个 VPK' }
}
$Actions.Add_Checked({ Update-VoiceNote })
$Actions.Add_Unchecked({ Update-VoiceNote })
$Voice.Add_SelectionChanged({
    $VoiceGain.IsEnabled = $Voice.SelectedIndex -ne 1
    $FriendlyFire.IsEnabled = $Actions.IsEnabled = $VoiceGain.IsEnabled -and $CharacterNumber.SelectedIndex -eq 0
    Update-VoiceNote
})
$Voice.SelectedIndex = if ($env:BP_PAK_DIR) {0} else {1}
if (!$env:BP_BLENDER -or !$env:L4D2_ROOT) { $Status.Text = '首次使用请点击「路径设置」，选择 Blender 和求生之路 2。' }
if ($pathWarning) { $Status.Text = "无法读取路径配置，请重新保存。$pathWarning" }
# Keep the action bar fixed. On short screens compress only the section insets.
function Update-StudioLayout {
    $compact = $window.ActualHeight -lt 705
    $inline = $compact -and $window.ActualWidth -ge 830
    $dock = if ($inline) { [Windows.Controls.Dock]::Left } else { [Windows.Controls.Dock]::Top }
    foreach ($field in $Survivor,$Quality,$Shading,$Voice,$VoiceGain) {
        [Windows.Controls.DockPanel]::SetDock($field.Parent.Children[0], $dock)
    }
    $Form.Margin = if ($compact) { '24,4' } else { '24,10' }
    foreach ($card in $ImportArea,$ModelSection,$VoiceSection,$Results) {
        $card.Padding = if ($compact -or $UseEnglishName.IsChecked) { '20,3' } else { '20,9' }
    }
    $Portrait.Height = [Math]::Max(180, $window.ActualHeight - 341)
}
$window.Add_SizeChanged({ Update-StudioLayout })
$CharacterNumber.Add_SelectionChanged({
    $custom = $CharacterNumber.SelectedIndex -gt 0
    $NameLabel.Content = if ($custom) { '角色名（必填）' } else { '角色名（选填）' }
    $RoleLabel.Content = if ($custom) { '动作骨架' } else { '替换幸存者' }
    if ($custom -and !$script:stockOptions) {
        $script:stockOptions = @($Arms.IsChecked,$Icons.IsChecked,$Actions.IsChecked,$FriendlyFire.IsChecked)
        $Arms.IsChecked = $true
        $Icons.IsChecked = $FriendlyFire.IsChecked = $false
        $Actions.IsChecked = $true
        $Actions.Content = '动作语音随所选音色启用'
        $Actions.ToolTip = '联机选角会过滤所选角色的原版人声，保留 BP 语音和游戏音效。'
        $Arms.Content = '第一人称手臂和状态头像'
        $Arms.ToolTip = '勾选后生成配套 ZIP。放在编号 VPK 旁，生成 BP Sync 时一起制作。'
    } elseif (!$custom -and $script:stockOptions) {
        $Arms.Content = '第一人称手臂与袖口'
        $Arms.ToolTip = $null
        $Arms.IsChecked = $script:stockOptions[0]
        $Icons.IsChecked = $script:stockOptions[1]
        $Actions.IsChecked = $script:stockOptions[2]
        $FriendlyFire.IsChecked = $script:stockOptions[3]
        $script:stockOptions = $null
        $Actions.Content = '静音原版对白，启用动作语音'
        $Actions.ToolTip = $script:actionTip
    }
    $Icons.IsEnabled = !$custom
    $Arms.IsEnabled = $true
    $Actions.IsEnabled = $FriendlyFire.IsEnabled = !$custom -and $Voice.SelectedIndex -ne 1
    Update-VoiceNote
    Update-QualityNote
})
$script:actionTip = $Actions.ToolTip

function Select-StudioFolder($box) {
    Add-Type -AssemblyName System.Windows.Forms
    $picker = New-Object System.Windows.Forms.FolderBrowserDialog
    $picker.ShowNewFolderButton = $false
    if ([IO.Directory]::Exists($box.Text)) { $picker.SelectedPath = $box.Text }
    try {
        if ($picker.ShowDialog() -eq 'OK') { $box.Text = $picker.SelectedPath }
    } finally { $picker.Dispose() }
}

. (Join-Path $PSScriptRoot 'fastdl\panel.ps1')
$FastDLButton.Add_Click({ Show-FastDL })

function Show-StudioPaths([switch]$CheckOnly) {
    [xml]$xml = Get-Content -LiteralPath "$PSScriptRoot\settings.xaml" -Raw -Encoding UTF8
    $panel = [Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $xml))
    foreach ($node in $xml.SelectNodes('//*[@Name]')) {
        Set-Variable -Name $node.Name -Value $panel.FindName($node.Name)
    }
    foreach ($type in [Windows.Controls.TextBox],[Windows.Controls.Label]) {
        $panel.Resources.Add($type, $window.FindResource($type))
    }
    foreach ($button in $FindBlender,$FindGame,$FindPaks,$SavePaths,$CancelPaths) {
        $button.Style = $window.FindResource([Windows.Controls.Button])
        $button.Height = 36
        $button.Width = 90
        $button.Margin = '8,0,0,0'
    }
    $BlenderPath.Text = $env:BP_BLENDER
    $GamePath.Text = $env:L4D2_ROOT
    $PaksPath.Text = $env:BP_PAK_DIR
    $FindBlender.Add_Click({
        $picker = New-Object Microsoft.Win32.OpenFileDialog
        $picker.Filter = 'Blender 4.4|blender.exe'
        if ($picker.ShowDialog($panel)) { $BlenderPath.Text = $picker.FileName }
    })
    $FindGame.Add_Click({ Select-StudioFolder $GamePath })
    $FindPaks.Add_Click({ Select-StudioFolder $PaksPath })
    $SavePaths.Add_Click({
        try {
            Save-StudioPaths $BlenderPath.Text $GamePath.Text $PaksPath.Text
            $panel.DialogResult = $true
        } catch {
            $PathHint.Foreground = '#AA3722'
            $PathHint.Text = $_.Exception.Message
        }
    })
    if ($CheckOnly) { return $panel }
    $panel.Owner = $window
    if ($panel.ShowDialog()) {
        if (!$env:BP_PAK_DIR) { $Voice.SelectedIndex = 1 }
        $Status.Text = '本机路径已保存。'
    }
}
$PathsButton.Add_Click({ Show-StudioPaths })

function Update-QualityNote {
    $note = @('1024 贴图，近景最多约 2.2 万面。','2048 贴图，保留近景和面部细节。','4096 贴图，服饰更细致，显存占用更高。')[$Quality.SelectedIndex]
    if ($Quality.SelectedIndex -eq 2 -and $Arms.IsChecked) {
        $note = '4096 贴图，细化第一人称手部，开销更高。'
    }
    if ($Shading.SelectedIndex -eq 0 -and $Quality.SelectedIndex -gt 0) {
        $note += ' 兼容时保留头部描边。'
    }
    $QualityNote.Text = $note
}
$Arms.Add_Checked({ Update-QualityNote })
$Arms.Add_Unchecked({ Update-QualityNote })
$Quality.Add_SelectionChanged({ Update-QualityNote })
$Shading.Add_SelectionChanged({ Update-QualityNote })
Update-QualityNote

function Show-StudioDetail([switch]$CheckOnly) {
    if (!$Portrait.Source) { return }
    [xml]$markup = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Title="检查模型细节"
 Background="#F3F6FB" Foreground="#182840" FontSize="14" FontFamily="Segoe UI, Microsoft YaHei UI, Yu Gothic UI" Width="920" Height="760" WindowStartupLocation="CenterOwner">
 <DockPanel>
  <DockPanel DockPanel.Dock="Top" Margin="24,12">
   <Button Name="CloseDetail" IsCancel="True" DockPanel.Dock="Right" Width="80" Content="关闭"/>
   <TextBlock VerticalAlignment="Center" Text="缩放" Margin="0,0,14,0"/>
   <Slider Name="Scale" Minimum=".5" Maximum="3" Value="1" TickFrequency=".25" VerticalAlignment="Center" Margin="0,0,22,0"/>
  </DockPanel>
  <ScrollViewer HorizontalScrollBarVisibility="Auto" VerticalScrollBarVisibility="Auto">
   <Image Name="Detail" HorizontalAlignment="Center" VerticalAlignment="Center" Stretch="Uniform" RenderOptions.BitmapScalingMode="HighQuality"/>
  </ScrollViewer>
 </DockPanel>
</Window>
'@
    $dialog=[Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $markup))
    $dialog.FindName('CloseDetail').Style=$window.FindResource([Windows.Controls.Button])
    $detail=$dialog.FindName('Detail')
    $detail.Source=$Portrait.Source
    $scale=$dialog.FindName('Scale')
    $scale.Add_ValueChanged({ $detail.Width=$detail.Source.PixelWidth*$scale.Value }.GetNewClosure())
    $detail.Width=$detail.Source.PixelWidth
    if ($CheckOnly) { return $dialog }
    $dialog.Owner=$window
    $dialog.MaxHeight=[Windows.SystemParameters]::WorkArea.Height
    $dialog.MaxWidth=[Windows.SystemParameters]::WorkArea.Width
    [void]$dialog.ShowDialog()
}
$ZoomButton.Add_Click({ Show-StudioDetail })
$Portrait.Add_MouseLeftButtonUp({ Show-StudioDetail })
$script:outDir = Join-Path $PSScriptRoot 'output'
function Show-PoseCheck([switch]$CheckOnly) {
    [xml]$xml = Get-Content -LiteralPath "$PSScriptRoot\poses.xaml" -Raw -Encoding UTF8
    $dialog = [Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $xml))
    $item = $script:poseReport
    $dialog.FindName('PoseImage').Source = $script:poseImage
    if (!$item.pose_checks.rescue) { $dialog.FindName('RescueLabel').Visibility = 'Collapsed' }
    $dialog.FindName('PoseTitle').Text = "姿势检查  /  $($item.role)"
    $dialog.FindName('Usage').Text = '近景 {0:N0} 面    图集 {1:N2} MiB    VPK {2:N2} MiB' -f $item.triangles[0],($item.model.atlas_bytes / 1MB),($item.model.vpk_bytes / 1MB)
    $labels = [ordered]@{stride='跨步';crouch='下蹲';rescue='救援';reach='前伸';flex='屈肘抬膝'}
    $parts = [ordered]@{sleeve='袖与手臂';pants='下装与腿';sleeve_lower='袖与下半身';bodice='上衣与胸前皮肤';sleeve_chest='袖与胸前'}
    $notes = foreach ($part in $parts.Keys) {
        $base = $item.pose_checks.bind.$part
        if ($null -eq $base) { "$($parts[$part]) 无可比网格"; continue }
        $extra = foreach ($name in $labels.Keys) {
            $val = $item.pose_checks.$name.$part
            if ($null -ne $val -and $val -gt $base) { "$($labels[$name]) +$($val-$base)" }
        }
        $line = "$($parts[$part]) 绑定 $base 面"
        if ($extra) { $line += '，' + ($extra -join '、') }
        $line
    }
    $dialog.FindName('PoseAdvice').Text = $notes -join '    /    '
    if ($CheckOnly) { return $dialog }
    $dialog.Owner = $window
    $dialog.MaxWidth = [Windows.SystemParameters]::WorkArea.Width
    $dialog.MaxHeight = [Windows.SystemParameters]::WorkArea.Height
    [void]$dialog.ShowDialog()
}
$PoseButton.Add_Click({ Show-PoseCheck })
function Reset-Preview {
    $script:poseReport = $null
    $script:poseImage = $null
    $PoseButton.IsEnabled = $false
    $script:fullPic = $null
    $script:handsPic = $null
    $SwapPreview.Visibility = 'Collapsed'
    $SwapPreview.Content = '查看手臂'
    $ZoomButton.IsEnabled = $false
    $Portrait.Cursor = 'Arrow'
    $Stats.Text = ''
    $ResultView.Visibility = 'Collapsed'
    $Hint.Text = '模型已就绪'
    $ImportNote.Visibility = 'Visible'
    $ImportNote.Text = '生成后可查看角色全身、第一人称手臂和姿势检查。'
    $Browse.Content = '更换模型'
    $PreviewCaption.Text = '绑定姿势 · 游戏内光照会变化'
    $IconStrip.Visibility = 'Collapsed'
    $Portrait.Source = $null
    $OptionsScroll.ScrollToHome()
}
$SwapPreview.Add_Click({
    if ($Portrait.Source -eq $script:fullPic) {
        $Portrait.Source = $script:handsPic
        $PreviewCaption.Text = '双手展开 · 检查袖口与手指'
        $Stats.Text = $script:armsStats
        $IconStrip.Visibility = 'Collapsed'
        $SwapPreview.Content = '查看全身'
    } else {
        $Portrait.Source = $script:fullPic
        $PreviewCaption.Text = '绑定姿势 · 游戏内光照会变化'
        $Stats.Text = $script:modelStats
        $IconStrip.Visibility = $script:portraitVisibility
        $SwapPreview.Content = '查看手臂'
    }
})
function Select-Blend([string]$path) {
    if ((Test-Path -LiteralPath $path -PathType Leaf) -and [IO.Path]::GetExtension($path) -eq '.blend') {
        $Blend.Text = [IO.Path]::GetFileName($path)
        $Blend.ToolTip = $path
        $Blend.Foreground = $window.Foreground
        $Status.ToolTip = $null
        $Status.Text = '已选择模型，可以开始生成。'
        Reset-Preview
        $Progress.Value = 0
        $RunButton.IsEnabled = $true
    }
}
function Open-BlendPicker {
    $dialog = New-Object Microsoft.Win32.OpenFileDialog
    $dialog.Filter = 'BP Character Studio (*.blend)|*.blend'
    if ($Blend.ToolTip -and (Test-Path -LiteralPath $Blend.ToolTip)) {
        $dialog.InitialDirectory = Split-Path -LiteralPath $Blend.ToolTip
    }
    if ($dialog.ShowDialog($window)) { Select-Blend $dialog.FileName }
}
$Browse.Add_Click({ Open-BlendPicker })
$window.Add_Drop({
    if ($Browse.IsEnabled -and $_.Data.GetDataPresent([Windows.DataFormats]::FileDrop)) {
        Select-Blend ($_.Data.GetData([Windows.DataFormats]::FileDrop)[0])
    }
})
$BackButton.Add_Click({
    $OptionsScroll.ScrollToHome()
    [void]$Browse.Focus()
})
$OpenButton.Add_Click({
    [void][IO.Directory]::CreateDirectory($script:outDir)
    if (Test-Path -LiteralPath $script:outDir) { Start-Process explorer.exe -ArgumentList ('"' + $script:outDir + '"') }
})
$timer = New-Object Windows.Threading.DispatcherTimer
$timer.Interval = [TimeSpan]::FromMilliseconds(300)
function Toggle-Controls([bool]$enabled) {
    $RunButton.IsEnabled = $enabled -and [bool]$Blend.ToolTip
    $VoiceGain.IsEnabled = $enabled -and $Voice.SelectedIndex -ne 1
    $Arms.IsEnabled = $enabled
    $Icons.IsEnabled = $enabled -and $CharacterNumber.SelectedIndex -eq 0
    $Actions.IsEnabled = $FriendlyFire.IsEnabled = $VoiceGain.IsEnabled -and $Icons.IsEnabled
    foreach ($control in $Browse,$FastDLButton,$Voice,$Survivor,$Quality,$Shading,$CharacterName,$CharacterNumber,$UseEnglishName,$EnglishName,$ClothFit,$PathsButton) { $control.IsEnabled = $enabled }
}
function Show-Result([string]$path) {
    $script:outDir = $path
    $report = Get-Content -LiteralPath "$path\report.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    function Load-Image([string]$name) {
        $pic = New-Object Windows.Media.Imaging.BitmapImage
        $pic.BeginInit()
        $pic.CacheOption = 'OnLoad'
        $pic.UriSource = [Uri](Join-Path $path $name)
        $pic.EndInit()
        $pic.Freeze()
        return $pic
    }
    Reset-Preview
    $script:fullPic = Load-Image 'preview.png'
    $Portrait.Source = $script:fullPic
    if ($report.pose_checks -and [IO.File]::Exists((Join-Path $path 'poses.png'))) {
        $script:poseReport = $report
        $script:poseImage = Load-Image 'poses.png'
        $PoseButton.IsEnabled = $true
    }
    if ($report.model.arms) {
        $script:handsPic = Load-Image 'arms.png'
        $script:armsStats = '双臂 {0:N0} 面    顶点 {1:N0}    预览 {2} × {3}' -f $report.model.arms.triangles,$report.model.arms.vertices,$script:handsPic.PixelWidth,$script:handsPic.PixelHeight
        $SwapPreview.Visibility = 'Visible'
    }
    if ($report.model.portraits.hud) {
        $HudPic.Source = Load-Image 'hud.png'
        $LobbyPic.Source = Load-Image 'lobby.png'
        $IncapPic.Source = Load-Image 'incap.png'
        $IconStrip.Visibility = 'Visible'
    } else { $IconStrip.Visibility = 'Collapsed' }
    $ImportNote.Visibility = 'Collapsed'
    $ResultView.Visibility = 'Visible'
    $ZoomButton.IsEnabled = $true
    $Portrait.Cursor = 'Hand'
    $Stats.Text = '近景 {0:N0} 面    描边 {1:N0} 面    贴图 {2}    {3:N1} MiB' -f $report.triangles[0],[int]$report.outline_triangles,$report.texture,($report.model.vpk_bytes / 1MB)
    $script:modelStats = $Stats.Text
    $script:portraitVisibility = $IconStrip.Visibility
    $Progress.Value=100
    $Status.ToolTip = $null
    $filename = if ($report.filename) { $report.filename } else { "BP-$($report.role).vpk" }
    $Status.Text = "已生成 $filename"
    if ($report.audio.actions) { $Status.Text += " · 含动作语音，替换 $($report.audio.files) 条，静音 $($report.audio.muted) 条" }
    elseif ($report.audio) { $Status.Text += "，已合并语音 +$($report.audio.gain_db) dB，替换 $($report.audio.files) 条，保留 $(@($report.audio.kept_original).Count) 条" }
    if ($report.compact_mesh) { $Status.Text += " · 第三人称已减面，保留 $($report.texture)" }
    elseif ($report.requested_quality) { $Status.Text += "。顶点超限，已切换为轻量模式" }
    if ($report.audio_error) { $Status.Text += "。仅模型，语音失败，$($report.audio_error)" }
    if ($report.audio.action_warning) { $Status.Text = "已生成 $filename。$($report.audio.action_warning)" }
    if ($report.number) {
        $Status.Text = "已生成 $filename · 两端安装后输入 !bp $($report.number)"
        if ($report.hands_part) { $Status.Text += " · 含独立手臂组件" }
        if ($report.hands_error) { $Status.Text += " · 手臂未生成，$($report.hands_error)" }
        if ($report.audio_error) { $Status.Text += "。仅模型，语音失败，$($report.audio_error)" }
        elseif ($report.audio.action_warning) { $Status.Text += "。$($report.audio.action_warning)" }
    } elseif ($report.server) { $Status.Text += "。专服包在 server 目录，文件名为 $([IO.Path]::GetFileName($report.server.path))" }
    if ($report.server_error) { $Status.Text = "已保留 $filename。专服包生成失败，$($report.server_error)" }
    $Status.ToolTip=$Status.Text
    $OptionsScroll.ScrollToEnd()
}
$timer.Add_Tick({
    try {
        while ($script:line.IsCompleted) {
            $msg = $script:line.GetAwaiter().GetResult()
            if ($null -eq $msg) { break }
            if ($msg -match '^(\d+)%\s+(.+)$') {
                $Progress.Value = [int]$Matches[1]
                $Status.Text = $Matches[2]
                if ($Progress.Value -eq 100) { $script:result = $Matches[2] }
            }
            $script:line = $script:task.StandardOutput.ReadLineAsync()
        }
        if (!$script:task.HasExited -or !$script:line.IsCompleted) { return }
        $timer.Stop()
        $errorText = $script:errors.GetAwaiter().GetResult()
        if ($script:result) { Show-Result $script:result }
        else { $Hint.Text = '生成失败'; $ImportNote.Text = '将鼠标移至错误提示查看详情'; $Status.Text = "生成失败。$errorText"; $Status.ToolTip = $errorText }
        $script:task.Dispose()
        Toggle-Controls $true
    } catch {
        $timer.Stop()
        $Hint.Text = '无法显示结果，请检查输出目录'
        $Status.Text = $_.Exception.Message
        Toggle-Controls $true
    }
})
function Start-StudioBuild {
    try {
        if (!$env:BP_BLENDER -or !$env:L4D2_ROOT -or ![IO.File]::Exists((Get-StudioPython $env:BP_BLENDER))) {
            throw '请先在路径设置中选择 Blender 4.4 和求生之路 2。'
        }
        $role = @($roles.Keys)[$Survivor.SelectedIndex]
        $preset = @('low','balanced','high')[$Quality.SelectedIndex]
        $sound = $voices[$Voice.SelectedIndex]
        $displayName = ($CharacterName.Text.Trim() -replace '\s+',' ')
        if ($CharacterNumber.SelectedIndex -gt 0 -and !$displayName) { throw '请先填写独立角色的名字。' }
        if ($displayName -and ($displayName -notmatch '^[\p{L}\p{N}_ .·-]+$' -or $displayName -match '^\d+$')) {
            throw '角色名可用中英文、数字、空格和 _ . · -，不能全为数字。'
        }
        $englishNameValue = ''
        $encoding = [Text.Encoding]::Default
        if (!$UseEnglishName.IsChecked -and $encoding.GetString($encoding.GetBytes($displayName)) -cne $displayName) {
            $UseEnglishName.IsChecked = $true
            [void]$EnglishName.Focus()
            throw '本机无法读取这个中文文件名。请填写文件英文名，例如 QingLan。游戏里的角色名会保留。'
        }
        if ($UseEnglishName.IsChecked) {
            $englishNameValue = $EnglishName.Text.Trim()
            if ($englishNameValue -cnotmatch '^[A-Za-z0-9_-]{1,24}$' -or $englishNameValue -cnotmatch '[A-Za-z]') {
                [void]$EnglishName.Focus()
                throw '请填写文件英文名，例如 QingLan。可带数字、下划线和短横线，最长 24 位。'
            }
        }
        $script:result = $null
        $arg = '-u "'+$PSScriptRoot+'\src\build.py"'
        $arg += ' "'+$Blend.ToolTip+'" --quality '+$preset
        $arg += ' --style ' + @('toon','base')[$Shading.SelectedIndex]
        if ($displayName) { $arg += ' --name="' + $displayName + '"' }
        if ($englishNameValue) { $arg += ' --english-name=' + $englishNameValue }
        if ($CharacterNumber.SelectedIndex -gt 0) { $arg += ' --number ' + $CharacterNumber.SelectedIndex }
        if (!$ClothFit.IsChecked) { $arg += ' --no-clothing-fit' }
        if (!$Arms.IsChecked) { $arg += ' --no-arms' }
        if (!$Icons.IsChecked) { $arg += ' --no-icons' }
        $arg += ' --voice-gain ' + @(0,8,12)[$VoiceGain.SelectedIndex]
        if (!$Actions.IsChecked) { $arg += ' --keep-original' }
        if ($FriendlyFire.IsChecked -and $sound -ne 'off') { $arg += ' --friendly-fire' }
        $arg += ' --role '+$role+' --voice '+$sound
        $p = New-Object Diagnostics.ProcessStartInfo
        $p.FileName = Get-StudioPython $env:BP_BLENDER
        $p.EnvironmentVariables['BP_STUDIO_GUI'] = '1'
        $p.EnvironmentVariables['PYTHONUTF8'] = '1'
        $p.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
        $p.EnvironmentVariables['PYTHONDONTWRITEBYTECODE'] = '1'
        $p.Arguments = $arg
        $p.WorkingDirectory = $PSScriptRoot
        $p.UseShellExecute = $false
        $p.CreateNoWindow = $true
        $p.RedirectStandardOutput = $true
        $p.RedirectStandardError = $true
        $p.StandardOutputEncoding = [Text.Encoding]::UTF8
        $p.StandardErrorEncoding = [Text.Encoding]::UTF8
        $script:task = [Diagnostics.Process]::Start($p)
        $script:line = $script:task.StandardOutput.ReadLineAsync()
        $script:errors = $script:task.StandardError.ReadToEndAsync()
        $Progress.Value = 0
        Reset-Preview
        $Status.ToolTip = $null
        $Status.Text = '准备导出…'
        $Hint.Text = '正在转换模型…'
        $ImportNote.Text = '正在生成 MOD，请留意窗口底部的进度。'
        Toggle-Controls $false
        $timer.Start()
    } catch { $Status.Text = $_.Exception.Message; Toggle-Controls $true }
}
$RunButton.Add_Click({ Start-StudioBuild })
if ($CheckUI) {
    [void](Show-StudioPaths -CheckOnly)
    if ($Survivor.Items.Count -ne 8 -or $Voice.Items.Count -ne 14 -or $Quality.SelectedIndex -ne 1 -or !$ClothFit.IsChecked -or !$Arms.IsChecked -or !$Icons.IsChecked -or $Shading.SelectedIndex -ne 0) { throw 'Invalid choices' }
    $window.Measure((New-Object Windows.Size $window.Width,$window.Height))
    $window.Arrange((New-Object Windows.Rect 0,0,$window.Width,$window.Height))
    Write-Output "UI OK $($voices[4]) $($Survivor.SelectedItem)"
    return
}
$window.MaxHeight=[Windows.SystemParameters]::WorkArea.Height
[void]$window.ShowDialog()

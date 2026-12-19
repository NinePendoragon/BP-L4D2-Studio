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
    $inline = $compact -and $window.ActualWidth -ge 1020
    $QueuePanel.Width = if ($window.ActualWidth -lt 990) { 215 } else { 258 }
    $dock = if ($inline) { [Windows.Controls.Dock]::Left } else { [Windows.Controls.Dock]::Top }
    foreach ($field in $Survivor,$Quality,$Shading,$Voice,$VoiceGain) {
        [Windows.Controls.DockPanel]::SetDock($field.Parent.Children[0], $dock)
    }
    $Form.Margin = if ($compact) { '12,4' } else { '14,12' }
    foreach ($card in $ImportArea,$ModelSection,$VoiceSection,$Results) {
        $card.Padding = if ($compact -or ($UseEnglishName.IsChecked -and $window.ActualHeight -lt 730)) { '14,3' } else { '16,10' }
    }
    $Portrait.Height = [Math]::Max(180, $window.ActualHeight - 341)
}
$window.Add_SizeChanged({ Update-StudioLayout })
$CharacterNumber.Add_SelectionChanged({
    $custom = $CharacterNumber.SelectedIndex -gt 0
    $NameLabel.Content = if ($custom) { '角色名（必填）' } else { '角色名（选填）' }
    $RoleLabel.Content = if ($custom) { '动作骨架' } else { '替换幸存者 / 骨架' }
    if ($custom -and !$script:stockOptions) {
        $script:stockOptions = @($Arms.IsChecked,$Icons.IsChecked,$Actions.IsChecked,$FriendlyFire.IsChecked)
        $Arms.IsChecked = $true
        $Icons.IsChecked = $FriendlyFire.IsChecked = $false
        $Actions.IsChecked = $true
        $Actions.Content = '动作语音随所选音色启用'
        $Actions.ToolTip = '联机选角会过滤所选角色的原版人声，保留 BP 语音和游戏音效。'
        $Arms.Content = '第一人称手臂和状态头像'
        $Arms.ToolTip = '每个角色单独精简第一人称手臂，生成 2048 专用贴图。请将配套 ZIP 放在编号 VPK 旁。'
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
    foreach ($button in $FindBlender,$FindGame,$FindPaks,$FindStudio,$FindUmodel,$SavePaths,$CancelPaths) {
        $button.Style = $window.FindResource([Windows.Controls.Button])
        $button.Height = 36
        $button.Width = 90
        $button.Margin = '8,0,0,0'
    }
    $BlenderPath.Text = $env:BP_BLENDER
    $GamePath.Text = $env:L4D2_ROOT
    $PaksPath.Text = $env:BP_PAK_DIR
    $StudioPath.Text = $env:BP_STUDIO_HOME
    $UmodelPath.Text = $env:BP_UMODEL
    $FindStudio.Add_Click({ Select-StudioFolder $StudioPath })
    $FindUmodel.Add_Click({
        $picker = New-Object Microsoft.Win32.OpenFileDialog
        $picker.Filter = 'UModel|umodel_64.exe;umodel.exe|EXE|*.exe'
        if ($picker.ShowDialog($panel)) { $UmodelPath.Text = $picker.FileName }
    })
    $FindBlender.Add_Click({
        $picker = New-Object Microsoft.Win32.OpenFileDialog
        $picker.Filter = 'Blender 4.4|blender.exe'
        if ($picker.ShowDialog($panel)) { $BlenderPath.Text = $picker.FileName }
    })
    $FindGame.Add_Click({ Select-StudioFolder $GamePath })
    $FindPaks.Add_Click({ Select-StudioFolder $PaksPath })
    $SavePaths.Add_Click({
        try {
            Save-StudioPaths $BlenderPath.Text $GamePath.Text $PaksPath.Text $StudioPath.Text $UmodelPath.Text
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

$script:hasBareHands = Test-Path -LiteralPath (Join-Path $PSScriptRoot 'output/BP-BareHands.vpk') -PathType Leaf
function Update-QualityNote {
    if ($script:hasBareHands) {
        $Arms.Content = if ($CharacterNumber.SelectedIndex -gt 0) { '共用裸手和状态头像' } else { '附带全员共用裸手包' }
        $Arms.ToolTip = '八名幸存者固定使用同一套裸手。联机整合包已包含手模，单独替换时只安装一次 Shared 目录下的 VPK。'
    }
    $note = @('1024 贴图，近景最多约 2.2 万面。','2048 贴图，保留近景和面部细节。','4096 贴图，服饰更细致，显存占用更高。')[$Quality.SelectedIndex]
    if ($script:hasBareHands -and $Arms.IsChecked) {
        $note = @('1024','2048','4096')[$Quality.SelectedIndex] + ' 角色贴图，全员共用 1024 裸手。'
    } elseif ($CharacterNumber.SelectedIndex -gt 0 -and $Arms.IsChecked) {
        $note = @('1024','2048','4096')[$Quality.SelectedIndex] + ' 角色贴图，联机手臂独立精简。'
    } elseif ($Quality.SelectedIndex -eq 2 -and $Arms.IsChecked) {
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
    $ImportNote.Visibility = 'Visible'
    $ImportNote.Text = '生成后可查看角色全身、第一人称手臂和姿势检查。'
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
. (Join-Path $PSScriptRoot 'queue.ps1')
function Select-Blend([string]$path) { Add-StudioFiles @($path) }
$Browse.Add_Click({
    $dialog = New-Object Microsoft.Win32.OpenFileDialog
    $dialog.Title = '选择一个或多个蓝色协议存档'
    $dialog.Multiselect = $true
    $dialog.Filter = '角色存档和模型|*.json;*.blend|蓝色协议存档|*.json|Blender 模型|*.blend'
    if ($Blend.ToolTip -and (Test-Path -LiteralPath $Blend.ToolTip)) {
        $dialog.InitialDirectory = Split-Path -LiteralPath $Blend.ToolTip
    } elseif ($env:BP_PAK_DIR) {
        $state = [IO.Path]::GetFullPath((Join-Path $env:BP_PAK_DIR '..\..\..\data\state'))
        if ([IO.Directory]::Exists($state)) { $dialog.InitialDirectory = $state }
    }
    if ($dialog.ShowDialog($window)) { Add-StudioFiles $dialog.FileNames }
})
$window.Add_PreviewDrop({
    if ($Browse.IsEnabled -and $_.Data.GetDataPresent([Windows.DataFormats]::FileDrop)) {
        $_.Handled = $true
        Add-StudioFiles ($_.Data.GetData([Windows.DataFormats]::FileDrop))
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
    $script:busy = !$enabled
    $StopAfter.Visibility = if (!$enabled -and $script:batch.Count -gt 1) { 'Visible' } else { 'Collapsed' }
    $Queue.IsEnabled = $enabled
    Update-Queue
    $VoiceGain.IsEnabled = $enabled -and $Voice.SelectedIndex -ne 1
    $Arms.IsEnabled = $enabled
    $Icons.IsEnabled = $enabled -and $CharacterNumber.SelectedIndex -eq 0
    $Actions.IsEnabled = $FriendlyFire.IsEnabled = $VoiceGain.IsEnabled -and $Icons.IsEnabled
    foreach ($control in $ReuseBuild,$Browse,$FastDLButton,$Voice,$Survivor,$Quality,$Shading,$CharacterName,$CharacterNumber,$UseEnglishName,$EnglishName,$ClothFit,$PathsButton) { $control.IsEnabled = $enabled }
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
        if ($report.model.arms.compact) {
            $script:armsStats = '联机手臂 {0:N0} 面    顶点 {1:N0}    贴图 2048' -f $report.model.arms.triangles,$report.model.arms.vertices
        }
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
    if ($report.audio.actions) { $Status.Text += " · 动作语音 +$($report.audio.gain_db) dB，替换 $($report.audio.files) 条，静音 $($report.audio.muted) 条" }
    elseif ($report.audio) { $Status.Text += "，已合并语音 +$($report.audio.gain_db) dB，替换 $($report.audio.files) 条，保留 $(@($report.audio.kept_original).Count) 条" }
    if ($report.compact_mesh) { $Status.Text += " · 第三人称已减面，保留 $($report.texture)" }
    elseif ($report.requested_quality) { $Status.Text += "。顶点超限，已切换为轻量模式" }
    if ($report.audio_error) { $Status.Text += "。仅模型，语音失败，$($report.audio_error)" }
    if ($report.audio.action_warning) { $Status.Text = "已生成 $filename。$($report.audio.action_warning)" }
    if ($report.number) {
        $Status.Text = "已生成 $filename · 两端安装后输入 !bp $($report.number)"
        if ($report.shared_hands -and $report.hands_part) { $Status.Text += ' · 分发时共用裸手' }
        elseif ($report.hands_part -and $report.model.arms.compact) { $Status.Text += " · 轻量手臂" }
        elseif ($report.hands_part) { $Status.Text += " · 含独立手臂组件" }
        if ($report.audio.integrated) { $Status.Text += " · 语音 +$($report.audio.gain_db) dB" }
        if ($report.hands_error) { $Status.Text += " · 手臂未生成，$($report.hands_error)" }
        if ($report.audio_error) { $Status.Text += "。仅模型，语音失败，$($report.audio_error)" }
        elseif ($report.audio.action_warning) { $Status.Text += "。$($report.audio.action_warning)" }
    } elseif ($report.server) { $Status.Text += "。专服包在 server 目录，文件名为 $([IO.Path]::GetFileName($report.server.path))" }
    if (!$report.number -and $report.shared_hands) { $Status.Text += ' · Shared 中的全员裸手只安装一次' }
    if ($report.server_error) { $Status.Text = "已保留 $filename。专服包生成失败，$($report.server_error)" }
    if ($null -ne $report.seconds) {
        $parts = @{body='三档模型'; visual='外观和预览'; voice='语音'; rigs='动作'; result='完整成品'}
        $hits = @($report.reused | Where-Object { $_ } | ForEach-Object { $parts[$_] })
        $Hint.Text = if ($hits.Count) { '复用' + ($hits -join '、') } else { '重新制作' }
        $Hint.Text += (' · {0:N1} 秒' -f $report.seconds)
    }
    $Status.ToolTip=$Status.Text
    $OptionsScroll.ScrollToEnd()
}
function Get-ExportArguments($row, [switch]$Silent) {
    $opt = $row.Opt
    $role = @($roles.Keys)[$opt.Survivor]
    $preset = @('low','balanced','high')[$opt.Quality]
    $sound = if ($Silent) { 'off' } else { $voices[$opt.Voice] }
    $displayName = ($opt.CharacterName.Trim() -replace '\s+',' ')
    if ($opt.CharacterNumber -gt 0 -and !$displayName) { throw '请先填写独立角色的名字。' }
    if ($displayName -and ($displayName.Length -gt 24 -or $displayName -notmatch '^[\p{L}\p{N}_ .·-]+$' -or $displayName -match '^\d+$')) {
        throw '角色名限 24 字，可用中英文、数字、空格和 _ . · -，不能全为数字。'
    }
    $englishNameValue = ''
    $encoding = [Text.Encoding]::Default
    if (!$opt.UseEnglishName -and $encoding.GetString($encoding.GetBytes($displayName)) -cne $displayName) {
        $row.Opt.UseEnglishName = $true
        throw '本机无法读取这个中文文件名。请填写文件英文名，例如 QingLan。游戏里的角色名会保留。'
    }
    if ($opt.UseEnglishName) {
        $englishNameValue = $opt.EnglishName.Trim()
        if ($englishNameValue -cnotmatch '^[A-Za-z0-9_-]{1,24}$' -or $englishNameValue -cnotmatch '[A-Za-z]') {
            throw '请填写文件英文名，例如 QingLan。可带数字、下划线和短横线，最长 24 位。'
        }
    }
    $arg = '"'+$PSScriptRoot+'\src\build.py"'
    $arg += ' "'+$row.Path+'" --quality '+$preset
    if ($row.Slot) { $arg += ' --character ' + $row.Slot + ' --save-sha256 ' + $row.Digest }
    $arg += ' --style ' + @('toon','base')[$opt.Shading]
    if ($displayName) { $arg += ' --name="' + $displayName + '"' }
    if ($englishNameValue) { $arg += ' --english-name=' + $englishNameValue }
    if ($opt.CharacterNumber -gt 0) { $arg += ' --number ' + $opt.CharacterNumber }
    if (!$opt.ClothFit) { $arg += ' --no-clothing-fit' }
    if (!$opt.Arms) { $arg += ' --no-arms' }
    if (!$opt.Icons) { $arg += ' --no-icons' }
    $arg += ' --voice-gain ' + @(0,8,12)[$opt.VoiceGain]
    if (!$opt.Actions) { $arg += ' --keep-original' }
    if ($opt.FriendlyFire -and $sound -ne 'off') { $arg += ' --friendly-fire' }
    $arg += ' --role '+$role+' --voice '+$sound
    if (!$ReuseBuild.IsChecked) { $arg += ' --rebuild' }
    return $arg
}

function New-DeliveryPlan($cards) {
    if ($cards.Count -gt 32) { throw '一份专服分发包最多支持 32 个角色。' }
    $used = @{}
    foreach ($card in $cards) {
        $n = $card.Tag.Opt.CharacterNumber
        if (!$n) { continue }
        if ($used[$n]) { throw "独立编号 $n 重复，请为「$($card.Tag.Title.Text)」选择其他编号。" }
        $used[$n] = $true
    }
    $next = 1
    $rows = foreach ($card in $cards) {
        $opt = $card.Tag.Opt.Clone()
        if (!$opt.CharacterNumber) {
            while ($used[$next]) { $next++ }
            $opt.CharacterNumber = $next
            $next++
            $opt.Stock = @($opt.Arms,$opt.Icons,$opt.Actions,$opt.FriendlyFire)
            $opt.Icons = $opt.FriendlyFire = $false
            $opt.Actions = $true
            if (!$card.Tag.RoleEdited) { $opt.Survivor = 0 }
        }
        $role = @($roles.Keys)[$opt.Survivor]
        [pscustomobject]@{
            Name=('BP{0:00}    {1}    ·    {2}    ·    {3}' -f $opt.CharacterNumber,$opt.CharacterName,$role,@(1024,2048,4096)[$opt.Quality])
            FullName=$card.Tag.Path
            Card=$card
            Opt=$opt
        }
    }
    return @{Rows=@($rows)}
}

function Complete-Delivery([string]$message) {
    $timer.Stop()
    if ($script:task) { $script:task.Dispose(); $script:task=$null }
    $script:packing = $false
    $script:delivery = $null
    Toggle-Controls $true
    Show-Card $script:batch[-1]
    $Status.Text = $Status.ToolTip = $message
}

function Start-Delivery {
    $files = foreach ($card in $script:batch) {
        $row = $card.Tag
        if ($row.Status -ne '已生成') {
            throw "「$($row.Title.Text)」$($row.Status)，请点选检查。已成功的角色文件保留。"
        }
        $info = Get-Content -LiteralPath "$($row.Result)\report.json" -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($info.number -ne $row.Opt.CharacterNumber -or !$info.filename -or !$info.rigs_part -or
            ($row.Opt.Arms -and !$info.hands_part)) { throw "「$($row.Title.Text)」的独立角色组件不完整。" }
        foreach ($name in $info.filename,$info.rigs_part,$info.hands_part) {
            if ($name -and (![IO.File]::Exists("$($row.Result)\$name") -or [IO.Path]::GetFileName($name) -cne $name)) {
                throw "找不到组件 $name，请重新导出。"
            }
        }
        '"'+$row.Result+'\'+$info.filename+'"'
    }
    $script:packing = $true
    $Hint.Text = '专服分发'
    $ImportNote.Text = '角色已导出，正在检查动作组件和分发文件。'
    $StopAfter.Visibility = 'Collapsed'
    $Status.Text = '正在合并所有角色，生成专服分发包…'
    $Progress.Value = 95
    $script:result = $null
    Start-QueueWorker ($script:delivery.Command+' '+($files -join ' '))
}

function Start-QueueWorker([string]$command) {
    $script:task = New-StudioWorker $command
    $script:line = $script:task.StandardOutput.ReadLineAsync()
    $script:errors = $script:task.StandardError.ReadToEndAsync()
    $timer.Start()
}

function Finish-Delivery([string]$errorText) {
    if ($script:task.ExitCode -ne 0 -or !$script:result) { throw "打包失败。$errorText" }
    $manifest = Get-Content -LiteralPath "$script:result\manifest.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($manifest.roles.Count -ne $script:batch.Count) { throw '分发包人数与队列不符。' }
    $script:serverDir = $script:result
    $RevealServer.ToolTip = $script:serverDir
    $RevealServer.Visibility = 'Visible'
    $note = if ($manifest.mode -eq 'sync') { '请保管 BP 目录，仅向玩家发送 BP-Players.zip。' } else { '请按部署步骤.txt 上传。' }
    Complete-Delivery "已生成 $($manifest.roles.Count) 人专服包。$note"
    $Progress.Value = 100
}

function Finish-Card([string]$statusText, [string]$message) {
    $card = $script:batch[$script:cursor]
    $card.Tag.Status = $statusText
    $card.Tag.Message = $message
    Update-Card $card
    if ($script:task) { $script:task.Dispose(); $script:task = $null }
    $script:cursor++
}

function Start-NextCard {
    while ($script:cursor -lt $script:batch.Count) {
        $card = $script:batch[$script:cursor]
        $StopAfter.IsEnabled = $script:cursor + 1 -lt $script:batch.Count
        $script:prefix = "[$($script:cursor+1)/$($script:batch.Count)] $($card.Tag.Title.Text)  ·  "
        $script:result = $null
        $card.Tag.Result = ''
        $card.Tag.Message = ''
        $card.Tag.Status = '生成中'
        Update-Card $card
        $Queue.SelectedItem = $card
        $Queue.ScrollIntoView($card)
        Reset-Preview
        Toggle-Controls $false
        $Progress.Value = $script:buildShare * $script:cursor / $script:batch.Count
        $Status.ToolTip = $null
        $Status.Text = $script:prefix + '准备导出…'
        $Hint.Text = '正在生成'
        $ImportNote.Text = '生成完成后，点击左侧角色查看对应结果。'
        try {
            Start-QueueWorker $card.Tag.Command
            return
        } catch { Finish-Card '失败' $_.Exception.Message }
    }
    if ($script:delivery) {
        try { Start-Delivery } catch { Complete-Delivery "未生成专服包。$($_.Exception.Message)" }
        return
    }
    $timer.Stop()
    Toggle-Controls $true
    Show-Card $script:batch[-1]
    if ($script:batch.Count -gt 1) {
        $failed = @($script:batch | Where-Object { $_.Tag.Status -eq '失败' }).Count
        $warnings = @($script:batch | Where-Object { $_.Tag.Status -eq '有提示' }).Count
        $Progress.Value = 100
        $Status.Text = "已生成 $($script:batch.Count-$failed) 个，其中 $warnings 个有提示，失败 $failed 个。点选角色查看详情。"
        $Status.ToolTip = $Status.Text
    }
}
$timer.Add_Tick({
    try {
        while ($script:line.IsCompleted) {
            $msg = $script:line.GetAwaiter().GetResult()
            if ($null -eq $msg) { break }
            if ($script:packing) {
                if ($msg -match '^OK (.+)$') { $script:result = $Matches[1] }
                elseif ($msg) { $Status.Text = '专服分发  ·  ' + $msg }
            } elseif ($msg -match '^(\d+)%\s+(.+)$') {
                $value = $script:buildShare * ($script:cursor + [int]$Matches[1]/100) / $script:batch.Count
                $Progress.Value = [Math]::Max($Progress.Value, $value)
                $Status.Text = $script:prefix + $Matches[2]
                if ([int]$Matches[1] -eq 100) { $script:result = $Matches[2] }
            }
            $script:line = $script:task.StandardOutput.ReadLineAsync()
        }
        if (!$script:task.HasExited -or !$script:line.IsCompleted) { return }
        $errorText = $script:errors.GetAwaiter().GetResult()
        if ($script:packing) { Finish-Delivery $errorText; return }
        if (!$script:result -or $script:task.ExitCode -notin 0,2) {
            Finish-Card '失败' ("生成失败。$errorText".Trim())
        } else {
            $script:batch[$script:cursor].Tag.Result = $script:result
            $outcome = if ($script:task.ExitCode -eq 2) { '有提示' } else { '已生成' }
            Finish-Card $outcome $script:result
        }
    } catch {
        if ($script:packing) { Complete-Delivery "未生成专服包。$($_.Exception.Message)"; return }
        Finish-Card '失败' $_.Exception.Message
    }
    Start-NextCard
})
function Start-StudioBuild([switch]$Server) {
    if ($script:busy) { return }
    Save-Card
    $script:batch = @($Queue.Items | Where-Object { $_.Tag.Check.IsChecked })
    if (!$script:batch.Count) { return }
    if (!$env:L4D2_ROOT -or !$env:BP_BLENDER) { $Status.Text = '请先设置 Blender 和求生之路 2 路径。'; return }
    $script:delivery = $null
    $script:buildShare = 100
    if ($Server) {
        try { $plan = New-DeliveryPlan $script:batch }
        catch { $Status.Text = $Status.ToolTip = $_.Exception.Message; return }
    }
    for ($i=0; $i -lt $script:batch.Count; $i++) {
        $card = $script:batch[$i]
        try {
            $row = $card.Tag.Clone()
            if ($Server) { $row.Opt = $plan.Rows[$i].Opt }
            $card.Tag.Command = Get-ExportArguments $row
        } catch {
            $Queue.SelectedItem = $card
            $Queue.ScrollIntoView($card)
            $OptionsScroll.ScrollToHome()
            if ($row.Opt.UseEnglishName) {
                $UseEnglishName.IsChecked = $true
                [void]$EnglishName.Focus()
            } else { [void]$CharacterName.Focus() }
            $Status.Text = $Status.ToolTip = "$($card.Tag.Label)  $($_.Exception.Message)"
            return
        }
    }
    if ($Server) {
        Show-FastDL -Plan $plan
        if (!$plan.Command) { return }
        $script:delivery = $plan
        $script:buildShare = 95
        $script:serverDir = $null
        $RevealServer.Visibility = 'Collapsed'
        foreach ($entry in $plan.Rows) {
            $row = $entry.Card.Tag
            if (!$row.Opt.CharacterNumber) {
                $row.Result = $row.Message = ''
                $row.Status = '待生成'
            }
            $row.Opt = $entry.Opt
            if (!$plan.Audio) {
                $row.Command = Get-ExportArguments $row -Silent
            }
        }
    }
    Toggle-Controls $false
    if ($Server) { Show-Card $script:activeCard }
    $StopAfter.Content = '停止排队'
    foreach ($card in $script:batch) {
        $card.Tag.PreviousStatus = $card.Tag.Status
        $card.Tag.Status = '排队中'
        Update-Card $card
    }
    $script:cursor = 0
    Start-NextCard
}
$RunButton.Add_Click({ Start-StudioBuild })
$ServerButton.Add_Click({ Start-StudioBuild -Server })
$RevealServer.Add_Click({
    if ([IO.Directory]::Exists($script:serverDir)) { Start-Process explorer.exe -ArgumentList ('"'+$script:serverDir+'"') }
    else { $Status.Text='分发包目录已移动或删除。' }
})
$StopAfter.Add_Click({
    $script:delivery = $null
    for ($i=$script:cursor+1; $i -lt $script:batch.Count; $i++) {
        $pending = $script:batch[$i]
        $pending.Tag.Status = $pending.Tag.PreviousStatus
        Update-Card $pending
    }
    $script:batch = @($script:batch[0..$script:cursor])
    $StopAfter.IsEnabled = $false
    $StopAfter.Content = '当前完成后停止'
    $script:prefix = "$($script:activeCard.Tag.Title.Text)  ·  "
})
$window.Add_Closing({
    if ($script:busy) {
        $_.Cancel = $true
        if ($script:packing) { $Status.Text='专服分发包正在生成，请完成后关闭。'; return }
        $Status.Text = '当前角色正在生成，请等它完成后关闭。'
        if ($StopAfter.IsEnabled -and $StopAfter.IsVisible) { $Status.Text += '可用「停止排队」跳过后续角色。' }
    }
})
if ($CheckUI) {
    [void](Show-StudioPaths -CheckOnly)
    if ($VoiceGain.SelectedIndex -ne 2 -or $Survivor.Items.Count -ne 8 -or $Voice.Items.Count -ne 14 -or $Quality.SelectedIndex -ne 1 -or !$ClothFit.IsChecked -or !$Arms.IsChecked -or !$Icons.IsChecked -or $Shading.SelectedIndex -ne 0) { throw 'Invalid choices' }
    $window.Measure((New-Object Windows.Size $window.Width,$window.Height))
    $window.Arrange((New-Object Windows.Rect 0,0,$window.Width,$window.Height))
    Write-Output "UI OK $($voices[4]) $($Survivor.SelectedItem)"
    return
}
$window.MaxHeight=[Windows.SystemParameters]::WorkArea.Height
[void]$window.ShowDialog()

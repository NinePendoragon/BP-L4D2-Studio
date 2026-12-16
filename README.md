# BP L4D2 Studio

**L4D2 MOD 工坊（BP L4D2 Studio）是《蓝色协议》Blender 角色导出器 [BP Character Studio](https://github.com/NinePendoragon/BP-Character-Studio) 的可选插件。**

请先用 BP Character Studio 将角色导出为完整的 `.blend` 文件。工坊会把这个文件转换为《求生之路 2》幸存者 MOD，将角色模型、第一人称手臂、头像及可选语音打包为一个 VPK。

**[下载 BP Character Studio 导出器](https://github.com/NinePendoragon/BP-Character-Studio/releases)** · [独立版 1.0 RC4](https://github.com/NinePendoragon/BP-L4D2-Studio/releases/tag/v1.0.0-rc.4) · [试用指南](TRIAL.md) · [测试方法](docs/testing.md)

## 在导出器中启用工坊（推荐）

支持插件的 BP Character Studio 已随包提供工坊，默认未启用，无需单独下载。

1. 打开导出器右上角的「插件」，勾选「L4D2 MOD 工坊」，点击「应用选择」。
2. 导出角色后，在「导出结果」中选中对应的 `.blend`，点击「发送到 L4D2 MOD 工坊」。
3. 首次使用时，打开工坊右上角的「路径设置」，选择 Blender 4.4 和《求生之路 2》根目录。

如果已安装旧版工坊，请先关闭工坊窗口，再到导出器的「插件」中点击「检查插件更新」。

![L4D2 MOD 工坊主界面](docs/studio.png)

## 已有导出的模型（独立版）

独立版同样依赖 BP Character Studio 导出的完整 `.blend`，需要保留 `Character` 网格、骨架、控制数据、打包贴图和 `bp_appearance`。已有该文件时，转换期间无需运行导出器。

完整解压 RC4 试用包，双击 `BP-L4D2-Studio.exe`，在「路径设置」中选择 Blender 和游戏根目录，然后将模型拖入工坊。只做模型时可以留空语音资源路径。

## 生成和安装 MOD

两种启动方式都需要 Windows 64 位、Blender 4.4、《求生之路 2》和 Steam 工具库中的 Left 4 Dead 2 Authoring Tools。

1. 选择要替换的幸存者。首次建议用「精细 · 2048」「三渲二 · 色板烘焙」和「仅生成模型包」。
2. 点击「生成 MOD」。完成后，工坊会自动滚到「生成结果」，可查看全身、手臂和姿势检查。点击「返回设置」可继续调整，每次生成的文件都会单独保存。
3. 点击「打开输出目录」找到 VPK。退出游戏，移走同一角色的旧替换包，再把生成的 VPK 放入 `left4dead2/addons`。进入游戏后在附加内容里启用。移走该 VPK 即可撤销。

## Windows 启动方式

RC4 的 `BP-L4D2-Studio.exe` 直接在应用进程中运行 WPF 界面。请将旧快捷方式改为指向这个应用程序。旧的 `.cmd` 入口会转交给它，批处理启动时仍可能闪一下控制台。RC1 试用包只有批处理入口。

从源码运行时，先在项目根目录执行 `launcher\build.cmd`，编译启动器。需要 Windows PowerShell 5.1 和 64 位 .NET Framework 4.8。启动器源码在 `launcher/Studio.cs`，试用版程序未签名。命令行转换、语音组件安装和测试脚本仍在终端显示日志。

## 画质选择

| 选项 | 图集 | 适用情况 |
| --- | --- | --- |
| 轻量 | 1024 | 显存有限或同时替换多名角色 |
| 精细 | 2048 | 日常游玩，优先保留近景轮廓 |
| 超清 | 4096 | 近距离查看衣纹和面部，细化第一人称手指与手腕 |

- 精细和超清会给脸、眉眼和头发分配更多贴图空间。兼容模型的三渲二模式会保留近景头部描边和衣物明暗色板。日光调色仅适用于带对应材质节点的文件。
- 头、颈、躯干按同一比例适配。手脚对齐动作骨架。宽袖下缘与袖口分开处理，长裙和短装使用不同的调整方式。
- 超清档遇到角色顶点超限时只精简第三人称网格，保留 4096 图集和独立的第一人称手部源网格。精细档仍可回退到轻量。请以界面实际数值和 `report.json` 为准。
- 预览使用烘焙贴图。游戏会叠加现场光照，强光、暗处和极端动作的效果仍需实机检查。当前版本未实现实时布料与动态口型。

## 语音

语音可选，首次使用请按[指南](TRIAL.md)运行 `setup-voice.cmd` 并配置本机资源。启用完整替换会静音该角色未匹配的原版对白和警告，可能缺少部分队友提示。治疗、推击命中和随机职业大招语音依赖房主加载事件脚本。工具不加入背景音乐。

## 命令行

在界面保存路径后，也可以在项目目录运行以下命令。将示例文件名换成本地角色文件。

```bat
build.cmd "character.blend" --role Zoey --quality balanced --style toon --voice off
build.cmd "character.blend" --role Coach --quality high --voice auto --friendly-fire
build.cmd --help
```

## 许可和反馈

按 [GPL-3.0-only](LICENSE) 发布。改编来源见 [NOTICE.txt](NOTICE.txt)。这是独立的非官方工具，仓库和发布包不包含角色模型、游戏素材、语音、密钥或编译工具。请只处理你有权使用的资源。

反馈问题时请提供版本、替换目标、参数和复现动作。可附脱敏后的报告。请勿上传本机路径设置、存档、密钥或游戏文件。

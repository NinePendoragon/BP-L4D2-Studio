# BP L4D2 Studio

把 BP Character Studio 导出的角色转换为《求生之路 2》幸存者 MOD。在 Windows 上选择本地模型和替换目标，生成一个包含角色、手臂、头像及可选语音的 VPK。

**[下载 1.0 RC1 试用包](https://github.com/NinePendoragon/BP-L4D2-Studio/releases/tag/v1.0.0-rc.1)** · [安装与试用指南](TRIAL.md) · [测试方法](docs/testing.md)

![BP L4D2 Studio 主界面](docs/studio.png)

## 开始使用

1. 准备 Windows 64 位、Blender 4.4、《求生之路 2》和 Steam 工具库中的 Left 4 Dead 2 Authoring Tools。
2. 完整解压发布页的 trial.zip。双击 `BP-L4D2-Studio.cmd`，在「路径设置」里选择 Blender 和游戏根目录。只做模型时可以留空语音资源路径。
3. 拖入带有绑定数据和打包贴图的 `.blend`，选择八名幸存者中的一名。首次建议用「精细 · 2048」「三渲二 · 色板烘焙」和「仅生成模型包」。
4. 点击「生成 MOD」。完成后检查放大预览、手臂和姿势，再打开输出目录。每次生成都会单独保存，不会自动安装。
5. 退出游戏，移走同一角色的旧替换包，再把生成的 VPK 放入 `left4dead2/addons`。进入游戏后在附加内容里启用。移走该 VPK 即可撤销。

需要由 [BP Character Studio](https://github.com/NinePendoragon/BP-Character-Studio) 导出的完整角色文件，包含 Character、骨架、控制数据和 bp_appearance。转换时无需运行原导出器。

## 画质选择

| 选项 | 图集 | 适用情况 |
| --- | --- | --- |
| 轻量 | 1024 | 显存有限或同时替换多名角色 |
| 精细 | 2048 | 日常游玩，优先保留近景轮廓 |
| 超清 | 4096 | 近距离查看衣纹与面部细节 |

- 精细和超清会给脸、眉眼和头发分配更多贴图空间。兼容模型的三渲二模式会保留近景头部描边和衣物明暗色板。日光调色仅适用于带对应材质节点的文件。
- 头、颈、躯干按同一比例适配。手脚对齐动作骨架。宽袖下缘与袖口分开处理，长裙和短装使用不同的调整方式。
- 编译顶点超限时先保留贴图精度、简化网格，仍然超限才回退到轻量。请以界面实际数值和 `report.json` 为准。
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

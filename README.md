# BP L4D2 Studio · 求生之路 2 MOD 工坊

这是 [BP Character Studio](https://github.com/NinePendoragon/BP-Character-Studio) 的可选插件。RC34 支持从《蓝色协议》JSON 存档直接批量生成《求生之路 2》角色 VPK，也保留了完整 `.blend` 模型入口。

在工坊点「添加存档」或拖入多份存档。文件中的每个角色各占一行，可以分别设置名字、幸存者骨架、独立编号、精度和语音。勾选需要的行，点「生成所选」。Blender 4.4 在后台运行，临时模型自动清理。[查看批量导出步骤](TRIAL.md#打开工坊)

**RC34 存档批量导出**　[下载工坊](https://github.com/NinePendoragon/BP-L4D2-Studio/releases/download/v1.0.0-rc.34/BP-L4D2-Studio-1.0.0-rc.34-trial.zip) · [升级步骤](TRIAL.md#升级工坊) · [手臂、头像和动作组件](TRIAL.md#独立角色手臂试用)

重新导出角色后，近景描边会随环境光变暗，脸部轮廓也更细。混合房间试用按 BP 语音音量驱动下颌，部分角色的嘴部开合仍不明显。服主需要重新制作动作组件和分发包。工坊不含游戏、角色或语音资源。

独立角色按八个幸存者槽位生成动作组件。混合房间插件新增闲置接管、倒地和救起后的外观同步，并适配使用中间实体挂载身体的 Survivor Legs 脚本。希望保留其他角色 MOD 的手臂和头像时，请在生成独立角色前取消勾选相关选项。

**[BP Sync](TRIAL.md#专服自动分发)（试用）。** Linux 服主在「专服分发」填公网 IP，生成后照「部署步骤.txt」上传 BP。只把 **BP-Players.zip** 发给玩家。以后更新角色，在服主目录运行 `sh bp_reload` 并重启游戏服。

**收到 BP-Players.zip？** 完整解压，退出游戏，打开 BP-Sync.exe 选「同步并进入游戏」。进图发 `!bpsync` 开启，再发 `!bp` 选角。想保留原版可直接连接。[玩家操作图解](TRIAL.md#玩家只用看这三步)

工坊默认把角色名写进文件名。队友或服务器读不了中文时，可[单独填写文件英文名](TRIAL.md#队友或服务器读不了中文文件名)，游戏内的名字保持不变。

从工坊 ZIP 解压后，用浏览器打开 `fastdl/bp-check.html` [检查角色 MOD 冲突](TRIAL.md#角色-mod-冲突怎么办) · [同房自选安装说明](TRIAL.md#玩家进服和更新)

**朋友已经给了你 VPK？** 你只需要游戏和角色包。按文件名选择 [BP-09-晴岚.vpk 等编号包](TRIAL.md#安装独立角色) 或 [BP-Zoey-晴岚.vpk 等替换包](TRIAL.md#原版替换的本地服和自建专服)。无需下载工坊、Blender 或语音工具。

| 你想做什么 | 从这里开始 |
| --- | --- |
| 从《蓝色协议》存档制作角色 | [下载导出器](https://github.com/NinePendoragon/BP-Character-Studio/releases) → [在 RC34 工坊添加存档](TRIAL.md#打开工坊) |
| 已有完整的 `.blend`，想自己制作 MOD | [下载 RC34 工坊 ZIP](https://github.com/NinePendoragon/BP-L4D2-Studio/releases/download/v1.0.0-rc.34/BP-L4D2-Studio-1.0.0-rc.34-trial.zip) → [打开工坊](TRIAL.md#打开工坊) |
| 给本地房间或云服装独立角色 | [房主、玩家和服主各装什么](TRIAL.md#安装独立角色) |
| 让所有佐伊自动换成一个外观，连手臂和头像一起换 | [原版替换](TRIAL.md#原版替换) |
| 升级旧版、加语音或排查问题 | [升级工坊](TRIAL.md#升级工坊) · [加语音](TRIAL.md#可选语音) · [按现象排查](TRIAL.md#按现象排查) |

## 两个人就能试独立选角（手动安装）

假设你和朋友想分别扮演「晴岚」和「星遥」。两人都能用佐伊的动作，外观各选各的。**09 是角色编号，任何玩家都能选，无需等到第九个人加入。**

1. **制作人**添加两个角色，分别设为「独立角色 09 号」晴岚和「独立角色 10 号」星遥。都选「仅生成模型包」，勾选两行后点「生成所选」。完成后逐行点「打开输出目录」取出对应的 VPK。
2. **每位玩家**都把 `BP-09-晴岚.vpk` 和 `BP-10-星遥.vpk` 两个文件放进游戏的 `left4dead2/addons`，在「附加内容」中启用。本地开房的房主也这样装一次。
3. **用独立服务器开房时**，服主还要把同样两个文件放进服务端的 `left4dead2/addons` 并重启。这种安装方式不会自动下载。
4. **进入地图后**，在游戏聊天栏发 `!bp` 看名单。你发 `!bp 9`，朋友发 `!bp 10`。面对面看对方的外观，再交换编号试一次。发 `!bp 0` 恢复。

[查看完整图文步骤](TRIAL.md) · [直接看工坊设置示例](docs/studio.png)

手动使用独立编号 VPK 时保留原版手臂和头像。若要切换手臂或使用按槽位适配的动作，请用工坊生成配套的专服分发包。支持 01–32 号，人数上限由服务器决定。

## 下载和反馈

[公开版本与校验文件](https://github.com/NinePendoragon/BP-L4D2-Studio/releases) · [画质和语音参考](docs/reference.md) · [开发与测试](docs/testing.md) · [反馈问题](https://github.com/NinePendoragon/BP-L4D2-Studio/issues)

工坊 ZIP 只提供制作工具，不含示例角色、存档、游戏资源或密钥。请只处理你有权使用的素材。反馈时提供版本、模式和出错的步骤，并隐去私人路径和账号信息。

本项目为非官方工具，按 [GPL-3.0-only](LICENSE) 发布。改编来源见 [NOTICE.txt](NOTICE.txt)。

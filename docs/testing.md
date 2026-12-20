# 1.0.1 开发与测试

只想装角色包或做 MOD，请看[图文教程](../TRIAL.md)。本页供从源码运行工坊、复现问题和检查发布包的人使用。下列命令默认在项目根目录的 Windows 命令提示符中执行。

## 先选需要验证的部分

| 目标 | 所需环境 |
| --- | --- |
| [验证模型处理逻辑](#离线测试) | Python 3.11、NumPy |
| [验证选角与语音事件](#离线测试) | Python 3.11、Squirrel 3.2 命令行解释器 |
| [检查窗口和启动器](#窗口和启动器) | Windows PowerShell 5.1、64 位 .NET Framework 4.8 |
| [生成真实 VPK](#命令行生成) | 已保存工坊路径、Blender 4.4、L4D2、Authoring Tools、存档及其资源或完整模型 |
| [验证多人联机](#联机检查清单) | 两个游戏客户端、本地房间或独立专服 |

## 角色外观复核

语音表情验收时，分别观察一代、二代生还者的面部。在安静、连续对白、切换角色和语音结束后检查口型与下颌复位。另用未启用 BP 外观的客户端核对原版表情。控制值变化本身不能证明实际画面同步。

1. 用同一角色分别检查基础风格与卡通风格。观察日光和夜间检查图中的眼睑、发束、衣领和鼻尖。检查透明发片、贴图黑斑及颌线漏边。
2. 复核三档模型的三角面、权重和法线。核对挂点、动作标签与原版表情控制器顺序。检查张口与微笑测试图。离线检查无法确认引擎会为每条语音发送口型。
3. 用第一人称和第三人称检查走动、治疗、闲置接管、倒地和救起。在室外、暗室及手电筒下观察色彩、衣摆和头发。用两个客户端检查联机同步。
4. 重新生成完整分发包，检查名单切换、原版回退、头像和语音。检查两个客户端都有匹配的资源，避免把旧图集和新版网格混用。

## 离线测试

运行 `python -m unittest discover -s tests` 检查完整的 Python 单元测试集。缓存测试使用合成文件，覆盖校验失败、强制刷新和空间清理。

做实际导出回归时，记录每次 `report.json` 的 `seconds` 和 `reused`。第一次勾选两人生成，保持原设置再生成一次。对比 VPK、动作 ZIP、手臂 ZIP 和预览，确认内容一致。只改第二人的显示名，确认第一人复用完整成品，第二人的新名字进入名单。调整语音增益后核对音频变化并检查模型与动作不变。最后取消勾选「复用已生成的内容」验证强制重做。计时不含启动器和合包。

```bat
python tests\test_core.py
python tests\test_look.py
python -m unittest discover -s tests -p test_jaw.py
python tests\test_fastdl.py
python tests\scene_matrix.py "sq.exe"
```

第三条命令中的 `sq.exe` 要换成 Squirrel 3.2 解释器的实际文件路径。

- 单元测试应以 `OK` 结束，覆盖模型处理、命名、语音路径隔离和缓存格式。
- 选角模拟应先报告 32 个独立编号通过，再逐一报告 12 套音色通过。脚本模拟重名、翻页、恢复原模型、重生和同一底模的多人互动。可选的 `--audit` 指向有各音色 `lines.json` 的实测录音时长目录。
- 这些测试能确认脚本给哪个实体发出了播放请求。游戏里能否看到模型、听到声音，需另做联机检查。

## 窗口和启动器

从源码运行时，先用 `launcher\build.cmd` 编译 `BP-L4D2-Studio.exe`。发行 ZIP 已含启动器，可跳过编译。

```bat
launcher\build.cmd
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File tests\gui.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tests\launcher.ps1
```

界面测试会切换窗口尺寸和角色模式，检查控件、画质提示和语音选项。可追加 `-ResultPath "output\已有结果目录名"` 验证预览和返回设置。启动器测试会打开并关闭自己启动的窗口，检查是否只有一个可见窗口。可追加 `-Root "解压目录"` 测试试用包。

要复核多文件导入、角色参数隔离、存档变更和停止排队，请配置 Blender 4.4、L4D2 及 BP Character Studio 主目录，再运行 `powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File tests\queue.ps1`。该测试使用临时存档。

用相同配置运行 `powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File tests\server-queue.ps1`，检查专服编号分配、骨架选择、地址校验、停止排队和失败处理。可用 `python -m unittest discover -s tests -p test_rig_queue.py` 检查附加动作并行编译失败时的串行重试。

## 命令行生成

从存档直接生成时，先在工坊配置资源路径。示例命令 `build.cmd "personal_new.json" --character 2 --role Ellis --name QingLan --voice off` 选择第二个可导出的角色。`--number` 指定独立角色编号，与存档序号无关。检查输出报告中的 `source_slot` 和 `source_sha256` 可以核对输入。

先打开工坊，按[路径设置](../TRIAL.md#设置路径)保存路径。把示例文件名换成本机模型。第一条查看参数，第二条生成独立 09 号，第三条生成原版佐伊替换。最后一条需要已安装语音组件。

```bat
build.cmd --help
build.cmd "character.blend" --number 9 --name "晴岚" --role Zoey --quality balanced --style toon --voice off
build.cmd "character.blend" --role Zoey --name "晴岚" --quality balanced --style toon --voice off
build.cmd "character.blend" --role Coach --quality high --voice auto --friendly-fire
```

检查新建的 `output` 子目录。09 号应只有一个两端共用的 `BP-09-晴岚.vpk`。原版佐伊应有 `BP-Zoey-晴岚.vpk`。教练若成功生成完整动作语音，还应有 `server/left4dead2/addons/bp-server-coach.vpk`。详情见[报告字段](reference.md#生成报告速查)。

给独立 09 号命令加上 `--english-name QingLan` 时应生成 `BP-09-QingLan.vpk`，游戏内仍显示「晴岚」。未填名字的原版替换保留原来的文件名。

### 骨架与动作

```bat
tests\standalone.cmd
tests\motion.cmd "character.blend" --quality balanced --compile --jobs 2 --report work\motion.json
```

第一条检查界面、路径、骨架和头像映射。第二条编译八名幸存者。分别用宽袖长裙和短装对照绑定、跨步、下蹲、前伸、屈肘抬膝及救援姿势。几何交叉计数包含内层和接缝，仍需检查画面。

### 手臂、音色与成品

以下 Python 脚本需要 Blender 自带的 Python 和工坊环境。先在项目根目录运行 `call env.cmd`，再在同一命令提示符中设置 `BP_BLENDER`、`L4D2_ROOT`，音频测试另设 `BP_PAK_DIR`。路径值与工坊设置一致。直接调用 Python 不会自动读取 `paths.local.json`。

| 脚本与参数 | 检查内容 |
| --- | --- |
| `tests/verify_arms.py character.blend --high` | 八种第一人称手臂的骨架、法线和权重。也可传入烘焙后的 `mesh0.npz` |
| `tests/verify_hands.py mesh0.npz "游戏根目录" Zoey` | 普通和超清手部的静态、屈腕、伸腕及弯指姿势 |
| `tests/bank.py` | 12 套音色的动作事件与录音选择，需先运行 `setup-voice.cmd` |
| `tests/verify_combined.py` | 原版替换模式的完整包与精简专服包，包括音频、脚本、缓存和 SHA-256 |

运行最后一项前，生成佐伊（女声 04）和教练（女声 01），两份都开启头像和完整动作语音。使用空目录 `work/rc18/fixture`，也可通过 `BP_L4D2_FIXTURE` 另指定空目录。

验证完成后进入该目录，用 Squirrel 3.2 运行 `sq ../../../tests/events.nut`，自选目录时相应修改脚本路径。应看到 9、12、16、24、32 人各一行 `Expanded team OK`，最后一行以 `PASS` 开头。检查是否出现脚本错误，不能只看退出码。

## 联机检查清单

1. 先让两名玩家和房主装同一批 09、10 号独立包，使用两个不同模型和同一动作骨架。用原版地图开房，各自选角再互换，确认队友视角中的变化。
2. 给两份包选不同音色，测试递药、吃药、获救、同时倒地。记录双方听到的声音和房主日志。可参考[语音排查](reference.md#排查动作没有声音)。
3. 换图、死亡重生、接管机器人、断线重连后分别检查当前外观。验证 `!bp 0` 能恢复。不要把换图后仍保持选择作为通过条件。
4. 换成独立专服重复以上步骤，再启用常用扩位插件。记录地图、人数、已装角色包数、`roster`、`banks` 和 `precached`。超过四个语音库时检查 `reduced banks`。
5. 单测和离线模拟不能确认服务器人数上限。实测报告应写明游戏模式、扩位插件版本和客户端是否装齐相同文件。

## 验证专服分发

同房自选插件另需从 [SafeProxy 1.2.0](https://github.com/Mikusch/safeproxy/tree/1.2.0/include) 获取 safeproxy.inc，放入 SourceMod 1.12 SDK 的 scripting/include。复制 bp_fastdl.sp 和 bp_view.sp 到 scripting，运行 `spcomp64.exe -iinclude -E -obp_view.smx bp_view.sp`，将结果放回 fastdl。分发目录只安装一种插件，文件名统一为 bp_fastdl.smx。自选下载时网页包只能有资源、声音缓存和 addoninfo，专服的选角脚本不应调用 SetModel。请按[同房检查步骤](../TRIAL.md#玩家进服和更新)做三人实测。

以下为全员 FastDL 回归步骤。

1. 使用 SourceMod 1.12 SDK 的 scripting 目录，把 `fastdl/bp_fastdl.sp` 复制到该目录并运行 `spcomp64.exe -iinclude -E -obp_fastdl.smx bp_fastdl.sp`。将生成的 SMX 放回 `fastdl`。使用相对路径，避免在调试记录中写入本机 SDK 路径。
2. 参照[专服分发](../TRIAL.md#专服自动分发)生成含语音和不含语音的两组分发包。核对网站原文件、解压后的 BZip2、服务器 VPK 中的资源及 manifest 哈希。网站不能带脚本或插件。
3. 使用纯净客户端进服，在网站访问日志中比较首次连接、再次连接和更新单个角色后的请求。检验两人选用不同外观、切图和声音。测试关闭客户端下载的情况。服务端命令 `bp_fastdl_status` 不会验证网络。
4. 协议兼容性仍需实机验证。1.0.1 脚本沿用 RC17 命名空间，日志版本是预期行为。

## 打包

先依次运行 `launcher/build.cmd` 和 `sync/build.cmd` 编译启动器与玩家助手，然后执行 `python tests/release.py`。输出的 ZIP 和 SHA-256 校验文件位于 `release`。打包脚本按清单收集文件并清空默认路径。不要把工作目录、存档、配置或测试素材打进发布包。

<details>
<summary>历史数据 · RC1 两份模型的离线结果</summary>

两份本地样本各完成八个目标的身体和第一人称手臂编译，覆盖绑定、跨步、下蹲、前伸、屈肘抬膝五种姿势。样本不随项目提供。

| 试验 | 宽袖长裙 | 短上衣短裤 |
| --- | ---: | ---: |
| 主体三角面，近景 | 44,635 | 38,050 |
| 近景头部描边三角面 | 6,620 | 6,034 |
| 主体三角面，中景 | 26,372 | 23,934 |
| 主体三角面，远景 | 5,499 | 5,499 |
| 试验图集 | 4096 | 2048 |

宽袖样本的袖片表面积保留比例从 0.9 的 44.95% 提高到 81.82%。计算使用衣物修正前后的同一组袖片三角形，在适配目标骨架前分别求面积总和。该数值衡量收拢程度，不能推断动作中的实际外观。

已知的几何交叉包括宽袖与手臂的 20 个面、短下装与腿的 34 个面，以及短装替换佐伊时前伸的 2 个袖胸相交面。计数包含衣物内层及接缝。实际动作、联机触发、语音缓存、帧率和功耗尚未全面实机验证。

</details>

## BP Sync

使用 Windows 的 .NET Framework 4.8 编译器，在项目根目录运行 sync/build.cmd。分发包包括 C# 源码、助手、Linux 端源码和专服插件。重新编译 SourcePawn 时使用 SourceMod 1.12 和 SafeProxy 1.2.0 的 include。

在隔离的 Linux 测试目录创建 left4dead2/addons/sourcemod/plugins，将生成的 BP 放在 left4dead2 同级。按部署说明生成清单。只在回环地址测试下载时可在 BP 目录用 Python 导入 src/sync_server.py 并传入 Service(ROOT,("localhost",port))，在玩家资料的测试副本同步替换 IP。禁止将私钥放入玩家包。确认除 manifest 和清单内哈希外的路径无法下载。

检查首次、重复和中断重试、签名不符、缓存损坏、重复编号、旧包改名、同名用户文件保护、原版进入和上一版回退。真实联机另需验证 Steam 连接、换图、三人不同视角、音效与其他换模插件。

### 专服升级回归

按[旧服升级说明](../TRIAL.md#更新已有专服)保留测试服密钥，更换完整名单和插件，核对玩家端合成结果，回退后逐项比较旧清单与专服文件。使用两名开启 BP 的玩家和一名保留原版的玩家，交叉检查倒地、阵亡、附近有人同时阵亡、复活、闲置接管与切换显示。另用相同武器对比各编号的连续枪声和换弹声。共用裸手模式下切换选角应保留手模。

### RC24 同房选角命令回归

1. 在服主控制台运行 `bp_fastdl_status`，检查当前地图、真人数及 `sm_bp=1 sm_bpsync=1`。记录计数。部署 BP Sync 时应确认 `BP/fastdl/bp_view.smx` 和 `left4dead2/addons/sourcemod/plugins/bp_fastdl.smx` 内容一致。
2. 玩家未开启显示时依次单独测试 `!bp`、`/bp`、`！bp`、控制台 `sm_bp` 和 `sm_bpstudio`。每次输入后关闭菜单，再测试下一项。每次 `lists` 只增加 1。其他消息如 `!bptest`、`!bpsyncx`、正文中带 `!bp` 不应触发。使用全角叹号可测试补处理路径。
3. 确认选角前需要主动启用显示。测试 `!bpsync on`、按编号和名字选择、翻页、恢复原版及 `!bpsync off`。重复姓名使用编号。观察队友视角，确认关闭显示者不受影响。断线后重用槽位的玩家不能继承未处理的请求。
4. 服主用 `bp_show <userid>` 向单个在线玩家展示名单，不能替其开启。错误编号和机器人应被拒绝。已有其他菜单时应保留原菜单，名单仍发到聊天和控制台。

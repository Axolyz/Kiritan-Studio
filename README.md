# Kiritan Studio

用真实歌声切片构建日语 CVVC 声库。OpenUtau 音素器根据音高、时长和相邻歌词选录音，优先利用原有的连读，再按条件插入 VC。适合研究选音和拼接，也可以逐字指定录音。无需训练模型或安装 HiFiUTAU。

**[下载 Quick v0.2.0](https://github.com/Axolyz/Kiritan-Studio/releases/download/v0.2.0/Kiritan-Studio-v0.2.0.zip)** · [SHA256SUMS](https://github.com/Axolyz/Kiritan-Studio/releases/download/v0.2.0/SHA256SUMS) · [技术架构与复现](docs/Architecture.md) · [24 项参数与逐音指令](docs/Guide.md)

> Experimental Japanese CVVC for OpenUtau. Bring your own original WAVs. No Python, LAB files or pitch model required for Quick.
>
> 非公式の研究用ツールです。音声は含まれていません。利用規約に従い、各自で原音を入手してください。

## 用 Quick 安装

请先阅读[官方使用条款并申请录音](https://zunko.jp/kiridev/login.php)。准备好普通版 OpenUtau（插件针对 .NET 10 编译）和约 1 GB 可用空间。Quick 内含固定的 FCPE 选音索引，导入时只需自备 WAV，断网也能完成。无需 Python、标注或模型。

1. 把 50 个原始 WAV 放在同一个文件夹内。不用改名，保留原始 96 kHz、单声道、24 位 PCM 数据。请勿转码、增减静音或调整增益。
2. 两个平台共用上方的 `Kiritan-Studio-v0.2.0.zip`。GitHub 自动生成的 Source code 包没有导入程序。Windows 用 `Get-FileHash 文件名.zip`，macOS 用 `shasum -a 256 文件名.zip`，与 SHA256SUMS 核对后完整解压到可写目录。保留同目录的 `Studio.kit`。
3. Windows x64 双击 **Import.exe**，macOS 双击 **Import.command**，选择直接含有 WAV 的目录。程序读取原音，生成并逐个核验 530 个 WAV，成功后生成 `output`。已有同名目录时会停止，请先备份移走。跨平台使用时在各台电脑分别导入。
4. 退出 OpenUtau。按包内 [Install.txt](quick/Install.txt) 找到数据目录，将 `output/Singers/Kiritan-CVVC` 整个文件夹放进 `Singers`，把 `output/Plugins/KiritanCVVC.dll` 放进 `Plugins`。升级前将旧歌手与插件整体移出备份，保留 `weights.txt` 和个人预设。
5. 重启 OpenUtau，打开 `output/Check.ustx`。在轨道上确认歌手为 **Kiritan-CVVC**，音素器为 **KIRITAN CVVC**，渲染器为 **WORLDLINE-R**。播放后应听到两句「しまうの」。第一句自动选音，第二句的「ま」指定了录音。若提示缺音，先确认歌手与 DLL 同版。卸载时移出歌手目录与插件即可。

macOS 程序包含 Apple Silicon 和 Intel 两种架构，已本地签名，未经 Apple 公证。若脚本丢失执行权限，可在解压目录运行 `zsh Import.command`。Windows 已交叉编译，实机未验证。

## 怎么调整

先用 **Standard**。想知道独立 VC 的影响时换 **CV**，想排查连读修饰时换 **Basic**。打开歌手目录里的 `KiritanSettings.exe` 或 `Settings.command`，按 3 选预设，Enter 载入草稿，S 应用，重新打开工程。参数由同一声库的所有工程共用。

只改一个字时，试试把歌词写成 `ま@2`，或在同目录的 `Takes.html` 听原录音并复制歌词。希望一个元音跨多个音符时，在后续格使用 `+`。本工具不会主动把两个相同歌词合并。极端移调、短音挤压和个别录音强弱变化仍需人工判断。

## 从源码研究制作过程

从 v0.2.0 起，Release 只提供 Quick。想研究切点、重测音高或移植到其他语料，请按[架构与复现步骤](docs/Architecture.md)使用源码。完整构建读取原始 WAV、指定版本的 LAB 和 FCPE 模型，生成歌手与导入所需的处理参数。[打包脚本](package.py)从这次构建中提取索引并生成 Quick。[导入器](quick/)只在用户电脑上还原波形。两条路径共用[同一套参考摘要](builder/reference.json)。

## 授权与来源

原创软件及文档按 [MIT](LICENSE) 授权。第三方组件遵循[各自许可](settings/Notices.txt)。录音、角色、标注、曲谱、选音索引和生成声库均不在本项目的 MIT 授权范围内。本仓库与原权利方无隶属关系。

请遵守[歌唱数据库条款](https://zunko.jp/kiridev/login.php)和[官方标注说明](https://github.com/mmorise/kiritan_singing)。仅在条款允许的非商业研究与信息分析范围内使用数据库。请勿再分发录音或含音频的生成目录。公开软件或服务如需集成用这些数据制作的模型等，请事先联系权利方并取得批准。

数据出处为 東北きりたん歌唱データベース ©SSS。研究引用请参照 I. Ogawa 与 M. Morise，*Tohoku Kiritan singing database: A singing database for statistical parametric singing synthesis using Japanese pop songs*，Acoustical Science and Technology 42(3)，140–145，2021。

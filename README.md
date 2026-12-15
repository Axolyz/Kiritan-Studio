# Kiritan Studio

用真实歌声切片构建日语 CVVC 声库。OpenUtau 音素器根据音高、时长和相邻歌词选录音，优先利用原有的连读，再按条件插入 VC。适合研究选音和拼接，也可以逐字指定录音。无需训练模型或安装 HiFiUTAU。

**[下载 v0.1.1 构建工具](https://github.com/Axolyz/Kiritan-Studio/releases/tag/v0.1.1)** · [技术架构、复现与路线](docs/Architecture.md) · [24 项参数与逐音指令](docs/Guide.md)

> Experimental OpenUtau Japanese CVVC builder. No audio, original labels or trained models included. Obtain the source material independently and follow the database terms.
>
> 非公式の研究用ツールです。音声と原ラベルは含まれていません。利用規約に従い、各自で入手してください。

## 开始之前

- **录音**　请先阅读[官方使用条款并申请数据](https://zunko.jp/kiridev/login.php)。适用对象为 東北きりたん歌唱データベース ©SSS。需要未改动的 50 条单声道 96 kHz、24 bit PCM WAV，按原编号放在同一目录，文件名为 `01.wav` 至 `50.wav`。勿按文件名排序后任意重编号。
- **标注**　下载 [mmorise/kiritan_singing 指定版本](https://github.com/mmorise/kiritan_singing/archive/260e4c126a2aa2808478e695386cec4c32d2f275.zip)，解压，找到 `mono_label`。程序校验每份 LAB，避免错用另一版边界或行号。
- **环境**　建议 Python 3.12、普通 OpenUtau（插件针对 .NET 10 编译）和约 2 GB 可用空间，不含原录音。首次运行需要联网安装 NumPy 和 SciPy。Windows x64 已交叉编译，尚未在 Windows 实机验证。macOS 管理器含 Apple Silicon 和 Intel 两种架构，采用本地签名，未公证。

## 从 Release 安装

1. 两个平台共用 [Kiritan-Studio-v0.1.1.zip](https://github.com/Axolyz/Kiritan-Studio/releases/download/v0.1.1/Kiritan-Studio-v0.1.1.zip)，另下载 SHA256SUMS。Windows 用 `Get-FileHash 文件名.zip`，macOS 用 `shasum -a 256 文件名.zip` 核对摘要。完整解压到可写目录。GitHub 自动生成的 Source code 包缺少二进制，请使用上面的 ZIP。
2. Windows 双击 `Build.cmd`，macOS 打开 `Build.command`。若解压时丢失可执行权限，在该目录的终端运行 `zsh Build.command`。构建器只复制当前平台的参数管理器。若两台电脑系统不同，请在两端分别解压并构建，切勿跨系统复用 .venv。脚本在当前文件夹创建 .venv。按提示分别粘贴录音目录和 mono_label 目录的完整路径，不需要选择单个文件。请使用未转义的路径。
3. 程序生成 `output`，已有同名目录会停止。退出 OpenUtau，先把同名旧歌手和插件移到安装目录外备份。把 `output/Singers/Kiritan-CVVC` 整个目录复制到 OpenUtau 的歌手目录，把 `output/Plugins/KiritanCVVC.dll` 复制到插件目录。
4. 重启 OpenUtau，打开 `output/Check.ustx`，选 **Kiritan-CVVC** 和 **KIRITAN CVVC**，用 **WORLDLINE-R** 试听。两句共八个音符，第二句的「ま」固定录音。若出现 missing，请先核对歌手、插件、索引是否同版。
5. 升级前备份歌手内的 `weights.txt`、`presets/user`、`presets/exchange` 和 `presets/backups`。卸载时将歌手和 DLL 移出并恢复旧版。构建工具不会改动 OpenUtau 设置或工程。

## 怎么调整

先用 **Standard**。想知道独立 VC 的影响时换 **CV**，想排查连读修饰时换 **Basic**。打开歌手目录里的 `KiritanSettings.exe` 或 `Settings.command`，按 3 选预设，Enter 载入草稿，S 应用，重新打开工程。参数由同一声库的所有工程共用。

只改一个字时，试试把歌词写成 `ま@2`，或在同目录的 `Takes.html` 听原录音并复制歌词。希望一个元音跨多个音符时，在后续格使用 `+`。本工具不会主动把两个相同歌词合并。极端移调、短音挤压和个别录音强弱变化仍需人工判断。

## 授权与来源

原创软件及文档按 [MIT](LICENSE) 授权。第三方组件遵循[各自许可](settings/Notices.txt)。录音、角色、标注、曲谱和生成声库均不在本项目的 MIT 授权范围内。本仓库与原权利方无隶属关系。

请遵守[歌唱数据库条款](https://zunko.jp/kiridev/login.php)和[官方标注说明](https://github.com/mmorise/kiritan_singing)。仅在条款允许的非商业研究与信息分析范围内使用数据库。请勿再分发录音或含音频的生成目录。公开软件或服务如需集成用这些数据制作的模型等，请事先联系权利方并取得批准。

数据出处为 東北きりたん歌唱データベース ©SSS。研究引用请参照 I. Ogawa 与 M. Morise，*Tohoku Kiritan singing database: A singing database for statistical parametric singing synthesis using Japanese pop songs*，Acoustical Science and Technology 42(3)，140–145，2021。

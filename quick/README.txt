Kiritan Studio v0.2.0  |  Quick 离线导入工具
Windows x64 和 macOS Apple Silicon / Intel 共用此包。

首次使用
1. 准备本人依法取得的東北きりたん歌唱データベース ©SSS 原录音。先解压原录音，50 个原始 WAV 放在同一个文件夹内。无需改名。请勿转码、剪掉静音或改增益。
2. 把本工具 ZIP 完整解压到一个可写的本地目录，留出约 1 GB 空间。不要在压缩包中直接运行。
3. Windows 双击 Import.exe，macOS 双击 Import.command，选择第 1 步的录音文件夹。也可以将录音文件夹拖到 Windows 的 Import.exe 上。
4. 程序自动切片、转换、处理衔接，并校验全部 530 个 WAV。完成后打开 output，里面是可安装的歌手、插件和试唱工程。每台机器仅需导入一次，之后可离线使用。
5. 退出 OpenUtau，按 output 中的 README.txt 安装。将 Singers 内的 Kiritan-CVVC 整个文件夹放入 OpenUtau 的 Singers，将 Plugins 中的 DLL 放入 OpenUtau 的 Plugins。再次启动后打开 Check.ustx，选择 KIRITAN CVVC 和 WORLDLINE-R。OpenUtau 需另行安装。

无需 Python、Go、LAB、音高模型或联网。Studio.kit 保存 FCPE 选音索引、切点、拼接参数、离线试听索引、工具和校验信息。缺少它将无法导入。这个包不含原录音。
Windows 二进制已交叉编译，实机未验证。macOS 程序为本地签名，未经 Apple 公证。只运行自己信任并校验过的文件。macOS 若丢失执行权限，请在解压目录的终端运行 zsh Import.command。
若找不到录音，请直接选择包含 WAV 的目录，不要选上层目录。只支持原始 96 kHz 单声道 24 位 PCM 数据，也兼容按项目精确坐标保留的 244 个原始片段。程序按样本数和内容校验，不会修改输入。旧 output 已存在时程序会停止，请先备份并移走它。
索引只供符合数据使用条款的本地研究。请勿分发含录音的 output。软件与文档采用 MIT 许可，第三方数据、索引与角色不在该许可范围内。
https://zunko.jp/kiridev/login.php
https://github.com/mmorise/kiritan_singing

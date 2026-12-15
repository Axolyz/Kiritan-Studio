---
type: software
summary: 从本地合法取得的東北きりたん歌唱录音 构建日语 CVVC，按曲谱在 OpenUtau 中检索原声。
tags: [openutau, kiritan, cvvc, phonemizer]
---

# Kiritan Studio

[安装与使用](README.md) · [架构和复现](docs/Architecture.md) · [参数](docs/Guide.md)

Release 只发布 Quick 跨平台导入工具和校验文件。普通用户自备原始 WAV 与 OpenUtau。制作流程保留在源码中，Python 用官方 LAB 和 FCPE 生成参考歌手及切片参数，Go 导入器按同一份参数重建 WAV，C# 音素器读取固定索引。仓库不含录音、原标注或训练模型。生成目录仅供按源许可进行本机研究，Windows 实机待验证。

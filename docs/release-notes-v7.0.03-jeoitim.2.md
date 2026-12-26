# Praat 修改版 v7.0.03-jeoitim.2

本版沿用 Praat 7.0.03 和 KasumiKitsune 的 [modern 分支基线](https://github.com/KasumiKitsune/praat-simplified-chinese/commit/3c9099348f027facdf0cd109d5c1d9d5c323b122)，主要改进声音编辑器的测量操作和关于窗口。

## 修改内容

- 选中声音片段后，在声音编辑器中按下对应的快捷键，即可打开“常用”菜单里的测量参数窗口。快捷键与点击菜单使用相同的脚本，原有测量方法和保存位置保持不变。
- 数字键使用主键盘上方的数字行。TextGrid 编辑器保留原有的分层操作。如果快捷键已被桌面环境或输入法占用，仍可从菜单执行。
- Praat 菜单和帮助菜单各保留一个“关于 Praat 修改版…”入口。新版窗口集中显示发行版本、上游内核、运行平台和组件署名，支持检查更新、打开项目主页和下载页。检查更新时单独标明线上最新发行版。旧脚本中的关于命令仍可使用。
- 移除旧的自绘关于页和随包 HTML 介绍。本次未新增系统声音录制功能或独立录制工具。

| 常用命令 | Windows / Linux | macOS |
| --- | --- | --- |
| 测量幅度积 | Alt+1 | ⌥1 |
| 测量频带能量(dB) | Alt+2 | ⌥2 |
| 测量基频 | Alt+3 | ⌥3 |
| 测量共振峰 | Alt+4 | ⌥4 |

## 下载与使用

| 平台 | 使用方式 |
| --- | --- |
| Windows x64 | 完整解压后运行 PraatChineseModified.exe，保留 assets 和辅助工具 |
| Linux x64 | 运行 PraatChineseModified，需兼容的 GTK 3、音频库和 C++ 运行库 |
| macOS 通用应用 | 将完整 .app 放在可写目录，适用于 arm64 和 x86_64 |

升级前请备份旧版的 `settings` 和 `data`，完整解压新包后按需迁移。macOS 使用 .app 所在目录。测量文本仍会按脚本原设计规范分隔符，写回前保存原始字节备份。原生 Table 保持不变。平台依赖和设备要求见随包跨平台指南。

## 验证与已知限制

Windows x64 本地验证涵盖菜单与快捷键打开的四组参数窗、TextGrid 快捷键隔离、关于窗口、五项分析开关、编辑器测量、便携目录、脚本结构、数值和音频读写、统计绘图及输入文件备份。

本轮未在 Linux、macOS 实机构建或测试，未测试麦克风、摄像头、播放设备或屏幕录制。Windows 本地程序未附带发行者代码签名。

## 内容来源与作者

- jeoitim 维护修改版，负责脚本调整与平台适配。
- 贝先明、向柠提供汉化及自定义内容，来源为公众号“实验语音学与praat软件”的源码和安装包，脚本保留原署名。
- KasumiKitsune 及贡献者提供现代界面、播放器和汉化手册。
- Praat 核心由 Paul Boersma、David Weenink、Anastasia Shchupak 及各模块贡献者开发。具体补丁和资源来源见 THIRD_PARTY_NOTICES.md。

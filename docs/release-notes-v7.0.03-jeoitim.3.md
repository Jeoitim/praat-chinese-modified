# Praat 修改版 v7.0.03-jeoitim.3

本版沿用 Praat 7.0.03 和 KasumiKitsune 的 [modern 分支基线](https://github.com/KasumiKitsune/praat-simplified-chinese/commit/3c9099348f027facdf0cd109d5c1d9d5c323b122)。影音工作台统一提供录制、播放、剪辑、批量处理和音量调整。

## 修改内容

- 从 Praat 菜单打开“影音工作台”。Windows 也可在解压目录中双击 `影音工作台.bat` 独立启动。
- 可录屏、录摄像头或仅录声音。按需选择麦克风与系统播放设备，支持混录。声音默认关闭，水印文字默认留空。录制过程中显示计时、电平和画面预览，点击“停止并保存”后即可打开成品。
- 带声音录像先等待声音输入稳定，再按画面首帧的采集时间对齐。看到“正在录制”后再开始讲解。修复连续录制时预览图片失效导致窗口无法响应的问题。
- 支持拖动定位、试听选区、截取片段、提取多音轨、移除声音及转码。修复视频播放闪退和录制的 WAV 定位后无声的问题。播放与录音音量分别调整，确认后生效。
- 随包增强工具共用 CPython 3.14.10。各平台使用 Bytedeco 的 FFmpeg 6.1.1 GPL 预编译组件，工作台播放、采集和导出共用包内动态库。
- 内置菜单脚本校验通过后免去本次信任确认。外部脚本、修改过的脚本和脚本编辑器沿用 Praat 的确认机制。保留“常用”菜单、测量快捷键、独立 TextGrid 行为和便携配置。

## 下载与使用

| 平台 | 使用方式 |
| --- | --- |
| Windows x64 | 完整解压后运行 PraatChineseModified.exe，保留 assets 和 runtime |
| Linux x64 | 运行 PraatChineseModified，需要兼容的 GTK 3、音频库和系统运行库。录屏使用 X11 |
| macOS 通用应用（验证通过后补充） | 将完整 .app 放在可写目录。影音工作台的采集组件要求 macOS 14 或更高版本 |

升级前请备份旧版 `settings` 和 `data`，完整解压到新目录后按需迁移。macOS 使用 .app 所在目录。运行完整包无需另装 Python 或 FFmpeg。附件中的 source 和 media-sources 分别提供项目源码、影音依赖源码及构建脚本。Windows、Linux 和源码的校验值见 SHA256SUMS.txt。macOS 验证通过后另附通用包及 .sha256 校验文件。

## 验证与已知限制

Windows 本地验证覆盖隐藏窗口连续录制、模拟设备、合成视频播放与定位、录制 WAV 回放、独立启动、菜单信任范围及增强脚本回归。Windows 和 WSL Linux 均用合成媒体验证转码、混录、时长对齐和闪光与脉冲同步。同步测试允许两帧以内的偏差。

未使用真实屏幕、摄像头、麦克风或系统回环测试，未改动系统音量。驱动缓冲、独占模式、受保护内容和平台权限可能影响实际效果，建议先试录短片。Linux 暂不支持原生 Wayland 录屏。macOS 使用本地签名，未做 Apple 公证。Windows 未附带发行者签名。

## 内容来源与作者

- jeoitim 维护修改版，负责脚本调整与平台适配。
- 贝先明、向柠提供汉化及自定义内容，来源为公众号“实验语音学与praat软件”的源码和安装包，脚本保留原署名。
- KasumiKitsune 及贡献者提供现代界面、播放器和汉化手册。
- Praat 核心由 Paul Boersma、David Weenink、Anastasia Shchupak 及各模块贡献者开发。具体补丁和资源来源见 THIRD_PARTY_NOTICES.md。

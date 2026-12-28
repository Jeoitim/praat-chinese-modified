# 跨平台构建与增强脚本

本项目以 KasumiKitsune 的 `modern` 分支为唯一开发上游。Praat 核心、汉化手册和增强分析脚本面向 Windows、Linux 与 macOS；上游的 Windows 现代控件仍使用 Win32 实现，Linux 与 macOS 使用各自的 GTK、Cocoa 界面。

## 1. 构建与验证范围

项目提供三个平台的构建入口，以及 GitHub Actions 构建和资源打包流程。能编译不等于每一种设备或语料都已验证：麦克风、摄像头、系统回环音源和图形桌面仍需在实际设备上测试。

| 平台 | 构建入口 | 运行资源 |
| :--- | :--- | :--- |
| Windows x64 | `build-windows.ps1` | 可执行文件旁的 `assets` 与 Windows 辅助工具 |
| Linux x64 | `bash build-linux.sh` | 可执行文件旁的 `assets`；FFmpeg 使用随包运行时 |
| macOS arm64 / x86_64 | `bash build-macos.sh` | `.app/Contents/Resources/assets`，FFmpeg 使用随包运行时 |

程序按可执行文件位置查找资源，不依赖启动时的工作目录。Linux 安装到 `bin` 时，也可使用同一前缀下的 `share/PraatChineseModified/assets`。特殊安装可将 `PRAAT_MODIFIED_RESOURCES` 设置为包含 `assets/legacy` 的绝对目录。

`applicationDirectory$` 表示修改版资源根目录；macOS 下是应用包的 Resources 目录。`dataDirectory$` 为便携分析数据目录：Windows、Linux 使用可执行程序旁的 `data`，macOS 使用 `.app` 所在目录的 `data`。配置默认写入同级 `settings`；临时文件和缓存写入 `data/.tmp`、`data/.cache`。目录不可写时会报错，不回退到用户目录。`--pref-dir=<目录>` 仅覆盖显式指定的配置位置。

三个平台构建完整包均需 Python 3 与 uv 0.13.7。首次打包会下载指定的 CPython 和经哈希锁定的依赖。运行已解压的增强工具无需另装 Python 或联网。已有打包目录不会被覆盖，请指定新目录。

## 2. Windows

准备 MinGW-w64 GCC、`mingw32-make` 与 Git for Windows。先在 Linux x64 或 WSL 中从项目目录执行 `python3 tools/build_media_cli.py windows x64`。这一步使用 Python 3、curl、tar、xz、make、pkg-config 和本机构建工具，脚本下载并校验 LLVM-MinGW 与 SDL2 开发包。Windows 打包读取 build/media/windows/x64。然后在 PowerShell 中运行以下命令。

```powershell
.\build-windows.ps1
```

可用 `-Jobs 4` 调整并行数量，或用 `-PackageDirectory` 指定新输出目录。可执行文件先生成到 `build`，完整包默认位于 `dist/PraatChineseModified-7.0.03-jeoitim.3`。保留整包资源后运行 `PraatChineseModified.exe`。

CI 使用 MSYS2 CLANG64 的工具链，并以 `x64v1` 为目标。修改版不使用原参考安装包的 `setup.exe`，也不向 `C:\scrpt` 部署脚本。

## 3. Linux

Debian / Ubuntu 的依赖示例：

```bash
sudo apt-get update
sudo apt-get install build-essential pkg-config python3 libgtk-3-dev \
  libasound2-dev libpulse-dev libjack-jackd2-dev libfontconfig1-dev xdg-utils patchelf nasm curl libxcb1-dev libxcb-shm0-dev libxcb-shape0-dev libxcb-xfixes0-dev zlib1g-dev
bash build-linux.sh
```

Arch Linux 的依赖示例：

```bash
sudo pacman -Syu --needed base-devel pkgconf python gtk3 alsa-lib libpulse jack2 fontconfig xdg-utils patchelf nasm curl libxcb zlib
bash build-linux.sh
```

脚本默认使用 4 个编译任务，`JOBS=2 bash build-linux.sh` 可降低内存占用。跨架构构建需使用对应工具链，并调整 `PRAAT_ARCH`；不要混用不同平台、架构或编译参数产生的 `.o` 文件，建议使用独立源码检出目录。

解压完整 Linux 包，直接运行 `./PraatChineseModified`。GTK 和系统音频库仍需由目标系统提供；这不是将所有系统库静态打包的发行格式。对外分发宜使用较旧的受支持发行版构建，并在目标发行版上检查依赖。

## 4. macOS

准备支持当前 Praat 源码的 Xcode、命令行工具、Python 3、pkg-config 与 nasm。打包时将分别构建两种架构的 FFmpeg 库和命令行工具。

```bash
xcode-select -p
python3 --version
bash build-macos.sh
```

构建脚本从 Praat 官方发行库获取与 `main/main_Praat.h` 版本一致的 Xcode 工程。7.0.03 模板有校验和检查。适配工具将汉化、Python、设置窗口和本项目新增模块加入源码编译阶段，使用 C++17，再构建 arm64 与 x86_64 通用应用。

只构建当前架构时可设置：

```bash
PRAAT_MAC_ARCHS=arm64 JOBS=4 bash build-macos.sh
```

完整 `.app` 包含脚本、字体、图标、关于页及许可。资源打包和 Info.plist 更新完成后，脚本进行本机临时签名。公开分发应使用维护者自己的 Developer ID 完成签名、公证和装订；临时签名不等同于经过公证的正式发行包。不要沿用 Praat 原作者的签名身份。

## 5. 全部增强脚本的适配范围

本次参考公众号“实验语音学与praat软件”提供的汉化修改版 6.1 安装包。随包提供 81 份增强脚本与影音工作台。逐文件适配记录见 [script-platforms.json](../assets/legacy/script-platforms.json)，[6.1 校验记录](../assets/legacy/reference-6.1.json)列出相对[6.0 基线](../assets/legacy/reference-6.0.json)变化的脚本。6.1 新增的独立系统声音录制工具未随包分发。

- 所有脚本的文件路径改用 `/`；国际音标的反斜杠转义保留。
- 绘图脚本在 Windows 导出 600 dpi PNG，在 Linux / macOS 导出 PDF，代替固定使用 Windows 专用 EMF。原来以 `.xls` 命名的表格仍为制表符分隔文本，可用表格软件导入。
- 目录创建与撤销数据操作改用 Praat 自身的文件函数，不调用 `md`、`del` 或批处理。
- 调查表录音在各平台写入便携数据目录的 `data/sound`。
- 转码、截取、音频提取和去除音轨通过参数列表调用 FFmpeg，支持包含空格、中文和 shell 特殊字符的路径，不拼接 shell 命令。
- 文件夹、文件和关于页分别使用 Windows ShellExecute、macOS `open`、Linux `xdg-open`。

这些适配保留分析脚本的原算法与署名。需要编辑器选区、输入表、互动对话框或设备的脚本，必须用适当数据和环境运行；静态检查不能证明这些工作流全部正确。

## 6. 影音工作台与便携 Python

从 **Praat → 影音工作台** 打开独立窗口。Windows 解压后也可双击根目录的“影音工作台.bat”，与菜单入口共用便携运行时和 data 目录。请保留批处理文件与 runtime、assets 的相对位置。原有视频处理、转码和音量菜单已合并。录制时仍可操作 Praat。麦克风与系统声音分别选择，初始均为关闭。选择摄像头后请确认设备名称。插拔设备后可点击“刷新设备”。开始录制前只查询设备列表，不开流或播放。系统音量页分别显示默认播放和录音设备的音量。拖动滑条只预览目标百分比，点击对应的“确认调整”后生效。

| 目标 | 画面 | 麦克风 | 系统声音 |
| --- | --- | --- | --- |
| 屏幕和讲解 | 屏幕 | 选择输入 | 关闭 |
| 屏幕与双路声音 | 屏幕 | 选择输入 | 选择扬声器或耳机 |
| 摄像头与双路声音 | 摄像头 | 选择输入 | 选择扬声器或耳机 |
| 只录系统声音 | 仅声音 | 关闭 | 选择扬声器或耳机 |
| 线路输入 | 仅声音 | 选择实际线路输入 | 关闭 |

点击“开始录制”后，计时旁的电平表显示写入声音的混合峰值（dBFS）。接近 0 dBFS 时会亮红，显示“静音”表示信号低于电平表的显示范围。只录画面时显示“未启用”。录屏和摄像头模式在开始录制后显示实时缩略图，取自加好水印的画面，每秒更新约 5 次。停止后清空预览，仅声音模式隐藏预览。录制整个桌面时，工作台如在屏幕上也会出现在成品中。点击“停止并保存”并等待完成，无需预设时长。默认写入 data，可更改目录。录制视频在 data/.tmp 暂存 MKV 和声音分轨，结束后封装 MP4。以 25 帧/秒的画面为准，带声音录像先等待 100 毫秒的声音数据，再启动画面采集。按音频样本数与读取时刻估算声音起点，使用视频输入的首帧时间戳对齐。等所选输入均有数据并且时间重叠后才显示“正在录制”。声音提前时裁去开头，延后时补静音，末尾按画面长度裁剪或补静音。设备内部延迟仍可能影响口型同步。声音为 48 kHz 双声道 16 位 PCM，每小时约 691 MB，另需视频和成品空间。WAV 临近 4 GB 时会停止并提示。异常时按提示检查临时分轨，其中可能含有个人音视频，请妥善保管或自行清理。无预设水印文字，开启后使用本机中文黑体或所选字体。

- Windows 使用随包 FFmpeg 的 gdigrab、DirectShow 与 WASAPI 共享回环。录制所选播放端点的声音，独占模式及受保护内容可能无法获取。没有“立体声混音”时仍可选择播放设备。“线路输入”是否能接收扬声器声音取决于布线与驱动。
- Linux 使用 X11、V4L2 和 PipeWire 或 PulseAudio。原生 Wayland 屏幕录制尚未支持。系统音量需要 pactl，设置界面可使用 pavucontrol。音频库的 Linux x64 wheel 要求 glibc 2.28 或更高版本。
- macOS 使用 AVFoundation，需确认屏幕或摄像头索引对应的设备。音频组件的二进制包要求 macOS 14 或更高版本，具体后端还受系统版本与授权限制。允许实际采集程序使用相应的屏幕、摄像头和麦克风权限。通用包分别装配 Apple Silicon 与 Intel 运行时。
- Linux 和 macOS 完整包内置 FFmpeg，视频输出使用 libx264、AAC，文字水印使用 drawtext。系统声音与设备选择受本机驱动和权限限制。没有可用来源时请检查权限和共享模式，勿将另一支麦克风当作回环。

“播放与剪辑”使用 ffpyplayer 在窗口内播放。拖动后点击播放会从附近的关键帧解码，跳过定位点之前的画面和声音。高分辨率或关键帧间隔较长的文件可能仍需短暂等待。进度线表示当前位置，蓝色手柄标明选区，可直接输入起止秒数。视频片段转为 MP4 并保留音轨，纯音频片段导出首条音轨为 WAV。需要所有声音时，在“批量处理”选择“提取全部音轨”，多音轨文件分别编号保存。移除声音使用 MKV 以便直接复制视频流。批处理不会覆盖已有文件，单项失败后继续下一项。选文件夹时只处理本层，建议输出到新目录。

#### 便携运行时

内置工具通过 `toolsPython$` 运行。用户 Python 脚本仍使用设置中的 `pythonExecutable$`。分词、词性和词云分别使用 jieba、wordcloud、Pillow 等内置库。词云需要指定支持中文的字体。可从包根目录独立启动影音工作台，例如 Windows 下运行

```powershell
.\runtime\x64\python\python.exe -I -B assets/platform/launcher.py studio data .\runtime\x64\packages\share\ffpyplayer\ffmpeg\bin\ffmpeg.exe
```

版本由 tools/bundle_runtime.py 固定为 CPython 3.14.10，依赖与哈希清单见 tools/runtime。升级依赖后按 requirements.txt 开头的命令重新生成锁文件并验证各目标。运行时由构建脚本生成，不提交本机环境。

#### 三平台共享的 FFmpeg 构建

工作台、ffpyplayer 4.5.4 和命令行工具使用同一套 FFmpeg 6.1.7 库。构建使用 tools/runtime/media-sources.txt 校验源码，tools/build_media.sh 统一配置编码器、滤镜与设备后端，tools/build_media_cli.py 负责安装和重定位。运行无需联网。更新版本或编译选项后重新构建相应架构的 build/media 目录。

Linux 和 macOS 的完整包在运行时目录使用 bin/ffmpeg。Linux 通过相对 RPATH 加载 packages/ffpyplayer.libs 中的库。macOS 分别生成 arm64 和 x64 工具并改写动态库引用，重签名后打包。Windows 从 packages/share/ffpyplayer/ffmpeg/bin 加载工具及 DLL。原 wheel 的 FFmpeg 二进制和专用编解码依赖均在打包阶段替换或移除。各系统仍需提供桌面、驱动、系统框架和基础运行库。

用随包 Python 运行 tests/chinese/probe_media_runtime.py 可检查输入后端、编码器、滤镜和许可，不会打开设备。tests/chinese/test_recorder.py 用同一时间点的闪光和声音脉冲检查输出同步。升级 ffpyplayer 时应核对八个库的 ABI，再验证各平台输入、播放与合成。许可和源码见[第三方组件说明](../THIRD_PARTY_NOTICES.md)。

## 7. 验证与贡献

```bash
python3 tests/chinese/test_portability.py
python3 tests/chinese/test_recorder.py
python3 tests/chinese/test_media_jobs.py
./PraatChineseModified --utf8 --FULL-TRUST --run tests/chinese/compatibility.praat /absolute/path/result.txt
python3 tests/chinese/run_script_checks.py /absolute/path/PraatChineseModified
```

Windows 将可执行路径换为包内 `.exe`。测试录制和导出时，可将环境变量 `PRAAT_TEST_FFMPEG` 指向包内的 FFmpeg。用包内 Python 运行 `tests/chinese/test_studio.py <包根目录>`，在隐藏窗口中验证模拟设备、电平显示及合成视频的播放和定位。`--FULL-TRUST` 只应用于已审阅的仓库测试脚本：这些测试在独立目录写入样本和结果，并调用 FFmpeg 转换样本，不操作录音、录像、音量或应用启动。自动验证覆盖全部脚本的平台依赖检查、脚本控制结构、兼容数值、资源定位、PNG / PDF、代表性数据脚本和媒体转换。设备操作不在无人值守测试中自动执行。

贡献平台适配时，请提供操作系统、架构、依赖版本、构建日志及重现数据；涉及录像或音量时补充设备后端和权限状态。GitHub Actions 生成构建产物供验证，正式发布仍通过草稿 Release 检查后进行。

### 内置脚本的信任范围

对象窗口和编辑器菜单仅对随包脚本的本次执行免去信任确认。校验依据为程序内置的相对路径和脚本执行文本的 SHA-256，脚本对话框提交时再次校验。调用 Python 的三个入口还会核对随包的 Python 工具源码。外部脚本、脚本编辑器、命令行和校验失败的文件沿用原信任机制。程序不自动授予整个目录或会话信任。校验范围不包括整个解释器和第三方库，仍应从可靠来源获取完整发行包。

修改菜单脚本或 Python 工具后，先审阅变更，再运行 `python tools/build_bundled_trust.py` 更新清单并重新编译。用 `python tools/build_bundled_trust.py --check` 检查一致性。Windows 可用 `python tests/chinese/run_menu_trust.py <程序路径>` 在隔离副本中测试，需 GCC 或 Clang。

### 分析脚本适配与验证

81 份增强脚本保留原作者署名。历史脚本中的专用语句需要按当前 API 核查，不能直接用于任意 Praat。修改版保留必要的兼容命令，并将旧的半音换算改为明确的公式；表格导入支持带表头、无表头和原生 Table。19 份数据脚本保留安装包中的格式化写回：全部空格转为制表符，合并连续分隔符、移除空行，再分析数据；字段内空格也作为分隔符，空单元格不会保留。仅在文本发生变化时写回所选输入文件，并先在同目录保存逐字节备份（`.before-tabs.bak`，已有备份时递增编号）；目录必须可写，备份失败时不改写。原生 Table 不格式化。“只保留汉字／数字／英文”继续另存筛选结果，不覆盖输入文本。默认统计表和图形保存到便携 `data`。自动标注可按对话框选项写回用户选定的输入目录，或另存到 `data`；需要该目录具有写入权限。

`python3 tests/chinese/run_analysis_regressions.py <可执行程序>` 检查字调、起伏度、语调、按列统计和输入完整性；可用 `--tone`、`--intonation` 提供数据副本。三平台构建流程执行相同回归。涉及录音、录像、设备和交互选择的分支仍需要在相应平台人工验证。

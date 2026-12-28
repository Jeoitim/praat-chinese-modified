# 来源与署名

- Praat v7.0.03 核心源码，版本提交 671f0aaaaeb2a36c3faa18b1d8fc5b4f4899d3b8。Paul Boersma、David Weenink、Anastasia Shchupak 及原仓库各文件署名的贡献者。https://github.com/praat/praat
- 中文汉化及自定义内容：贝先明、向柠，来自公众号“实验语音学与praat软件”提供的源码和安装包（本次最新参考安装包为汉化修改版 6.1，早期移植曾参考 5.2）；保留每个脚本的原署名。http://blog.sina.com.cn/xianmingbei
- 中文词典和现代 Windows 控件绘制：KasumiKitsune/praat-simplified-chinese 及其贡献者；初始移植参考 master 2b70d22c6da8b750049ec81cd58e41184692205b，modern 39c8cf719f14264ede85465ec977cdb7bbc9f711. https://github.com/KasumiKitsune/praat-simplified-chinese

本项目按 Praat 的 GPL-3.0-or-later 条款分发。第三方外部库的许可保留在各原目录中。

参考源码标记为 7.0beta，未提供安装版 H 测量命令的源码。本项目按脚本使用的输出格式用 v7.0.02 的 Pitch/Formant API 补齐；9 个基频点含选区两端（与提供的 PitchEditor 测量脚本一致），10 点共振峰含选区两端。数值使用当前版本的分析算法，可能与旧版不同。

## 原资源缺失与兼容重建

原安装包的 Buttons5.ini 引用了不存在的 `by.praat` 和 `bz.praat`，C:\scrpt 也没有它们。补充版 by 绘制五度制声调示意（明确非实测 T 值），bz 使用用户选定的 V 值表。旧版 H 测量与 Bei 数值命令源码亦未提供；幅度、频谱功率、能量分布、偏度、峰度、标准误、Jarque–Bera 已通过旧版可执行程序的测试结果核对。绘图辅助语句和视频处理脚本用原版脚本 API 重写。

官方 v7.0.02 缺失 external/zlib/zconf.h；补齐文件取自 madler/zlib 官方仓库 commit 767c4c947852e143f582c85f14cf573411df1b35.

Doulos SIL 4.110 字体：SIL International，按 SIL Open Font License 1.1 原样分发，许可见 assets/fonts/OFL.txt；以 FR_PRIVATE 为本进程加载，不安装到系统。

## 当前唯一上游

新项目直接 fork KasumiKitsune/praat-simplified-chinese，初始基线为 modern 分支 commit 39c8cf719f14264ede85465ec977cdb7bbc9f711，2026-10-19 跟进至 commit 17b9c1d82bf1e5a2d6e60e5af40d9ad1faa9bc2c；保留其现代界面、右键菜单、播放器、编辑器快捷按钮和汉化帮助手册。Jeoitim 的修改仓库为 https://github.com/Jeoitim/praat-chinese-modified 。本修改版作者署名：jeoitim。

## 公众号 6.0 参考包与跨平台适配

参考来源：贝先明、向柠的汉化及自定义内容，来自公众号“实验语音学与praat软件”提供的源码和安装包。此前按提供的汉化修改版 6.0 安装程序核对资源，原脚本的作者注释保留；安装包和原脚本校验记录见 `assets/legacy/reference-6.0.json`。

新增 dl（绝对时长 T 值平均）、do（音韵条件检索）、dr（字符提取）、ds（字频）及词频脚本，更新 14 份原脚本与配套资料。by、bz 在 6.0 包中仍缺失，沿用明确标注的补充实现。

跨平台路径、PNG/PDF、文件操作、外部工具与影音工作台由 jeoitim 实现。原录屏、摄像头、播放、截取、转码、音轨和音量脚本源自贝先明。保留贝先明、向柠的汉化与自定义内容署名，来源为公众号“实验语音学与praat软件”提供的源码和安装包。扬声器录制和分词功能按原有用途重新实现，未分发原 PyInstaller 程序。分词结果可能与原工具不同。

### 便携组件

- [CPython](https://www.python.org/) 3.14.10 由 [python-build-standalone](https://github.com/astral-sh/python-build-standalone) 提供，含 Tcl/Tk。版本和平台选择见 tools/bundle_runtime.py。保留随发行包提供的解释器许可证、库元数据和许可文件。
- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) 5.2.2、[capture-system-or-process-audio](https://pypi.org/project/capture-system-or-process-audio/1.4.2/) 1.4.2（MIT OR Apache-2.0）及 Windows pycaw、comtypes 用于界面与设备操作。
- [ffpyplayer](https://github.com/matham/ffpyplayer) 4.5.4 用于窗口内播放。保留其 Python 扩展、SDL2 和许可，替换 wheel 自带的 FFmpeg 二进制文件。三个平台使用 [Bytedeco JavaCPP Presets 的 FFmpeg 6.1.1-1.5.10 GPL 预编译包](https://repo.maven.apache.org/maven2/org/bytedeco/ffmpeg/6.1.1-1.5.10/)。发行包只提取命令行工具和八个原生动态库。Linux 与 macOS 为兼容扩展调整加载路径及库文件名，实际版本以包内 ffmpeg -version 为准。
- [供应方构建配方](https://github.com/bytedeco/javacpp-presets/blob/1.5.10/ffmpeg/cppbuild.sh)启用 GPL、version3、x264、x265 和 OpenSSL 3，未启用 nonfree。FFmpeg 库报告 GPL 第 3 版或更高版本。各架构 runtime 目录中的 media-licenses.txt、media-sources.txt 列出相关许可与源码。包含 FreeType 项目的软件，版权归 The FreeType Project 所有（www.freetype.org）。
- 发行附件 `PraatChineseModified-media-sources.zip` 包括 FFmpeg、相关编解码器、ffpyplayer、供应方构建脚本及本项目重定位脚本。x264 对应供应方发布当日的 stable 分支。主程序源码、锁文件与 CI 配置另附。再次分发时须保留许可和版权声明并提供对应源码，参见 [FFmpeg 许可说明](https://ffmpeg.org/legal.html)。编解码器的专利许可还需结合使用地区和用途评估。
- jieba、wordcloud、NumPy、Pillow、Matplotlib 用于词频统计与词云。全部直接及间接依赖版本、平台标记和下载哈希见 [锁文件](https://github.com/Jeoitim/praat-chinese-modified/blob/jeoitim-modified/tools/runtime/requirements.txt)。包内第三方许可位于 runtime 下的解释器目录和各库的 dist-info 目录。

## Whisper / ggml 编译兼容补丁

`external/whispercpp/ops.h` 的缓存行大小处理回移自 ggml / whisper.cpp 已采用的上游修复：[llama.cpp #28882](https://github.com/ggml-org/llama.cpp/pull/28882)，2026-09-14 合入，commit `2f539596c6e9a977e91b6bc6344650422c6bc3b0`。核对来源为 whisper.cpp 同路径头文件 blob `2728b08b6c976ed864353f8eb84e2e10d309f287`。

仅回移该头文件的缓存行代码块，保留上游注释及引用，不整体升级 Whisper。统一使用原有架构常量，避免 C / C++ 编译单元或头文件包含顺序造成取值不一致，同时消除新版 Clang / libc++ 中标准常量未声明的编译错误。此前临时补入 `<new>` 的本地处理由此上游方案替代；不修改 Praat 声学分析算法。

## 2026-12-26 同步与最小回移

- 开发基线更新至 [KasumiKitsune modern 3c9099348](https://github.com/KasumiKitsune/praat-simplified-chinese/commit/3c9099348f027facdf0cd109d5c1d9d5c323b122)。此前 ggml 缓存行修复已由上游等效实现覆盖，保留前述来源记录。
- 从 Praat [372f59918](https://github.com/praat/praat/commit/372f599185d6771f1ab97f2766ba67c120f6d064) 回移 Sound_trimSilences 对单个静音区间的保护。从 [ed5bc4233](https://github.com/praat/praat/commit/ed5bc423343744a9535a81ebad5104b5559bdd2d) 仅回移提取声音成功后再创建语图列表的改动。两项修复来自 7.0.04，核心版本仍为 7.0.03。
- 公众号“实验语音学与praat软件”提供的贝先明、向柠汉化及自定义内容以 6.1 安装包为本轮参考。对照 [6.0 原始清单](assets/legacy/reference-6.0.json) 的 88 项脚本，仅 cf.cab 发生变化。[6.1 增量记录](assets/legacy/reference-6.1.json)保留安装包与原脚本校验值。cf、cg 的兼容改动由 jeoitim 完成，原作者署名保留。新增的独立录制程序未移植或打包。

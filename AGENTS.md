# Praat 修改版维护约定

## 定位与改动边界

本项目是由 jeoitim 维护的长期增强发行版：跟进 KasumiKitsune 的现代界面和功能，维护增强脚本、菜单、汉化、资源与便携适配。不以上游接纳修改版功能为目标，也不把向上游贡献作为完成维护任务的条件。只有用户明确要求时，才向其他仓库提交 issue、PR 或评论。

功能优先通过脚本、资源或独立兼容模块实现，尽量少改 Praat 核心。通用缺陷先检查直接上游、Praat 及对应第三方依赖的已有修复，优先最小回移已合入的上游补丁；记录来源、提交与用途，避免仅为消除错误而自行改写已有方案。上游吸收后复核能否撤掉本地补丁。

## 分支与 PR

- 唯一日常同步对象是 `upstream/modern`，远程为 `KasumiKitsune/praat-simplified-chinese`。不能按其默认 `master` 盲目执行 Sync fork，也不同时直接合并 Praat 或 Whisper 的整个开发分支。
- `modern` 是纯上游镜像：只通过 `git merge --ff-only upstream/modern` 更新；不加入修改版内容，不 squash，不重写上游历史。
- `jeoitim-modified` 是修改版主线，保持默认分支不变。只改维护约定、说明等非代码文档时，核对远端主线和差异后可直接在主线提交、推送，无需新分支或 PR。涉及程序、脚本、构建、工作流或运行资源的修改仍经本仓库 PR 合入。
- 先更新 `modern` 镜像，再从最新主线建立 `codex/sync-modern-YYYYMMDD` 临时分支，使用 `git merge --no-ff modern` 保留上游提交；冲突解决应保留双方有意义的功能，自动合并成功也要核对语义。
- 同步分支向 **Jeoitim/praat-chinese-modified** 提 PR，合入时使用 **Create a merge commit**，不能 squash 或 rebase。普通独立功能 PR 可以 squash。
- PR 合入后，核对主线已包含该 PR 的变更且没有未提交、未推送或仍需保留的工作，再清理本次任务的临时本地分支与 origin 上对应的远程分支，并刷新失效的远程跟踪引用。保留 `jeoitim-modified`、`modern` 等长期分支，不删除上游仓库的分支或未合并的工作。清理只针对本次创建或用户明确确认废弃的分支；squash 合入时须结合 PR 状态及内容确认，不单凭祖先关系判断。完成报告中说明分支是否已清理。
- 不为了线性历史重写已公开主线，不强推现有发行 tag。可用 `git log --first-parent` 查看简洁主线。
- 默认不擅自合并 PR；但用户已要求完成一次通过 PR 的上游跟进时，授权包括验证后合入该同步 PR，无需重复确认。

## 同步时机与验证

定期查看上游变动，但不必逐提交合并。录音、播放、保存、崩溃和构建兼容修复应及时评估；较大新功能先观察稳定性。只更新说明或截图时可等待下次同步，不必等待重大版本才累计合并所有修复。

同步需记录原基线、目标提交、本地重叠改动、处理方式与验证范围。优先复用现有测试：`test_portability.py`、`compatibility.praat`、`run_script_checks.py`、`run_analysis_regressions.py`、`run_input_format_regressions.py`；涉及 Windows 编辑器测量时运行 `run_editor_measurements.py`。界面、录音设备及跨平台实机未验证的部分应明确说明，不以静态检查代替实测。

`--FULL-TRUST` 仅用于已审阅、隔离的测试脚本及样本，测试产物放在独立验证目录。研究数据通过副本测试，不能为验证而改写研究原文件。不自动操作录音录像、系统音量或用户正在使用的应用。检查通过后清理本轮原型、日志、缓存及生成数据，不删除用户的已有包、数据、配置或备份。

## 构建、tag 与发布

- 普通分支 push 和 PR 不触发完整构建。保留两个工作流。`release.yml` 是发布入口，由 `v*-jeoitim.*` tag 或手动指定已有发行 tag 启动。`build-cross-platform.yml` 只供它调用。优先在本机或 WSL 做依赖试验，避免为一次性测试增加常驻工作流。
- 发布前核对 `sys/praat_zh_version.h`、关于页、打包路径、`docs/release-notes-<tag>.md` 和目标提交。合入后从干净主线创建附注 tag。Windows x64、Linux x64 验证通过即可生成草稿，核对两个运行包、项目源码、影音源码和 `SHA256SUMS.txt`。正式公开是单独步骤，之后核对公开下载和 Latest 指向。
- macOS 单独构建。运行机不足时整个 Actions 运行可能标红，分别检查必需构建、草稿和附件状态。macOS 失败不阻塞其余平台发布，发行说明注明缺包。补发优先重跑失败任务，或在 Prepare modified release 选择原 tag、勾选 `mac_only`，按需切换运行机。检查 `attach-mac` 只追加缺失的通用包及独立 `.sha256`，不覆盖已有附件。启用不可变发行时需在公开前备齐附件。
- 删除临时 YAML 后，Actions 侧栏仍可能保留旧工作流。获准清理时先核实仓库、工作流路径、分支、运行 ID 和产物用途，仅删除已废弃的试验记录。保留正式发布记录及补发入口，清理后复核侧栏。

用户要求“纯仓库处理／不 tag／不发布”时，只做本地构建、验证、镜像更新及 PR 合入，不能为了验证创建候选 tag、手动启动发布工作流或发布版本。只有用户明确要求版本发布时才创建新 tag；旧 tag、附件和 release 不覆盖。发布文案沿用此前结构，按实际变更与验证结果更新。

## 修改版功能需保留

- 保留上游现代控件、右键菜单、播放器、编辑器快捷按钮与汉化手册。
- 配置使用程序旁的 `settings`，结果使用 `data`；macOS 使用 `.app` 所在目录。不可写时应提示，不回退到用户配置目录；显式 `--pref-dir` 和用户选择的输出位置继续有效。不向 `C:\scrpt` 部署资源。
- 增强脚本的特殊处理不能仅因写回或删行而删除。19 份测量脚本有意把全部空格转制表符、合并连续分隔符、移除空行并写回用户选中的文本，先保存原始字节备份；字段内空格也作分隔符，空单元格不保留。原生 Table 不执行文本格式化。字符筛选继续另存结果。
- 自动 TextGrid 标注可按用户选项写回输入目录；异常值删除、声韵调分组及拟音转换等依原设计保留。不明确的用途先对照原脚本，仍拿不准再问用户。
- 改过的增强脚本注明 jeoitim 的修改，保留原作者署名。贝先明、向柠提供的汉化及自定义内容注明来自公众号“实验语音学与praat软件”的源码和安装包；KasumiKitsune 使用完整名字。
- 关于页保持图标、标语“电脑上的语音实验台”和清晰简洁的组件／作者署名，不加入术语优先等维护说明。

### 编辑器、术语与内置脚本

- 以贝先明 6.1 版用词为准，保留“语图、基频、音强、共振峰、脉冲”。编辑 `localization/贝先明优先术语.json` 后运行 `python tools/build_bei_terms.py`，提交生成的 `sys/praat_bei_terms.inc`，用同一命令加 `--check` 复核。检查简繁、英文、旧命令别名，以及菜单和底部分析复选框能否双向同步。
- 声音编辑器最右侧的“常用”菜单保留测量幅度积、频带能量、基频、共振峰，依次对应主键盘 Alt+1～4（macOS 为 Option+1～4）。快捷键和菜单应打开相同参数窗。单独打开 TextGrid 保持上游行为。涉及这些入口时在 Windows 运行 `tests/chinese/run_analysis_controls.py`。
- 塞擦音测量保留 8 列和默认 13 列两种输出。追加时避免混列，统计兼容历史混列表并只读前 8 列。回归覆盖双选区、TextGrid 超出声音范围和静音裁剪保留短有声段。
- 仅随包菜单入口在相对路径、脚本执行文本和关联工具校验通过后免去当次信任确认。表单提交时再次校验。外部脚本、编辑器、命令行及校验失败时沿用原机制。修改菜单脚本、注册路径或 `assets/platform/*.py` 后，先审阅实际执行内容及依赖，再运行 `python tools/build_bundled_trust.py`，提交 `sys/praat_bundled_hashes.inc` 并重编主程序。用 `--check` 检查清单，Windows 另跑 `tests/chinese/run_menu_trust.py`。不要通过全局授信消除弹窗。

### 影音工作台与发行依赖

- Praat 菜单与 Windows 根目录的 `影音工作台.bat` 共用便携运行时和 `data`。保留工作台的手动启停、画面预览、电平、定位试听、剪辑、批处理和音量确认。声音来源初始关闭，水印默认留空。录制不调整系统音量。
- `jeoitim.3` 基线为 CPython 3.14.10、ffpyplayer 4.5.4 与 Bytedeco FFmpeg 6.1.1-1.5.10 GPL。版本和哈希以 `tools/bundle_runtime.py`、`tools/runtime/requirements.txt`、`tools/build_media_cli.py` 为准。四种目标架构共用预编译包来源，每个架构保留一套供播放器和命令行共用的八个库及 ffmpeg、ffprobe。无需 Java、Conda、独立 ffplay 或旧版 PyInstaller 工具。避免在 Actions 重编 FFmpeg。
- 升级时逐架构核对 ABI、实际加载路径、Linux RPATH、macOS 动态库引用和签名。检查被替换的 wheel 库及其专用依赖没有混入成品。曾发现 Unix wheel 标记为 `nonfree and unredistributable`，遇到此标记停止分发。校验下载哈希、构建配方与库报告的许可，更新 `tools/runtime/media-sources.txt`、`media-licenses.txt`、`THIRD_PARTY_NOTICES.md` 及对应源码附件。预编译包仍有再分发义务。
- 带声音录像先预热音频，再按首帧采集时间和音频样本估算起点，确认时间重叠后进入录制。编码进度不可用作采集时间。合成按画面长度裁剪或补静音，另用闪光与脉冲检查内容同步。预览控件先销毁再释放图片，停止后清理定时器和采集资源，回调异常后仍须处理保存和关闭事件。
- 使用新打包目录，明确用户实际启动的目录。更新已有预览包时备份被替换的文件，保留 `settings`、`data` 和用户文件，同时核对主程序、脚本和运行时，避免只验证隔离包却留下旧入口。
- 用包内 Python 运行 `tests/chinese/probe_media_runtime.py`、`test_recorder.py` 和隐藏窗口 `test_studio.py`，将 `PRAAT_TEST_FFMPEG` 指向包内程序，另跑 `test_media_jobs.py` 和 Windows 的 `test_studio_bat.py`。覆盖连续五轮启停、取消关闭、保存退出、WAV 定位播放、长关键帧间隔、中文水印及特殊路径。合成音画偏差阈值为 80 毫秒。WSL 可在隔离目录清空子进程 PATH 验证随包解码和合成，不能据此宣称实机回环、桌面授权或 macOS 已验证。
- Linux 现有录屏使用 X11，摄像头使用 V4L2。Wayland 下保留明确提示。若后续支持，优先在 Linux 采集端接入 XDG ScreenCast Portal 和 PipeWire，先完成授权再启动声音输入，复用已有预览、编码和混录。覆盖取消、撤权、重复录制、时间戳和分辨率变化，勿把 XWayland 的 DISPLAY 当作完整桌面录制能力。

## 文档与仓库整洁

根目录只维护一份用户说明 `README.md`；打包脚本也使用它，并包含其引用的本地预览图片。维护规则统一写在根目录 `AGENTS.md`，不维护另一个小写文件或中转文件。用户文档面向用户和贡献者，不写成针对维护者个人的对话。

保留现有文件换行方式，避免整个源文件出现无意义格式差异。源码、第三方来源和验证说明随改动更新。不要提交编译产物、验证样本、缓存或本地配置。

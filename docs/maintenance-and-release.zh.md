# 开发与发布指南

本指南对应 Jeoitim/praat-chinese-modified。开发分支为 `jeoitim-modified`，唯一同步上游为 KasumiKitsune/praat-simplified-chinese 的 `modern` 分支。发布版本从干净提交创建附注 tag，经三平台构建和附件检查后公开。以下命令供后续维护与发版参考。

## 1. 发布版本怎么命名

修改版 tag 示例为 `v7.0.03-jeoitim.1`。其中 `7.0.03` 是 Praat 基础版本，`jeoitim.1` 是该基础版本的第一次修改。这个命名与原 Praat 和 KasumiKitsune 的 tag 分开。

同一基础版本的修复递增修订号，例如 `v7.0.03-jeoitim.2`。上游切换到新 Praat 版本后，再更新基础部分。首次公开测试可使用 `v7.0.03-jeoitim.1-rc.1`，并在 GitHub 标记为 prerelease。

每次发版应记录 tag、修改提交、上游基线提交、编译工具链和文件 SHA-256。“关于 Praat 修改版…”同时显示基础版本和完整发行版本号，检查更新时使用完整发行版本号。两者应与 Release 标题及说明一致。

## 2. 构建与草稿发布流程

普通分支与 PR 只做本地验证。发布工作流由修改版 tag 或手动选择已有 tag 启动，再调用三平台构建与验证流程。草稿说明来自对应版本的发行说明文件，正式公开需另行操作。

## 3. 首次发布步骤

### 3.1 固定发布提交

先完成所有修改的提交与推送，确认工作区干净、分支正确：

```powershell
git switch jeoitim-modified
git status --short
git log -1 --oneline
git pull --ff-only origin jeoitim-modified
```

仓库默认开发分支为 `jeoitim-modified`。发行 tag 应从该分支上已验证的修改提交创建；使用其他分支工作时，先确认 tag 指向的内容属于修改版。

### 3.2 构建并检查完整目录

打包使用 uv 0.13.7 生成便携 CPython 3.14.10 与带哈希的锁定依赖。使用新输出目录，避免混入旧版程序和用户数据。打包只下载校验指定的预编译影音组件，不在 Actions 编译 FFmpeg。

```powershell
.\build-windows.ps1
```

关闭占用同一路径的程序后再构建。检查 `dist/PraatChineseModified-7.0.03-jeoitim.3`，至少应包含：

```text
PraatChineseModified.exe
影音工作台.bat
assets/
  legacy/
  data/
  fonts/
  platform/
  docs/
  icon.png
libwinpthread-1.dll
runtime/x64/python/
runtime/x64/packages/share/ffpyplayer/ffmpeg/bin/
README.md
THIRD_PARTY_NOTICES.md
gpl-3.0.txt
```

在一个新的目录解压测试，检查中文界面、增强菜单、声音编辑器、播放器、手册、关于页、结果输出和中文路径。还应使用自己的实际音频素材复核常用脚本。对外发布仅提供已完成相应验证的平台包，并记录设备功能的实际测试范围。

运行 tests/chinese/probe_media_runtime.py 核对完整包的输入格式、滤镜、编码器和 GPL 标记。检查发行附件含对应版本的影音源码及构建脚本，详见[第三方组件说明](../THIRD_PARTY_NOTICES.md)。

### 3.3 创建附注 tag 与附件

普通分支推送及 PR 不触发完整构建。推送 `v*-jeoitim.*` tag 会统一启动发布流程，验证 tag、构建并测试三平台、生成源码与校验清单，最后创建草稿 Release；`-rc.*` tag 自动标记为候选版。跨平台构建工作流只供发布流程调用，避免同一 tag 在两个工作流重复编译。也可在 Actions 的 Prepare modified release 中手动指定已有 tag；已有的正式 release 不会被覆盖。

Windows、Linux、项目源码和影音源码是必需附件。macOS 独立构建，不阻塞草稿和正式发布。若 macOS 缺少运行机或构建失败，可以重跑失败任务。成功后自动向同一版本补充通用包及独立的 .sha256 文件。也可手动运行 Prepare modified release，选择同一 tag 并勾选 mac_only，按需切换运行机。补传仅适用于允许追加附件的版本。遇到已有同名附件时不覆盖。若仓库启用了不可变发行，需在公开前等齐附件。

使用自动发布流程时，不需要再执行下面的手动打包与创建草稿步骤。以下命令作为本地构建和手动发布的备用方式。

下面示例使用 v7.0.03-jeoitim.3。若它已经存在，应选择下一修订号。

```powershell
$releaseTag = 'v7.0.03-jeoitim.3'
git tag -a $releaseTag -m "Praat 修改版 $releaseTag"
git push origin $releaseTag

$releaseFolder = Join-Path (Get-Location) "dist/releases/$releaseTag"
New-Item -ItemType Directory -Path $releaseFolder -Force | Out-Null

$runtimeZip = Join-Path $releaseFolder "PraatChineseModified-$releaseTag-Windows-x64.zip"
$sourceZip = Join-Path $releaseFolder "PraatChineseModified-$releaseTag-source.zip"
Compress-Archive -LiteralPath 'dist/PraatChineseModified-7.0.03-jeoitim.3' -DestinationPath $runtimeZip
git archive --format=zip --prefix=PraatChineseModified-source/ "--output=$sourceZip" $releaseTag

$mediaZip = Join-Path $releaseFolder 'PraatChineseModified-media-sources.zip'
python tools/build_media_cli.py $mediaZip
$checksumFile = Join-Path $releaseFolder 'SHA256SUMS.txt'
$checksumLines = Get-FileHash -LiteralPath $runtimeZip,$sourceZip,$mediaZip -Algorithm SHA256 |
    ForEach-Object { $_.Hash.ToLowerInvariant() + '  ' + [System.IO.Path]::GetFileName($_.Path) }
[System.IO.File]::WriteAllText($checksumFile, ($checksumLines -join "`n") + "`n", [System.Text.UTF8Encoding]::new($false))
```

源码包从 tag 生成，避免把工作区中的临时文件或未提交修改混进附件。运行包和源码包应对应同一份经过验证的代码；不要把旧构建目录和新的 source tag 拼在一起。

### 3.4 先创建草稿 Release

编辑 `docs/release-notes-v7.0.03-jeoitim.3.md`，确认内容与实际验证范围一致。然后执行：

```powershell
gh release create $releaseTag $runtimeZip $sourceZip $mediaZip $checksumFile `
  --repo Jeoitim/praat-chinese-modified `
  --verify-tag `
  --draft `
  --title "Praat 修改版 $releaseTag" `
  --notes-file docs/release-notes-v7.0.03-jeoitim.3.md
```

候选版在创建时再加 `--prerelease`。`--verify-tag` 要求 tag 已在远程存在，防止 CLI 自动在默认分支创建另一个 tag。

打开草稿页面，核对 tag 提交、附件、校验值、署名、许可和已知限制。确认后在网页点击发布，或执行：

```powershell
gh release edit $releaseTag --repo Jeoitim/praat-chinese-modified --draft=false
```

已发布版本出现问题时发布下一修订号，不移动原 tag，也不覆盖旧附件。若启用 GitHub 的 immutable releases，应先把全部附件传到草稿，再发布。

GitHub 官方说明：[创建 Release](https://cli.github.com/manual/gh_release_create)、[管理 Release](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)。

## 4. 跟进上游的工作流

### 4.1 分支职责

| 分支 | 用途 |
| :--- | :--- |
| `modern` | 保留 KasumiKitsune modern 的镜像，不加入本项目修改 |
| `jeoitim-modified` | 日常开发、构建和发布修改版 |
| `codex/sync-modern-日期` | 处理某次上游同步，完成检查后合入修改分支 |
| 发行 tag | 固定已发布版本，不随开发分支移动 |

同步对象必须是 `upstream/modern`。GitHub 的普通 Sync fork 或 `gh repo sync` 默认可能跟随上游默认 `master`，不能不加区分地用于本项目。

### 4.2 同步步骤

先确认工作区干净，再更新上游镜像：

```powershell
git fetch upstream
git switch modern
git merge --ff-only upstream/modern
git push origin modern
```

然后从修改分支建立一次独立的同步分支。把日期换成实际同步日期：

```powershell
git switch jeoitim-modified
git pull --ff-only origin jeoitim-modified
git switch -c codex/sync-modern-20261019
git merge --no-ff modern
```

解决冲突时优先保留上游的算法和平台修复，再复核本项目的资源路径、菜单层级、术语表、关于页及构建脚本。当前克隆较浅；遇到缺少合并历史的提示时，按需要补充历史，不使用强制同步覆盖修改分支。

完成构建、兼容测试和实际素材检查后，把同步分支推到自己的仓库，通过 PR 合入 `jeoitim-modified`。PR 的目标是本 fork，而不是 KasumiKitsune 的仓库。

```powershell
git push -u origin codex/sync-modern-20261019
gh pr create --repo Jeoitim/praat-chinese-modified `
  --base jeoitim-modified --head codex/sync-modern-20261019
```

修改版主线通过本仓库 PR 接收功能与同步变更。上游同步 PR 必须使用 Create a merge commit，不能 squash 或 rebase，以保留上游提交的祖先关系；普通独立功能 PR 可 squash。已公开的修改分支采用 merge 同步，保留发布提交的历史关系。不要为了跟进上游对发布历史反复 rebase，也不要强推覆盖已有 tag。确认上游重要更新后再同步，比每次提交都直接合入发布分支更容易验证。

参考：[GitHub 的 fork 同步说明](https://docs.github.com/en/pull-requests/how-tos/work-with-forks/syncing-a-fork)。

## 5. 跨平台构建与验证

Windows 使用 MinGW-w64 / MSYS2，Linux 使用 GTK 与系统音频库，macOS 使用版本匹配的官方 Xcode 工程。依赖、架构选择、完整资源打包、签名及设备限制见 [跨平台指南](cross-platform.zh.md)。

每个平台应使用独立检出或构建目录，避免复用其他平台的目标文件。发布正式 macOS 包时，需要维护者自己的签名与公证；Linux 包需要检查目标发行版的库依赖。Windows ARM64 和其他架构尚无本项目验证记录，不应将 x64 辅助工具视作其他架构的原生实现。

界面适配和算法测试分开记录：GTK/Cocoa 的外观不会自动获得 Win32 的现代控件样式。麦克风、摄像头、回环音源和桌面录制需有实际设备记录后再声明支持。

## 6. 2026-12-26 同步与术语复核

同步从 modern 的 17b9c1d82 到 3c9099348，修改版原主线为 47503fd5c。双方共同改动 16 个文件。8 个冲突文件中，README 和发布工作流沿用本仓库，版本头保留程序名，Meson 保留本地模块，GuiShell 和翻译引擎接入上游语言切换，Ui 保留说明行完整高度，Whisper 采用上游等效宏。另核对自动合并的便携目录、脚本变量、菜单、更新链接与关于页。

贝先明、向柠提供的汉化和自定义内容来自公众号“实验语音学与praat软件”的源码与安装包。以 6.1 声音编辑器用词为准，在 localization/贝先明优先术语.json 中逐条维护。该文件也包括修改版窗口标题和兼容别名对应的译文。菜单标题与命令各有独立键，避免按二进制字符串邻接顺序推断对应关系。测量用语采用“语图、基频、音强”，手册关于感知音高的描述保留。

修改词表后执行 python tools/build_bei_terms.py，再用 python tools/build_bei_terms.py --check 检查。生成的 sys/praat_bei_terms.inc 随源码保存。上游 TSV 和嵌入表先加载，修改版词表最后覆盖显示文本，保留脚本原命令和已登记的旧译名。新词条同步检查简体、繁体、英文以及“常用”菜单。

Windows 上通过 tests/chinese/run_analysis_controls.py 检查独立测试进程中的菜单与复选框状态，参数为测试包可执行文件。脚本还检查旧关于命令与两个菜单入口是否共用同一窗口，比较四个快捷键和对应菜单打开的参数窗，并验证 TextGrid 不触发这些测量。另用 run_editor_measurements.py 检查双选区及 TextGrid 长于 Sound 时移出和移回声音范围的语图提取，run_analysis_regressions.py 检查新旧结果统计。测试只用专用验证目录和合成样本。

# 修改：jeoitim（Praat 修改版）。按贝先明 6.1 版保留两次选区，追加前核对旧数据列数。
# 已进行跨平台、便携路径或兼容性适配，与参考安装包中的原始脚本有差异；保留原作者署名。
legacyResourceDirectory$ = applicationDirectory$ + "/assets/legacy"
legacyDataDirectory$ = dataDirectory$
#本脚本由贝先明编写，经由praat汉化修改版测试通过。
#本脚本的功能是测量塞擦音数据，并将数据自动保存到软件所在文件夹下的data\affricate.txt中。
#请勿在其他praat软件上运行本脚本，因为有的语句是praat汉化修改版独有的。
#2021.09.30

#repeat;如果一个文件要测量多次，例如语调，则开放。
editorInfo$ = Editor info
fileName$ = extractLine$(editorInfo$,"Data name: ")
fileReadable = fileReadable("'legacyDataDirectory$'/affricateIPA.txt")
if fileReadable = 1
	endeditor
	Read from file: "'legacyDataDirectory$'/affricateIPA.txt"
	row = Search column: "affricate", fileName$
	if row != 0
		ipa$ = Get value: row, "IPA"
	else
		ipa$ = ""
	endif
	Remove
	select Sound 'fileName$'
else
	ipa$ = ""
endif

beginPause: "Set parameters"
	comment: "请确保采样率在22050Hz及以上"
	boolean: "print_title_of_data", 0
	boolean: "erase_all", 0
	boolean: "draw", 1
	comment: "附加 Sound 对象名和两段选区时间（13 列）"
	boolean: "include_metadata", 1
	sentence: "affricate", ipa$
clicked = endPause: "继续", 1
affricate$ = backslashTrigraphsToUnicode$(affricate$)
editor Sound 'fileName$'
if affricate$ = "affricate" or affricate$ = ""
	exit please set parameters correctly
endif

if index (affricate$, " ") or index (affricate$, tab$)
	exitScript: "塞擦音标签不能包含空格或制表符。"
endif
gapStart = Get start of selection
gapEnd = Get end of selection
if gapEnd = gapStart
	exit 您还没有选择gap区间。
endif
gap = gapEnd - gapStart
pause 请选择摩擦段区间，然后点击Continue
votStart = Get start of selection
votEnd = Get end of selection
if votEnd = votStart
	exit 您还没有选择摩擦段区间。
endif
vot = votEnd - votStart

endeditor
# 使用当前编辑器的对象名，避免在暂停期间误用对象窗口里的其他选择。
select Sound 'fileName$'
sourceId = selected ("Sound")
if erase_all = 1
	Erase all
endif
Axes... 0 8 0 24
Draw inner box
Text left... yes %Friction Index
Text bottom... yes %Duration Index
Marks left every... 1 2 yes yes yes
Marks bottom every... 1 1 yes yes yes
createDirectory: legacyDataDirectory$
select Sound 'fileName$'
editor Sound 'fileName$'
Extract selected sound (windowed)... slice Hamming 1 yes
endeditor
sliceId = selected ("Sound")
To Spectrum... yes
spectrumId = selected ("Spectrum")
endeditor
centreOfGravity = Get centre of gravity... 2
for j from 2 to 24
	critical_bandstart = Get bin number from frequency... 650*sinh((j-1)/7)+1
	critical_bandend = Get bin number from frequency... 650*sinh(j/7)
	critical_bandstart = round(critical_bandstart)
	critical_bandend = round(critical_bandend)
	dBAll = 0
	for i from critical_bandstart to critical_bandend
		dB = Bei 功率谱分贝值... i
		dBAll = dBAll + dB
	endfor
	x'j' = dBAll / (critical_bandend - critical_bandstart + 1)
endfor
energyDistribution$ = Bei 计算能量分布模式... 'x2' 'x3' 'x4' 'x5' 'x6' 'x7' 'x8' 'x9' 'x10' 'x11' 'x12' 'x13' 'x14' 'x15' 'x16' 'x17' 'x18' 'x19' 'x20' 'x21' 'x22' 'x23' 'x24'
length0 = length(energyDistribution$)
position0 = index(energyDistribution$,"	")
m$ = left$(energyDistribution$,position0-1)
s$ = right$(energyDistribution$,length0-position0)
m = 'm$'
s = 's$'
durationIndex = vot / gap
frictionIndex = m / s
header$ = "塞擦音	空白段时长	摩擦段时长	谱重心	离散度	谱重心（Hz）	时长指数	摩擦指数"
row$ = affricate$ + tab$ + fixed$ (gap, 3) + tab$ + fixed$ (vot, 3) + tab$ + energyDistribution$
... + tab$ + fixed$ (centreOfGravity, 0) + tab$ + fixed$ (durationIndex, 2) + tab$ + fixed$ (frictionIndex, 2)
width = 8
if include_metadata
	width = 13
	# 第九列来自 Sound 对象名。保留备份格式化规则所需的单字段形式。
	objectName$ = replace$ (fileName$, "%", "%25", 0)
	objectName$ = replace$ (objectName$, " ", "%20", 0)
	objectName$ = replace$ (objectName$, tab$, "%09", 0)
	header$ = header$ + tab$ + "文件名	gap起点	gap止点	VOT起点	VOT止点"
	row$ = row$ + tab$ + objectName$ + tab$ + fixed$ (gapStart, 3) + tab$ + fixed$ (gapEnd, 3)
	... + tab$ + fixed$ (votStart, 3) + tab$ + fixed$ (votEnd, 3)
endif
if draw = 1
	Text special... 'durationIndex' Centre 'frictionIndex' Half Times 10 0 'affricate$'
endif
endeditor
removeObject: sliceId, spectrumId
selectObject: sourceId
editor Sound 'fileName$'

output$ = legacyDataDirectory$ + "/affricate.txt"
@checkWidth: output$
if existingWidth <> 0 and existingWidth <> width
	output$ = legacyDataDirectory$ + "/affricate-" + string$ (width) + ".txt"
	@checkWidth: output$
	if existingWidth <> 0 and existingWidth <> width
		exitScript: "已有文件列数不同，请先移走：", output$
	endif
	appendInfoLine: "原文件列数不同，本次另存至 ", output$
endif
if needsNewline
	appendFileLine: output$, newline$, row$
else
	appendFileLine: output$, row$
endif
if print_title_of_data
	appendInfoLine: header$
endif
appendInfoLine: row$

procedure checkWidth: .path$
	existingWidth = 0
	needsNewline = 0
	if fileReadable (.path$)
		.contents$ = readFile$ (.path$)
		needsNewline = length (.contents$) > 0 and right$ (.contents$, 1) <> newline$
		.lines$# = splitBy$# (.contents$, newline$)
		for .line to size (.lines$#)
			.fields$# = splitByWhitespace$# (.lines$# [.line])
			.n = size (.fields$#)
			if .n > 0
				if (.n <> 8 and .n <> 13) or (existingWidth <> 0 and .n <> existingWidth)
					exitScript: "已有文件混列或列数异常，请先检查：", .path$
				endif
				existingWidth = .n
			endif
		endfor
	endif
endproc
# 修改：jeoitim（Praat 修改版）。
# 已进行跨平台、便携路径或兼容性适配，与参考安装包中的原始脚本有差异；保留原作者署名。
legacyResourceDirectory$ = applicationDirectory$ + "/assets/legacy"
legacyDataDirectory$ = dataDirectory$
#本脚本由贝先明编写，经由praat汉化修改版测试通过。
#本脚本的功能是调整录音音量。
#2022.11.06
# jeoitim：跨平台资源与外部工具适配；算法来源署名保留。
form 调整系统音量
    comment 此操作调整系统默认设备的音量。
    choice action 1
        button 打开系统音量设置
        button 静音
        button 最大音量
endform
runSubprocess: toolsPython$, "-I", "-B", applicationDirectory$ + "/assets/platform/launcher.py", "volume", dataDirectory$, "recording", string$(action), applicationDirectory$

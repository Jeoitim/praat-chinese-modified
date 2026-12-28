# 修改：jeoitim。原功能由贝先明编写，来自公众号“实验语音学与praat软件”。
# 统一录制、剪辑、转换与音量界面。仅启动窗口，不启动采集。
runSubprocess: toolsPython$, "-I", "-B", applicationDirectory$ + "/assets/platform/launcher.py", "open", dataDirectory$, ffmpegExecutable$

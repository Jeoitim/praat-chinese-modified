# 修改：jeoitim（Praat 修改版）。
# 已进行跨平台、便携路径或兼容性适配，与参考安装包中的原始脚本有差异；保留原作者署名。
legacyResourceDirectory$ = applicationDirectory$ + "/assets/legacy"
legacyDataDirectory$ = dataDirectory$
#本脚本由贝先明编写，经由praat汉化修改版测试通过。
#本脚本的功能是打开常见的几个程序（记事本、word、excel、powerpoint、dos、ie、edge）。
#2021.08.13
# jeoitim：跨平台资源与外部工具适配；算法来源署名保留。
form 打开常用程序
    choice application 1
        button 文本编辑器
        button 文字处理
        button 电子表格
        button 演示文稿
        button 终端
        button 浏览器
endform
runSubprocess: toolsPython$, "-I", "-B", applicationDirectory$ + "/assets/platform/launcher.py", "application", dataDirectory$, string$(application)

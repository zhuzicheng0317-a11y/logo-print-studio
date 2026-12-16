Windows 10/11（64 位 x86_64）首次准备：
1. 从 https://www.python.org/downloads/ 安装 Python 3.12（64 位，保留 Python Launcher）。
2. 从 https://www.msys2.org/ 安装 MSYS2，使用默认路径 C:\msys64。
3. 打开 MSYS2 UCRT64 终端，按官方提示更新：
   pacman -Syu
   如提示关闭窗口，重新打开 UCRT64，再执行：
   pacman -Syu
   pacman -S --needed mingw-w64-ucrt-x86_64-potrace mingw-w64-ucrt-x86_64-cairo
4. 双击 start-logo.cmd。程序会安装 Python 依赖、检查原生库，然后打开本机网页。
5. 保持终端运行，在固定团队网站选择 Logo 并发送到本机。首次安装需要网络。
若安装路径不同，设置 LOGO_NATIVE_BIN 为 UCRT64 bin 文件夹后重新运行。
本包不内置 Python、MSYS2 或任何 API Key；实际 Windows 安装仍需在同事电脑验收。

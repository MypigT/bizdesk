"""PyInstaller 打包后端为单文件 exe：python build_exe.py

产物：server/dist/bizdesk-server.exe
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRONTEND = HERE.parent / "web" / "dist"

cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm", "--clean",
    "--onefile",
    "--name", "bizdesk-server",
    "--distpath", str(HERE / "dist"),
    "--workpath", str(HERE / "build"),
    "--specpath", str(HERE),
    "--collect-all", "uvicorn",
    "--add-data", f"{FRONTEND};web/dist",
    "run_server.py",
]

if __name__ == "__main__":
    if not FRONTEND.exists():
        sys.exit("请先在 web/ 下执行 npm run build")
    subprocess.check_call(cmd, cwd=HERE)
    print("\n完成：", HERE / "dist" / "bizdesk-server.exe")

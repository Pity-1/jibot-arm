"""用本机 GCC 编译并运行 App 离线测试，所有编译产物存入临时目录。"""
from pathlib import Path
import subprocess
import tempfile

TESTS = Path(__file__).resolve().parent
MODULES = ("action", "flash", "global", "k210", "kinematics", "main", "servo", "usart", "vision")


def main():
    sources = [f"../App/Src/app_{name}.c" for name in MODULES]
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "test_control.exe"
        subprocess.run(
            ["gcc", "-std=c11", "-Imock", "-I../App/Inc", "test_control.c",
             *sources, "-lm", "-o", str(binary)],
            cwd=TESTS, check=True,
        )
        subprocess.run([str(binary)], cwd=tmp, check=True, timeout=30)


if __name__ == "__main__":
    main()

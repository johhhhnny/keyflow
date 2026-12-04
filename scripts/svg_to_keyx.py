#!/usr/bin/env python3
"""历史入口的薄壳：真正的实现在 `svg2keyx/cli.py`（打包后就是 `keyflow` 命令）。

直接跑这个脚本仍然可用：
    python scripts/svg_to_keyx.py <ppt-master 项目目录> -o out.keyx
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from svg2keyx.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

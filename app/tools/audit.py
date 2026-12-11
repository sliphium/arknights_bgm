"""发布前自检：确认仓库里没有音频/截图/大文件。

    start.bat audit

检查 git **已跟踪** 的文件（也就是会 push 上去的东西）：
* 有没有音频（mp3/wav/ogg/flac/m4a/ncm...）
* 有没有游戏截图、裁剪模板
* 有没有超过 2MB 的文件
* 有没有把 .venv / state.json / config.json 提交进去

只读检查，不修改任何东西。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

AUDIO_RE = re.compile(r"\.(mp3|wav|ogg|flac|m4a|aac|ncm|mflac|qmc0|qmcflac)$", re.I)
IMAGE_RE = re.compile(r"\.(png|jpe?g|bmp|webp)$", re.I)
BAD_PATH_RE = re.compile(r"(^|/)(\.venv|__pycache__|shots)(/|$)|(^|/)(state|config)\.json$", re.I)
MAX_BYTES = 2 * 1024 * 1024


def _git(*args):
    try:
        out = subprocess.run(["git"] + list(args), cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace")
    except FileNotFoundError:
        return None
    if out.returncode != 0:
        return None
    return out.stdout


def main(argv=None) -> int:
    files = _git("ls-files")
    if files is None:
        print("这个目录不是 git 仓库（或者没装 git）")
        return 1
    files = [f.strip().strip('"') for f in files.splitlines() if f.strip()]
    print(f"仓库已跟踪文件：{len(files)} 个\n")

    problems = []
    audio = [f for f in files if AUDIO_RE.search(f)]
    images = [f for f in files if IMAGE_RE.search(f)]
    bad_paths = [f for f in files if BAD_PATH_RE.search(f)]
    big = []
    for f in files:
        p = os.path.join(ROOT, f)
        if os.path.isfile(p) and os.path.getsize(p) > MAX_BYTES:
            big.append((f, os.path.getsize(p)))

    if audio:
        problems.append(("音频文件", audio))
    if images:
        problems.append(("图片/截图", images))
    if bad_paths:
        problems.append(("不该提交的路径", bad_paths))
    if big:
        problems.append(("超过 2MB", [f"{f} ({s // 1024} KB)" for f, s in big]))

    if not problems:
        print("通过：仓库里没有音频、没有截图、没有大文件。")
        print("别人 clone 下来是一个纯代码仓库，音频需要他们自己准备。")
        return 0

    print("发现问题：")
    for label, items in problems:
        print(f"\n  [{label}] {len(items)} 个")
        for it in items[:20]:
            print(f"    {it}")
        if len(items) > 20:
            print(f"    ... 还有 {len(items) - 20} 个")
    print("\n处理办法：")
    print("  git rm --cached <文件>      从仓库移除（本地文件保留）")
    print("  然后检查 .gitignore 是否覆盖它")
    return 1


if __name__ == "__main__":
    sys.exit(main())

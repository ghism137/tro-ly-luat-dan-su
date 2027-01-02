"""Tra quan hệ trong code bằng Graphify, chạy hoàn toàn trên máy, không gọi model. Luật: `.Agent/rules/code-graph.md`.

Chạy từ gốc worktree đang làm (mỗi worktree có đồ thị riêng ở `graphify-out/`, không commit):

    python .Agent/scripts/codegraph.py def NAME            # định nghĩa ở đâu
    python .Agent/scripts/codegraph.py callers NAME        # ai gọi; tên trùng thì dùng FILE:NAME
    python .Agent/scripts/codegraph.py callees NAME        # hàm này gọi những gì
    python .Agent/scripts/codegraph.py affected NAME       # sửa thì ảnh hưởng đâu; dùng cho class
    python .Agent/scripts/codegraph.py tests NAME          # test nào chạm tới
    python .Agent/scripts/codegraph.py importers FILE      # file nào import
    python .Agent/scripts/codegraph.py outline FILE        # các hàm trong file, kèm số dòng
    python .Agent/scripts/codegraph.py chain FROM TO       # đường gọi từ FROM tới TO
    python .Agent/scripts/codegraph.py update              # chỉ dựng lại đồ thị

Code đổi từ lần dựng trước thì tự dựng lại rồi mới trả lời. Mã thoát của Graphify giữ nguyên: 0 có kết quả, 3 tên trùng,
4 không thấy; 2 là công cụ không dùng được, khi đó dùng grep.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

VERSION = "0.9.139"
COMMANDS = ("def", "callers", "callees", "affected", "tests", "importers", "outline", "chain")
CODE = {".py", ".js", ".jsx", ".ts", ".tsx", ".ps1"}
STAMP = Path("graphify-out") / ".codegraph_stamp"
MISS_LINES = 15  # tên chung như `join` có hàng trăm dòng trùng chữ


def fail(message: str) -> None:
    print(f"codegraph: {message} Dùng grep thay thế.", file=sys.stderr)
    sys.exit(2)


def graphify(root: Path, *args: str) -> subprocess.CompletedProcess:
    # Bỏ API key khỏi môi trường và tắt backend: Graphify tự chọn model theo key nó thấy (R-duyệt-model).
    env = {k: v for k, v in os.environ.items() if not k.upper().endswith("_API_KEY")}
    env |= {"GRAPHIFY_BACKEND": "none", "GRAPHIFY_QUERY_LOG_DISABLE": "1", "GRAPHIFY_VIZ_NODE_LIMIT": "0",
            "PYTHONUTF8": "1"}
    return subprocess.run([shutil.which("graphify"), *args], cwd=root, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def fingerprint(root: Path) -> str:
    """Băm tên, cỡ và giờ sửa của mọi file code; đổi, thêm hay xóa file đều làm khác đi."""
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=root, capture_output=True,
                         check=True).stdout.decode("utf-8")
    h = hashlib.sha256(VERSION.encode())
    for name in sorted(set(out.split("\0"))):
        path = root / name
        if path.suffix in CODE and path.is_file():
            st = path.stat()
            h.update(f"{name}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def refresh(root: Path) -> None:
    now, stamp = fingerprint(root), root / STAMP
    if (root / "graphify-out" / "graph.json").is_file() and stamp.is_file() and stamp.read_text("utf-8") == now:
        return
    print("codegraph: code đã đổi, đang dựng lại đồ thị...", file=sys.stderr)
    done = graphify(root, "update", ".", "--no-cluster")
    if done.returncode != 0:
        fail(f"dựng đồ thị lỗi: {(done.stderr or done.stdout).strip()[-400:]}")
    stamp.write_text(now, encoding="utf-8")


def shorten(text: str) -> str:
    """Cắt phần đối chiếu rg (dòng trùng chữ mà đồ thị không có) còn MISS_LINES dòng, nói rõ đã cắt bao nhiêu."""
    lines = text.splitlines()
    start = next((i + 1 for i, line in enumerate(lines) if line.startswith("rg found")), None)
    if start is None or len(lines) - start <= MISS_LINES:
        return text.rstrip()
    cut = len(lines) - start - MISS_LINES
    return "\n".join([*lines[:start + MISS_LINES], f"  ... còn {cut} dòng trùng chữ chưa in, CHƯA kiểm; lọc bằng importers hoặc grep"])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if not args or args[0] not in (*COMMANDS, "update"):
        print(__doc__)
        sys.exit(0 if args in ([], ["--help"], ["-h"]) else 2)
    if shutil.which("graphify") is None:
        fail(f"chưa cài Graphify (uv tool install graphifyy=={VERSION}).")
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, encoding="utf-8")
    if top.returncode != 0:
        fail("không đứng trong repo git.")
    root = Path(top.stdout.strip())
    found = graphify(root, "--version").stdout.strip()
    if VERSION not in found:
        fail(f"cần Graphify {VERSION}, máy đang có '{found}'.")
    refresh(root)
    if args[0] == "update":
        print("codegraph: đồ thị đã mới.")
        return
    done = graphify(root, *args)
    if done.stdout.strip():
        print(shorten(done.stdout))
    if done.stderr.strip():
        print(done.stderr.strip(), file=sys.stderr)
    hits = [x for x in done.stdout.splitlines() if x and not x.startswith((" ", "rg found", "note:", "no "))]
    if args[0] in ("callers", "tests") and done.returncode == 0 and not hits:
        print("codegraph: đồ thị không có kết quả; KHÔNG có nghĩa là không ai dùng. Xem `affected` rồi kiểm bằng grep.")
    sys.exit(done.returncode)


if __name__ == "__main__":
    main()

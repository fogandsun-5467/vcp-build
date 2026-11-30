#!/usr/bin/env python3
"""让 build-tdb-migrator.js 在 clone TriviumDB 后调用 musl statx 补丁脚本。幂等。"""
import sys, pathlib
p = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "scripts/build-tdb-migrator.js")
s = p.read_text()
needle = "        call('git', ['checkout', '--detach', commit]);"
if needle not in s:
    if "patch-triviumdb-musl.py" in s:
        print("[skip] 已打过补丁")
        raise SystemExit(0)
    raise SystemExit("[FATAL] 未找到 checkout 锚点")
add = needle + "\n        call('python3', [path.join(__dirname, 'patch-triviumdb-musl.py'), temp]);"
p.write_text(s.replace(needle, add, 1))
print("[ok] build-tdb-migrator.js 已在 clone 后打 musl 补丁")

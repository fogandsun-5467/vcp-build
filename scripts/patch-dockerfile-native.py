#!/usr/bin/env python3
"""
给 VCPToolBox 的 Dockerfile 打补丁（幂等）：

1. build 阶段末尾注入"基线原生模块"，覆盖 npm 预编译产物：
   - skia.linux-x64-musl.node       -> @napi-rs/canvas-linux-x64-musl
   - triviumdb.linux-x64-musl.node  -> triviumdb
   并断言 canvas 版本确为 0.1.80（基线产物按该版本源码编译）

2. final 阶段补 COPY ToolConfigs / TVStxt（源码里有，原 COPY 白名单漏了）

用法： python3 patch-dockerfile-native.py <Dockerfile 路径>
"""

import sys
import pathlib

INJECT_MARK = "# >>> 基线原生模块注入（J3160 适配） >>>"
INJECT = """
# >>> 基线原生模块注入（J3160 适配） >>>
# .node 由 vcp-build 的 native-baseline job 用基线指令集重编，覆盖 npm 预编译产物
# 注意：插件目录（如 Plugin/VCPClawMail）可能自带一份 npm 官方 canvas（带 AVX），
# 它不被顶层 node_modules 覆盖，会在插件加载时直接 SIGILL，这里一并替换。
COPY baseline/ /tmp/baseline/
RUN set -e && \\
    node -e "const v=require('/usr/src/app/node_modules/@napi-rs/canvas/package.json').version; if(v!=='0.1.80'){console.error('canvas 版本不是 0.1.80，实际 '+v);process.exit(1)}" && \\
    cp /tmp/baseline/skia.linux-x64-musl.node ./node_modules/@napi-rs/canvas-linux-x64-musl/skia.linux-x64-musl.node && \\
    cp /tmp/baseline/triviumdb.linux-x64-musl.node ./node_modules/triviumdb/triviumdb.linux-x64-musl.node && \\
    find /usr/src/app -path "*/@napi-rs/canvas-linux-x64-musl/skia.linux-x64-musl.node" -not -path "/usr/src/app/node_modules/*" > /tmp/nested_canvas.txt && \\
    while read -r f; do cp /tmp/baseline/skia.linux-x64-musl.node "$f"; echo "[baseline] 替换插件内嵌 canvas: $f"; done < /tmp/nested_canvas.txt && \\
    rm -rf /tmp/baseline
# <<< 基线原生模块注入 <<<
"""

COPY_ANCHOR = "COPY --from=build /usr/src/app/AdminPanel-Vue/dist ./AdminPanel-Vue/dist"
COPY_ADD = """
# 工具调用配置与提示词（源码里有货，原 COPY 白名单漏了，缺了会静默失灵）
COPY --from=build /usr/src/app/ToolConfigs ./ToolConfigs
COPY --from=build /usr/src/app/TVStxt ./TVStxt
"""


def main() -> int:
    path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "Dockerfile")
    if not path.exists():
        print(f"[FATAL] 找不到 {path}")
        return 1

    text = path.read_text(encoding="utf-8")

    if INJECT_MARK in text:
        print("[skip] 原生模块注入已存在")
    else:
        stage2 = "# =================================================================\n# Stage 2"
        if stage2 not in text:
            print("[FATAL] 找不到 Stage 2 标记")
            return 1
        text = text.replace(stage2, INJECT.strip("\n") + "\n\n" + stage2, 1)
        print("[ok] 已注入基线原生模块覆盖步骤")

    if "COPY --from=build /usr/src/app/ToolConfigs" in text:
        print("[skip] ToolConfigs COPY 已存在")
    else:
        if COPY_ANCHOR not in text:
            print("[FATAL] 找不到 AdminPanel-Vue dist 的 COPY 锚点")
            return 1
        text = text.replace(COPY_ANCHOR, COPY_ANCHOR + COPY_ADD.rstrip("\n"), 1)
        print("[ok] 已补 COPY ToolConfigs / TVStxt")

    path.write_text(text, encoding="utf-8")
    print("[done] Dockerfile 补丁应用完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

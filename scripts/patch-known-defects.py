#!/usr/bin/env python3
"""修复两处有官方依据的缺陷（构建期补丁）。

1) /admin_api/rag-params 文件缺失时返回 500
   官方依据：docs/CONFIGURATION.md 说明 rag_params.json 为“可选（有默认值）”；
   同文件 createJsonConfigRoutes 已使用 readJsonFile(path, {}) 兜底；
   KnowledgeBaseManager.loadRagParams 缺文件时回退 { KnowledgeBaseManager: {} }。

2) 请求体 JSON 解析失败返回 HTML
   官方依据：docs/API_ROUTES.md §9.1 标准错误格式 {error,message,details}，
   §9.2 规定 400 为请求格式错误。

实现说明：按字节替换，只改动锚点所在片段，文件其余字节（含 CRLF/混合换行）原样保留。

用法：
    python3 patch-known-defects.py <源码根目录>            # 打补丁（幂等）
    python3 patch-known-defects.py <源码根目录> --check    # 只校验
"""

import sys
from pathlib import Path

REPLACEMENTS = [
    (
        "routes/admin/rag.js",
        """        try {
            const content = await fs.readFile(ragParamsPath, 'utf-8');
            res.json(cleanRagParams(JSON.parse(content)));
        } catch (error) { res.status(500).json({ error: 'Failed' }); }""",
        """        try {
            // 文件缺失时按官方默认值返回（rag_params.json 为可选配置）。
            res.json(cleanRagParams(await readJsonFile(ragParamsPath, { KnowledgeBaseManager: {} })));
        } catch (error) { res.status(500).json({ error: 'Failed', message: error.message }); }""",
        "rag-params 缺失时回退默认值",
    ),
]

INSERTIONS = [
    (
        "server.js",
        "    server = app.listen(port, () => {",
        """    // JSON 请求体解析失败时返回标准错误格式（docs/API_ROUTES.md §9.1 / §9.2）。
    app.use((err, req, res, next) => {
        if (err && err.type === 'entity.parse.failed') {
            return res.status(400).json({
                error: 'Bad Request',
                message: 'Invalid JSON body',
                details: err.message,
            });
        }
        next(err);
    });

""",
        "server.js 增加 JSON 解析错误中间件",
    ),
    (
        "adminServer.js",
        "app.listen(ADMIN_PORT, () => {",
        """// JSON 请求体解析失败时返回标准错误格式（docs/API_ROUTES.md §9.1 / §9.2）。
app.use((err, req, res, next) => {
  if (err && err.type === 'entity.parse.failed') {
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Invalid JSON body',
      details: err.message,
    });
  }
  next(err);
});

""",
        "adminServer.js 增加 JSON 解析错误中间件",
    ),
]


def variants(text: str):
    """同一段文本的 LF / CRLF 两种字节形态。"""
    return text.encode("utf-8"), text.replace("\n", "\r\n").encode("utf-8")


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check_only = "--check" in sys.argv
    root = Path(args[0] if args else ".").resolve()

    failed = []
    skipped = 0

    for rel, old, new, label in REPLACEMENTS:
        path = root / rel
        if not path.exists():
            failed.append(f"{rel}: 文件不存在")
            continue

        raw = path.read_bytes()

        if check_only:
            if not any(v in raw for v in variants(new)):
                failed.append(f"{rel}: 未生效 -> {label}")
            continue

        if any(v in raw for v in variants(new)) and not any(v in raw for v in variants(old)):
            print(f"[skip] {rel}: {label}（已生效）")
            skipped += 1
            continue

        hit = None
        for old_v, new_v in zip(variants(old), variants(new)):
            if raw.count(old_v) == 1:
                hit = (old_v, new_v)
                break

        if not hit:
            counts = [raw.count(v) for v in variants(old)]
            failed.append(f"{rel}: 锚点命中 {counts} 次（LF/CRLF，应为 1）-> {label}")
            continue

        path.write_bytes(raw.replace(hit[0], hit[1], 1))
        print(f"[ok] {rel}: {label}")

    for rel, anchor, block, label in INSERTIONS:
        path = root / rel
        if not path.exists():
            failed.append(f"{rel}: 文件不存在")
            continue

        raw = path.read_bytes()

        if check_only:
            if not any(v in raw for v in variants(block)):
                failed.append(f"{rel}: 未生效 -> {label}")
            continue

        if any(v in raw for v in variants(block)):
            print(f"[skip] {rel}: {label}（已生效）")
            skipped += 1
            continue

        applied = False
        # 插入块跟随文件自身的换行风格，避免 CRLF 文件里混入 LF 行
        block_v = variants(block)[1 if raw.count(b"\r\n") > 0 else 0]
        for anchor_v in variants(anchor):
            if raw.count(anchor_v) == 1:
                path.write_bytes(raw.replace(anchor_v, block_v + anchor_v, 1))
                print(f"[ok] {rel}: {label}")
                applied = True
                break

        if not applied:
            counts = [raw.count(v) for v in variants(anchor)]
            failed.append(f"{rel}: 锚点命中 {counts} 次（LF/CRLF，应为 1）-> {label}")

    if failed:
        print("\n[FAIL] 补丁未完成：")
        for item in failed:
            print("  - " + item)
        return 1

    print("\n[ok] 校验通过" if check_only else f"\n[ok] 补丁完成（跳过 {skipped} 项已生效）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

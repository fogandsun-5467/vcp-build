#!/usr/bin/env python3
"""把嵌入相关默认值固定为 bge-m3 / 1024 维 / 不发送 dimensions。

只改「环境变量缺省时的 fallback」，不写死最终值：
    config.env 或容器 ENV 一旦提供同名变量，仍以环境变量为准。

用法：
    python3 patch-embedding-defaults.py <源码根目录>            # 打补丁
    python3 patch-embedding-defaults.py <源码根目录> --check    # 只校验，不改文件
"""

import sys
from pathlib import Path

RULES = [
    (
        "KnowledgeBaseManager.js",
        "process.env.WhitelistEmbeddingModel || 'google/gemini-embedding-001'",
        "process.env.WhitelistEmbeddingModel || 'bge-m3'",
    ),
    (
        "KnowledgeBaseManager.js",
        "process.env.EmbeddingModelSig || process.env.WhitelistEmbeddingModel || 'gemini-embedding-2-preview'",
        "process.env.EmbeddingModelSig || process.env.WhitelistEmbeddingModel || 'bge-m3'",
    ),
    (
        "KnowledgeBaseManager.js",
        "parseInt(process.env.VECTORDB_DIMENSION) || 3072",
        "parseInt(process.env.VECTORDB_DIMENSION) || 1024",
    ),
    (
        "EmbeddingUtils.js",
        "process.env.EMBEDDING_SEND_DIMENSIONS || 'true'",
        "process.env.EMBEDDING_SEND_DIMENSIONS || 'false'",
    ),
    (
        "TDBKnowledge.js",
        "process.env.TDB_KNOWLEDGE_MODEL || process.env.WhitelistEmbeddingModel || 'google/gemini-embedding-001'",
        "process.env.TDB_KNOWLEDGE_MODEL || process.env.WhitelistEmbeddingModel || 'bge-m3'",
    ),
    (
        "TDBKnowledge.js",
        "process.env.VECTORDB_DIMENSION, 10) || 3072",
        "process.env.VECTORDB_DIMENSION, 10) || 1024",
    ),
]


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check_only = "--check" in sys.argv
    root = Path(args[0] if args else ".").resolve()

    failed = []
    for rel, old, new in RULES:
        path = root / rel
        if not path.exists():
            failed.append(f"{rel}: 文件不存在")
            continue

        text = path.read_text(encoding="utf-8")

        if check_only:
            if new not in text:
                failed.append(f"{rel}: 未找到目标默认值 -> {new}")
            continue

        hits = text.count(old)
        if hits != 1:
            failed.append(f"{rel}: 锚点命中 {hits} 次（应为 1）-> {old}")
            continue

        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        print(f"[ok] {rel}\n     - {old}\n     + {new}")

    if failed:
        print("\n[FAIL] 补丁未完成：")
        for item in failed:
            print("  - " + item)
        return 1

    print("\n[ok] 校验通过" if check_only else "\n[ok] 嵌入默认值补丁完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())

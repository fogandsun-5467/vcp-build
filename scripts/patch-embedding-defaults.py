#!/usr/bin/env python3
"""把嵌入相关默认值固定为 bge-m3 / 1024 维 / 不发送 dimensions。

只改「环境变量缺省时的 fallback」，不写死最终值：
    config.env 或容器 ENV 一旦提供同名变量，仍以环境变量为准。

用法：
    python3 patch-embedding-defaults.py <源码根目录>            # 打补丁（幂等）
    python3 patch-embedding-defaults.py <源码根目录> --check    # 只校验，不改文件
"""

import sys
from pathlib import Path

RULES = [
    # 主知识库：模型 / 语义空间签名 / 维度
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
    # 嵌入请求：候选模型为空时的兜底（实际发请求用的就是这里）
    (
        "EmbeddingUtils.js",
        "return candidates.length > 0 ? candidates : ['google/gemini-embedding-001'];",
        "return candidates.length > 0 ? candidates : ['bge-m3'];",
    ),
    # 是否发送 dimensions 参数
    (
        "EmbeddingUtils.js",
        "process.env.EMBEDDING_SEND_DIMENSIONS || 'true'",
        "process.env.EMBEDDING_SEND_DIMENSIONS || 'false'",
    ),
    # 冷知识库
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
    # 冷知识库默认开启（仍可用 TDB_KNOWLEDGE_ENABLED=false 关闭）
    (
        "TDBKnowledge.js",
        "process.env.TDB_KNOWLEDGE_ENABLED || 'false'",
        "process.env.TDB_KNOWLEDGE_ENABLED || 'true'",
    ),
    # 独立脚本：模型与维度必须成对修改，避免 bge-m3 被配上 3072 维。
    (
        "scripts/diary-semantic-classifier.js",
        "process.env.WhitelistEmbeddingModel || 'google/gemini-embedding-001'",
        "process.env.WhitelistEmbeddingModel || 'bge-m3'",
    ),
    (
        "scripts/diary-semantic-classifier.js",
        "parseInt(process.env.VECTORDB_DIMENSION) || 3072",
        "parseInt(process.env.VECTORDB_DIMENSION) || 1024",
    ),
    (
        "scripts/musicdiary-vector-bundle.js",
        "env.WhitelistEmbeddingModel || 'google/gemini-embedding-001'",
        "env.WhitelistEmbeddingModel || 'bge-m3'",
    ),
    (
        "scripts/musicdiary-vector-bundle.js",
        "Number(env.VECTORDB_DIMENSION || 3072)",
        "Number(env.VECTORDB_DIMENSION || 1024)",
    ),
    # 与主线共用嵌入模型的维护脚本：只改缺省值，不改变显式配置。
    (
        "scripts/rebuild_vector_indexes.js",
        "parseInt(process.env.VECTORDB_DIMENSION) || 3072",
        "parseInt(process.env.VECTORDB_DIMENSION) || 1024",
    ),
    (
        "scripts/rebuild_tag_index_custom.js",
        "parseInt(process.env.VECTORDB_DIMENSION) || 3072",
        "parseInt(process.env.VECTORDB_DIMENSION) || 1024",
    ),
    (
        "scripts/check_diary_vectors.js",
        "parseInt(process.env.VECTORDB_DIMENSION, 10) || 3072",
        "parseInt(process.env.VECTORDB_DIMENSION, 10) || 1024",
    ),
    (
        "scripts/repair_database.js",
        "parseInt(process.env.VECTORDB_DIMENSION) || 3072",
        "parseInt(process.env.VECTORDB_DIMENSION) || 1024",
    ),
]

# 上游可能精简独立/维护脚本；文件缺失可以跳过，文件存在但锚点不符必须失败。
OPTIONAL_FILES = {
    "scripts/diary-semantic-classifier.js",
    "scripts/musicdiary-vector-bundle.js",
    "scripts/rebuild_vector_indexes.js",
    "scripts/rebuild_tag_index_custom.js",
    "scripts/check_diary_vectors.js",
    "scripts/repair_database.js",
}


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check_only = "--check" in sys.argv
    root = Path(args[0] if args else ".").resolve()

    failed = []
    skipped = 0

    for rel, old, new in RULES:
        path = root / rel
        if not path.exists():
            if rel in OPTIONAL_FILES:
                print(f"[skip] {rel}: 文件不存在（可选）")
                continue
            failed.append(f"{rel}: 文件不存在")
            continue

        text = path.read_text(encoding="utf-8")

        if check_only:
            if new not in text:
                failed.append(f"{rel}: 未找到目标默认值 -> {new}")
            continue

        # 幂等：已经是目标值就跳过
        if new in text and old not in text:
            print(f"[skip] {rel}: 已是目标值")
            skipped += 1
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

    if check_only:
        print("\n[ok] 校验通过")
    else:
        print(f"\n[ok] 嵌入默认值补丁完成（跳过 {skipped} 处已生效项）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# vcp-build

VCPToolBox 镜像构建流水线（面向 NAS / 老 CPU，无 AVX）。

## 产物

- 镜像：`vcp:<image_tag>`
- Release 资产：`vcp-image-<image_tag>.tar.gz`
- 源码基线：fork `fogandsun-5467/VCPToolBox` 的指定 commit（`upstream_ref`）

## 嵌入模型默认值（重要）

镜像**不包含** `config.env`（`.dockerignore` 已排除），向量维度是**运行时参数**，不在镜像里。
为了让镜像在完全没有配置时也能开箱可用，构建期会把下列 fallback 改成 bge-m3 / 1024：

| 文件 | 默认值 |
|---|---|
| `KnowledgeBaseManager.js` | `model=bge-m3`、`modelSig=bge-m3`、`dimension=1024` |
| `EmbeddingUtils.js` | `EMBEDDING_SEND_DIMENSIONS=false` |
| `TDBKnowledge.js` | `model=bge-m3`、`dimension=1024` |

冷知识库（TriviumDB）默认开启：构建期把 `TDB_KNOWLEDGE_ENABLED` 的 fallback 改为 `true`，
需要关闭时在 `config.env` 写 `TDB_KNOWLEDGE_ENABLED=false` 即可。

三条硬规则：

1. **只改 fallback，不写死**。`config.env` 或容器 `ENV` 提供同名变量时仍然优先。
2. **不要用 Dockerfile `ENV` 固化维度**。`dotenv.config()` 不覆盖已存在的 `process.env`，一旦烘进 ENV，`config.env` 会永久失效且无任何报错。
3. **`EMBEDDING_SEND_DIMENSIONS=false` 是必需的**。bge-m3（硅基流动 / new-api）不接受 `dimensions` 参数，带上直接返回 400。

换嵌入模型时的操作顺序：

1. 改 `WhitelistEmbeddingModel` + `VECTORDB_DIMENSION`（+ `EmbeddingModelSig`）
2. 清空 `VectorStore/`（TDB 另清 `VectorStoreTDB/`）
3. 重启，启动全量扫描会自动重建索引

> 旧向量不会迁移：维度不同的向量在检索时会被当作 0 相似度跳过（静默搜不到），重新入库则会抛 `Chunk vector dimension mismatch`。所以换维度必须清库重建。

## 目录

- `.github/workflows/build-vcp-image.yml` —— 三段式构建（Skia 基线 / triviumdb musl / 镜像）
- `scripts/patch-dockerfile-native.py` —— Dockerfile 注入基线原生模块
- `scripts/patch-triviumdb-musl.py` —— triviumdb musl 补丁
- `scripts/patch-migrator-build.py` —— tdb-migrator 编译路径补丁
- `scripts/patch-embedding-defaults.py` —— 嵌入默认值补丁（bge-m3 / 1024 / 不发 dimensions）

## 构建门禁

镜像自检包含：

- `ToolConfigs` ≥ 3、`TVStxt` ≥ 20
- 四个原生模块可 `require`
- 维度默认值为 1024、`EMBEDDING_SEND_DIMENSIONS` 默认 false
- **负向断言**：镜像内不得存在 `VECTORDB_DIMENSION` 环境变量（防止有人改用 ENV 固化）

# vcp-build

VCPToolBox 镜像构建流水线（面向 NAS / 老 CPU，无 AVX）。

## 产物

- 镜像：`vcp:<image_tag>`
- Release 资产：`vcp-image-<image_tag>.tar.gz`
- 源码基线：fork `fogandsun-5467/VCPToolBox` 的指定 commit（`upstream_ref`）
- 推荐标签：`main-<上游短提交>-build-<构建短提交>`，避免同一上游提交下不同补丁集共用名称
- OCI 元数据：写入上游 revision、镜像版本、构建仓库及构建 revision

## 嵌入模型默认值（重要）

镜像**不包含** `config.env`（`.dockerignore` 已排除），向量维度是**运行时参数**，不在镜像里。
为了让镜像在完全没有配置时也能开箱可用，构建期会把下列 fallback 改成 bge-m3 / 1024：

| 文件 | 默认值 |
|---|---|
| `KnowledgeBaseManager.js` | `model=bge-m3`、`modelSig=bge-m3`、`dimension=1024` |
| `EmbeddingUtils.js` | `EMBEDDING_SEND_DIMENSIONS=false` |
| `TDBKnowledge.js` | `model=bge-m3`、`dimension=1024` |
| `scripts/diary-semantic-classifier.js` | `model=bge-m3`、`dimension=1024` |
| `scripts/musicdiary-vector-bundle.js` | `model=bge-m3`、`dimension=1024` |
| `scripts/rebuild_vector_indexes.js`、`scripts/rebuild_tag_index_custom.js` | `dimension=1024` |
| `scripts/check_diary_vectors.js`、`scripts/repair_database.js` | `dimension=1024` |

以上脚本仍允许显式环境变量覆盖；`migrate_tdb_legacy16.js` 的 `dim <= 3072` 是旧格式上限校验，不属于默认维度，不做机械替换。

冷知识库（TriviumDB）默认开启：构建期把 `TDB_KNOWLEDGE_ENABLED` 的 fallback 改为 `true`，
需要关闭时在 `config.env` 写 `TDB_KNOWLEDGE_ENABLED=false` 即可。

三条硬规则：

1. **只改 fallback，不写死**。`config.env` 或容器 `ENV` 提供同名变量时仍然优先。
2. **不要用 Dockerfile `ENV` 固化维度**。`dotenv.config()` 不覆盖已存在的 `process.env`，一旦烘进 ENV，`config.env` 会永久失效且无任何报错。
3. **`EMBEDDING_SEND_DIMENSIONS=false` 是必需的**。bge-m3（硅基流动 / new-api）不接受 `dimensions` 参数，带上直接返回 400。

换嵌入模型或维度时：

1. 停止写入并备份 `config.env`、`VectorStore/` 和 `VectorStoreTDB/`；SQLite 一致性备份应在停服后完成。
2. 修改 `WhitelistEmbeddingModel`、`VECTORDB_DIMENSION`、冷知识库对应项及必要的 `EmbeddingModelSig`。
3. 按官方流程重新向量化；确需移空索引目录时，先将旧目录改名留作回滚副本，不直接删除唯一副本。
4. 启动全量扫描并核验检索结果，确认新库可用后再另行处理旧备份。

> 旧向量不会自动转换到新语义空间，不同维度的向量不能混用，重新入库还可能抛 `Chunk vector dimension mismatch`。换维度必须安排备份和重新向量化，不能把新默认值当作旧零配置数据库的无感升级。

## 目录

- `.github/workflows/build-vcp-image.yml` —— 三段式构建（Skia 基线 / triviumdb musl / 镜像）
- `scripts/patch-dockerfile-native.py` —— Dockerfile 注入基线原生模块
- `scripts/patch-triviumdb-musl.py` —— triviumdb musl 补丁
- `scripts/patch-migrator-build.py` —— tdb-migrator 编译路径补丁
- `scripts/patch-embedding-defaults.py` —— 嵌入默认值补丁（bge-m3 / 1024 / 不发 dimensions）
- `scripts/test-embedding-defaults.js` —— 零配置与显式旧配置覆盖的构建回归门禁

## 构建门禁

镜像自检包含：

- `ToolConfigs` ≥ 3、`TVStxt` ≥ 20
- 四个原生模块可 `require`
- 维度默认值为 1024、`EMBEDDING_SEND_DIMENSIONS` 默认 false
- **负向断言**：镜像内不得存在 `VECTORDB_DIMENSION` 环境变量（防止有人改用 ENV 固化）

## 已知缺陷修复（官方依据）

构建期额外修两处与配置无关的缺陷：

1. `GET /admin_api/rag-params` 在 `rag_params.json` 缺失时返回 500
   - 官方依据：`docs/CONFIGURATION.md` 说明该文件「可选（有默认值）」；`routes/admin/rag.js` 内 `createJsonConfigRoutes` 已用 `readJsonFile(path, {})` 兜底；`KnowledgeBaseManager.loadRagParams` 缺文件时回退 `{ KnowledgeBaseManager: {} }`
   - 修法：改用 `readJsonFile(ragParamsPath, { KnowledgeBaseManager: {} })`
2. 请求体 JSON 解析失败返回 HTML
   - 官方依据：`docs/API_ROUTES.md` §9.1 标准错误格式 `{error,message,details}`、§9.2 规定 400 为请求格式错误
   - 修法：`server.js` / `adminServer.js` 各加 `entity.parse.failed` 中间件，返回 400 JSON

明确不做的（无官方依据或属既有契约）：

- `pm2 uptime` 返回启动时间戳：`API_ROUTES.md` 示例即时间戳，属既有契约，改动会破坏兼容
- 插件加载失败状态：官方插件接口无状态字段、无 health 端点，属功能扩展
- 登录页中文字体回退：官方未定义，收益低

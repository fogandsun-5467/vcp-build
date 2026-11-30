#!/usr/bin/env node
'use strict';

/**
 * 嵌入默认值构建门禁。
 *
 * 用法：node scripts/test-embedding-defaults.js <已打补丁的 VCP 源码根目录>
 *
 * 静态检查覆盖主线与维护脚本；动态检查直接调用音乐向量脚本的配置函数，
 * 验证零配置默认值和显式旧配置覆盖，避免只检查文本而没有验证有效参数。
 */

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const Module = require('node:module');

const root = path.resolve(process.argv[2] || '.');
const rules = [
    ['KnowledgeBaseManager.js', "process.env.WhitelistEmbeddingModel || 'bge-m3'", "process.env.WhitelistEmbeddingModel || 'google/gemini-embedding-001'"],
    ['KnowledgeBaseManager.js', "process.env.EmbeddingModelSig || process.env.WhitelistEmbeddingModel || 'bge-m3'", "process.env.EmbeddingModelSig || process.env.WhitelistEmbeddingModel || 'gemini-embedding-2-preview'"],
    ['KnowledgeBaseManager.js', 'parseInt(process.env.VECTORDB_DIMENSION) || 1024', 'parseInt(process.env.VECTORDB_DIMENSION) || 3072'],
    ['EmbeddingUtils.js', "return candidates.length > 0 ? candidates : ['bge-m3'];", "return candidates.length > 0 ? candidates : ['google/gemini-embedding-001'];"],
    ['EmbeddingUtils.js', "process.env.EMBEDDING_SEND_DIMENSIONS || 'false'", "process.env.EMBEDDING_SEND_DIMENSIONS || 'true'"],
    ['TDBKnowledge.js', "process.env.TDB_KNOWLEDGE_MODEL || process.env.WhitelistEmbeddingModel || 'bge-m3'", "process.env.TDB_KNOWLEDGE_MODEL || process.env.WhitelistEmbeddingModel || 'google/gemini-embedding-001'"],
    ['TDBKnowledge.js', 'process.env.VECTORDB_DIMENSION, 10) || 1024', 'process.env.VECTORDB_DIMENSION, 10) || 3072'],
    ['TDBKnowledge.js', "process.env.TDB_KNOWLEDGE_ENABLED || 'true'", "process.env.TDB_KNOWLEDGE_ENABLED || 'false'"],
    ['scripts/diary-semantic-classifier.js', "process.env.WhitelistEmbeddingModel || 'bge-m3'", "process.env.WhitelistEmbeddingModel || 'google/gemini-embedding-001'"],
    ['scripts/diary-semantic-classifier.js', 'parseInt(process.env.VECTORDB_DIMENSION) || 1024', 'parseInt(process.env.VECTORDB_DIMENSION) || 3072'],
    ['scripts/musicdiary-vector-bundle.js', "env.WhitelistEmbeddingModel || 'bge-m3'", "env.WhitelistEmbeddingModel || 'google/gemini-embedding-001'"],
    ['scripts/musicdiary-vector-bundle.js', 'Number(env.VECTORDB_DIMENSION || 1024)', 'Number(env.VECTORDB_DIMENSION || 3072)'],
    ['scripts/rebuild_vector_indexes.js', 'parseInt(process.env.VECTORDB_DIMENSION) || 1024', 'parseInt(process.env.VECTORDB_DIMENSION) || 3072'],
    ['scripts/rebuild_tag_index_custom.js', 'parseInt(process.env.VECTORDB_DIMENSION) || 1024', 'parseInt(process.env.VECTORDB_DIMENSION) || 3072'],
    ['scripts/check_diary_vectors.js', 'parseInt(process.env.VECTORDB_DIMENSION, 10) || 1024', 'parseInt(process.env.VECTORDB_DIMENSION, 10) || 3072'],
    ['scripts/repair_database.js', 'parseInt(process.env.VECTORDB_DIMENSION) || 1024', 'parseInt(process.env.VECTORDB_DIMENSION) || 3072'],
];

for (const [relative, expected, legacy] of rules) {
    const file = path.join(root, relative);
    if (!fs.existsSync(file)) {
        assert.ok(relative.startsWith('scripts/'), `必需文件缺失: ${relative}`);
        console.log(`[skip] ${relative}: 上游未提供该可选脚本`);
        continue;
    }
    const text = fs.readFileSync(file, 'utf8');
    assert.ok(text.includes(expected), `${relative}: 缺少目标默认值 -> ${expected}`);
    assert.ok(!text.includes(legacy), `${relative}: 仍残留旧默认值 -> ${legacy}`);
}
console.log(`[ok] 静态默认值门禁：${rules.length} 条规则通过`);

const musicPath = path.join(root, 'scripts/musicdiary-vector-bundle.js');
if (fs.existsSync(musicPath)) {
    const keys = [
        'WhitelistEmbeddingModel',
        'TDB_KNOWLEDGE_MODEL',
        'VECTORDB_DIMENSION',
        'TDB_KNOWLEDGE_DIMENSION',
        'EmbeddingModelSig',
    ];
    const saved = Object.fromEntries(keys.map(key => [key, process.env[key]]));
    const originalLoad = Module._load;
    try {
        // configuration() 不访问 SQLite；仅隔离顶层原生依赖，避免测试依赖安装。
        Module._load = function (request, parent, isMain) {
            if (request === 'better-sqlite3') return class BetterSqlite3Stub {};
            return originalLoad.call(this, request, parent, isMain);
        };
        const music = require(musicPath);
        for (const key of keys) delete process.env[key];

        const defaults = music.configuration(root);
        assert.equal(defaults.model, 'bge-m3');
        assert.equal(defaults.dimension, 1024);
        console.log('[ok] 零配置有效参数：bge-m3 / 1024');

        process.env.WhitelistEmbeddingModel = 'google/gemini-embedding-001';
        process.env.TDB_KNOWLEDGE_MODEL = 'google/gemini-embedding-001';
        process.env.VECTORDB_DIMENSION = '3072';
        process.env.TDB_KNOWLEDGE_DIMENSION = '3072';
        process.env.EmbeddingModelSig = 'legacy-test-signature';
        const legacy = music.configuration(root);
        assert.equal(legacy.model, 'google/gemini-embedding-001');
        assert.equal(legacy.dimension, 3072);
        assert.equal(legacy.modelSig, 'legacy-test-signature');
        console.log('[ok] 显式旧配置覆盖：gemini / 3072 保持不变');
    } finally {
        Module._load = originalLoad;
        for (const key of keys) {
            if (saved[key] === undefined) delete process.env[key];
            else process.env[key] = saved[key];
        }
    }
}

console.log('[ok] 嵌入默认值回归测试全部通过');

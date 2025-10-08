# 讓記憶成群結隊：GraphRAG 銀行理專 AI 系統

**版本**: 1.1
**技術棧**: LlamaIndex + Neo4j + Python 3.11

## 專案目標

以 **GraphRAG** 架構打造客製化銀行理專 AI，透過「子圖檢索（圖拓撲 + 語義）」提升：
- ✅ 關聯度（Relevance）
- ✅ 人稱一致性（PersonaConsistency）
- ✅ 背景衝突率下降 ≥30%（vs 向量 RAG baseline）

支援兩大情境：
1. **新聞級問答**：快速事實查找
2. **長篇對話**：多輪上下文穩定性

## 快速啟動

```bash
# 1. 初始化環境
make setup
source .venv/bin/activate

# 2. 安裝套件
make install

# 3. 編輯 .env（填入 OPENAI_API_KEY）
vim .env

# 4. 啟動 Neo4j
make start

# 5. 執行 Demo（vector vs graph 對比）
make demo

# 6. 執行完整評估
make eval
```

## 目錄結構

```
記憶成群結隊/
├── data/
│   ├── raw/              # 原始資料
│   ├── processed/        # ETL 後資料
│   ├── graphs/           # KG 快照（版本化）
│   └── indexes/          # 向量索引
├── src/
│   ├── etl/              # ETL pipeline
│   ├── kg/               # KG 建構與寫入
│   ├── retrieval/        # 子圖檢索 + 向量 RAG
│   ├── eval/             # 評估框架
│   └── utils/            # 工具函式
├── config/               # Schema 與配置
├── tests/                # 測試案例
├── reports/              # 評估報告
├── notebooks/            # Jupyter 分析
├── docker-compose.yml    # Neo4j 容器
├── Makefile              # 指令集
└── README.md
```

## 資料模型

### 節點類型
- **Person**: `{name, role[客戶/理專], persona_tags}`
- **Event**: `{type[詢問/推薦/交易/揭露], topic, amount?, product?}`
- **Time**: `{ts, granularity}`
- **Location**: `{branch?, region?}`
- **Emotion**: `{polarity, intensity}`
- **Doc**: `{doc_id, title, source, spans[]}`

### 邊類型（含權重）
- `INTERACTS_WITH`, `MENTIONS`, `OCCURS_AT`, `ABOUT`, `FEELS`, `BEFORE`, `AFTER`
- **權重計算**: `final_edge = α*type + β*semantic + γ*topo`

## 子圖檢索流程

1. **解析查詢** → 抽 seed nodes（人/事/時/地/情緒）
2. **r-hop 圈選** + 社群邊界 + `BEFORE`/`AFTER` 時序篩選
3. **候選集合** = 子圖文段 ∪ 向量 TopK
4. **交叉重排** → 合成回覆 + 證據鏈（doc_id + node/edge 路徑）

## 評估指標

| 指標 | 目標 | 說明 |
|------|------|------|
| **Relevance@K** | > baseline | 檢索相關性 |
| **PersonaConsistency** | ≥0.85 | 人稱與角色一致性 |
| **BackgroundConflictRate** | ↓≥30% | 背景矛盾比率下降 |
| **Latency** | < 2s | 端到端回應時間 |

## 合規與證據鏈

- ❌ **禁止杜撰**：所有回覆必附來源
- ✅ **證據鏈格式**：`[doc_id: XXX] → [Person:王小明] -INTERACTS_WITH-> [Event:基金推薦]`
- 🔒 **版本化**：`/data/graphs/v1`, `/data/graphs/v2`...

## 增量更新

```bash
# 新增資料後執行
python src/kg/incremental_update.py --version v2
```

## 開發指令

```bash
make test      # 執行測試
make clean     # 清理資料與容器
make stop      # 停止 Neo4j
```

## 授權

本專案為教學與研究用途。請遵守 LlamaIndex、Neo4j 與 OpenAI 使用條款。

---
**作者**: GraphRAG 團隊
**聯絡**: [您的聯絡方式]

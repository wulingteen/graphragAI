# 檔案索引

## 📂 專案結構總覽

```
記憶成群結隊/
├── 📄 文件（Markdown）
│   ├── README.md                      # 專案介紹
│   ├── QUICKSTART.md                  # 5 分鐘快速開始
│   ├── IMPLEMENTATION_REPORT.md       # 詳細實作報告（420 行）
│   ├── PROJECT_SUMMARY.md             # 專案總結
│   ├── CHEATSHEET.md                  # 速查表
│   └── FILE_INDEX.md                  # 本檔案
│
├── ⚙️ 配置檔
│   ├── .env.sample                    # 環境變數範本
│   ├── docker-compose.yml             # Neo4j 容器配置
│   ├── requirements.txt               # Python 依賴
│   ├── Makefile                       # 指令集
│   ├── .gitignore                     # Git 忽略規則
│   ├── setup_quick.sh                 # 快速安裝腳本
│   └── verify_setup.sh                # 環境驗證腳本
│
├── 📊 資料（data/）
│   ├── generate_synthetic_data.py     # 合成資料生成器
│   ├── raw/                           # 原始資料
│   │   ├── conversations.json         # 100 筆對話（合成）
│   │   └── news.json                  # 30 筆新聞（可改用真實來源）
│   ├── processed/                     # ETL 輸出
│   │   └── extraction_results.json    # 抽取結果（260 人+382 事件+1592 關係）
│   ├── graphs/                        # KG 快照（版本化）
│   └── indexes/                       # 向量索引（待擴充）
│
├── 🔧 原始碼（src/）
│   ├── __init__.py
│   ├── demo.py                        # 互動式 Demo 腳本
│   │
│   ├── etl/                           # ETL 模組
│   │   ├── __init__.py
│   │   └── extractor.py               # 規則式抽取器（~200 行）
│   │
│   ├── kg/                            # 知識圖譜模組
│   │   ├── __init__.py
│   │   └── builder.py                 # KG 建構器（~250 行）
│   │
│   ├── retrieval/                     # 檢索模組（待擴充）
│   ├── eval/                          # 評估模組（待擴充）
│   │
│   └── utils/                         # 工具模組
│       ├── __init__.py
│       ├── config.py                  # 配置管理（Pydantic）
│       ├── neo4j_client.py            # Neo4j 客戶端（~180 行）
│       └── label_normalizer.py        # LLM 標籤收斂工具
│
├── 🎨 配置模組（config/）
│   ├── __init__.py
│   └── schema.py                      # 資料模型 Schema（~200 行）
│
├── 🧪 測試（tests/）
│   └── __init__.py                    # 測試案例（待擴充）
│
├── 📓 筆記本（notebooks/）
│   └── （Jupyter notebooks 用於分析）
│
└── 📊 報告（reports/）
    └── （評估報告輸出目錄）
```

---

## 📄 核心檔案說明

### 使用者文件

| 檔案 | 用途 | 目標讀者 |
|------|------|----------|
| `README.md` | 專案概覽、功能介紹、快速啟動 | 所有人 |
| `QUICKSTART.md` | 逐步安裝與執行指南 | 新手 |
| `CHEATSHEET.md` | 常用指令與 Cypher 查詢範例 | 開發者 |
| `IMPLEMENTATION_REPORT.md` | 詳細技術報告、架構設計、擴充建議 | 架構師/決策者 |
| `PROJECT_SUMMARY.md` | 成果總結、驗收標準、下一步計畫 | 專案管理 |

### 設定檔

| 檔案 | 用途 |
|------|------|
| `.env.sample` | 環境變數範本（需複製為 `.env`） |
| `docker-compose.yml` | Neo4j 5.15 容器定義（含 APOC + GDS） |
| `requirements.txt` | Python 依賴套件清單 |
| `Makefile` | 常用指令封裝（setup/start/demo/clean） |
| `.gitignore` | Git 版本控制忽略規則 |

### 腳本

| 檔案 | 用途 | 指令 |
|------|------|------|
| `verify_setup.sh` | 自動驗證環境是否正確設置 | `./verify_setup.sh` |
| `setup_quick.sh` | 快速安裝核心依賴（選用） | `./setup_quick.sh` |
| `scripts/fetch_financial_news.py` | 透過 NewsAPI 抓取真實財經新聞，覆寫 `data/raw/news.json` | `uv run python scripts/fetch_financial_news.py --page-size 30` |
| `scripts/nl_neo4j_chat.py` | 理專自然語言提問 → Cypher → Neo4j → LLM 回覆 | `uv run python scripts/nl_neo4j_chat.py` |

---

## 🐍 Python 模組說明

### config/schema.py
**功能**：定義資料模型 Schema
- 6 種節點：`Person`, `Event`, `Time`, `Location`, `Emotion`, `Doc`
- 7 種關係：`INTERACTS_WITH`, `MENTIONS`, `OCCURS_AT`, `ABOUT`, `FEELS`, `BEFORE`, `AFTER`
- Pydantic 模型確保型別安全
- 權重計算配置：`EdgeWeightConfig`

**關鍵類別**：
```python
class Person(BaseModel)
class Event(BaseModel)
class Relationship(BaseModel)
class ExtractionResult(BaseModel)
```

### src/etl/extractor.py
**功能**：ETL Pipeline（抽取實體與關係）
- 規則式 NER（可擴充至 LLM-based）
- 情緒偵測（正向/中性/負向）
- 事件類型分類
- 金額與產品抽取
- 時間戳解析

**核心類別**：
```python
class SimpleExtractor:
    def extract_conversation(self, conv: Dict) -> ExtractionResult
    def extract_news(self, news: Dict) -> ExtractionResult
```

**使用**：
```bash
uv run python src/etl/extractor.py
```

### src/kg/builder.py
**功能**：知識圖譜建構
- Neo4j 節點/邊寫入
- MERGE 去重
- 度中心性計算
- 社群偵測（選填）
- 統計輸出

**核心類別**：
```python
class KGBuilder:
    def create_node(self, node, label)
    def create_relationship(self, rel)
    def compute_centrality()
    def detect_communities()
```

**使用**：
```bash
# 首次建構（清空資料庫）
uv run python src/kg/builder.py --reset

# 增量更新
uv run python src/kg/builder.py
```

### src/utils/config.py
**功能**：配置管理（載入 `.env`）
- Neo4j 連線設定
- LLM/Embedding 模型配置
- 檢索參數（r-hop, TopK, 權重）
- 路徑配置

**使用**：
```python
from src.utils import config

print(config.neo4j.uri)
print(config.retrieval.vector_top_k)
```

### src/utils/neo4j_client.py
**功能**：Neo4j 客戶端封裝
- 連線管理
- Cypher 查詢執行
- Schema 約束/索引建立
- 資料庫統計

**核心類別**：
```python
class Neo4jClient:
    def connect()
    def execute_query(query, params)
    def create_constraints()
    def get_stats()
```

**測試連線**：
```bash
uv run python src/utils/neo4j_client.py
```

### src/demo.py
**功能**：互動式 Demo
- 5 個典型查詢示範
- 證據鏈追蹤
- GraphRAG vs 向量 RAG 概念對比

**執行**：
```bash
make demo
# 或
uv run python src/demo.py
```

---

## 📊 資料檔案

### data/raw/conversations.json
**格式**：
```json
{
  "doc_id": "conv_0001",
  "advisor": "陳俊宏",
  "client": "劉先生",
  "product": "科技股基金",
  "turns": [
    {
      "turn": 1,
      "speaker": "劉先生",
      "role": "客戶",
      "type": "詢問",
      "text": "我想了解一下高收益債券基金的風險",
      "timestamp": "2025-07-15T10:30:00"
    }
  ]
}
```

**統計**：100 筆對話，平均 3-5 輪次

### data/raw/news.json
**格式**：
```json
{
  "doc_id": "news_0001",
  "title": "台股震盪，理專建議分散投資",
  "content": "近期台股受國際情勢影響...",
  "mentions": ["陳俊宏", "劉先生"],
  "created_at": "2024-08-20T00:00:00"
}
```

**統計**：30 筆金融新聞

### data/processed/extraction_results.json
**格式**：
```json
{
  "doc": {...},
  "persons": [{...}],
  "events": [{...}],
  "times": [{...}],
  "emotions": [{...}],
  "relationships": [{...}]
}
```

**統計**：130 份文件 → 260 人員 + 382 事件 + 1592 關係

---

## 🔍 快速查找

### 我想要...

| 需求 | 檔案 |
|------|------|
| 快速啟動專案 | `QUICKSTART.md` |
| 查看 Cypher 範例 | `CHEATSHEET.md` |
| 了解技術細節 | `IMPLEMENTATION_REPORT.md` |
| 修改資料模型 | `config/schema.py` |
| 調整 ETL 邏輯 | `src/etl/extractor.py` |
| 修改 KG 建構 | `src/kg/builder.py` |
| 新增查詢示範 | `src/demo.py` |
| 調整 Neo4j 配置 | `docker-compose.yml` |
| 修改環境變數 | `.env` |

---

## 📈 程式碼統計

| 類型 | 檔案數 | 程式碼行數（估計） |
|------|--------|-------------------|
| Python | 10 | ~1100 |
| Markdown | 6 | ~1300 |
| Config | 4 | ~150 |
| Shell | 2 | ~100 |
| **總計** | **22** | **~2650** |

---

## 🎯 關鍵入口點

1. **新手入門**：`README.md` → `QUICKSTART.md`
2. **執行 Demo**：`make demo` 或 `uv run python src/demo.py`
3. **開發擴充**：參考 `IMPLEMENTATION_REPORT.md` 第 6 節
4. **故障排除**：`verify_setup.sh` + `CHEATSHEET.md`

---

**最後更新**：2025-10-08
**版本**：v1.0

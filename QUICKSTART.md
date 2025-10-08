# 快速開始指南

## 前置需求

- Docker Desktop（用於 Neo4j）
- Python 3.11+
- `uv`（Python 套件管理器）

## 一鍵啟動流程

### 1. 設定環境

```bash
# 複製環境變數範本
cp .env.sample .env

# 編輯 .env（選填，OpenAI API key 用於進階功能）
vim .env
```

### 2. 安裝依賴

```bash
# 使用 uv 建立虛擬環境
uv venv

# 安裝核心依賴
uv pip install pydantic python-dotenv neo4j
```

### 3. 生成合成資料

```bash
uv run python data/generate_synthetic_data.py
```

輸出：
- `data/raw/conversations.json` (100 筆對話)
- `data/raw/news.json` (30 筆新聞)

### 4. ETL 抽取

```bash
uv run python src/etl/extractor.py
```

輸出：
- `data/processed/extraction_results.json`（包含節點與關係）

### 5. 啟動 Neo4j

```bash
make start
# 或
docker-compose up -d
```

等待 10 秒後，前往 http://localhost:7474 驗證連線：
- Username: `neo4j`
- Password: `graphrag2024`

### 6. 建構知識圖譜

```bash
# 首次建構
uv run python src/kg/builder.py --reset

# 增量更新
uv run python src/kg/builder.py
```

### 7. 測試連線

```bash
uv run python src/utils/neo4j_client.py
```

## 下一步

當前已完成：
- ✅ 專案骨架
- ✅ Neo4j 配置
- ✅ 資料模型 Schema
- ✅ 合成資料生成（130 筆文件）
- ✅ ETL Pipeline（260 人員、382 事件、1592 關係）
- ✅ KG 建構器（含去重、中心性計算）

待實作（原型階段可選）：
- ⏳ 向量索引（LlamaIndex）
- ⏳ 子圖檢索引擎
- ⏳ 向量 RAG baseline
- ⏳ 評估框架
- ⏳ Demo 腳本

## 常見問題

**Q: Neo4j 無法啟動？**

A: 檢查 Docker Desktop 是否運行，埠 7474/7687 是否被佔用

**Q: 虛擬環境問題？**

A: 確保已安裝 `uv`：`brew install uv`（macOS）

**Q: 想要清空資料庫重建？**

A: 使用 `make clean` 或 `uv run python src/kg/builder.py --reset`

## 驗證 KG

在 Neo4j Browser (http://localhost:7474) 執行：

```cypher
// 查看總節點數
MATCH (n) RETURN count(n)

// 查看人員與事件關係
MATCH (p:Person)-[r:MENTIONS]->(e:Event)
RETURN p.name, e.type, e.description
LIMIT 10

// 查看理專與客戶互動
MATCH (a:Person {role: '理專'})-[r:INTERACTS_WITH]->(c:Person {role: '客戶'})
RETURN a.name, c.name, r.weight
LIMIT 5
```

## 版本記錄

- v1.0: 基礎架構與 KG 建構
- v1.1: 規劃檢索與評估模組（進行中）

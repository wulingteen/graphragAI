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

# 編輯 .env（填入 OPENAI_API_KEY、NEWSAPI_KEY 等）
vim .env
```

### 2. 安裝依賴

```bash
# 使用 uv 建立虛擬環境
uv venv

# 安裝專案依賴（含 requests、openai 等選用套件）
uv pip install -r requirements.txt
```

### 3. 生成合成資料

```bash
uv run python data/generate_synthetic_data.py
```

輸出：
- `data/raw/conversations.json` (100 筆對話)
- `data/raw/news.json` (30 筆新聞，預設為模擬資料)

> 想改用真實財經新聞？請先在 `.env` 設定 `NEWSAPI_KEY`（或直接傳入 `--api-key`），再執行：
> ```bash
> uv run python scripts/fetch_financial_news.py --page-size 30
> ```
> 這會透過 NewsAPI 取得最新財經新聞並覆寫 `data/raw/news.json`。

### 4. ETL 抽取

**方式一：規則式提取（快速）**
```bash
uv run python src/etl/extractor.py
```

**方式二：LLM 提取（語義豐富，需設定 OPENAI_API_KEY）** ✨ 新功能
```bash
# 測試版（前 5 個文件）
uv run python scripts/etl_with_llm_sample.py

# 完整版（全部文件，成本約 $0.025）
uv run python scripts/etl_with_llm.py
```

輸出：
- `data/processed/extraction_results.json`（規則式）
- `data/processed/extraction_results_llm.json`（LLM 式，標籤自動收斂至 15/20 類）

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
# 首次建構（使用規則式抽取結果）
uv run python src/kg/builder.py --reset --force

# 使用 LLM 抽取結果（含自定義標籤）✨
uv run python src/kg/builder.py --input data/processed/extraction_results_llm.json --reset --force

# 增量更新
uv run python src/kg/builder.py
```

### 7. 測試連線

```bash
uv run python src/utils/neo4j_client.py
```

### 8. NL 查詢（Explain / Cypher）

```bash
# 概念型（Explain）：不查 DB，說明傳統 RAG 問題與 GraphRAG 優勢
uv run python scripts/nl_neo4j_chat.py --question "高維向量檢索為何在長對話會失真？" --show-cypher

# 數據型（Cypher）：查 Neo4j 並回覆
uv run python scripts/nl_neo4j_chat.py --question "陳俊宏理專最近推薦了哪些產品？" --show-cypher
```

## 下一步

當前已完成：
- ✅ 專案骨架
- ✅ Neo4j 配置
- ✅ 資料模型 Schema（支援動態標籤）
- ✅ 資料準備：合成對話 + 實際新聞（NewsAPI 抓取腳本）
- ✅ ETL Pipeline（規則式 + LLM 式）
- ✅ KG 建構器（含去重、中心性計算、多標籤支援）
- ✅ LLM 動態標籤提取（41+ 語義標籤）✨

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

### 基礎查詢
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

### LLM 標籤查詢 ✨ v1.1 新功能
```cypher
// 查看所有自定義標籤
MATCH (n)
UNWIND labels(n) AS label
WHERE NOT label IN ['Person', 'Event', 'Doc', 'Time', 'Location', 'Emotion']
RETURN DISTINCT label

// 查詢資深理專
MATCH (p:資深理專)
RETURN p.name, p.role, labels(p)

// 查詢客戶不滿事件
MATCH (e:客戶不滿)
RETURN e.event_id, e.topic, e.description

// 混合標籤查詢
MATCH (p:Person:高資產客戶)-[:MENTIONS]->(e:Event:投資決策)
RETURN p, e
```

**驗證腳本**：
```bash
uv run python scripts/verify_labels.py
```

## 版本記錄

- v1.0: 基礎架構與 KG 建構
- v1.1: LLM 動態標籤提取 ✨
  - 新增 LLMExtractor（OpenAI GPT-4o-mini）
  - 支援多標籤知識圖譜
  - 生成 41+ 語義標籤
  - 成本極低（~$0.025 處理全部資料）
- v1.2: 規劃檢索與評估模組（進行中）

## 進階功能

詳見完整文檔：
- **LLM 標籤提取**：[docs/LLM_LABEL_EXTRACTION.md](docs/LLM_LABEL_EXTRACTION.md)
- **Cypher 查詢範例**：[CHEATSHEET.md](CHEATSHEET.md)
- **專案架構**：[CLAUDE.md](CLAUDE.md)

## 開發者注意事項 ⚠️

**重要規則**：任何程式碼變更都必須同步更新相關文檔並提交到 GitHub。

詳細開發流程與文檔更新規範請參閱 [CLAUDE.md - Development Workflow & Git Policy](CLAUDE.md#development-workflow--git-policy)

### 快速檢查清單
提交前確認：
- [ ] 程式碼功能正常運作
- [ ] 更新所有相關 `.md` 文檔
- [ ] 在 CHANGELOG.md 新增條目（如適用）
- [ ] 程式碼有完整註解
- [ ] 文檔中的範例已測試
- [ ] 沒有洩漏 API keys 或敏感資訊

```bash
# 範例：提交新功能與文檔
git add src/ scripts/ *.md docs/
git commit -m "feat: 新增功能 X

- 實作 src/module.py 功能
- 更新 CLAUDE.md 使用說明
- 更新 CHANGELOG.md

🤖 Generated with [Claude Code](https://claude.com/claude-code)

Co-Authored-By: Claude <noreply@anthropic.com>
"
git push origin main
```

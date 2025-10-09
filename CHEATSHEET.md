# GraphRAG 專案速查表

## 🚀 快速啟動（5 分鐘）

```bash
# 1. 安裝依賴
uv venv && uv pip install -r requirements.txt

# 2. 準備資料
uv run python data/generate_synthetic_data.py                     # 合成對話 + 模擬新聞
# 或
uv run python scripts/fetch_financial_news.py --page-size 30      # 真實財經新聞（需 NEWSAPI_KEY）

# 3. ETL 抽取（選擇一種）
uv run python src/etl/extractor.py                    # 規則式
uv run python scripts/etl_with_llm_sample.py          # LLM 式 ✨

# 4. 啟動 Neo4j
make start

# 5. 建構知識圖譜
uv run python src/kg/builder.py --reset --force       # 規則式
uv run python src/kg/builder.py --input data/processed/extraction_results_llm.json --reset --force  # LLM ✨

# 6. 驗證標籤
uv run python scripts/verify_labels.py                # ✨ LLM 標籤檢查

# 7. 執行 Demo
make demo

### NL 查詢（Explain / Cypher）
```bash
# 啟動互動模式（建議加上 --show-cypher）
uv run python scripts/nl_neo4j_chat.py --show-cypher

# 概念型：不查 DB、只解釋
若只用向量檢索來回答長篇對話，會遇到哪些問題？

# 數據型：產生 Cypher 並查 Neo4j
陳俊宏理專最近推薦了哪些產品？
請列出謝太太與林佳穎最近一次對話的時序鏈
```
```

---

## 📂 檔案說明

| 檔案 | 用途 |
|------|------|
| `.env.sample` | 環境變數範本（複製為 `.env`） |
| `docker-compose.yml` | Neo4j 容器配置 |
| `data/generate_synthetic_data.py` | 生成台灣理專對話資料 |
| `src/etl/extractor.py` | ETL 抽取器（NER/RE） |
| `src/kg/builder.py` | 知識圖譜建構器 |
| `src/demo.py` | 互動式 Demo |
| `src/utils/neo4j_client.py` | Neo4j 連線客戶端 |
| `config/schema.py` | 資料模型 Schema |

---

## 🛠️ 常用指令

### Makefile 指令
```bash
make setup    # 初始化環境
make start    # 啟動 Neo4j
make stop     # 停止 Neo4j
make clean    # 清理資料與容器
make demo     # 執行 Demo
```

### 手動執行
```bash
# 驗證設置
./verify_setup.sh

# 測試 Neo4j 連線
uv run python src/utils/neo4j_client.py

# 清空資料庫重建
uv run python src/kg/builder.py --reset

# 查看 KG 統計
uv run python -c "from src.utils import init_neo4j; init_neo4j()"
```

---

## 🔍 Neo4j Cypher 查詢範例

### 基礎查詢

```cypher
// 查看所有節點類型
MATCH (n) RETURN DISTINCT labels(n), count(*)

// 查看所有關係類型
MATCH ()-[r]->() RETURN DISTINCT type(r), count(*)

// 查看理專列表
MATCH (p:Person {role: '理專'}) RETURN p.name

// 查看客戶列表
MATCH (p:Person {role: '客戶'}) RETURN p.name LIMIT 10
```

### 進階查詢

```cypher
// 理專推薦的產品統計
MATCH (p:Person {role: '理專'})-[:MENTIONS]->(e:Event {type: '推薦'})
RETURN p.name AS 理專, e.product AS 產品, count(*) AS 推薦次數
ORDER BY 推薦次數 DESC

// 客戶互動網路
MATCH (a:Person {role: '理專'})-[r:INTERACTS_WITH]->(c:Person {role: '客戶'})
RETURN a.name, c.name, r.weight
ORDER BY r.weight DESC
LIMIT 10

// 2-hop 關係探索
MATCH path = (p1:Person)-[*1..2]-(p2:Person)
WHERE p1.name = '陳俊宏' AND p1 <> p2
RETURN path
LIMIT 5

// 時序鏈：詢問 → 推薦 → 交易
MATCH path = (e1:Event {type: '詢問'})-[:BEFORE]->(e2:Event {type: '推薦'})
             -[:BEFORE]->(e3:Event {type: '交易'})
RETURN e1.description, e2.description, e3.description
LIMIT 3

// 證據鏈追蹤
MATCH path = (d:Doc)-[:ABOUT]->(e:Event)-[:OCCURS_AT]->(t:Time)
WHERE d.doc_id = 'conv_0001'
RETURN [node in nodes(path) | labels(node)[0] + ':' + coalesce(node.name, node.event_id, node.ts)]
```

### LLM 標籤查詢 ✨ v1.1 新功能

```cypher
// 查看所有自定義標籤
MATCH (n)
UNWIND labels(n) AS label
WHERE NOT label IN ['Person', 'Event', 'Doc', 'Time', 'Location', 'Emotion']
RETURN DISTINCT label
ORDER BY label

// 查詢資深理專
MATCH (p:資深理專)
RETURN p.name, p.role, labels(p)

// 查詢高資產客戶
MATCH (p:高資產客戶)
RETURN p.name, labels(p)

// 查詢客戶不滿事件
MATCH (e:客戶不滿)
RETURN e.event_id, e.topic, e.description

// 多標籤組合查詢
MATCH (p:Person:風險評估專家)-[:MENTIONS]->(e:Event:資產配置建議)
RETURN p.name, e.topic, labels(e)

// 標籤統計
MATCH (n)
UNWIND labels(n) AS label
WITH label, count(*) AS cnt
WHERE NOT label IN ['Person', 'Event', 'Doc', 'Time', 'Location', 'Emotion']
RETURN label, cnt
ORDER BY cnt DESC
```

> 提示：系統會自動將語義相近的標籤彙整成有限集合（人物約 15 類、事件約 20 類，其餘統一為「其他」），查詢時更容易解讀。

### 圖演算法與計數查詢

⚠️ **重要**：Neo4j 5.x 必須使用 `COUNT {}` 子查詢語法，不可使用 `SIZE(pattern)`

```cypher
// ✅ 正確：計算節點度數（中心性）
MATCH (n)
WITH n, COUNT { (n)--() } AS degree
RETURN labels(n)[0] AS type, n.name AS name, degree
ORDER BY degree DESC
LIMIT 10

// ✅ 正確：理專的客戶數量
MATCH (p:Person {role: '理專'})
RETURN p.name AS 理專, COUNT { (p)-[:INTERACTS_WITH]->(:Person) } AS 客戶數
ORDER BY 客戶數 DESC

// ✅ 正確：計算事件提及次數
MATCH (e:Event)
RETURN e.event_id, e.topic, COUNT { (e)<-[:MENTIONS]-() } AS 提及次數
ORDER BY 提及次數 DESC
LIMIT 10

// ❌ 錯誤：舊版 SIZE() 語法（會報錯）
// MATCH (p:Person) RETURN p.name, SIZE((p)-[:INTERACTS_WITH]->()) AS count

// 尋找孤立節點
MATCH (n)
WHERE NOT (n)--()
RETURN n

// 刪除孤立節點
MATCH (n)
WHERE NOT (n)--()
DELETE n
```

---

## 🐛 故障排除

### Neo4j 無法連線
```bash
# 檢查容器狀態
docker ps | grep neo4j

# 重啟容器
make stop && make start

# 查看日誌
docker logs graphrag-neo4j
```

### 資料抽取失敗
```bash
# 檢查原始資料是否存在
ls -lh data/raw/

# 重新生成
uv run python data/generate_synthetic_data.py

# 檢查抽取結果
uv run python -c "import json; print(len(json.load(open('data/processed/extraction_results.json'))))"
```

### KG 建構失敗
```bash
# 確認 Neo4j 已啟動
uv run python src/utils/neo4j_client.py

# 清空資料庫重建
uv run python src/kg/builder.py --reset

# 檢查 Neo4j Browser
open http://localhost:7474
```

---

## 📊 資料統計

### 合成資料
- 對話：100 筆
- 新聞：30 筆
- 總文件：130 份

### ETL 輸出
- 人員：260
- 事件：382
- 關係：1592

### KG 規模
- 節點：~650+（依去重結果）
- 邊：~1500+
- 節點類型：6 種（Person, Event, Time, Location, Emotion, Doc）
- 關係類型：7 種（INTERACTS_WITH, MENTIONS, OCCURS_AT, ABOUT, FEELS, BEFORE, AFTER）

---

## 🎯 Schema 速查

### 節點類型
- **Person**: `{name, role, persona_tags}`
- **Event**: `{event_id, type, topic, amount, product, description}`
- **Time**: `{ts, granularity}`
- **Location**: `{branch, region, address}`
- **Emotion**: `{polarity, intensity, keywords}`
- **Doc**: `{doc_id, title, source, spans, created_at}`

### 關係類型
- `INTERACTS_WITH`: Person ↔ Person（互動）
- `MENTIONS`: Person/Event → Event/Person（提及）
- `OCCURS_AT`: Event → Time/Location（發生於）
- `ABOUT`: Doc → Event/Person（關於）
- `FEELS`: Person → Emotion（感受）
- `BEFORE`: Event → Event（之前）
- `AFTER`: Event → Event（之後）

---

## 🔗 資源連結

- [Neo4j Browser](http://localhost:7474)（帳密：neo4j/graphrag2024）
- [Neo4j Cypher 文件](https://neo4j.com/docs/cypher-manual/current/)
- [LlamaIndex 文件](https://docs.llamaindex.ai/)
- [專案 README](./README.md)
- [實作報告](./IMPLEMENTATION_REPORT.md)
- [快速開始](./QUICKSTART.md)

---

**提示**：遇到問題先執行 `./verify_setup.sh` 檢查環境！

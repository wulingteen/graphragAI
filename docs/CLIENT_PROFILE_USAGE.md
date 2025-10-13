# 客戶畫像功能使用指南

## 功能概述

客戶畫像（ClientProfile）功能為 GraphRAG 系統增加了豐富的客戶背景資訊，實現個性化的金融服務推薦和風險管理。

**新增版本**: v1.4 (2025-10-13)

## 核心價值

### 1. 個性化推薦
- 根據客戶風險承受度推薦合適產品
- 基於投資經驗調整溝通策略
- 匹配投資目標與產品特性

### 2. 風險管理
- 偵測風險不匹配：保守型客戶詢問高風險產品
- 資產配置警示：超出風險承受範圍
- 合規檢查：確保適合性原則

### 3. 主動服務
- 人生事件觸發：結婚/生子/退休 → 理財規劃調整
- 投資目標追蹤：定期檢視目標達成度
- 產品偏好記錄：提升服務體驗

## 數據結構

### ClientProfile 節點屬性

```python
{
    "client_id": "profile_劉先生",        # 唯一識別碼
    "name": "劉先生",                     # 客戶姓名
    "age_range": "60+",                   # 年齡區間: 30-40, 40-50, 50-60, 60+
    "risk_tolerance": "穩健型",            # 風險承受度: 保守型, 穩健型, 積極型
    "investment_experience": "新手",       # 投資經驗: 新手, 1-3年, 3年以上
    "asset_range": "<100萬",              # 資產區間: <100萬, 100-500萬, 500-1000萬, 1000萬+
    "investment_goals": [                 # 投資目標（多選）
        "退休規劃",
        "資產保值",
        "被動收入"
    ],
    "preferred_products": [               # 偏好產品（多選）
        "平衡型基金",
        "債券ETF",
        "REITs基金"
    ],
    "life_events": [                      # 人生事件（多選）
        "子女留學",
        "購屋"
    ],
    "occupation": "教育業",                # 職業
    "created_at": "2025-03-24T11:06:06"  # 建檔時間
}
```

### 關係定義

```cypher
// Person 節點與 ClientProfile 節點透過 HAS_PROFILE 關係連接
(client:Person {role: '客戶'}) -[:HAS_PROFILE]-> (profile:ClientProfile)
```

## 使用流程

### 1. 生成資料

```bash
# 生成合成資料（自動產生客戶畫像）
uv run python data/generate_synthetic_data.py --conversations 100 --news 30

# 輸出：
# ✓ 已生成 100 筆對話 -> data/raw/conversations.json
# ✓ 已生成 30 筆新聞 -> data/raw/news.json
# ✓ 已生成 10 筆客戶畫像 -> data/raw/client_profiles.json
```

**生成邏輯**：
- 自動從對話中提取唯一客戶名單
- 根據風險承受度智能推斷年齡、資產、偏好產品
- 保守型：年長、中高資產、債券/定存
- 積極型：年輕、承擔風險、股票/ETF
- 穩健型：居中配置

### 2. ETL 抽取

```bash
# 執行抽取（包含客戶畫像）
uv run python src/etl/extractor.py

# 輸出：
# 📝 處理對話資料... ✓ 已處理 100 筆對話
# 📰 處理新聞資料... ✓ 已處理 30 筆新聞
# 👤 處理客戶畫像資料... ✓ 已處理 10 筆客戶畫像
# ✓ 抽取結果已儲存至 data/processed/extraction_results.json
```

**抽取內容**：
- 建立 `ClientProfile` 節點
- 建立 `Person` 節點（客戶）
- 建立 `HAS_PROFILE` 關係
- Person 的 `persona_tags` 包含風險承受度和投資經驗

### 3. 建構知識圖譜

```bash
# 啟動 Neo4j
make start

# 建構 KG（首次使用加 --reset）
uv run python src/kg/builder.py --reset

# 驗證
uv run python scripts/test_client_profiles.py
```

## 查詢範例

### 基礎查詢

```cypher
-- 1. 查看所有客戶畫像
MATCH (cp:ClientProfile)
RETURN cp.name, cp.risk_tolerance, cp.asset_range, cp.age_range
LIMIT 10

-- 2. 查詢保守型客戶
MATCH (cp:ClientProfile {risk_tolerance: '保守型'})
RETURN cp.name, cp.age_range, cp.preferred_products

-- 3. 查詢高資產客戶
MATCH (cp:ClientProfile)
WHERE cp.asset_range IN ['1000萬+', '500-1000萬']
RETURN cp.name, cp.risk_tolerance, cp.investment_goals
```

### 進階應用

#### 風險不匹配偵測

```cypher
-- 找出保守型客戶卻詢問高風險產品的情況
MATCH (client:Person {role: '客戶'})-[:HAS_PROFILE]->(cp:ClientProfile {risk_tolerance: '保守型'})
MATCH (client)-[:MENTIONS]->(e:Event {type: '詢問'})
WHERE e.product CONTAINS '股票' OR e.product CONTAINS '科技股'
RETURN client.name, cp.risk_tolerance, e.product, e.description
```

#### 產品推薦

```cypher
-- 根據偏好產品推薦類似客戶
MATCH (cp1:ClientProfile {name: '劉先生'})
MATCH (cp2:ClientProfile)
WHERE cp2.name <> cp1.name
  AND cp2.risk_tolerance = cp1.risk_tolerance
  AND ANY(p IN cp1.preferred_products WHERE p IN cp2.preferred_products)
RETURN cp2.name, cp2.preferred_products, cp2.investment_goals
LIMIT 5
```

#### 生命週期事件觸發

```cypher
-- 找出近期退休的客戶，需要調整資產配置
MATCH (cp:ClientProfile)
WHERE '退休' IN cp.life_events
  AND cp.age_range IN ['60+']
RETURN cp.name, cp.risk_tolerance, cp.asset_range, cp.preferred_products
```

#### 投資目標群組

```cypher
-- 統計各投資目標的客戶數量
MATCH (cp:ClientProfile)
UNWIND cp.investment_goals AS goal
RETURN goal, COUNT(cp) AS 客戶數
ORDER BY 客戶數 DESC
```

#### 風險偏好分布

```cypher
-- 分析不同資產區間的風險偏好分布
MATCH (cp:ClientProfile)
RETURN cp.asset_range, cp.risk_tolerance, COUNT(cp) AS 數量
ORDER BY cp.asset_range, 數量 DESC
```

## 整合查詢範例

### 理專服務歷史 + 客戶畫像

```cypher
-- 查詢理專服務過的客戶及其畫像
MATCH (advisor:Person {name: '林佳穎', role: '理專'})
      -[:INTERACTS_WITH]->(client:Person {role: '客戶'})
      -[:HAS_PROFILE]->(cp:ClientProfile)
MATCH (client)-[:MENTIONS]->(e:Event)
RETURN client.name,
       cp.risk_tolerance,
       cp.asset_range,
       COUNT(e) AS 互動次數,
       COLLECT(DISTINCT e.type) AS 事件類型
ORDER BY 互動次數 DESC
```

### 產品適配性檢查

```cypher
-- 檢查推薦事件是否符合客戶風險屬性
MATCH (advisor:Person {role: '理專'})-[:MENTIONS]->(e:Event {type: '推薦'})
MATCH (client:Person {role: '客戶'})-[:MENTIONS]->(e)
MATCH (client)-[:HAS_PROFILE]->(cp:ClientProfile)
RETURN advisor.name AS 理專,
       client.name AS 客戶,
       cp.risk_tolerance AS 風險承受度,
       e.product AS 推薦產品,
       CASE
         WHEN cp.risk_tolerance = '保守型' AND e.product IN ['債券基金', '定存', '平衡型基金'] THEN '✓ 適配'
         WHEN cp.risk_tolerance = '積極型' AND e.product IN ['股票基金', 'ETF', '科技股'] THEN '✓ 適配'
         ELSE '⚠ 需審查'
       END AS 適配狀態
LIMIT 20
```

### 客戶分群分析

```cypher
// 建立客戶群組標籤
MATCH (cp:ClientProfile)
WITH cp,
     CASE
       WHEN cp.age_range = '60+' AND '退休' IN cp.life_events THEN '退休族群'
       WHEN cp.asset_range IN ['1000萬+', '500-1000萬'] THEN '高資產族群'
       WHEN cp.investment_experience = '新手' THEN '新手投資者'
       ELSE '一般客戶'
     END AS 客戶群組
RETURN 客戶群組, COUNT(cp) AS 數量, COLLECT(cp.name)[0..5] AS 客戶樣本
```

## 自然語言查詢範例

使用 `scripts/nl_neo4j_chat.py` 進行自然語言查詢：

```bash
uv run python scripts/nl_neo4j_chat.py
```

**查詢範例**：

1. "有哪些保守型客戶的資產超過 500 萬？"
2. "幫我找出投資目標是退休規劃的客戶，並顯示他們的偏好產品"
3. "哪些客戶最近有購屋事件，可能需要理財規劃調整？"
4. "積極型客戶中，有多少人投資經驗不到 3 年？"
5. "統計各風險承受度的客戶人數分布"

## 數據維護

### 更新客戶畫像

```cypher
-- 更新風險承受度（例如客戶重新評估後）
MATCH (cp:ClientProfile {name: '劉先生'})
SET cp.risk_tolerance = '積極型',
    cp.investment_experience = '3年以上'

-- 新增人生事件
MATCH (cp:ClientProfile {name: '劉先生'})
SET cp.life_events = cp.life_events + '退休'

-- 更新偏好產品
MATCH (cp:ClientProfile {name: '劉先生'})
SET cp.preferred_products = ['ETF', 'REITs基金', '平衡型基金']
```

### 批次更新

```python
# 從 CRM 系統同步客戶畫像
from pathlib import Path
import json

# 讀取 CRM 匯出資料
crm_data = json.load(open("crm_export.json"))

# 更新 client_profiles.json
profiles = []
for client in crm_data:
    profile = {
        "client_id": f"profile_{client['name']}",
        "name": client["name"],
        "age_range": client["age_range"],
        "risk_tolerance": client["risk_profile"],
        # ... 其他欄位
    }
    profiles.append(profile)

with open("data/raw/client_profiles.json", "w", encoding="utf-8") as f:
    json.dump(profiles, f, ensure_ascii=False, indent=2)

# 重新執行 ETL + KG 建構
# uv run python src/etl/extractor.py
# uv run python src/kg/builder.py --reset
```

## 效能考量

### 索引優化

Neo4j 已自動建立以下索引：

```cypher
-- 風險承受度索引
CREATE INDEX client_profile_risk IF NOT EXISTS
FOR (cp:ClientProfile) ON (cp.risk_tolerance)

-- 資產區間索引
CREATE INDEX client_profile_asset IF NOT EXISTS
FOR (cp:ClientProfile) ON (cp.asset_range)
```

### 查詢最佳化

```cypher
-- ❌ 慢：未使用索引
MATCH (cp:ClientProfile)
WHERE '退休規劃' IN cp.investment_goals
RETURN cp

-- ✅ 快：先用索引過濾
MATCH (cp:ClientProfile {risk_tolerance: '保守型'})
WHERE '退休規劃' IN cp.investment_goals
RETURN cp
```

## 擴充方向

### 1. 動態畫像更新

根據交易行為動態調整風險承受度：

```cypher
-- 統計客戶實際交易的風險偏好
MATCH (client:Person {role: '客戶'})-[:MENTIONS]->(e:Event {type: '交易'})
MATCH (client)-[:HAS_PROFILE]->(cp:ClientProfile)
WITH client, cp,
     SUM(CASE WHEN e.product CONTAINS '股票' THEN 1 ELSE 0 END) AS 高風險交易,
     COUNT(e) AS 總交易
WHERE 總交易 > 5 AND 高風險交易 > 總交易 * 0.6
SET cp.risk_tolerance = '積極型'
RETURN client.name, cp.risk_tolerance
```

### 2. 產品推薦引擎

基於協同過濾推薦產品：

```cypher
-- 找出相似客戶喜歡但該客戶未接觸的產品
MATCH (target:ClientProfile {name: '劉先生'})
MATCH (similar:ClientProfile)
WHERE similar.risk_tolerance = target.risk_tolerance
  AND similar.age_range = target.age_range
  AND similar.name <> target.name
WITH target, similar
UNWIND similar.preferred_products AS product
WHERE NOT product IN target.preferred_products
RETURN product, COUNT(similar) AS 推薦強度
ORDER BY 推薦強度 DESC
LIMIT 5
```

### 3. 合規警示系統

```cypher
-- 找出需要重新進行風險評估的客戶（超過 1 年未更新）
MATCH (cp:ClientProfile)
WHERE datetime(cp.created_at) < datetime() - duration('P365D')
RETURN cp.name, cp.created_at, '需重新評估' AS 狀態
```

## 故障排除

### 問題 1：找不到客戶畫像檔案

```bash
# 檢查檔案是否存在
ls -la data/raw/client_profiles.json

# 重新生成
uv run python data/generate_synthetic_data.py
```

### 問題 2：ETL 未包含客戶畫像

```bash
# 檢查 extractor.py 版本
grep "client_profiles" src/etl/extractor.py

# 確認 process_dataset 函數有 profiles_path 參數
```

### 問題 3：Neo4j 無 ClientProfile 節點

```cypher
-- 檢查節點是否存在
MATCH (cp:ClientProfile) RETURN COUNT(cp)

-- 檢查約束是否建立
SHOW CONSTRAINTS

-- 重建 KG
uv run python src/kg/builder.py --reset --force
```

## 相關文件

- [Schema 定義](../config/schema.py) - `ClientProfile` 資料模型
- [ETL 抽取器](../src/etl/extractor.py) - `extract_client_profile()` 方法
- [KG 建構器](../src/kg/builder.py) - ClientProfile 節點處理
- [測試腳本](../scripts/test_client_profiles.py) - 完整測試流程

## 版本歷史

- **v1.4** (2025-10-13): 初次發布客戶畫像功能
  - 新增 ClientProfile 節點
  - 新增 HAS_PROFILE 關係
  - 智能畫像生成邏輯
  - 完整 ETL + KG 整合

---

**需要幫助？**

- 查看測試腳本：`uv run python scripts/test_client_profiles.py`
- 檢查 Neo4j Browser：http://localhost:7474
- 自然語言查詢：`uv run python scripts/nl_neo4j_chat.py`

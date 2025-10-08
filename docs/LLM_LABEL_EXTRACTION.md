# LLM 動態標籤提取指南

## 概述

從 v1.1 開始，系統支援使用 LLM 動態生成實體標籤，讓知識圖譜更豐富、更語義化。

## 核心概念

### 傳統 vs LLM 標籤

**傳統方式**（規則式）：
```
Person:客戶
Event:推薦
```

**LLM 增強方式**：
```
Person:客戶:高資產客戶:保守型投資人
Event:推薦:首次諮詢:退休規劃
```

### 多標籤優勢

1. **語義豐富性**：標籤反映實體的多維特徵
2. **查詢靈活性**：可用任何標籤進行檢索
3. **知識發現**：自動發現隱含的分類維度
4. **合規性**：自動標記風險事件、敏感客戶

## 使用方法

### 1. 安裝依賴

```bash
uv pip install openai
```

### 2. 設定 API Key

在 `.env` 添加：
```bash
OPENAI_API_KEY=sk-your-api-key-here
```

### 3. 使用 LLMExtractor

```python
from src.etl.llm_extractor import LLMExtractor

# 初始化
extractor = LLMExtractor(model="gpt-4o-mini")  # 經濟實惠的選擇

# 提取實體與標籤
text = """
理專: 陳先生您好，今天想了解什麼投資商品？
客戶: 我 50 歲了，想為退休做準備，有什麼穩健的選擇？
"""

result = extractor.extract_with_labels(text)
print(result)
# 輸出:
# {
#   "persons": [
#     {
#       "name": "陳先生",
#       "role": "客戶",
#       "custom_labels": ["退休規劃客戶", "中高齡投資人", "穩健型偏好"]
#     }
#   ],
#   "events": [
#     {
#       "event_id": "evt_001",
#       "type": "詢問",
#       "topic": "退休規劃",
#       "custom_labels": ["退休諮詢", "風險評估階段"]
#     }
#   ]
# }
```

### 4. 完整 ETL 流程

```python
from pathlib import Path
from src.etl.llm_extractor import LLMExtractor
import json

extractor = LLMExtractor()

# 讀取原始對話資料
with open("data/raw/conversations/conv_0001.json") as f:
    doc_data = json.load(f)

# 提取實體與關係
result = extractor.extract_conversation(doc_data)

# 檢視生成的標籤
for person in result.persons:
    print(f"{person.name}: {person.custom_labels}")

for event in result.events:
    print(f"{event.event_id} ({event.type}): {event.custom_labels}")
```

### 5. 建構知識圖譜

```bash
# 使用 LLM 提取器處理所有文件
uv run python scripts/etl_with_llm.py

# 建構圖譜（支援多標籤）
uv run python src/kg/builder.py --reset --force
```

## 配置選項

### 模型選擇

```python
# 經濟實惠（推薦）
extractor = LLMExtractor(model="gpt-4o-mini")

# 高品質（成本較高）
extractor = LLMExtractor(model="gpt-4o")

# 本地部署（需要額外設定）
extractor = LLMExtractor(
    api_key="local",
    model="llama-3-70b",
    base_url="http://localhost:8000/v1"
)
```

### 自定義 Prompt

修改 `src/etl/llm_extractor.py` 中的 prompt 模板，調整標籤生成策略：

```python
# 範例：強調合規標籤
prompt = f"""
...
# 特殊要求
- 對於風險揭露事件，必須添加 "合規事件" 標籤
- 對於投訴事件，必須添加 "客訴" 標籤並評估嚴重程度
- 對於高資產客戶（金額 > 500 萬），添加 "高資產客戶" 標籤
...
"""
```

## Neo4j 查詢範例

### 查詢所有退休規劃客戶

```cypher
MATCH (p:退休規劃客戶)
RETURN p
```

### 查詢首次諮詢事件

```cypher
MATCH (e:首次諮詢)
RETURN e.event_id, e.topic, e.description
```

### 混合標籤查詢

```cypher
MATCH (p:Person:高資產客戶)-[:MENTIONS]->(e:Event:風險揭露事件)
RETURN p.name, e.description
```

### 標籤統計

```cypher
MATCH (n)
UNWIND labels(n) AS label
WITH label, count(*) AS cnt
WHERE label NOT IN ['Person', 'Event', 'Doc', 'Time', 'Location', 'Emotion']
RETURN label, cnt
ORDER BY cnt DESC
LIMIT 20
```

## 成本估算

使用 `gpt-4o-mini`（2025 年 1 月價格）：
- **Input**: $0.15 / 1M tokens
- **Output**: $0.60 / 1M tokens

**示例**：處理 130 個對話文件
- 平均每對話：500 tokens input + 200 tokens output
- 總成本：(130 × 500 × $0.15 + 130 × 200 × $0.60) / 1,000,000 ≈ **$0.025 USD**

極低成本，適合實驗與小規模生產使用！

## 進階應用

### 1. 批次處理腳本

創建 `scripts/etl_with_llm.py`：

```python
from pathlib import Path
from src.etl.llm_extractor import LLMExtractor
import json

extractor = LLMExtractor()
raw_dir = Path("data/raw/conversations")
output_file = Path("data/processed/extraction_results_llm.json")

results = []

for conv_file in raw_dir.glob("*.json"):
    with open(conv_file) as f:
        doc_data = json.load(f)

    result = extractor.extract_conversation(doc_data)
    results.append(result.model_dump())

    print(f"✓ 處理完成: {conv_file.name}")

with open(output_file, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print(f"✅ 共處理 {len(results)} 份文件")
```

### 2. 混合模式（規則 + LLM）

對於高價值文件使用 LLM，一般文件使用規則：

```python
from src.etl.extractor import SimpleExtractor
from src.etl.llm_extractor import LLMExtractor

simple = SimpleExtractor()
llm = LLMExtractor()

def smart_extract(doc_data):
    # 判斷是否為高價值文件
    if is_high_value(doc_data):
        return llm.extract_conversation(doc_data)
    else:
        return simple.extract_conversation(doc_data)

def is_high_value(doc_data):
    # 示例：客訴、高額交易、VIP 客戶
    keywords = ["投訴", "不滿", "經理"]
    text = " ".join([t["text"] for t in doc_data["content"]["turns"]])
    return any(k in text for k in keywords)
```

## 最佳實踐

1. **迭代優化 Prompt**：根據實際標籤品質調整 prompt
2. **人工審核**：定期抽查 LLM 生成的標籤
3. **標籤標準化**：建立標籤詞典，避免同義詞（如 "退休規劃" vs "退休理財"）
4. **版本控制**：保留不同 prompt 版本的提取結果
5. **混合策略**：結合規則式與 LLM，平衡成本與品質

## 故障排除

### Q: OpenAI API 超時
**A**: 設定更長的 timeout 或切換到本地模型

### Q: 標籤過於碎片化
**A**: 在 prompt 中限制標籤數量（1-3 個）並提供標準範例

### Q: 成本過高
**A**:
- 使用 `gpt-4o-mini` 而非 `gpt-4o`
- 僅對高價值文件使用 LLM
- 考慮本地部署 Llama-3 或 Qwen

### Q: 標籤語言不一致
**A**: 在 prompt 中明確要求使用繁體中文

## 下一步

- [ ] 實現標籤後處理（同義詞合併、拼寫修正）
- [ ] 建立標籤詞典與本體論（Ontology）
- [ ] 支援 Few-shot 學習（提供標籤範例）
- [ ] 整合向量搜尋（標籤語義相似度）

## 參考資料

- [OpenAI API 文檔](https://platform.openai.com/docs)
- [Neo4j 多標籤節點](https://neo4j.com/docs/cypher-manual/current/syntax/node-patterns/#syntax-node-labels)
- [GraphRAG 論文](https://arxiv.org/abs/2404.16130)

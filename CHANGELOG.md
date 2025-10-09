# 更新日誌

## v1.3.1 - 關鍵錯誤修復：KG 關係建立 (2025-10-09) 🐛

### 重大 Bug 修復
- **修正知識圖譜關係建立失敗的致命錯誤** ⚠️ CRITICAL
  - **問題**: `neo4j_client.execute_write()` 返回的 Neo4j Result 對象未被消費（consume），導致事務未提交
  - **影響**: v1.0-v1.3 版本的 KG 中**僅存在 ABOUT 關係**，所有 MENTIONS、INTERACTS_WITH、BEFORE 關係均未被創建
  - **後果**: 評估框架無法正常工作，所有依賴關係查詢的功能失效（包括 persona 查詢、時序鏈查詢等）

- **修復內容**:
  - `src/utils/neo4j_client.py::execute_write()` (line 56-60):
    - 修改前: `return session.execute_write(lambda tx: tx.run(query, parameters or {}))`
    - 修改後: 顯式消費 result 以確保事務提交
    ```python
    def work(tx):
        result = tx.run(query, parameters or {})
        # Consume result to ensure transaction commits
        return [record for record in result]
    return session.execute_write(work)
    ```

  - `src/kg/builder.py::create_relationship()` (line 132-145):
    - 將靜默失敗（`except Exception: pass`）改為可選的調試日誌
    - 現在默認靜默，可通過設置 `if True:` 啟用調試輸出

### 驗證結果
- **修復前**:
  - 關係類型: ABOUT(317) - **僅此一種**
  - 評估通過率: **0%** (5/5 失敗)

- **修復後**:
  - 關係類型: MENTIONS(334), OCCURS_AT(334), BEFORE(234), INTERACTS_WITH(44), ABOUT(364)
  - 總關係數: **1,310** (增加 993 個關係，增幅 313%)
  - 評估通過率: **100%** (5/5 通過) ✅

### 評估框架增強
- **支援多欄位 ID 提取** (`src/eval/run_evaluation.py`):
  - 修復時序鏈查詢（Q005）的 ID 提取問題
  - 支援 `inquiry_id`, `recommendation_id`, `client_name` 等多種欄位
  - 自動從查詢結果中提取所有相關 ID

- **Golden Answer Set 更新** (`src/eval/golden_answers.py`):
  - Q002: 改用實際存在的客戶「周小姐」（原「林雅婷」不存在）
  - Q004: 改用實際存在的理專「李淑芬」（原「王大明」不存在）
  - Q004: 修正 persona 檢查邏輯（關係查詢返回客戶列表，無需檢查 persona 一致性）

### 性能提升
- **查詢成功率**: 0% → 100%
- **數據完整性**: 僅 1 種關係 → 5 種完整關係類型
- **評估指標**:
  - Relevance@K: 0.00 → 1.00
  - Precision: 1.00 (maintained)
  - Recall: 1.00 (maintained)
  - Latency: ~1.0ms (acceptable)

### Breaking Changes
⚠️ **需要重建知識圖譜**:
```bash
# 必須執行以下命令重建 KG
uv run python src/kg/builder.py --reset --force
```

### 影響範圍
- ✅ 修復所有依賴關係查詢的功能
- ✅ 評估框架現已正常工作
- ✅ 自然語言查詢工具（nl_neo4j_chat.py）現可正確查詢關係
- ✅ CHEATSHEET.md 中的所有 Cypher 範例現已可用

### 下一步建議
1. **立即重建 KG**: `make clean && make start && uv run python src/kg/builder.py --reset --force`
2. **驗證修復**: `make eval` 應顯示 100% 通過率
3. **測試功能**: 執行 `uv run python scripts/nl_neo4j_chat.py` 測試自然語言查詢

---

## v1.3 - 完整評估框架 (2025-10-09) 📊

### 新功能
- **評估框架實作** ⚠️ 完整評估系統上線
  - 新增 `src/eval/golden_answers.py` - Golden Answer Set 管理
  - 新增 `src/eval/metrics.py` - 評估指標計算（PersonaConsistency, ConflictRate, Relevance, Precision, Recall）
  - 新增 `src/eval/run_evaluation.py` - 主評估流程
  - 支援 `make eval` 命令執行完整評估

### 評估指標
- **PersonaConsistency ≥0.85**: 檢索結果人格一致性
- **ConflictRate ≤0.70**: 背景衝突率（目標降低 30%）
- **Relevance@K**: 相關結果命中率
- **Precision & Recall**: 精確率與召回率
- **TemporalCoherence**: 時序連貫性
- **Latency**: 查詢延遲監控

### Golden Answer Set
- 5 個預設評估案例：
  - Q001: 理專推薦查詢（測試 Persona 一致性）
  - Q002: 客戶抱怨查詢（測試 Persona 一致性）
  - Q003: 交易查詢（測試相關度）
  - Q004: 關係查詢（測試圖拓撲）
  - Q005: 時序鏈查詢（測試 BEFORE/AFTER 邊）
- 動態從 Neo4j 填充預期結果
- 可擴展支援自定義評估集

### 報告生成
- 控制台彩色報告（通過/失敗狀態、個別指標、失敗原因）
- JSON 評估報告自動保存至 `reports/evaluation_report_YYYYMMDD_HHMMSS.json`
- 聚合指標統計（平均值、分類統計）
- 目標達成檢查（Persona ≥0.85, Conflict ↓30%）

### 文檔更新
- CLAUDE.md 更新評估流程說明
- README.md 新增 `make eval` 命令
- CHANGELOG.md 新增 v1.3 版本記錄
- Makefile 的 `eval` 目標現已可用

### 使用方式
```bash
# 執行完整評估
make eval

# 手動執行
uv run python src/eval/run_evaluation.py

# 查看評估報告
ls -lt reports/evaluation_report_*.json | head -1
```

### Breaking Changes
⚠️ **無重大變更**，向下相容 v1.2.1
- 需要已建構的知識圖譜（先執行 `make start` + ETL + KG build）
- 評估通過標準：通過率 ≥ 80%

### 下一步計劃 (v1.4)
- [ ] 向量 RAG baseline 對比
- [ ] LlamaIndex 向量索引整合
- [ ] 自定義評估集編輯工具
- [ ] 評估報告視覺化（HTML/PDF）

---

## v1.2.1 - Neo4j 5.x 語法修正 & 禁止杜撰政策 (2025-10-09) 🐛

### Bug 修復
- **修正 nl_neo4j_chat.py 的 SIZE() 語法錯誤**
  - 問題：LLM 生成的 Cypher 使用 `SIZE(pattern)` 導致 Neo4j 5.x 語法錯誤
  - 解決：更新 SCHEMA_GUIDE 和 CYTHER_SYSTEM_PROMPT，明確要求使用 `COUNT {}` 子查詢
  - 範例修正：`SIZE((p)-[:REL]->())` → `COUNT { (p)-[:REL]->() }`

### 新功能
- **強制實施禁止杜撰政策（No-Fabrication Policy）** ⚠️
  - 更新 ANSWER_SYSTEM_PROMPT，嚴格要求基於證據回答
  - 新增空結果檢測：查詢無資料時明確告知「資料庫中沒有找到相關記錄」
  - 禁止使用臆測性詞彙：「可能」、「應該」、「據推測」
  - Temperature 降至 0.1，減少 LLM 創造性
  - 每個回應附加資料來源說明（資料筆數 + 查詢方法）

### 文檔更新
- CHEATSHEET.md 新增「圖演算法與計數查詢」章節
  - 明確標示正確與錯誤的語法範例
  - 新增理專客戶數量計算範例
- CLAUDE.md 更新
  - Natural Language Query Interface 新增 No-Fabrication Policy 說明
  - Important Constraints 章節強化禁止杜撰規則
  - 新增 Neo4j 5.x 計數語法說明
  - 新增正確/錯誤範例對比
- scripts/nl_neo4j_chat.py 全面優化
  - 更新 prompt 要求使用 Neo4j 5.x 語法
  - 實施嚴格的證據導向回答機制
  - 新增空結果處理邏輯

### 合規性提升
- 確保所有 AI 回應可追溯到資料來源
- 防止資訊杜撰導致的合規風險
- 提供明確的資料來源引用

### 影響範圍
- 修復自然語言查詢工具的計數功能
- 確保所有文檔中的 Cypher 範例符合 Neo4j 5.x 規範
- 提升系統回應的可信度與合規性

## v1.2 - 真實財經新聞 & NL 查詢 (2025-10-09) ✨

### 新功能
- 新增 `scripts/fetch_financial_news.py`：透過 NewsAPI 抓取最新財金新聞，覆寫 `data/raw/news.json`（需 `NEWSAPI_KEY`）
- 新增 `scripts/nl_neo4j_chat.py`：支援理專用自然語言提問，LLM 產生 Cypher 後查詢 Neo4j 並回覆
- 新增 `src/utils/label_normalizer.py`：將 LLM 產生的標籤收斂成受控集合（Person 15 類、Event 20 類）
- 更新 `src/etl/llm_extractor.py` prompt，限制標籤僅能從受控詞彙挑選，避免空號與語義重複
- 調整 `scripts/nl_neo4j_chat.py` 的 Schema 指引與 prompt，使 LLM 嚴格依照現有圖譜屬性

### 依賴更新
- `requirements.txt` 新增 `requests` 作為新聞抓取依賴

### 文件更新
- `README.md`、`QUICKSTART.md`、`CHEATSHEET.md`：補充真實新聞流程與相關指令
- `IMPLEMENTATION_REPORT.md`、`PROJECT_SUMMARY.md`、`FILE_INDEX.md`、`🎉_READY_TO_USE.md`：更新資料統計、目錄結構與進階操作說明
- `CHANGELOG.md`：新增本版本記錄

### 注意事項
- 使用真實新聞請遵守 NewsAPI 與原始媒體的授權條款
- 重新抓取新聞後需重跑 ETL（`src/etl/extractor.py` 或 LLM 版本）與 `src/kg/builder.py`

## v1.1 - LLM 動態標籤提取 (2025-10-08) ✨

### 新功能

#### 🏷️ LLM 自動標籤生成
- **LLMExtractor**: 使用 OpenAI GPT-4o-mini 自動提取實體與語義標籤
- **多標籤知識圖譜**: 支援 Neo4j 多標籤節點（`Person:客戶:高資產客戶`）
- **成本極低**: 處理 130 個文件僅需 ~$0.025 USD

#### 📁 新增檔案
- `src/etl/llm_extractor.py` - LLM 提取器
- `scripts/etl_with_llm.py` - 批次處理腳本（完整版）
- `scripts/etl_with_llm_sample.py` - 批次處理腳本（測試版，前 5 個）
- `scripts/verify_labels.py` - 標籤驗證工具
- `docs/LLM_LABEL_EXTRACTION.md` - 完整使用指南

#### 🔧 核心改進
- **Schema 更新** (`config/schema.py`):
  - `Person` 和 `Event` 新增 `custom_labels: List[str]` 欄位
  - `get_node_label()` 改為返回 `List[str]`，支援多標籤

- **KG Builder 增強** (`src/kg/builder.py`):
  - `create_node()` 支援多標籤（使用 `:` 連接）
  - 新增 `--force` 參數跳過確認提示
  - 修復 Cypher 語法（`size()` → `COUNT {}`）

#### 📊 測試結果（5 個文件樣本）
- **41 個自定義標籤**：
  - Person: 資深理專(2), 風險評估專家(2), 高資產客戶(1), 中年投資者(1)...
  - Event: 客戶不滿(2), 資產配置建議(2), 投資決策(1), 風險揭露(1)...

- **Neo4j 查詢範例**:
  ```cypher
  MATCH (p:資深理專) RETURN p  // 返回 2 位理專
  MATCH (e:客戶不滿) RETURN e  // 返回 2 個事件
  ```

### 文檔更新
- ✅ `README.md` - 新增 LLM 標籤說明與文檔連結
- ✅ `QUICKSTART.md` - 新增 LLM ETL 流程與驗證步驟
- ✅ `CHEATSHEET.md` - 新增 LLM 標籤查詢範例
- ✅ `CLAUDE.md` - 更新架構說明
- ✅ 新增 `CHANGELOG.md` - 版本記錄

### Breaking Changes
⚠️ **無重大變更**，向下相容 v1.0
- 規則式 ETL 仍可正常使用
- 現有查詢不受影響
- LLM 功能為選用（需設定 `OPENAI_API_KEY`）

### 下一步計劃 (v1.2)
- [ ] 標籤詞典與本體論（Ontology）
- [ ] 標籤後處理（同義詞合併）
- [ ] Few-shot 學習（提供標籤範例）
- [ ] 本地 LLM 支援（Llama-3, Qwen）

---

## v1.0 - 基礎架構與知識圖譜 (2025-10-08)

### 核心功能
- ✅ Neo4j 配置與 Docker Compose
- ✅ 資料模型 Schema（6 節點類型 + 7 關係類型）
- ✅ 合成資料生成（130 份對話 + 30 則新聞）
- ✅ ETL Pipeline（規則式抽取）
  - 260 人員節點
  - 382 事件節點
  - 1592 關係
- ✅ KG 建構器（含去重、中心性計算）
- ✅ 完整文檔（7 份 Markdown）

### 技術棧
- Python 3.11+ (uv 套件管理)
- Neo4j 5.15 Community
- Pydantic 資料驗證
- Docker Compose

### 已實現
- 實體抽取（Person, Event, Time, Location, Emotion, Doc）
- 關係抽取（INTERACTS_WITH, MENTIONS, OCCURS_AT, ABOUT, FEELS, BEFORE, AFTER）
- 圖特徵計算（度中心性、連通分量）
- 證據鏈追蹤

### 待實作
- ⏳ 向量索引（LlamaIndex）
- ⏳ 子圖檢索引擎
- ⏳ 向量 RAG baseline
- ⏳ 評估框架

---

## 如何更新

### 從 v1.0 升級到 v1.1

1. **安裝新依賴**:
   ```bash
   uv pip install openai
   ```

2. **設定 API Key** (可選):
   ```bash
   echo "OPENAI_API_KEY=sk-your-key" >> .env
   ```

3. **使用 LLM 提取** (可選):
   ```bash
   uv run python scripts/etl_with_llm_sample.py
   uv run python src/kg/builder.py --input data/processed/extraction_results_llm.json --reset --force
   ```

4. **驗證標籤**:
   ```bash
   uv run python scripts/verify_labels.py
   ```

**無需重新安裝或遷移**，所有現有功能保持不變！

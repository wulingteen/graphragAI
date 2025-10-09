"""自然語言 RAG 端到端評估器"""
import json
import time
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.append(str(Path(__file__).parent.parent.parent))

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from src.eval.nl_golden_answers import NLGoldenAnswer
from src.utils.neo4j_client import neo4j_client

try:
    from openai import OpenAI
except ImportError:
    print("❌ 缺少 openai 套件，請執行: uv pip install openai")
    sys.exit(1)


# 重用 nl_neo4j_chat.py 的 prompts
SCHEMA_GUIDE = """
圖譜 Schema 與資料背景：
- 節點類型
  • Person：理專或客戶，屬性 {name, role}
  • Event：事件，屬性 {event_id, type, topic, amount, product, description}。type 可能為 詢問/推薦/交易/揭露/抱怨/讚揚
  • Doc：文件，屬性 {doc_id, title, source, created_at}，其中 source 為 conversation 或 news
  • Time：時間節點 {ts, granularity}
  • Emotion：情緒節點（少量），屬性 {polarity, intensity, keywords}
- 關係
  • (Person)-[:INTERACTS_WITH]->(Person) 代表理專與客戶互動次數
  • (Person)-[:MENTIONS]->(Event) 表示人物在對話或新聞中提到事件
  • (Event)-[:OCCURS_AT]->(Time) 連結事件與時間
  • (Doc)-[:ABOUT]->(Event) 將文件與事件關聯
  • (Person)-[:FEELS]->(Emotion) 少量存在
  • (Event)-[:BEFORE]->(Event) 代表事件時序
- 查詢建議
  • 所有 Cypher 都要加 LIMIT（預設 20）
  • ⚠️ 計數語法：必須使用 COUNT {} 子查詢，不可使用 SIZE(pattern)
"""

CYPHER_SYSTEM_PROMPT = """你是一位熟悉 Neo4j 5.x 與財富管理業務的 Cypher 專家助理。
請將理專的自然語言提問轉換成可以在下列圖譜上執行的 Cypher 查詢。
務必：
- 完整閱讀 schema 說明，僅使用其中提到的節點/屬性/標籤
- 提供 JSON 輸出，包含：
  - "cypher": 查詢字串
  - "thought": 你簡短的思考（中文）
- 每個查詢都要帶 LIMIT
- ⚠️ Neo4j 5.x 語法：計數必須用 COUNT {} 子查詢，絕不可使用 SIZE(pattern)
"""

ANSWER_SYSTEM_PROMPT = """你是一位支援銀行理專的 AI 助理。請根據使用者問題、Cypher 查詢與 Neo4j 回傳的資料，用中文總結重點。

⚠️ 嚴格遵守：
1. 禁止杜撰：只能根據 Neo4j 回傳的實際資料回答
2. 證據導向：每個陳述都必須有明確的資料來源
3. 誠實回應：若查詢結果為空，必須明確表示「資料庫中沒有相關記錄」
"""


class NLRAGResult(BaseModel):
    """單次 NL-RAG 評估結果"""

    query_id: str
    question: str

    # 執行結果
    generated_cypher: str = Field(default="", description="LLM 生成的 Cypher 查詢")
    cypher_thought: str = Field(default="", description="LLM 生成 Cypher 的思考過程")
    cypher_execution_success: bool = Field(default=False, description="Cypher 執行是否成功")
    cypher_error: Optional[str] = Field(default=None, description="Cypher 執行錯誤訊息")

    neo4j_results: List[Dict[str, Any]] = Field(default_factory=list, description="Neo4j 查詢結果")
    result_count: int = Field(default=0, description="查詢結果數量")

    generated_answer: str = Field(default="", description="LLM 生成的答案")

    # 評估指標
    answer_quality_score: float = Field(default=0.0, description="答案品質分數 (0-1)")
    factual_correctness_score: float = Field(default=0.0, description="事實正確性分數 (0-1)")
    completeness_score: float = Field(default=0.0, description="完整性分數 (0-1)")

    contains_required_entities: bool = Field(default=False, description="是否包含必需實體")
    contains_required_keywords: bool = Field(default=False, description="是否包含必需關鍵詞")
    contains_forbidden_content: bool = Field(default=False, description="是否包含禁止內容")

    # 時間統計
    cypher_generation_time_ms: float = Field(default=0.0)
    neo4j_query_time_ms: float = Field(default=0.0)
    answer_generation_time_ms: float = Field(default=0.0)
    total_time_ms: float = Field(default=0.0)

    # 綜合評估
    passed: bool = Field(default=False, description="是否通過評估")
    failure_reasons: List[str] = Field(default_factory=list, description="失敗原因列表")


class NLRAGEvaluator:
    """自然語言 RAG 端到端評估器"""

    def __init__(self, model: str = "gpt-4o-mini"):
        load_dotenv()
        self.client = OpenAI()
        self.model = model

    def generate_cypher(self, question: str, limit: int = 20) -> Dict[str, Any]:
        """使用 LLM 生成 Cypher 查詢"""
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0.1,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": CYPHER_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "schema": SCHEMA_GUIDE,
                            "question": question,
                            "default_limit": limit,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        )

        payload = json.loads(response.choices[0].message.content)
        cypher = payload.get("cypher", "")
        if "LIMIT" not in cypher.upper():
            cypher = f"{cypher.rstrip().rstrip(';')} LIMIT {limit}"
        payload["cypher"] = cypher
        return payload

    def execute_cypher(self, cypher: str) -> tuple[List[Dict[str, Any]], Optional[str]]:
        """執行 Cypher 查詢，返回 (結果, 錯誤訊息)"""
        try:
            results = neo4j_client.execute_query(cypher)
            # 將 Neo4j Node/Relationship 對象轉換為可序列化的字典
            serializable_results = []
            for record in results:
                serializable_record = {}
                for key, value in record.items():
                    serializable_record[key] = self._make_serializable(value)
                serializable_results.append(serializable_record)
            return serializable_results, None
        except Exception as e:
            return [], str(e)

    def _make_serializable(self, obj):
        """將 Neo4j 對象轉換為可序列化的格式"""
        # 處理 Neo4j Node
        if hasattr(obj, '_properties'):
            return dict(obj)
        # 處理 Neo4j Relationship
        elif hasattr(obj, 'type'):
            return {"type": obj.type, "properties": dict(obj)}
        # 處理列表
        elif isinstance(obj, list):
            return [self._make_serializable(item) for item in obj]
        # 處理字典
        elif isinstance(obj, dict):
            return {k: self._make_serializable(v) for k, v in obj.items()}
        # 其他類型直接返回
        else:
            return obj

    def generate_answer(
        self,
        question: str,
        cypher: str,
        rows: List[Dict[str, Any]],
    ) -> str:
        """使用 LLM 生成自然語言答案"""
        # 檢測空結果
        if not rows or len(rows) == 0:
            return "資料庫中沒有找到相關記錄。"

        rows_text = json.dumps(rows, ensure_ascii=False, indent=2)

        user_content = {
            "question": question,
            "cypher": cypher,
            "rows": rows_text,
            "data_count": len(rows),
            "reminder": "請確實根據上述 rows 中的資料回答，不可編造任何資料庫中沒有的資訊。"
        }

        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0.1,
            messages=[
                {"role": "system", "content": ANSWER_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(user_content, ensure_ascii=False),
                },
            ],
        )

        return response.choices[0].message.content

    def evaluate_single_query(self, golden_answer: NLGoldenAnswer) -> NLRAGResult:
        """評估單一自然語言查詢"""
        result = NLRAGResult(
            query_id=golden_answer.query_id,
            question=golden_answer.question,
        )

        total_start = time.perf_counter()

        # Step 1: LLM 生成 Cypher
        print(f"\n  [1/3] 生成 Cypher...")
        cypher_start = time.perf_counter()
        try:
            cypher_payload = self.generate_cypher(golden_answer.question)
            result.generated_cypher = cypher_payload.get("cypher", "")
            result.cypher_thought = cypher_payload.get("thought", "")
            result.cypher_generation_time_ms = (time.perf_counter() - cypher_start) * 1000
            print(f"      ✓ Cypher: {result.generated_cypher[:80]}...")
        except Exception as e:
            result.cypher_error = str(e)
            result.failure_reasons.append(f"Cypher 生成失敗: {e}")
            result.total_time_ms = (time.perf_counter() - total_start) * 1000
            return result

        # Step 2: 執行 Cypher 查詢
        print(f"  [2/3] 執行 Neo4j 查詢...")
        query_start = time.perf_counter()
        neo4j_results, error = self.execute_cypher(result.generated_cypher)
        result.neo4j_query_time_ms = (time.perf_counter() - query_start) * 1000

        if error:
            result.cypher_execution_success = False
            result.cypher_error = error
            result.failure_reasons.append(f"Cypher 執行失敗: {error}")
            result.total_time_ms = (time.perf_counter() - total_start) * 1000
            print(f"      ✗ 執行失敗: {error[:50]}...")
            return result

        result.cypher_execution_success = True
        result.neo4j_results = neo4j_results
        result.result_count = len(neo4j_results)
        print(f"      ✓ 查詢到 {result.result_count} 筆結果")

        # Step 3: LLM 生成答案
        print(f"  [3/3] 生成自然語言答案...")
        answer_start = time.perf_counter()
        try:
            result.generated_answer = self.generate_answer(
                golden_answer.question,
                result.generated_cypher,
                neo4j_results,
            )
            result.answer_generation_time_ms = (time.perf_counter() - answer_start) * 1000
            print(f"      ✓ 答案: {result.generated_answer[:80]}...")
        except Exception as e:
            result.failure_reasons.append(f"答案生成失敗: {e}")
            result.total_time_ms = (time.perf_counter() - total_start) * 1000
            return result

        result.total_time_ms = (time.perf_counter() - total_start) * 1000

        # Step 4: 評估答案品質
        self._evaluate_answer_quality(result, golden_answer)

        # Step 5: 判定是否通過
        result.passed = self._check_pass_criteria(result, golden_answer)

        return result

    def _evaluate_answer_quality(self, result: NLRAGResult, golden: NLGoldenAnswer):
        """評估答案品質（基於規則的簡化版本）"""
        answer = result.generated_answer.lower()

        # 檢查必需實體
        if golden.must_include_entities:
            result.contains_required_entities = all(
                entity.lower() in answer for entity in golden.must_include_entities
            )
        else:
            result.contains_required_entities = True

        # 檢查必需關鍵詞
        if golden.must_include_keywords:
            result.contains_required_keywords = all(
                keyword.lower() in answer for keyword in golden.must_include_keywords
            )
        else:
            result.contains_required_keywords = True

        # 檢查禁止內容
        if golden.must_not_include:
            result.contains_forbidden_content = any(
                forbidden.lower() in answer for forbidden in golden.must_not_include
            )
        else:
            result.contains_forbidden_content = False

        # 計算簡化的事實正確性分數
        if golden.allow_no_data and result.result_count == 0:
            # 無資料情況：檢查是否正確回答「沒有資料」
            has_no_data_message = any(
                phrase in answer for phrase in ["沒有找到", "沒有相關記錄", "資料庫中沒有"]
            )
            result.factual_correctness_score = 1.0 if has_no_data_message else 0.0
        else:
            # 有資料情況：基於實體和關鍵詞
            score = 0.0
            if result.contains_required_entities:
                score += 0.5
            if result.contains_required_keywords:
                score += 0.5
            if result.contains_forbidden_content:
                score -= 0.5
            result.factual_correctness_score = max(0.0, min(1.0, score))

        # 完整性分數（簡化）
        if result.result_count > 0:
            result.completeness_score = 1.0
        elif golden.allow_no_data:
            result.completeness_score = 1.0
        else:
            result.completeness_score = 0.0

        # 答案品質綜合分數
        result.answer_quality_score = (
            result.factual_correctness_score * 0.6 +
            result.completeness_score * 0.4
        )

    def _check_pass_criteria(self, result: NLRAGResult, golden: NLGoldenAnswer) -> bool:
        """檢查是否通過評估標準"""
        result.failure_reasons = []

        # 必須成功執行 Cypher
        if not result.cypher_execution_success:
            result.failure_reasons.append("Cypher 執行失敗")
            return False

        # 檢查事實正確性
        if result.factual_correctness_score < golden.min_factual_correctness:
            result.failure_reasons.append(
                f"事實正確性 {result.factual_correctness_score:.2f} < {golden.min_factual_correctness:.2f}"
            )

        # 檢查必需實體
        if not result.contains_required_entities and golden.must_include_entities:
            result.failure_reasons.append(
                f"缺少必需實體: {', '.join(golden.must_include_entities)}"
            )

        # 檢查必需關鍵詞
        if not result.contains_required_keywords and golden.must_include_keywords:
            result.failure_reasons.append(
                f"缺少必需關鍵詞: {', '.join(golden.must_include_keywords)}"
            )

        # 檢查禁止內容
        if result.contains_forbidden_content:
            result.failure_reasons.append("包含禁止內容")

        # 檢查答案品質
        if result.answer_quality_score < golden.min_answer_similarity:
            result.failure_reasons.append(
                f"答案品質 {result.answer_quality_score:.2f} < {golden.min_answer_similarity:.2f}"
            )

        return len(result.failure_reasons) == 0


if __name__ == "__main__":
    # 測試評估器
    from src.eval.nl_golden_answers import create_default_nl_golden_set
    from src.utils.neo4j_client import init_neo4j

    init_neo4j()

    evaluator = NLRAGEvaluator()
    golden_set = create_default_nl_golden_set()

    # 測試第一個查詢
    test_answer = golden_set.answers[0]
    print(f"\n測試查詢: {test_answer.question}")

    result = evaluator.evaluate_single_query(test_answer)

    print(f"\n評估結果:")
    print(f"  通過: {result.passed}")
    print(f"  生成的 Cypher: {result.generated_cypher}")
    print(f"  查詢結果數: {result.result_count}")
    print(f"  生成的答案: {result.generated_answer[:200]}...")
    print(f"  答案品質分數: {result.answer_quality_score:.2f}")
    print(f"  事實正確性: {result.factual_correctness_score:.2f}")
    print(f"  總耗時: {result.total_time_ms:.1f} ms")

    if not result.passed:
        print(f"\n失敗原因:")
        for reason in result.failure_reasons:
            print(f"  - {reason}")

    neo4j_client.close()

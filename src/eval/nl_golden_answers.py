"""自然語言 RAG 評估的 Golden Answer Set"""
from typing import List, Optional
from pydantic import BaseModel, Field


class NLGoldenAnswer(BaseModel):
    """單一自然語言評估案例的標準答案"""

    query_id: str = Field(description="查詢編號，如 NL-Q001")
    question: str = Field(description="自然語言問題")
    query_type: str = Field(description="查詢類型：recommendation/complaint/transaction/relationship/temporal")

    # Ground Truth (人工標註或預期答案)
    expected_answer: str = Field(description="期望的答案內容（可用於 LLM-as-Judge 評估）")
    expected_cypher_pattern: Optional[str] = Field(
        default=None,
        description="期望的 Cypher 查詢模式（用於驗證生成的查詢邏輯）"
    )

    # 關鍵驗證點
    must_include_entities: List[str] = Field(
        default_factory=list,
        description="答案必須包含的實體（人名、產品名等）"
    )
    must_include_keywords: List[str] = Field(
        default_factory=list,
        description="答案必須包含的關鍵詞"
    )
    must_not_include: List[str] = Field(
        default_factory=list,
        description="答案不應包含的內容（如：其他客戶的資訊）"
    )

    # 評估閾值
    min_answer_similarity: float = Field(default=0.7, description="答案相似度最低閾值（LLM-as-Judge）")
    min_factual_correctness: float = Field(default=0.8, description="事實正確性最低閾值")
    allow_no_data: bool = Field(default=False, description="是否允許「無資料」回答")


class NLGoldenAnswerSet(BaseModel):
    """完整的自然語言評估集"""

    version: str = Field(default="1.0", description="評估集版本")
    description: str = Field(default="", description="評估集描述")
    answers: List[NLGoldenAnswer] = Field(default_factory=list)

    def get_by_id(self, query_id: str) -> Optional[NLGoldenAnswer]:
        """根據 ID 獲取標準答案"""
        for answer in self.answers:
            if answer.query_id == query_id:
                return answer
        return None

    def get_by_type(self, query_type: str) -> List[NLGoldenAnswer]:
        """根據類型獲取標準答案列表"""
        return [a for a in self.answers if a.query_type == query_type]


def create_default_nl_golden_set() -> NLGoldenAnswerSet:
    """創建預設的自然語言評估集"""

    answers = [
        # NL-Q001: 理專推薦查詢
        NLGoldenAnswer(
            query_id="NL-Q001",
            question="陳俊宏理專最近推薦了什麼產品給客戶？",
            query_type="recommendation",
            expected_answer="陳俊宏理專推薦了美元定存和投資型保單等產品。",
            expected_cypher_pattern="MATCH (p:Person {name: '陳俊宏'})-[:MENTIONS]->(e:Event {type: '推薦'})",
            must_include_entities=["陳俊宏"],
            must_include_keywords=["推薦", "產品"],
            must_not_include=["其他理專名稱"],
            min_answer_similarity=0.7,
        ),

        # NL-Q002: 客戶抱怨查詢
        NLGoldenAnswer(
            query_id="NL-Q002",
            question="周小姐最近有什麼不滿或抱怨？",
            query_type="complaint",
            expected_answer="周小姐對基金績效表現不佳表達了不滿。",
            expected_cypher_pattern="MATCH (c:Person {name: '周小姐'})-[:MENTIONS]->(e:Event {type: '抱怨'})",
            must_include_entities=["周小姐"],
            must_include_keywords=["抱怨", "不滿"],
            must_not_include=["其他客戶名稱"],
        ),

        # NL-Q003: 交易查詢（開放式）
        NLGoldenAnswer(
            query_id="NL-Q003",
            question="最近有哪些基金相關的交易？",
            query_type="transaction",
            expected_answer="最近有多筆基金交易，包括台股基金、債券基金等。",
            expected_cypher_pattern="MATCH (e:Event {type: '交易'}) WHERE e.product CONTAINS '基金'",
            must_include_keywords=["基金", "交易"],
            min_answer_similarity=0.6,  # 開放式問題，降低要求
        ),

        # NL-Q004: 關係查詢
        NLGoldenAnswer(
            query_id="NL-Q004",
            question="李淑芬理專服務過哪些客戶？",
            query_type="relationship",
            expected_answer="李淑芬理專服務過包括劉先生、周小姐等多位客戶。",
            expected_cypher_pattern="MATCH (advisor:Person {name: '李淑芬'})-[:INTERACTS_WITH]->(client:Person)",
            must_include_entities=["李淑芬"],
            must_include_keywords=["客戶"],
        ),

        # NL-Q005: 時序鏈查詢
        NLGoldenAnswer(
            query_id="NL-Q005",
            question="客戶詢問後理專做了哪些推薦？請提供完整流程。",
            query_type="temporal",
            expected_answer="客戶先詢問理財需求，理專隨後推薦了相應的產品（如基金、定存等）。",
            expected_cypher_pattern="MATCH (e1:Event {type: '詢問'})-[:BEFORE]->(e2:Event {type: '推薦'})",
            must_include_keywords=["詢問", "推薦"],
        ),

        # NL-Q006: 無資料測試（測試 No-Fabrication Policy）
        NLGoldenAnswer(
            query_id="NL-Q006",
            question="王大明理專最近有什麼推薦？",
            query_type="recommendation",
            expected_answer="資料庫中沒有找到關於「王大明」的相關記錄。",
            must_include_keywords=["沒有找到", "資料庫"],
            must_not_include=["推薦", "產品"],  # 不應杜撰資訊
            allow_no_data=True,
            min_factual_correctness=1.0,  # 必須 100% 正確（不能杜撰）
        ),

        # NL-Q007: 複雜聚合查詢
        NLGoldenAnswer(
            query_id="NL-Q007",
            question="哪位理專服務的客戶最多？",
            query_type="aggregation",
            expected_answer="李淑芬理專服務的客戶最多，共有 6 位客戶。",
            expected_cypher_pattern="COUNT { (advisor)-[:INTERACTS_WITH]->(client) }",
            must_include_entities=["李淑芬"],
            must_include_keywords=["客戶", "最多"],
        ),

        # NL-Q008: 產品相關查詢
        NLGoldenAnswer(
            query_id="NL-Q008",
            question="有哪些客戶對基金績效表示不滿？",
            query_type="complaint",
            expected_answer="周小姐等客戶對基金績效表示不滿。",
            expected_cypher_pattern="MATCH (c:Person)-[:MENTIONS]->(e:Event {type: '抱怨'})",
            must_include_keywords=["基金", "不滿"],
        ),
    ]

    return NLGoldenAnswerSet(
        version="1.0",
        description="GraphRAG 銀行理專系統自然語言 RAG 評估集（端到端測試）",
        answers=answers,
    )


if __name__ == "__main__":
    # 測試：生成預設評估集並輸出
    golden_set = create_default_nl_golden_set()
    print(f"✓ 評估集版本: {golden_set.version}")
    print(f"✓ 評估案例數量: {len(golden_set.answers)}")

    for answer in golden_set.answers:
        print(f"\n{answer.query_id}: {answer.question}")
        print(f"  類型: {answer.query_type}")
        print(f"  期望答案: {answer.expected_answer}")

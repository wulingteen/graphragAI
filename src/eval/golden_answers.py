"""Golden Answer Set 定義與管理"""
from typing import List, Optional
from pydantic import BaseModel, Field


class GoldenAnswer(BaseModel):
    """單一評估案例的標準答案"""

    query_id: str = Field(description="查詢編號，如 Q001")
    query_text: str = Field(description="查詢問題")
    query_type: str = Field(description="查詢類型：recommendation/complaint/transaction/relationship")

    # Neo4j 查詢
    cypher_query: str = Field(description="標準 Cypher 查詢")
    cypher_params: dict = Field(default_factory=dict, description="查詢參數")

    # Ground Truth
    expected_event_ids: List[str] = Field(default_factory=list, description="預期的事件 ID 列表")
    expected_person_names: List[str] = Field(default_factory=list, description="預期的人員名稱")
    expected_products: List[str] = Field(default_factory=list, description="預期的產品名稱")

    # Persona 一致性檢查
    primary_persona_field: Optional[str] = Field(default=None, description="主要人格字段：advisor/client")
    primary_persona_name: Optional[str] = Field(default=None, description="主要人格名稱")

    # 評估閾值
    min_relevance: float = Field(default=0.8, description="最小相關度閾值")
    min_persona_consistency: float = Field(default=0.85, description="最小 Persona 一致性閾值")
    max_conflict_rate: float = Field(default=0.15, description="最大衝突率閾值")


class GoldenAnswerSet(BaseModel):
    """完整的評估集"""

    version: str = Field(default="1.0", description="評估集版本")
    description: str = Field(default="", description="評估集描述")
    answers: List[GoldenAnswer] = Field(default_factory=list)

    def get_by_id(self, query_id: str) -> Optional[GoldenAnswer]:
        """根據 ID 獲取標準答案"""
        for answer in self.answers:
            if answer.query_id == query_id:
                return answer
        return None

    def get_by_type(self, query_type: str) -> List[GoldenAnswer]:
        """根據類型獲取標準答案列表"""
        return [a for a in self.answers if a.query_type == query_type]


def create_default_golden_set() -> GoldenAnswerSet:
    """創建預設的評估集（基於合成資料）"""

    answers = [
        # Q001: 理專推薦查詢
        GoldenAnswer(
            query_id="Q001",
            query_text="陳俊宏理專最近推薦了什麼產品？",
            query_type="recommendation",
            cypher_query="""
                MATCH (p:Person {name: $advisor_name, role: '理專'})-[:MENTIONS]->(e:Event {type: '推薦'})
                RETURN e.event_id AS event_id,
                       e.product AS product,
                       e.description AS description
                ORDER BY e.event_id
                LIMIT 10
            """,
            cypher_params={"advisor_name": "陳俊宏"},
            expected_event_ids=[],  # 動態填充
            expected_products=["台股基金", "債券基金", "平衡型基金"],
            primary_persona_field="advisor",
            primary_persona_name="陳俊宏",
            min_persona_consistency=0.85,
        ),

        # Q002: 客戶抱怨查詢
        GoldenAnswer(
            query_id="Q002",
            query_text="周小姐最近有什麼抱怨？",
            query_type="complaint",
            cypher_query="""
                MATCH (c:Person {name: $client_name, role: '客戶'})-[:MENTIONS]->(e:Event {type: '抱怨'})
                RETURN e.event_id AS event_id,
                       e.description AS description,
                       e.topic AS topic
                ORDER BY e.event_id
                LIMIT 10
            """,
            cypher_params={"client_name": "周小姐"},
            expected_event_ids=[],
            primary_persona_field="client",
            primary_persona_name="周小姐",
            min_persona_consistency=0.9,
        ),

        # Q003: 交易查詢
        GoldenAnswer(
            query_id="Q003",
            query_text="過去有哪些基金交易？",
            query_type="transaction",
            cypher_query="""
                MATCH (e:Event {type: '交易'})
                WHERE e.product CONTAINS '基金'
                RETURN e.event_id AS event_id,
                       e.product AS product,
                       e.amount AS amount,
                       e.description AS description
                ORDER BY e.event_id
                LIMIT 20
            """,
            cypher_params={},
            expected_products=["台股基金", "債券基金", "平衡型基金", "科技基金"],
            min_relevance=0.7,
            min_persona_consistency=0.0,  # 不檢查 persona（多人參與）
        ),

        # Q004: 關係查詢
        GoldenAnswer(
            query_id="Q004",
            query_text="李淑芬理專服務過哪些客戶？",
            query_type="relationship",
            cypher_query="""
                MATCH (advisor:Person {name: $advisor_name, role: '理專'})
                      -[:INTERACTS_WITH]->(client:Person {role: '客戶'})
                RETURN DISTINCT client.name AS client_name
                ORDER BY client_name
            """,
            cypher_params={"advisor_name": "李淑芬"},
            expected_person_names=[],  # 動態填充
            primary_persona_field=None,  # 不檢查 persona（查詢返回客戶列表，非特定人格）
            primary_persona_name=None,
            min_persona_consistency=0.0,  # 不檢查 persona
            max_conflict_rate=1.0,  # 不檢查衝突率
        ),

        # Q005: 時序鏈查詢
        GoldenAnswer(
            query_id="Q005",
            query_text="詢問後接推薦的完整流程有哪些？",
            query_type="temporal_chain",
            cypher_query="""
                MATCH path = (e1:Event {type: '詢問'})-[:BEFORE]->(e2:Event {type: '推薦'})
                RETURN e1.event_id AS inquiry_id,
                       e2.event_id AS recommendation_id,
                       e1.description AS inquiry_desc,
                       e2.description AS recommendation_desc
                LIMIT 10
            """,
            cypher_params={},
            expected_event_ids=[],
            min_relevance=0.6,
            min_persona_consistency=0.0,  # 時序鏈不檢查單一人格
        ),
    ]

    return GoldenAnswerSet(
        version="1.0",
        description="GraphRAG 銀行理專系統預設評估集（基於合成資料）",
        answers=answers,
    )


if __name__ == "__main__":
    # 測試：生成預設評估集並輸出
    golden_set = create_default_golden_set()
    print(f"✓ 評估集版本: {golden_set.version}")
    print(f"✓ 評估案例數量: {len(golden_set.answers)}")

    for answer in golden_set.answers:
        print(f"\n{answer.query_id}: {answer.query_text}")
        print(f"  類型: {answer.query_type}")
        print(f"  Persona: {answer.primary_persona_name or 'N/A'}")

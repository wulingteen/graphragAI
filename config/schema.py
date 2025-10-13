"""GraphRAG 資料模型 Schema 定義"""
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


# ========== 節點類型 ==========

class PersonRole(str, Enum):
    """人員角色"""
    CLIENT = "客戶"
    ADVISOR = "理專"
    MANAGER = "經理"


class EventType(str, Enum):
    """事件類型"""
    INQUIRY = "詢問"
    RECOMMENDATION = "推薦"
    TRANSACTION = "交易"
    DISCLOSURE = "揭露"
    COMPLAINT = "抱怨"
    PRAISE = "讚揚"


class EmotionPolarity(str, Enum):
    """情緒極性"""
    POSITIVE = "正向"
    NEUTRAL = "中性"
    NEGATIVE = "負向"


class Person(BaseModel):
    """人員節點"""
    name: str
    role: PersonRole
    persona_tags: List[str] = Field(default_factory=list, description="性格標籤：保守型/積極型/謹慎型")
    contact: Optional[str] = None
    custom_labels: List[str] = Field(default_factory=list, description="LLM 自定義標籤")


class Event(BaseModel):
    """事件節點"""
    event_id: str
    type: EventType
    topic: str
    amount: Optional[float] = None
    product: Optional[str] = None
    description: str = ""
    custom_labels: List[str] = Field(default_factory=list, description="LLM 自定義標籤")


class Time(BaseModel):
    """時間節點"""
    ts: str  # ISO 8601 格式
    granularity: str = "day"  # hour/day/week/month


class Location(BaseModel):
    """地點節點"""
    branch: Optional[str] = None
    region: Optional[str] = None
    address: Optional[str] = None


class Emotion(BaseModel):
    """情緒節點"""
    polarity: EmotionPolarity
    intensity: float = Field(ge=0.0, le=1.0, description="強度 0-1")
    keywords: List[str] = Field(default_factory=list)


class Doc(BaseModel):
    """文件節點"""
    doc_id: str
    title: str
    source: str  # conversation/news/report
    spans: List[str] = Field(default_factory=list, description="文段列表")
    created_at: str


class ClientProfile(BaseModel):
    """客戶畫像節點"""
    client_id: str
    name: str
    age_range: str = Field(description="年齡區間: 30-40, 40-50, 50-60, 60+")
    risk_tolerance: str = Field(description="風險承受度: 保守型, 穩健型, 積極型")
    investment_experience: str = Field(description="投資經驗: 新手, 1-3年, 3年以上")
    asset_range: str = Field(description="資產區間: <100萬, 100-500萬, 500-1000萬, 1000萬+")
    investment_goals: List[str] = Field(default_factory=list, description="投資目標")
    preferred_products: List[str] = Field(default_factory=list, description="偏好產品")
    life_events: List[str] = Field(default_factory=list, description="人生事件")
    occupation: Optional[str] = None
    created_at: str


class CommunicationType(str, Enum):
    """通訊類型"""
    PHONE = "電話"
    EMAIL = "Email"
    VIDEO = "視訊"
    IN_PERSON = "面談"


class Communication(BaseModel):
    """通訊記錄節點"""
    comm_id: str
    type: CommunicationType
    direction: str = Field(description="方向: 來電/去電, 收件/寄件, 客戶來訪/理專拜訪")
    duration: Optional[int] = Field(None, description="通話時長（秒）或會議時長，Email 為 None")
    subject: Optional[str] = Field(None, description="Email 主旨或通話主題")
    summary: str = Field(description="內容摘要")
    sentiment_score: float = Field(ge=-1.0, le=1.0, description="整體情緒分數 -1(極負面)~1(極正面)")
    sentiment_label: EmotionPolarity = Field(description="情緒標籤")
    key_points: List[str] = Field(default_factory=list, description="關鍵要點")
    action_items: List[str] = Field(default_factory=list, description="待辦事項")
    created_at: str
    completed: bool = Field(default=False, description="是否完成後續處理")


# ========== 邊類型 ==========

class RelationType(str, Enum):
    """關係類型"""
    INTERACTS_WITH = "INTERACTS_WITH"  # Person -> Person
    MENTIONS = "MENTIONS"              # Event -> Person/Product
    OCCURS_AT = "OCCURS_AT"            # Event -> Time/Location
    ABOUT = "ABOUT"                    # Doc -> Event/Person
    FEELS = "FEELS"                    # Person -> Emotion
    BEFORE = "BEFORE"                  # Event -> Event (時序)
    AFTER = "AFTER"                    # Event -> Event (時序)
    CONTAINS = "CONTAINS"              # Doc -> Span
    HAS_PROFILE = "HAS_PROFILE"        # Person -> ClientProfile
    INITIATED_BY = "INITIATED_BY"      # Communication -> Person (發起者)
    RECEIVED_BY = "RECEIVED_BY"        # Communication -> Person (接收者)
    RESULTED_IN = "RESULTED_IN"        # Communication -> Event (產生的後續事件)


class Relationship(BaseModel):
    """關係邊"""
    type: RelationType
    source_id: str
    target_id: str
    weight: float = Field(default=1.0, description="邊權重")
    properties: dict = Field(default_factory=dict)


# ========== 權重計算參數 ==========

class EdgeWeightConfig(BaseModel):
    """邊權重計算配置"""
    alpha: float = Field(default=0.3, description="類型權重")
    beta: float = Field(default=0.4, description="語義權重")
    gamma: float = Field(default=0.3, description="拓撲權重")

    def calculate(self, type_score: float, semantic_score: float, topo_score: float) -> float:
        """計算最終權重"""
        return (
            self.alpha * type_score +
            self.beta * semantic_score +
            self.gamma * topo_score
        )


# ========== 抽取結果 ==========

class ExtractionResult(BaseModel):
    """ETL 抽取結果"""
    doc: Doc
    persons: List[Person] = Field(default_factory=list)
    events: List[Event] = Field(default_factory=list)
    times: List[Time] = Field(default_factory=list)
    locations: List[Location] = Field(default_factory=list)
    emotions: List[Emotion] = Field(default_factory=list)
    client_profiles: List[ClientProfile] = Field(default_factory=list)
    communications: List[Communication] = Field(default_factory=list)
    relationships: List[Relationship] = Field(default_factory=list)


# ========== Schema 輔助函數 ==========

def get_node_label(node: BaseModel) -> List[str]:
    """取得節點標籤（支援多標籤）"""
    type_map = {
        Person: "Person",
        Event: "Event",
        Time: "Time",
        Location: "Location",
        Emotion: "Emotion",
        Doc: "Doc",
        ClientProfile: "ClientProfile",
        Communication: "Communication",
    }
    base_label = type_map.get(type(node), "Unknown")

    # 加入自定義標籤
    labels = [base_label]
    if hasattr(node, 'custom_labels') and node.custom_labels:
        labels.extend(node.custom_labels)

    return labels


def to_cypher_properties(model: BaseModel) -> dict:
    """轉換為 Cypher 屬性字典"""
    data = model.model_dump(exclude_none=True)
    # 處理 Enum
    for key, value in data.items():
        if isinstance(value, Enum):
            data[key] = value.value
    return data


if __name__ == "__main__":
    # 測試範例
    person = Person(name="王小明", role=PersonRole.CLIENT, persona_tags=["保守型", "重視穩健"])
    event = Event(
        event_id="evt_001",
        type=EventType.INQUIRY,
        topic="基金投資",
        description="詢問債券基金的風險"
    )

    print("✓ Schema 定義測試通過")
    print(f"Person: {person.model_dump_json(indent=2)}")
    print(f"Event: {event.model_dump_json(indent=2)}")

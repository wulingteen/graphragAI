"""ETL 抽取器：從對話與新聞抽取實體與關係"""
import re
import json
from typing import List, Dict, Tuple
from datetime import datetime
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent))

from config.schema import (
    Person, PersonRole, Event, EventType, Time, Emotion, EmotionPolarity,
    Doc, ClientProfile, Location, Communication, CommunicationType,
    Relationship, RelationType, ExtractionResult
)


class SimpleExtractor:
    """簡化版抽取器（基於規則）"""

    def __init__(self):
        # 情緒關鍵字
        self.emotion_keywords = {
            EmotionPolarity.POSITIVE: ["滿意", "感謝", "不錯", "很好", "太棒了", "專業", "細心", "賺到"],
            EmotionPolarity.NEUTRAL: ["了解", "知道", "好的", "可以", "建議", "規劃"],
            EmotionPolarity.NEGATIVE: ["擔心", "不滿", "失望", "虧", "風險", "慢", "沒提早"],
        }

        # 事件類型關鍵字
        self.event_keywords = {
            EventType.INQUIRY: ["了解", "詢問", "請問", "想知道", "怎麼", "什麼", "適合", "?", "？"],
            EventType.RECOMMENDATION: ["建議", "推薦", "配置", "選擇", "適合", "不錯"],
            EventType.TRANSACTION: ["買", "申購", "贖回", "加碼", "試試"],
            EventType.DISCLOSURE: ["風險", "規定", "必須告知", "不是保本", "管理費", "過去績效"],
            EventType.COMPLAINT: ["虧", "慢", "沒提早", "怎麼", "為什麼"],
            EventType.PRAISE: ["謝謝", "感謝", "專業", "細心", "太棒"],
        }

        # 金融產品關鍵字
        self.product_pattern = re.compile(
            r"(基金|債券|股票|定存|ETF|保單|商品|存摺|外幣|REITs|黃金|美元|台股|科技股|平衡型|高收益)"
        )

        # 金額模式
        self.amount_pattern = re.compile(r"(\d+)萬")

    def detect_emotion(self, text: str) -> Tuple[EmotionPolarity, float]:
        """偵測情緒"""
        for polarity, keywords in self.emotion_keywords.items():
            for keyword in keywords:
                if keyword in text:
                    # 簡單強度計算
                    intensity = min(1.0, len([k for k in keywords if k in text]) * 0.3)
                    return polarity, intensity
        return EmotionPolarity.NEUTRAL, 0.5

    def detect_event_type(self, text: str, turn_type: str = None) -> EventType:
        """偵測事件類型"""
        # 優先使用標註的類型
        if turn_type:
            type_map = {
                "詢問": EventType.INQUIRY,
                "推薦": EventType.RECOMMENDATION,
                "交易": EventType.TRANSACTION,
                "揭露": EventType.DISCLOSURE,
                "抱怨": EventType.COMPLAINT,
                "讚揚": EventType.PRAISE,
            }
            if turn_type in type_map:
                return type_map[turn_type]

        # 關鍵字匹配
        scores = {}
        for event_type, keywords in self.event_keywords.items():
            score = sum(1 for kw in keywords if kw in text)
            if score > 0:
                scores[event_type] = score

        return max(scores, key=scores.get) if scores else EventType.INQUIRY

    def extract_amount(self, text: str) -> float:
        """抽取金額"""
        match = self.amount_pattern.search(text)
        if match:
            return float(match.group(1)) * 10000  # 萬元轉元
        return None

    def extract_product(self, text: str) -> str:
        """抽取產品名稱"""
        match = self.product_pattern.search(text)
        return match.group(0) if match else None

    def extract_conversation(self, conv: Dict) -> ExtractionResult:
        """抽取對話資料"""
        doc = Doc(
            doc_id=conv["doc_id"],
            title=conv["title"],
            source=conv["source"],
            spans=[turn["text"] for turn in conv["turns"]],
            created_at=conv["created_at"]
        )

        persons: List[Person] = []
        events: List[Event] = []
        times: List[Time] = []
        emotions: List[Emotion] = []
        locations: List[Location] = []
        relationships: List[Relationship] = []

        location_info = conv.get("location")
        location_node = None
        location_id = None
        if location_info:
            location_node = Location(
                branch=location_info.get("branch"),
                region=location_info.get("region"),
                address=location_info.get("address"),
            )
            locations.append(location_node)
            location_id = location_info.get("branch") or location_info.get("address") or location_info.get("region")

        # 抽取人員
        advisor = Person(
            name=conv["advisor"],
            role=PersonRole.ADVISOR,
            persona_tags=["專業"]
        )
        client = Person(
            name=conv["client"],
            role=PersonRole.CLIENT,
            persona_tags=[]
        )
        persons = [advisor, client]

        # 抽取每個對話輪次
        for turn in conv["turns"]:
            # 事件
            event_type = self.detect_event_type(turn["text"], turn.get("type"))
            product = self.extract_product(turn["text"])
            amount = self.extract_amount(turn["text"])

            event = Event(
                event_id=f"{conv['doc_id']}_turn{turn['turn']}",
                type=event_type,
                topic=turn.get("type", "對話"),
                amount=amount,
                product=product or conv.get("product"),
                description=turn["text"][:50]
            )
            events.append(event)

            # 時間
            time = Time(
                ts=turn["timestamp"],
                granularity="minute"
            )
            times.append(time)

            # 情緒
            polarity, intensity = self.detect_emotion(turn["text"])
            emotion = Emotion(
                polarity=polarity,
                intensity=intensity,
                keywords=[kw for kw in self.emotion_keywords[polarity] if kw in turn["text"]]
            )
            emotions.append(emotion)

            # 關係：Person -> Event
            speaker = advisor if turn["role"] == "理專" else client
            relationships.append(Relationship(
                type=RelationType.MENTIONS,
                source_id=speaker.name,
                target_id=event.event_id,
                weight=1.0
            ))

            # 關係：Event -> Time
            relationships.append(Relationship(
                type=RelationType.OCCURS_AT,
                source_id=event.event_id,
                target_id=time.ts,
                weight=1.0
            ))

            if location_id:
                relationships.append(Relationship(
                    type=RelationType.OCCURS_AT,
                    source_id=event.event_id,
                    target_id=location_id,
                    weight=1.0
                ))

            # 關係：Person -> Emotion
            if intensity > 0.3:
                relationships.append(Relationship(
                    type=RelationType.FEELS,
                    source_id=speaker.name,
                    target_id=f"{polarity.value}_{intensity}",
                    weight=intensity
                ))

        # 關係：Person <-> Person
        relationships.append(Relationship(
            type=RelationType.INTERACTS_WITH,
            source_id=advisor.name,
            target_id=client.name,
            weight=float(len(conv["turns"]))
        ))

        # 關係：Doc -> Event/Person
        for event in events:
            relationships.append(Relationship(
                type=RelationType.ABOUT,
                source_id=doc.doc_id,
                target_id=event.event_id,
                weight=0.8
            ))

        # 時序關係：Event BEFORE/AFTER Event
        for i in range(len(events) - 1):
            relationships.append(Relationship(
                type=RelationType.BEFORE,
                source_id=events[i].event_id,
                target_id=events[i + 1].event_id,
                weight=1.0
            ))

        return ExtractionResult(
            doc=doc,
            persons=persons,
            events=events,
            times=times,
            locations=locations,
            emotions=emotions,
            client_profiles=[],  # conversation 不包含畫像
            relationships=relationships
        )

    def extract_news(self, news: Dict) -> ExtractionResult:
        """抽取新聞資料（簡化版）"""
        doc = Doc(
            doc_id=news["doc_id"],
            title=news["title"],
            source=news["source"],
            spans=[news["content"]],
            created_at=news["created_at"]
        )

        persons: List[Person] = []
        locations: List[Location] = []
        for name in news.get("mentions", []):
            # 簡單判斷角色（實際需 NER）
            role = PersonRole.ADVISOR if any(x in name for x in ["林", "陳", "王", "張", "李"]) else PersonRole.CLIENT
            persons.append(Person(name=name, role=role, persona_tags=[]))

        location_info = news.get("location")
        location_node = None
        location_id = None
        if location_info:
            location_node = Location(
                branch=location_info.get("branch"),
                region=location_info.get("region"),
                address=location_info.get("address"),
            )
            locations.append(location_node)
            location_id = location_info.get("branch") or location_info.get("address") or location_info.get("region")

        # 簡化：將新聞視為一個 Event
        event = Event(
            event_id=f"{news['doc_id']}_main",
            type=EventType.INQUIRY,
            topic=news["title"],
            description=news["content"][:100]
        )

        time = Time(ts=news["created_at"], granularity="day")

        relationships = [
            Relationship(
                type=RelationType.ABOUT,
                source_id=doc.doc_id,
                target_id=event.event_id,
                weight=1.0
            )
        ]

        if location_id:
            relationships.append(Relationship(
                type=RelationType.OCCURS_AT,
                source_id=event.event_id,
                target_id=location_id,
                weight=1.0
            ))

        return ExtractionResult(
            doc=doc,
            persons=persons,
            events=[event],
            times=[time],
            locations=locations,
            emotions=[],
            client_profiles=[],  # news 不包含畫像
            relationships=relationships
        )


    def extract_client_profile(self, profile: Dict) -> ExtractionResult:
        """抽取客戶畫像資料"""
        # 創建虛擬文件節點
        doc = Doc(
            doc_id=profile["client_id"],
            title=f"客戶畫像: {profile['name']}",
            source="client_profile",
            spans=[],
            created_at=profile["created_at"]
        )

        # 創建客戶畫像節點
        client_profile = ClientProfile(
            client_id=profile["client_id"],
            name=profile["name"],
            age_range=profile["age_range"],
            risk_tolerance=profile["risk_tolerance"],
            investment_experience=profile["investment_experience"],
            asset_range=profile["asset_range"],
            investment_goals=profile["investment_goals"],
            preferred_products=profile["preferred_products"],
            life_events=profile["life_events"],
            occupation=profile.get("occupation"),
            created_at=profile["created_at"]
        )

        # 創建對應的 Person 節點（客戶）
        person = Person(
            name=profile["name"],
            role=PersonRole.CLIENT,
            persona_tags=[profile["risk_tolerance"], profile["investment_experience"]]
        )

        # 創建 HAS_PROFILE 關係
        relationships = [
            Relationship(
                type=RelationType.HAS_PROFILE,
                source_id=person.name,
                target_id=client_profile.client_id,
                weight=1.0
            )
        ]

        return ExtractionResult(
            doc=doc,
            persons=[person],
            events=[],
            times=[],
            locations=[],
            emotions=[],
            client_profiles=[client_profile],
            communications=[],
            relationships=relationships
        )

    def extract_communication(self, comm: Dict) -> ExtractionResult:
        """抽取通訊記錄資料"""
        # 創建文件節點
        doc = Doc(
            doc_id=comm["comm_id"],
            title=f"{comm['type']}記錄: {comm['subject']}",
            source="communication",
            spans=[comm["summary"]],
            created_at=comm["created_at"]
        )

        # 創建 Communication 節點
        communication = Communication(
            comm_id=comm["comm_id"],
            type=CommunicationType(comm["type"]),
            direction=comm["direction"],
            duration=comm.get("duration"),
            subject=comm.get("subject"),
            summary=comm["summary"],
            sentiment_score=comm["sentiment_score"],
            sentiment_label=EmotionPolarity(comm["sentiment_label"]),
            key_points=comm.get("key_points", []),
            action_items=comm.get("action_items", []),
            created_at=comm["created_at"],
            completed=comm.get("completed", False)
        )

        # 創建人員節點
        advisor = Person(
            name=comm["advisor"],
            role=PersonRole.ADVISOR,
            persona_tags=[]
        )
        client = Person(
            name=comm["client"],
            role=PersonRole.CLIENT,
            persona_tags=[]
        )

        # 創建時間節點
        time = Time(
            ts=comm["created_at"],
            granularity="minute" if comm["type"] == "電話" else "day"
        )

        # 創建情緒節點
        emotion = Emotion(
            polarity=EmotionPolarity(comm["sentiment_label"]),
            intensity=abs(comm["sentiment_score"]),
            keywords=comm.get("key_points", [])[:3]  # 取前3個關鍵點作為情緒關鍵字
        )

        # 建立關係
        relationships = []

        # INITIATED_BY: Communication -> Person (發起者)
        initiator = advisor if comm["direction"] in ["去電", "寄件"] else client
        relationships.append(Relationship(
            type=RelationType.INITIATED_BY,
            source_id=comm["comm_id"],
            target_id=initiator.name,
            weight=1.0
        ))

        # RECEIVED_BY: Communication -> Person (接收者)
        receiver = client if comm["direction"] in ["去電", "寄件"] else advisor
        relationships.append(Relationship(
            type=RelationType.RECEIVED_BY,
            source_id=comm["comm_id"],
            target_id=receiver.name,
            weight=1.0
        ))

        # OCCURS_AT: Communication -> Time
        relationships.append(Relationship(
            type=RelationType.OCCURS_AT,
            source_id=comm["comm_id"],
            target_id=time.ts,
            weight=1.0
        ))

        # FEELS: Communication -> Emotion (通訊記錄的情緒)
        if abs(comm["sentiment_score"]) > 0.3:  # 情緒明顯時才建立關係
            relationships.append(Relationship(
                type=RelationType.FEELS,
                source_id=comm["comm_id"],
                target_id=f"{emotion.polarity.value}_{emotion.intensity:.2f}",
                weight=emotion.intensity
            ))

        # ABOUT: Doc -> Communication
        relationships.append(Relationship(
            type=RelationType.ABOUT,
            source_id=doc.doc_id,
            target_id=comm["comm_id"],
            weight=1.0
        ))

        # INTERACTS_WITH: Person <-> Person
        relationships.append(Relationship(
            type=RelationType.INTERACTS_WITH,
            source_id=advisor.name,
            target_id=client.name,
            weight=1.0
        ))

        return ExtractionResult(
            doc=doc,
            persons=[advisor, client],
            events=[],
            times=[time],
            locations=[],
            emotions=[emotion],
            client_profiles=[],
            communications=[communication],
            relationships=relationships
        )


def process_dataset(conversations_path: Path, news_path: Path, profiles_path: Path, comms_path: Path, output_dir: Path):
    """處理整個資料集"""
    extractor = SimpleExtractor()
    output_dir.mkdir(exist_ok=True, parents=True)

    results = []

    # 處理對話
    print("📝 處理對話資料...")
    with open(conversations_path, "r", encoding="utf-8") as f:
        conversations = json.load(f)

    for conv in conversations:
        result = extractor.extract_conversation(conv)
        results.append(result)

    print(f"✓ 已處理 {len(conversations)} 筆對話")

    # 處理新聞
    print("📰 處理新聞資料...")
    with open(news_path, "r", encoding="utf-8") as f:
        news_list = json.load(f)

    for news in news_list:
        result = extractor.extract_news(news)
        results.append(result)

    print(f"✓ 已處理 {len(news_list)} 筆新聞")

    # 處理客戶畫像
    print("👤 處理客戶畫像資料...")
    if profiles_path.exists():
        with open(profiles_path, "r", encoding="utf-8") as f:
            profiles = json.load(f)

        for profile in profiles:
            result = extractor.extract_client_profile(profile)
            results.append(result)

        print(f"✓ 已處理 {len(profiles)} 筆客戶畫像")
    else:
        print(f"⚠️  找不到客戶畫像檔案: {profiles_path}")

    # 處理通訊記錄
    print("📞 處理通訊記錄資料...")
    if comms_path.exists():
        with open(comms_path, "r", encoding="utf-8") as f:
            communications = json.load(f)

        for comm in communications:
            result = extractor.extract_communication(comm)
            results.append(result)

        print(f"✓ 已處理 {len(communications)} 筆通訊記錄")
    else:
        print(f"⚠️  找不到通訊記錄檔案: {comms_path}")

    # 儲存結果
    output_path = output_dir / "extraction_results.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(
            [r.model_dump(mode="json") for r in results],
            f,
            ensure_ascii=False,
            indent=2
        )

    print(f"✓ 抽取結果已儲存至 {output_path}")
    print(f"📊 統計：{len(results)} 個文件，包含：")

    total_persons = sum(len(r.persons) for r in results)
    total_events = sum(len(r.events) for r in results)
    total_profiles = sum(len(r.client_profiles) for r in results)
    total_comms = sum(len(r.communications) for r in results)
    total_relations = sum(len(r.relationships) for r in results)

    print(f"  - {total_persons} 個人員")
    print(f"  - {total_events} 個事件")
    print(f"  - {total_profiles} 個客戶畫像")
    print(f"  - {total_comms} 個通訊記錄")
    print(f"  - {total_relations} 個關係")

    return results


if __name__ == "__main__":
    base_dir = Path(__file__).parent.parent.parent / "data"
    results = process_dataset(
        conversations_path=base_dir / "raw" / "conversations.json",
        news_path=base_dir / "raw" / "news.json",
        profiles_path=base_dir / "raw" / "client_profiles.json",
        comms_path=base_dir / "raw" / "communications.json",
        output_dir=base_dir / "processed"
    )

"""LLM-based 抽取器：使用 LLM 動態生成實體標籤與關係"""
import json
import os
from typing import List, Dict, Optional
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent))

# 載入環境變數
from dotenv import load_dotenv
load_dotenv()

from config.schema import (
    Person, PersonRole, Event, EventType, Time, Emotion, EmotionPolarity,
    Doc, Relationship, RelationType, ExtractionResult
)
from src.utils.label_normalizer import (
    ALLOWED_PERSON_LABELS,
    ALLOWED_EVENT_LABELS,
    normalize_person_labels,
    normalize_event_labels,
)

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    print("⚠️  OpenAI 未安裝，請執行: uv pip install openai")


class LLMExtractor:
    """LLM-based 抽取器（支援自定義標籤）"""

    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4o-mini"):
        """初始化 LLM 抽取器

        Args:
            api_key: OpenAI API Key (預設從環境變數讀取)
            model: 使用的模型 (預設 gpt-4o-mini，經濟實惠)
        """
        if not OPENAI_AVAILABLE:
            raise ImportError("需要安裝 openai: uv pip install openai")

        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("請設定 OPENAI_API_KEY 環境變數或傳入 api_key 參數")

        self.client = OpenAI(api_key=self.api_key)
        self.model = model

    def extract_with_labels(self, text: str, context: str = "銀行理專對話") -> Dict:
        """使用 LLM 提取實體與控制在有限集合的標籤"""

        person_label_guide = "\n".join(f"- {label}" for label in ALLOWED_PERSON_LABELS)
        event_label_guide = "\n".join(f"- {label}" for label in ALLOWED_EVENT_LABELS)

        prompt = f"""你是專業的金融領域知識圖譜構建專家。請分析以下{context}，提取實體並為每個實體指派最貼切的標籤。

# 任務說明
1. 提取人員（Person）、事件（Event）
2. 標籤僅能從下列清單挑選，每個實體最多 2 個；若沒有完全匹配的標籤，可使用「其他客戶特徵」或「其他事件」
3. 標籤需反映理專/客戶屬性、事件意圖、風險或服務面向

# Person 標籤清單
{person_label_guide}

# Event 標籤清單
{event_label_guide}

# 輸出格式（JSON）
{{
  "persons": [
    {{
      "name": "張經理",
      "role": "客戶",
      "custom_labels": ["高資產客戶", "保守型投資人"]
    }}
  ],
  "events": [
    {{
      "event_id": "evt_xxx",
      "type": "詢問",
      "topic": "基金配置",
      "description": "客戶詢問適合的基金配置",
      "custom_labels": ["資產配置建議"]
    }}
  ]
}}

# 待分析文本
{text}

請直接返回 JSON，不要加入額外說明。"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "你是金融知識圖譜專家，擅長實體抽取與標籤生成。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                response_format={"type": "json_object"}
            )

            result = json.loads(response.choices[0].message.content)
            return result

        except Exception as e:
            print(f"❌ LLM 抽取失敗: {e}")
            return {"persons": [], "events": []}

    def extract_conversation(self, doc_data: Dict) -> ExtractionResult:
        """從對話中抽取實體（使用 LLM）"""
        doc = Doc(
            doc_id=doc_data["doc_id"],
            title=doc_data["metadata"]["title"],
            source="conversation",
            spans=[],
            created_at=doc_data["metadata"]["created_at"]
        )

        # 組合完整對話文本
        full_text = "\n".join([
            f"{turn['speaker']}: {turn['text']}"
            for turn in doc_data["content"]["turns"]
        ])

        # 使用 LLM 提取
        llm_result = self.extract_with_labels(full_text)

        # 轉換為 Pydantic 模型
        persons = []
        for p_data in llm_result.get("persons", []):
            try:
                normalized_labels = normalize_person_labels(p_data.get("custom_labels", []))
                persons.append(Person(
                    name=p_data["name"],
                    role=PersonRole(p_data["role"]),
                    custom_labels=normalized_labels
                ))
            except Exception as e:
                print(f"⚠️  Person 轉換失敗: {p_data}, 錯誤: {e}")

        events = []
        relationships = []
        event_id_counter = 0

        for e_data in llm_result.get("events", []):
            try:
                event_id = f"{doc.doc_id}_evt_{event_id_counter:03d}"
                event_id_counter += 1

                normalized_labels = normalize_event_labels(e_data.get("custom_labels", []))

                event = Event(
                    event_id=event_id,
                    type=EventType(e_data["type"]),
                    topic=e_data.get("topic", ""),
                    description=e_data.get("description", ""),
                    custom_labels=normalized_labels
                )
                events.append(event)

                # 建立 Doc -> Event 關係
                relationships.append(Relationship(
                    type=RelationType.ABOUT,
                    source_id=doc.doc_id,
                    target_id=event_id
                ))

            except Exception as e:
                print(f"⚠️  Event 轉換失敗: {e_data}, 錯誤: {e}")

        return ExtractionResult(
            doc=doc,
            persons=persons,
            events=events,
            relationships=relationships
        )


if __name__ == "__main__":
    # 測試範例
    if not OPENAI_AVAILABLE:
        print("❌ 請先安裝 openai: uv pip install openai")
        sys.exit(1)

    extractor = LLMExtractor()

    test_text = """
理專: 張經理您好，今天想了解什麼投資商品？
客戶: 我想配置一些穩健的基金，退休規劃用的。
理專: 了解，我建議您可以考慮債券型基金和平衡型基金。
"""

    result = extractor.extract_with_labels(test_text)
    print(json.dumps(result, ensure_ascii=False, indent=2))

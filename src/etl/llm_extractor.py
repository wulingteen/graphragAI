"""LLM-based 抽取器：使用 LLM 動態生成實體標籤與關係"""
import json
import os
from typing import List, Dict, Optional
from pathlib import Path
import sys
import yaml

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

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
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
        self.model = model or os.getenv("OPENAI_MODEL") or "gpt-4o-mini"

        temperature_env = os.getenv("OPENAI_TEMPERATURE")
        if temperature_env is not None:
            try:
                self.temperature = float(temperature_env)
            except ValueError:
                print(f"⚠️  OPENAI_TEMPERATURE 無法解析為數字，將改用模型預設值：{temperature_env}")
                self.temperature = None
        else:
            self.temperature = None

        self.normalization_config = self._load_normalization_config()
        self.person_exact_map = self.normalization_config.get("person_exact", {})
        self.person_keyword_map = self.normalization_config.get("person_keywords", {})
        self.person_default = self.normalization_config.get("person_default", PersonRole.CLIENT.value)

        self.event_exact_map = self.normalization_config.get("event_exact", {})
        self.event_keyword_map = self.normalization_config.get("event_keywords", {})
        self.event_default = self.normalization_config.get("event_default", EventType.INQUIRY.value)

    def _load_normalization_config(self) -> Dict:
        default_config = {
            "person_exact": {
                "資深理專": PersonRole.ADVISOR.value,
                "投資顧問": PersonRole.ADVISOR.value,
                "專業理財顧問": PersonRole.ADVISOR.value,
                "高資產客戶": PersonRole.CLIENT.value,
                "首次投資者": PersonRole.CLIENT.value,
            },
            "person_keywords": {
                PersonRole.ADVISOR.value: ["理專", "顧問", "advisor", "專員", "經理人"],
                PersonRole.CLIENT.value: ["客戶", "投資人", "顧客", "用戶", "使用者"],
                PersonRole.MANAGER.value: ["經理", "branch manager"],
            },
            "person_default": PersonRole.CLIENT.value,
            "event_exact": {
                "產品推薦": EventType.RECOMMENDATION.value,
                "投資建議": EventType.RECOMMENDATION.value,
                "資產配置": EventType.RECOMMENDATION.value,
                "投資機會": EventType.RECOMMENDATION.value,
                "風險揭露": EventType.DISCLOSURE.value,
                "風險提示": EventType.DISCLOSURE.value,
                "風險管理": EventType.DISCLOSURE.value,
                "資金配置": EventType.TRANSACTION.value,
                "資金調整": EventType.TRANSACTION.value,
                "客戶滿意度": EventType.PRAISE.value,
                "滿意度反饋": EventType.PRAISE.value,
                "客戶不滿": EventType.COMPLAINT.value,
                "不滿意": EventType.COMPLAINT.value,
                "客訴處理": EventType.COMPLAINT.value,
            },
            "event_keywords": {
                EventType.RECOMMENDATION.value: ["推薦", "建議", "配置", "產品", "提案"],
                EventType.DISCLOSURE.value: ["揭露", "風險", "提醒", "告知"],
                EventType.TRANSACTION.value: ["交易", "加碼", "申購", "贖回", "下單", "資金"],
                EventType.COMPLAINT.value: ["抱怨", "不滿", "客訴", "投訴", "失望"],
                EventType.PRAISE.value: ["感謝", "滿意", "讚揚", "讚", "稱讚", "肯定"],
                EventType.INQUIRY.value: ["詢問", "提問", "諮詢", "了解", "問"],
            },
            "event_default": EventType.INQUIRY.value,
        }

        config_path = Path(__file__).parent.parent.parent / "config" / "llm_normalization.yaml"
        if not config_path.exists():
            return default_config

        try:
            with config_path.open("r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f) or {}
            merged = default_config.copy()
            for key, value in loaded.items():
                if isinstance(value, dict) and key in merged:
                    merged[key] = value
                else:
                    merged[key] = value
            return merged
        except Exception as exc:
            print(f"⚠️  無法讀取 llm_normalization.yaml，改用預設設定：{exc}")
            return default_config

    def _normalize_person_role(self, raw_role: Optional[str]) -> PersonRole:
        """將 LLM 輸出的角色字串轉成 PersonRole"""
        if not raw_role:
            return self._person_role_from_value(self.person_default)

        role_text = raw_role.strip()

        if role_text in PersonRole._value2member_map_:
            return PersonRole(role_text)

        mapped_value = self.person_exact_map.get(role_text)
        if mapped_value:
            return self._person_role_from_value(mapped_value)

        for target_value, keywords in self.person_keyword_map.items():
            keywords = keywords or []
            if any(keyword in role_text for keyword in keywords):
                return self._person_role_from_value(target_value)

        return self._person_role_from_value(self.person_default)

    def _person_role_from_value(self, value: str) -> PersonRole:
        return PersonRole._value2member_map_.get(value, PersonRole.CLIENT)

    def _normalize_event_type(self, raw_type: Optional[str]) -> EventType:
        """將 LLM 輸出的事件類型字串轉成 EventType"""
        if raw_type in EventType._value2member_map_:
            return EventType(raw_type)

        text = (raw_type or "").strip()

        mapped_value = self.event_exact_map.get(text)
        if mapped_value:
            return self._event_type_from_value(mapped_value)

        for target_value, keywords in self.event_keyword_map.items():
            keywords = keywords or []
            if any(keyword in text for keyword in keywords):
                return self._event_type_from_value(target_value)

        return self._event_type_from_value(self.event_default)

    def _event_type_from_value(self, value: str) -> EventType:
        return EventType._value2member_map_.get(value, EventType.INQUIRY)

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
            request_kwargs = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": "你是金融知識圖譜專家，擅長實體抽取與標籤生成。"},
                    {"role": "user", "content": prompt}
                ],
                "response_format": {"type": "json_object"}
            }

            if self.temperature is not None:
                request_kwargs["temperature"] = self.temperature

            response = self.client.chat.completions.create(**request_kwargs)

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
                normalized_role = self._normalize_person_role(p_data.get("role"))
                persons.append(Person(
                    name=p_data["name"],
                    role=normalized_role,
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
                normalized_type = self._normalize_event_type(e_data.get("type"))

                event = Event(
                    event_id=event_id,
                    type=normalized_type,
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

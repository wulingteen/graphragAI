"""使用 LLM 進行 ETL 批次處理（測試版：前 5 個文件）"""
import json
import os
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from src.etl.llm_extractor import LLMExtractor
from config.schema import Doc, Person, PersonRole, Event, EventType, Relationship, RelationType, ExtractionResult


def adapt_conversation_format(conv_data):
    """轉換對話格式為 LLMExtractor 期望的格式"""
    return {
        "doc_id": conv_data["doc_id"],
        "metadata": {
            "title": conv_data["title"],
            "created_at": conv_data["turns"][0]["timestamp"] if conv_data["turns"] else ""
        },
        "content": {
            "turns": [
                {
                    "speaker": turn["speaker"],
                    "text": turn["text"],
                    "role": turn["role"],
                    "type": turn.get("type", "")
                }
                for turn in conv_data["turns"]
            ]
        }
    }


def main():
    print("🤖 啟動 LLM-based ETL 處理（測試模式：前 5 個對話）...")

    # 初始化提取器
    model_name = os.getenv("OPENAI_MODEL")

    try:
        extractor = LLMExtractor(model=model_name)
        print("✓ LLM 提取器初始化成功")
    except Exception as e:
        print(f"❌ 初始化失敗: {e}")
        print("提示: 請設定 OPENAI_API_KEY 環境變數")
        sys.exit(1)

    # 路徑設定
    conversations_file = Path("data/raw/conversations.json")
    output_file = Path("data/processed/extraction_results_llm_sample.json")

    if not conversations_file.exists():
        print(f"❌ 找不到對話資料: {conversations_file}")
        sys.exit(1)

    # 讀取對話資料
    with open(conversations_file, encoding="utf-8") as f:
        all_conversations = json.load(f)

    # 只處理前 5 個
    conversations = all_conversations[:5]
    print(f"📖 測試處理 {len(conversations)} 個對話")

    # 批次處理
    results = []
    failed = []

    for i, conv_data in enumerate(conversations, 1):
        try:
            print(f"\n[{i}/{len(conversations)}] 處理 {conv_data['doc_id']} - {conv_data['title']}...")

            # 轉換格式
            adapted_data = adapt_conversation_format(conv_data)

            # LLM 提取
            result = extractor.extract_conversation(adapted_data)

            # 序列化
            results.append(result.model_dump())

            # 顯示生成的標籤
            print(f"  ✓ 提取完成")
            for person in result.persons:
                if person.custom_labels:
                    print(f"    👤 {person.name} ({person.role}): {person.custom_labels}")

            event_count = len(result.events)
            labeled_events = [e for e in result.events if e.custom_labels]
            print(f"    📋 事件: {event_count} 個，其中 {len(labeled_events)} 個有自定義標籤")

            for event in labeled_events[:3]:  # 只顯示前 3 個
                print(f"       • {event.type.value} - {event.topic}: {event.custom_labels}")

        except Exception as e:
            import traceback
            print(f"  ❌ 失敗: {e}")
            traceback.print_exc()
            failed.append(conv_data['doc_id'])

    # 儲存結果
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\n" + "="*60)
    print(f"📊 處理完成:")
    print(f"  ✓ 成功: {len(results)} 份")
    print(f"  ✗ 失敗: {len(failed)} 份")
    print(f"  💾 輸出: {output_file}")

    # 統計標籤
    all_person_labels = []
    all_event_labels = []

    for result in results:
        for person in result.get("persons", []):
            all_person_labels.extend(person.get("custom_labels", []))
        for event in result.get("events", []):
            all_event_labels.extend(event.get("custom_labels", []))

    print(f"\n🏷️  標籤統計:")
    print(f"  Person 標籤總數: {len(all_person_labels)} 個")
    print(f"  Event 標籤總數: {len(all_event_labels)} 個")

    # 顯示所有標籤
    from collections import Counter
    person_freq = Counter(all_person_labels)
    event_freq = Counter(all_event_labels)

    if person_freq:
        print(f"\n  Person 標籤分布:")
        for label, cnt in person_freq.most_common():
            print(f"    • {label}: {cnt}")

    if event_freq:
        print(f"\n  Event 標籤分布 (Top 20):")
        for label, cnt in event_freq.most_common(20):
            print(f"    • {label}: {cnt}")

    print("\n✅ ETL 測試完成！")
    print(f"下一步: uv run python src/kg/builder.py --input {output_file} --reset --force")


if __name__ == "__main__":
    main()

"""使用 LLM 進行 ETL 批次處理（完整版）"""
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
    print("🤖 啟動 LLM-based ETL 處理（完整版：全部對話）...")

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
    output_file = Path("data/processed/extraction_results_llm.json")

    if not conversations_file.exists():
        print(f"❌ 找不到對話資料: {conversations_file}")
        sys.exit(1)

    # 讀取對話資料
    with open(conversations_file, encoding="utf-8") as f:
        all_conversations = json.load(f)

    print(f"📖 準備處理 {len(all_conversations)} 個對話")
    print(f"💰 預估成本: ~${len(all_conversations) * 0.0002:.4f} USD")

    # 確認執行
    response = input("\n是否繼續？(yes/no): ").lower()
    if response != "yes":
        print("❌ 已取消")
        sys.exit(0)

    # 批次處理
    results = []
    failed = []

    for i, conv_data in enumerate(all_conversations, 1):
        try:
            # 顯示進度
            if i % 10 == 0 or i == 1:
                print(f"\n[{i}/{len(all_conversations)}] 處理中...")

            # 轉換格式
            adapted_data = adapt_conversation_format(conv_data)

            # LLM 提取
            result = extractor.extract_conversation(adapted_data)

            # 序列化
            results.append(result.model_dump())

            # 每 10 個顯示一次統計
            if i % 10 == 0:
                person_labels = sum(len(p.get("custom_labels", [])) for r in results for p in r.get("persons", []))
                event_labels = sum(len(e.get("custom_labels", [])) for r in results for e in r.get("events", []))
                print(f"  累計: {person_labels} 個 Person 標籤, {event_labels} 個 Event 標籤")

        except Exception as e:
            print(f"  ❌ 失敗 {conv_data['doc_id']}: {e}")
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

    # 顯示高頻標籤
    from collections import Counter
    person_freq = Counter(all_person_labels)
    event_freq = Counter(all_event_labels)

    if person_freq:
        print(f"\n  Person 高頻標籤 (Top 20):")
        for label, cnt in person_freq.most_common(20):
            print(f"    • {label}: {cnt}")

    if event_freq:
        print(f"\n  Event 高頻標籤 (Top 30):")
        for label, cnt in event_freq.most_common(30):
            print(f"    • {label}: {cnt}")

    if failed:
        print(f"\n⚠️  失敗文件 ({len(failed)}):")
        for doc_id in failed[:10]:  # 只顯示前 10 個
            print(f"  - {doc_id}")
        if len(failed) > 10:
            print(f"  ... 還有 {len(failed) - 10} 個")

    print("\n✅ ETL 處理完成！")
    print(f"\n下一步:")
    print(f"  1. 建構知識圖譜:")
    print(f"     uv run python src/kg/builder.py --input {output_file} --reset --force")
    print(f"  2. 驗證標籤:")
    print(f"     uv run python scripts/verify_labels.py")


if __name__ == "__main__":
    main()

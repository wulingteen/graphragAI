"""測試通訊記錄功能完整流程"""
import json
import sys
from pathlib import Path

# 加入專案根目錄到 sys.path
base_dir = Path(__file__).parent.parent
sys.path.append(str(base_dir))

from config.schema import (
    ExtractionResult,
    Communication,
    CommunicationType,
    EmotionPolarity,
)


def test_communication_records_feature():
    """測試通訊記錄功能的完整流程"""
    print("=" * 60)
    print("測試通訊記錄功能")
    print("=" * 60)

    # 1. 檢查通訊記錄檔案
    print("\n[1] 檢查通訊記錄檔案...")
    comms_path = base_dir / "data" / "raw" / "communications.json"

    if not comms_path.exists():
        print(f"❌ 找不到檔案: {comms_path}")
        print("請先執行: uv run python data/generate_communication_records.py")
        return False

    with open(comms_path, "r", encoding="utf-8") as f:
        comms = json.load(f)

    print(f"✓ 找到 {len(comms)} 筆通訊記錄")

    # 統計類型和情緒
    phone_count = sum(1 for c in comms if c["type"] == "電話")
    email_count = sum(1 for c in comms if c["type"] == "Email")
    print(f"  - 電話記錄: {phone_count}")
    print(f"  - Email 記錄: {email_count}")

    sentiment_counts = {}
    for c in comms:
        label = c["sentiment_label"]
        sentiment_counts[label] = sentiment_counts.get(label, 0) + 1
    print(f"  - 情緒分布: {sentiment_counts}")

    # 2. 檢查 ETL 抽取結果
    print("\n[2] 檢查 ETL 抽取結果...")
    extraction_path = base_dir / "data" / "processed" / "extraction_results.json"

    if not extraction_path.exists():
        print(f"❌ 找不到檔案: {extraction_path}")
        print("請先執行: uv run python src/etl/extractor.py")
        return False

    with open(extraction_path, "r", encoding="utf-8") as f:
        extraction_data = json.load(f)

    print(f"✓ 找到 {len(extraction_data)} 個抽取結果")

    # 檢查有多少結果包含通訊記錄
    comm_results = [r for r in extraction_data if r.get("communications")]
    print(f"  - 包含通訊記錄的結果: {len(comm_results)}")

    if comm_results:
        sample = comm_results[0]["communications"][0]
        print(f"  - 範例通訊記錄:")
        print(f"    comm_id: {sample['comm_id']}")
        print(f"    type: {sample['type']}")
        print(f"    sentiment_label: {sample['sentiment_label']}")
        print(f"    subject: {sample.get('subject', 'N/A')}")

    # 3. 檢查 Schema 定義
    print("\n[3] 檢查 Schema 定義...")
    try:
        # 測試 Communication 模型
        test_comm = Communication(
            comm_id="test_001",
            type=CommunicationType.PHONE,
            direction="來電",
            duration=600,
            subject="測試通話",
            summary="這是一筆測試通訊記錄",
            sentiment_score=0.5,
            sentiment_label=EmotionPolarity.POSITIVE,
            key_points=["測試要點"],
            action_items=["測試待辦"],
            created_at="2025-10-13T12:00:00",
            completed=False,
        )
        print(f"✓ Communication 模型驗證成功")
        print(f"  - comm_id: {test_comm.comm_id}")
        print(f"  - type: {test_comm.type.value}")
        print(f"  - sentiment: {test_comm.sentiment_label.value} ({test_comm.sentiment_score})")
    except Exception as e:
        print(f"❌ Communication 模型驗證失敗: {e}")
        return False

    # 4. 檢查 ExtractionResult 是否支援 communications
    print("\n[4] 檢查 ExtractionResult 支援...")
    try:
        from config.schema import Doc

        test_result = ExtractionResult(
            doc=Doc(
                doc_id="test_doc",
                title="測試文件",
                source="conversation",
                created_at="2025-10-13T12:00:00",
            ),
            communications=[test_comm],
        )
        print(f"✓ ExtractionResult 支援 communications 欄位")
        print(f"  - 包含 {len(test_result.communications)} 筆通訊記錄")
    except Exception as e:
        print(f"❌ ExtractionResult 驗證失敗: {e}")
        return False

    # 5. 檢查 Neo4j 連線（可選）
    print("\n[5] 檢查 Neo4j 資料庫...")
    try:
        from src.utils.neo4j_client import neo4j_client

        neo4j_client.connect()
        if neo4j_client.verify_connection():
            stats = neo4j_client.get_stats()
            print(f"✓ Neo4j 連線成功")
            print(f"  - 總節點數: {stats.get('nodes', 0)}")
            print(f"  - 通訊記錄節點: {stats.get('communications', 0)}")

            # 查詢通訊記錄範例
            query = """
            MATCH (c:Communication)
            RETURN c.comm_id, c.type, c.sentiment_label, c.subject
            LIMIT 3
            """
            results = neo4j_client.execute_query(query)
            if results:
                print(f"  - 通訊記錄範例:")
                for r in results:
                    print(f"    {r['c.comm_id']}: {r['c.type']} - {r['c.sentiment_label']}")

            neo4j_client.close()
        else:
            print("⚠️  Neo4j 未連線（請執行 make start）")
    except Exception as e:
        print(f"⚠️  Neo4j 檢查失敗: {e}")
        print("   （這不影響通訊記錄功能本身）")

    print("\n" + "=" * 60)
    print("✅ 通訊記錄功能測試完成！")
    print("=" * 60)
    print("\n下一步：")
    print("1. 確保 Neo4j 已啟動: make start")
    print("2. 重新建構知識圖譜: uv run python src/kg/builder.py --reset --force")
    print("3. 查詢通訊記錄:")
    print("   MATCH (c:Communication)-[:INITIATED_BY]->(p:Person)")
    print("   WHERE c.sentiment_label = '負向'")
    print("   RETURN p.name, c.subject, c.sentiment_score")

    return True


if __name__ == "__main__":
    success = test_communication_records_feature()
    sys.exit(0 if success else 1)

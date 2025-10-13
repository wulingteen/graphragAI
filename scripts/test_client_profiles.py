"""測試客戶畫像完整流程"""
import json
import sys
from pathlib import Path

# 加入 project root 到 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_client_profile_feature():
    """測試客戶畫像功能"""
    print("=" * 60)
    print("客戶畫像功能測試")
    print("=" * 60)

    base_dir = Path(__file__).parent.parent / "data"

    # 1. 檢查生成的客戶畫像
    profiles_path = base_dir / "raw" / "client_profiles.json"
    print(f"\n1. 檢查客戶畫像檔案: {profiles_path}")

    if not profiles_path.exists():
        print("❌ 找不到客戶畫像檔案")
        return False

    with open(profiles_path, "r", encoding="utf-8") as f:
        profiles = json.load(f)

    print(f"✓ 找到 {len(profiles)} 筆客戶畫像")

    # 顯示第一筆畫像
    if profiles:
        profile = profiles[0]
        print(f"\n範例客戶畫像:")
        print(f"  姓名: {profile['name']}")
        print(f"  風險承受度: {profile['risk_tolerance']}")
        print(f"  年齡區間: {profile['age_range']}")
        print(f"  資產區間: {profile['asset_range']}")
        print(f"  投資經驗: {profile['investment_experience']}")
        print(f"  投資目標: {', '.join(profile['investment_goals'])}")
        print(f"  偏好產品: {', '.join(profile['preferred_products'])}")
        print(f"  人生事件: {', '.join(profile.get('life_events', []))}")
        print(f"  職業: {profile.get('occupation', 'N/A')}")

    # 2. 檢查 ETL 抽取結果
    extraction_path = base_dir / "processed" / "extraction_results.json"
    print(f"\n2. 檢查 ETL 抽取結果: {extraction_path}")

    if not extraction_path.exists():
        print("❌ 找不到 ETL 抽取結果")
        return False

    with open(extraction_path, "r", encoding="utf-8") as f:
        results = json.load(f)

    print(f"✓ 找到 {len(results)} 筆抽取結果")

    # 統計
    profile_count = 0
    has_profile_rel_count = 0

    for result in results:
        if result.get("client_profiles"):
            profile_count += len(result["client_profiles"])

        for rel in result.get("relationships", []):
            if rel.get("type") == "HAS_PROFILE":
                has_profile_rel_count += 1

    print(f"  - 客戶畫像節點: {profile_count}")
    print(f"  - HAS_PROFILE 關係: {has_profile_rel_count}")

    # 顯示一筆完整的客戶畫像抽取結果
    for result in results:
        if result.get("client_profiles"):
            print(f"\n範例抽取結果 (doc_id: {result['doc']['doc_id']}):")
            profile = result["client_profiles"][0]
            print(f"  ClientProfile 節點:")
            print(f"    - client_id: {profile['client_id']}")
            print(f"    - name: {profile['name']}")
            print(f"    - risk_tolerance: {profile['risk_tolerance']}")

            person = result["persons"][0] if result.get("persons") else None
            if person:
                print(f"  Person 節點:")
                print(f"    - name: {person['name']}")
                print(f"    - role: {person['role']}")
                print(f"    - persona_tags: {person.get('persona_tags', [])}")

            for rel in result.get("relationships", []):
                if rel.get("type") == "HAS_PROFILE":
                    print(f"  關係:")
                    print(f"    - {rel['source_id']} -[HAS_PROFILE]-> {rel['target_id']}")
            break

    # 3. 檢查 Schema 定義
    print(f"\n3. 檢查 Schema 定義")
    try:
        from config.schema import ClientProfile, RelationType, get_node_label
        print("✓ ClientProfile 模型已定義")
        print(f"✓ RelationType.HAS_PROFILE = {RelationType.HAS_PROFILE.value}")

        # 測試 get_node_label
        test_profile = ClientProfile(
            client_id="test_001",
            name="測試客戶",
            age_range="30-40",
            risk_tolerance="穩健型",
            investment_experience="新手",
            asset_range="100-500萬",
            investment_goals=["退休規劃"],
            preferred_products=["平衡型基金"],
            life_events=[],
            created_at="2025-01-01T00:00:00"
        )
        labels = get_node_label(test_profile)
        print(f"✓ get_node_label 支援 ClientProfile: {labels}")
    except Exception as e:
        print(f"❌ Schema 檢查失敗: {e}")
        return False

    print("\n" + "=" * 60)
    print("✅ 客戶畫像功能測試通過！")
    print("=" * 60)

    print("\n下一步：")
    print("1. 啟動 Neo4j: make start")
    print("2. 建構知識圖譜: uv run python src/kg/builder.py --reset")
    print("3. 查詢客戶畫像:")
    print("   MATCH (p:Person)-[:HAS_PROFILE]->(cp:ClientProfile)")
    print("   RETURN p.name, cp.risk_tolerance, cp.asset_range")

    return True


if __name__ == "__main__":
    test_client_profile_feature()

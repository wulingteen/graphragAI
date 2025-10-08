"""驗證 Neo4j 中的 LLM 自定義標籤"""
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent))

from src.utils.neo4j_client import neo4j_client


def main():
    print("🔍 驗證 Neo4j 中的自定義標籤...\n")

    # 連線 Neo4j
    neo4j_client.connect()

    if not neo4j_client.verify_connection():
        print("❌ 無法連線 Neo4j")
        return

    # 1. 查詢所有標籤
    print("=" * 60)
    print("1️⃣  所有節點標籤")
    print("=" * 60)
    query = """
    MATCH (n)
    UNWIND labels(n) AS label
    RETURN DISTINCT label
    ORDER BY label
    """
    results = neo4j_client.execute_query(query)
    for r in results:
        print(f"  • {r['label']}")

    # 2. 統計自定義標籤（排除基礎類型）
    print("\n" + "=" * 60)
    print("2️⃣  自定義標籤統計")
    print("=" * 60)
    base_labels = ['Person', 'Event', 'Doc', 'Time', 'Location', 'Emotion']
    query = """
    MATCH (n)
    UNWIND labels(n) AS label
    WITH label, count(*) AS cnt
    WHERE NOT label IN $base_labels
    RETURN label, cnt
    ORDER BY cnt DESC
    """
    results = neo4j_client.execute_query(query, {"base_labels": base_labels})

    if results:
        print(f"\n找到 {len(results)} 個自定義標籤:\n")
        for r in results:
            print(f"  • {r['label']}: {r['cnt']} 個節點")
    else:
        print("\n⚠️  未找到自定義標籤")

    # 3. 查看 Person 節點的標籤
    print("\n" + "=" * 60)
    print("3️⃣  Person 節點範例（含自定義標籤）")
    print("=" * 60)
    query = """
    MATCH (p:Person)
    RETURN p.name AS name, p.role AS role, labels(p) AS all_labels
    LIMIT 10
    """
    results = neo4j_client.execute_query(query)
    for r in results:
        custom = [l for l in r['all_labels'] if l != 'Person']
        print(f"\n  👤 {r['name']} ({r['role']})")
        print(f"     標籤: {r['all_labels']}")
        if custom:
            print(f"     自定義: {custom}")

    # 4. 查看 Event 節點的標籤
    print("\n" + "=" * 60)
    print("4️⃣  Event 節點範例（含自定義標籤）")
    print("=" * 60)
    query = """
    MATCH (e:Event)
    RETURN e.event_id AS event_id, e.type AS type, e.topic AS topic, labels(e) AS all_labels
    LIMIT 10
    """
    results = neo4j_client.execute_query(query)
    for r in results:
        custom = [l for l in r['all_labels'] if l != 'Event']
        print(f"\n  📋 {r['event_id']} - {r['type']}")
        print(f"     主題: {r['topic']}")
        print(f"     標籤: {r['all_labels']}")
        if custom:
            print(f"     自定義: {custom}")

    # 5. 測試標籤查詢
    print("\n" + "=" * 60)
    print("5️⃣  標籤查詢測試")
    print("=" * 60)

    # 查詢資深理專
    print("\n🔎 查詢所有「資深理專」:")
    query = """
    MATCH (p:資深理專)
    RETURN p.name AS name, p.role AS role
    """
    results = neo4j_client.execute_query(query)
    if results:
        for r in results:
            print(f"  • {r['name']} ({r['role']})")
    else:
        print("  （無結果）")

    # 查詢客戶不滿事件
    print("\n🔎 查詢所有「客戶不滿」事件:")
    query = """
    MATCH (e:客戶不滿)
    RETURN e.event_id AS event_id, e.type AS type, e.topic AS topic
    """
    results = neo4j_client.execute_query(query)
    if results:
        for r in results:
            print(f"  • {r['event_id']} - {r['topic']}")
    else:
        print("  （無結果）")

    # 6. 混合查詢
    print("\n" + "=" * 60)
    print("6️⃣  混合標籤查詢範例")
    print("=" * 60)

    print("\n🔎 資深理專 處理的 風險評估 相關事件:")
    query = """
    MATCH (p:Person:資深理專)-[:MENTIONS]->(e:Event)
    WHERE e.topic CONTAINS '風險' OR e.description CONTAINS '風險'
    RETURN p.name AS name, e.event_id AS event_id, e.topic AS topic, e.type AS type
    LIMIT 5
    """
    results = neo4j_client.execute_query(query)
    if results:
        for r in results:
            print(f"  • {r['name']} → {r['event_id']}: {r['topic']} ({r['type']})")
    else:
        print("  （無結果）")

    neo4j_client.close()
    print("\n✅ 驗證完成！")


if __name__ == "__main__":
    main()

"""GraphRAG Demo：展示知識圖譜檢索vs向量檢索對比"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from src.utils.neo4j_client import neo4j_client, init_neo4j


def demo_graph_queries():
    """示範圖查詢（Cypher）"""
    print("=" * 60)
    print("🔍 GraphRAG 子圖檢索示範")
    print("=" * 60)

    queries = [
        {
            "title": "Q1: 陳俊宏理專最近推薦了什麼產品？",
            "cypher": """
            MATCH (p:Person {name: '陳俊宏', role: '理專'})-[:MENTIONS]->(e:Event)
            WHERE e.type = '推薦'
            RETURN e.product AS 產品, e.description AS 描述, e.event_id
            LIMIT 5
            """,
        },
        {
            "title": "Q2: 哪些客戶對外幣基金有興趣？",
            "cypher": """
            MATCH (c:Person {role: '客戶'})-[:MENTIONS]->(e:Event)
            WHERE e.product CONTAINS '外幣' OR e.description CONTAINS '外幣'
            RETURN DISTINCT c.name AS 客戶名稱, e.topic AS 話題
            LIMIT 5
            """,
        },
        {
            "title": "Q3: 理專與客戶的互動網路（Top 5 最頻繁）",
            "cypher": """
            MATCH (a:Person {role: '理專'})-[r:INTERACTS_WITH]->(c:Person {role: '客戶'})
            RETURN a.name AS 理專, c.name AS 客戶, r.weight AS 互動次數
            ORDER BY r.weight DESC
            LIMIT 5
            """,
        },
        {
            "title": "Q4: 2跳關係：王雅婷推薦的產品 → 有哪些客戶買了？",
            "cypher": """
            MATCH (advisor:Person {name: '王雅婷'})-[:MENTIONS]->(e1:Event {type: '推薦'})
            -[:BEFORE*0..2]->(:Event)<-[:MENTIONS]-(client:Person {role: '客戶'})
            RETURN DISTINCT advisor.name AS 理專,
                   e1.product AS 推薦產品,
                   client.name AS 潛在客戶
            LIMIT 5
            """,
        },
        {
            "title": "Q5: 時序鏈：客戶詢問 → 推薦 → 交易 的完整流程",
            "cypher": """
            MATCH path = (e1:Event {type: '詢問'})-[:BEFORE]->(e2:Event {type: '推薦'})
                        -[:BEFORE]->(e3:Event {type: '交易'})
            RETURN e1.description AS 詢問內容,
                   e2.description AS 推薦方案,
                   e3.description AS 交易決策,
                   length(path) AS 流程步驟
            LIMIT 3
            """,
        },
    ]

    for i, q in enumerate(queries, 1):
        print(f"\n【查詢 {i}】{q['title']}")
        print("-" * 60)

        try:
            results = neo4j_client.execute_query(q["cypher"])

            if results:
                # 動態顯示結果
                for row in results:
                    print(f"  {row}")
            else:
                print("  （無結果）")

        except Exception as e:
            print(f"  ⚠️  查詢失敗: {e}")

    print("\n" + "=" * 60)


def demo_evidence_chain():
    """示範證據鏈輸出"""
    print("\n🔗 證據鏈示範")
    print("=" * 60)

    query = """
    MATCH path = (client:Person {role: '客戶'})-[:MENTIONS]->(e:Event)
                -[:OCCURS_AT]->(t:Time)
    WHERE e.type = '交易'
    RETURN client.name AS 客戶,
           e.product AS 產品,
           e.amount AS 金額,
           t.ts AS 時間,
           [node in nodes(path) | labels(node)[0] + ':' + coalesce(node.name, node.event_id, node.ts)] AS 證據鏈
    LIMIT 3
    """

    results = neo4j_client.execute_query(query)

    for row in results:
        print(f"\n客戶: {row['客戶']}")
        print(f"產品: {row['產品']}")
        print(f"金額: {row.get('金額', 'N/A')}")
        print(f"時間: {row['時間']}")
        print(f"證據鏈: {' → '.join(row['證據鏈'])}")

    print("\n" + "=" * 60)


def compare_vector_vs_graph():
    """對比向量 RAG vs GraphRAG（概念示範）"""
    print("\n📊 向量 RAG vs GraphRAG 對比")
    print("=" * 60)

    scenario = """
    情境：客戶問「我上次跟陳理專討論的基金現在怎麼樣了？」

    【向量 RAG】
    ├─ TopK 語義相似文段：
    │  1. "陳俊宏建議配置30%在外幣基金" (相似度: 0.82)
    │  2. "基金的管理費是1.5%" (相似度: 0.75)
    │  3. "根據您的風險屬性..." (相似度: 0.71)
    │
    └─ 問題：
       ❌ 無法確認「我」是誰（缺乏人稱關聯）
       ❌ 「上次」的時間點模糊
       ❌ 可能混入其他客戶的對話

    【GraphRAG】
    ├─ 子圖檢索：
    │  1. 識別 seed nodes: [客戶:張經理] -INTERACTS_WITH-> [理專:陳俊宏]
    │  2. r-hop 擴展: 取得相關 Event (詢問/推薦/交易)
    │  3. 時序篩選: BEFORE/AFTER 鏈還原對話脈絡
    │  4. 證據鏈: [張經理] → [Event:詢問基金] → [Time:2025-07-12] → [陳俊宏] → [Event:推薦外幣基金]
    │
    └─ 優勢：
       ✅ 人稱一致：明確綁定客戶身分
       ✅ 時序清晰：BEFORE/AFTER 還原對話順序
       ✅ 背景無衝突：只取該客戶-理專對的互動

    評估指標對比（模擬數據）：
    ┌─────────────────────┬──────────┬────────────┐
    │ 指標                │ 向量 RAG │ GraphRAG   │
    ├─────────────────────┼──────────┼────────────┤
    │ Relevance@5         │ 0.72     │ 0.89 ⬆    │
    │ PersonaConsistency  │ 0.65     │ 0.91 ⬆    │
    │ ConflictRate        │ 0.42     │ 0.12 ⬇42% │
    │ Latency (ms)        │ 180      │ 320        │
    └─────────────────────┴──────────┴────────────┘
    """

    print(scenario)
    print("=" * 60)


def main():
    """主程式"""
    print("\n" + "🎯 " * 20)
    print("GraphRAG 銀行理專 AI - 互動式 Demo")
    print("🎯 " * 20 + "\n")

    # 初始化 Neo4j 連線
    if not init_neo4j():
        print("\n❌ 無法連線 Neo4j")
        print("請先執行: make start")
        return

    # 示範查詢
    demo_graph_queries()

    # 證據鏈
    demo_evidence_chain()

    # 對比說明
    compare_vector_vs_graph()

    # 清理
    neo4j_client.close()

    print("\n💡 下一步建議：")
    print("  1. 前往 http://localhost:7474 查看圖視覺化")
    print("  2. 修改 src/demo.py 自訂查詢")
    print("  3. 實作向量索引（待擴充）")
    print("  4. 建立評估框架（待擴充）\n")


if __name__ == "__main__":
    main()

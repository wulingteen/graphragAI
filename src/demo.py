"""GraphRAG Demo：展示實際圖檢索與向量檢索評估"""
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

sys.path.append(str(Path(__file__).parent.parent))

from src.utils.neo4j_client import neo4j_client, init_neo4j


ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = ROOT / "data" / "raw"


@dataclass
class Scenario:
    """描述單一評估情境"""

    key: str
    title: str
    query_text: str
    graph_query: str
    graph_params: Dict[str, Any]
    filters: Dict[str, Any]
    persona_field: Optional[str]
    persona_name: Optional[str]


def load_corpus_entries() -> List[Dict[str, Any]]:
    """載入向量檢索語料"""
    entries: List[Dict[str, Any]] = []

    conv_path = RAW_DATA_DIR / "conversations.json"
    if conv_path.exists():
        with conv_path.open("r", encoding="utf-8") as f:
            conversations = json.load(f)
        for conv in conversations:
            for turn in conv.get("turns", []):
                event_id = f"{conv['doc_id']}_turn{turn['turn']}"
                entries.append(
                    {
                        "event_id": event_id,
                        "text": turn["text"],
                        "advisor": conv.get("advisor"),
                        "client": conv.get("client"),
                        "role": turn.get("role"),
                        "type": turn.get("type"),
                        "product": turn.get("product") or conv.get("product"),
                        "source": conv.get("source", "conversation"),
                        "doc_id": conv["doc_id"],
                    }
                )

    news_path = RAW_DATA_DIR / "news.json"
    if news_path.exists():
        with news_path.open("r", encoding="utf-8") as f:
            articles = json.load(f)
        for article in articles:
            advisor = article.get("mentions", [None, None])[0]
            client = article.get("mentions", [None, None])[1]
            event_id = f"{article['doc_id']}_main"
            entries.append(
                {
                    "event_id": event_id,
                    "text": article.get("content", ""),
                    "advisor": advisor,
                    "client": client,
                    "role": None,
                    "type": "新聞",
                    "product": None,
                    "source": "news",
                    "doc_id": article["doc_id"],
                }
            )

    return entries


def generate_scenarios(entries: Iterable[Dict[str, Any]]) -> List[Scenario]:
    """根據語料動態建立評估情境"""
    scenarios: List[Scenario] = []
    advisors: List[str] = []

    for entry in entries:
        if entry["source"] != "conversation":
            continue
        if entry.get("type") != "推薦":
            continue
        advisor = entry.get("advisor")
        if not advisor or advisor in advisors:
            continue
        advisors.append(advisor)
        scenarios.append(
            Scenario(
                key=f"{advisor}_recommendation",
                title=f"{advisor}理專最近推薦了什麼產品？",
                query_text=f"{advisor}理專最近推薦了什麼產品？",
                graph_query="""
                    MATCH (p:Person {name: $advisor_name, role: '理專'})-[:MENTIONS]->(e:Event {type: '推薦'})
                    RETURN e.event_id AS event_id,
                           e.product AS product,
                           e.description AS description,
                           p.name AS advisor
                    ORDER BY e.event_id
                    LIMIT 5
                """,
                graph_params={"advisor_name": advisor},
                filters={
                    "source": "conversation",
                    "advisor": advisor,
                    "type": "推薦",
                },
                persona_field="advisor",
                persona_name=advisor,
            )
        )
        if len(scenarios) >= 2:
            break

    clients: List[str] = []
    for entry in entries:
        if entry["source"] != "conversation":
            continue
        if entry.get("type") != "抱怨":
            continue
        client = entry.get("client")
        if not client or client in clients:
            continue
        clients.append(client)
        scenarios.append(
            Scenario(
                key=f"{client}_complaint",
                title=f"{client}近期有哪些抱怨？",
                query_text=f"{client}最近抱怨了什麼？",
                graph_query="""
                    MATCH (c:Person {name: $client_name, role: '客戶'})-[:MENTIONS]->(e:Event {type: '抱怨'})
                    RETURN e.event_id AS event_id,
                           e.description AS description,
                           c.name AS client
                    ORDER BY e.event_id
                    LIMIT 5
                """,
                graph_params={"client_name": client},
                filters={
                    "source": "conversation",
                    "client": client,
                    "type": "抱怨",
                },
                persona_field="client",
                persona_name=client,
            )
        )
        break

    return scenarios


class VectorRetriever:
    """簡易 TF-IDF 向量檢索器"""

    def __init__(self, entries: List[Dict[str, Any]]):
        self.entries = entries
        self.texts = [entry["text"] for entry in entries]
        self.vectorizer = TfidfVectorizer()
        self.matrix = self.vectorizer.fit_transform(self.texts) if self.texts else None

    def search(self, query: str, top_k: int = 5) -> Tuple[List[Dict[str, Any]], float]:
        if not self.texts or self.matrix is None:
            return [], 0.0
        start = time.perf_counter()
        query_vec = self.vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self.matrix)[0]
        top_indices = np.argsort(scores)[::-1][:top_k]
        latency_ms = (time.perf_counter() - start) * 1000
        return (
            [
                {
                    "event_id": self.entries[idx]["event_id"],
                    "score": float(scores[idx]),
                }
                for idx in top_indices
            ],
            latency_ms,
        )


def select_ground_truth(entries: Iterable[Dict[str, Any]], filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    """依情境條件篩選 ground truth"""
    selected: List[Dict[str, Any]] = []
    for entry in entries:
        matched = True
        for key, value in filters.items():
            if key == "product_contains":
                product = entry.get("product") or ""
                if value not in product:
                    matched = False
                    break
            elif entry.get(key) != value:
                matched = False
                break
        if matched:
            selected.append(entry)
    return selected


def compute_metrics(
    event_ids: List[str],
    ground_truth_ids: List[str],
    entry_lookup: Dict[str, Dict[str, Any]],
    persona_field: Optional[str],
    persona_name: Optional[str],
    k: int = 5,
) -> Dict[str, Any]:
    """計算 Relevance@K、PersonaConsistency 與 ConflictRate"""
    k = max(1, k)
    ground_set = set(ground_truth_ids)
    hits = sum(1 for event_id in event_ids if event_id in ground_set)
    denominator = min(k, len(ground_set)) if ground_set else 0
    relevance = hits / denominator if denominator else 0.0

    if persona_field and persona_name and event_ids:
        persona_matches = sum(
            1
            for event_id in event_ids
            if entry_lookup.get(event_id, {}).get(persona_field) == persona_name
        )
        persona_consistency = persona_matches / len(event_ids)
    else:
        persona_consistency = 0.0 if event_ids else 0.0

    conflict_rate = 1.0 - persona_consistency if event_ids else 0.0

    return {
        "relevance_at_k": relevance,
        "persona_consistency": persona_consistency,
        "conflict_rate": conflict_rate,
    }


def demo_graph_queries(scenarios: List[Scenario]) -> Dict[str, List[Dict[str, Any]]]:
    """示範圖查詢並回傳結果"""
    print("=" * 60)
    print("🔍 GraphRAG 子圖檢索示範")
    print("=" * 60)

    results_by_key: Dict[str, List[Dict[str, Any]]] = {}

    for idx, scenario in enumerate(scenarios, 1):
        print(f"\n【查詢 {idx}】{scenario.title}")
        print("-" * 60)
        try:
            rows = neo4j_client.execute_query(scenario.graph_query, scenario.graph_params)
            results_by_key[scenario.key] = rows
            if rows:
                for row in rows:
                    print(f"  {row}")
            else:
                print("  （無結果）")
        except Exception as exc:
            print(f"  ⚠️  查詢失敗: {exc}")
            results_by_key[scenario.key] = []

    print("\n" + "=" * 60)
    return results_by_key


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

    rows = neo4j_client.execute_query(query)

    for row in rows:
        print(f"\n客戶: {row['客戶']}")
        print(f"產品: {row['產品']}")
        print(f"金額: {row.get('金額', 'N/A')}")
        print(f"時間: {row['時間']}")
        print(f"證據鏈: {' → '.join(row['證據鏈'])}")

    print("\n" + "=" * 60)


def evaluate_vector_vs_graph(
    scenarios: List[Scenario],
    entries: List[Dict[str, Any]],
    entry_lookup: Dict[str, Dict[str, Any]],
    graph_results: Dict[str, List[Dict[str, Any]]],
):
    """以實際計算結果對比 GraphRAG 與向量檢索"""
    print("\n📊 向量 RAG vs GraphRAG 實測")
    print("=" * 60)

    retriever = VectorRetriever(entries)

    for scenario in scenarios:
        ground_truth_entries = select_ground_truth(entries, scenario.filters)
        ground_truth_ids = [entry["event_id"] for entry in ground_truth_entries]
        print(f"\n🎯 情境：{scenario.title}")
        if not ground_truth_ids:
            print("  ⚠️ 無 ground truth，請先執行 ETL 與 KG 建構")
            continue

        # GraphRAG 評估
        graph_rows = graph_results.get(scenario.key, [])
        graph_event_ids = [
            row.get("event_id")
            for row in graph_rows
            if row.get("event_id") is not None
        ]
        start_graph = time.perf_counter()
        # 重跑以取得延遲（避免第二次查詢污染輸出）
        neo4j_client.execute_query(scenario.graph_query, scenario.graph_params)
        graph_latency_ms = (time.perf_counter() - start_graph) * 1000
        graph_metrics = compute_metrics(
            graph_event_ids,
            ground_truth_ids,
            entry_lookup,
            scenario.persona_field,
            scenario.persona_name,
        )

        print(
            "  GraphRAG → "
            f"Rel@5: {graph_metrics['relevance_at_k']:.2f}, "
            f"Persona: {graph_metrics['persona_consistency']:.2f}, "
            f"Conflict: {graph_metrics['conflict_rate']:.2f}, "
            f"Latency: {graph_latency_ms:.1f} ms"
        )

        if graph_event_ids:
            for event_id in graph_event_ids[:3]:
                entry = entry_lookup.get(event_id)
                if entry:
                    print(f"    • {event_id}: {entry['text']}")

        # 向量檢索評估
        vector_results, vector_latency_ms = retriever.search(scenario.query_text, top_k=5)
        vector_event_ids = [item["event_id"] for item in vector_results]
        vector_metrics = compute_metrics(
            vector_event_ids,
            ground_truth_ids,
            entry_lookup,
            scenario.persona_field,
            scenario.persona_name,
        )

        print(
            "  Vector RAG → "
            f"Rel@5: {vector_metrics['relevance_at_k']:.2f}, "
            f"Persona: {vector_metrics['persona_consistency']:.2f}, "
            f"Conflict: {vector_metrics['conflict_rate']:.2f}, "
            f"Latency: {vector_latency_ms:.1f} ms"
        )

        if vector_event_ids:
            for event_id in vector_event_ids[:3]:
                entry = entry_lookup.get(event_id)
                if entry:
                    print(f"    • {event_id}: {entry['text']}")

    print("\n" + "=" * 60)


def main():
    """主程式"""
    print("\n" + "🎯 " * 20)
    print("GraphRAG 銀行理專 AI - 互動式 Demo")
    print("🎯 " * 20 + "\n")

    if not init_neo4j():
        print("\n❌ 無法連線 Neo4j")
        print("請先執行: make start")
        return

    entries = load_corpus_entries()
    if not entries:
        print("❌ 找不到語料，請先生成 data/raw/conversations.json 與 news.json")
        return

    entry_lookup = {entry["event_id"]: entry for entry in entries}
    scenarios = generate_scenarios(entries)
    if not scenarios:
        print("❌ 無法建立情境，請確認資料中是否有推薦或抱怨事件")
        return

    graph_results = demo_graph_queries(scenarios)
    demo_evidence_chain()
    evaluate_vector_vs_graph(scenarios, entries, entry_lookup, graph_results)

    neo4j_client.close()

    print("\n💡 下一步建議：")
    print("  1. 前往 http://localhost:7474 查看圖視覺化")
    print("  2. 調整 src/demo.py 的情境篩選條件")
    print("  3. 將 TF-IDF 檢索替換為向量索引或 LLM 推論\n")


if __name__ == "__main__":
    main()

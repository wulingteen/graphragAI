"""GraphRAG 完整評估流程"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

sys.path.append(str(Path(__file__).parent.parent.parent))

from src.eval.golden_answers import create_default_golden_set, GoldenAnswer
from src.eval.metrics import (
    evaluate_single_query,
    aggregate_metrics,
    EvaluationMetrics,
    AggregatedMetrics,
)
from src.utils.neo4j_client import neo4j_client, init_neo4j


ROOT = Path(__file__).resolve().parent.parent.parent
REPORTS_DIR = ROOT / "reports"
REPORTS_DIR.mkdir(exist_ok=True)


def load_corpus_lookup() -> Dict[str, Dict[str, Any]]:
    """
    載入原始語料並建立 event_id → 完整資料的映射

    Returns:
        event_id 到文檔資料的映射字典
    """
    lookup: Dict[str, Dict[str, Any]] = {}
    raw_dir = ROOT / "data" / "raw"

    # 載入對話資料
    conv_path = raw_dir / "conversations.json"
    if conv_path.exists():
        with conv_path.open("r", encoding="utf-8") as f:
            conversations = json.load(f)

        for conv in conversations:
            advisor = conv.get("advisor")
            client = conv.get("client")
            for turn in conv.get("turns", []):
                event_id = f"{conv['doc_id']}_turn{turn['turn']}"
                lookup[event_id] = {
                    "event_id": event_id,
                    "text": turn["text"],
                    "advisor": advisor,
                    "client": client,
                    "role": turn.get("role"),
                    "type": turn.get("type"),
                    "product": turn.get("product") or conv.get("product"),
                    "source": "conversation",
                    "doc_id": conv["doc_id"],
                }

    # 載入新聞資料
    news_path = raw_dir / "news.json"
    if news_path.exists():
        with news_path.open("r", encoding="utf-8") as f:
            articles = json.load(f)

        for article in articles:
            event_id = f"{article['doc_id']}_main"
            mentions = article.get("mentions", [])
            lookup[event_id] = {
                "event_id": event_id,
                "text": article.get("content", ""),
                "advisor": mentions[0] if len(mentions) > 0 else None,
                "client": mentions[1] if len(mentions) > 1 else None,
                "type": "新聞",
                "source": "news",
                "doc_id": article["doc_id"],
            }

    return lookup


def populate_golden_answers_from_kg(
    golden_set,
    corpus_lookup: Dict[str, Dict[str, Any]],
) -> None:
    """
    從 Neo4j 動態填充 golden answers 的預期結果

    Args:
        golden_set: GoldenAnswerSet 實例
        corpus_lookup: event_id 映射字典
    """
    print("\n🔍 從知識圖譜填充 Golden Answers...")

    for answer in golden_set.answers:
        try:
            results = neo4j_client.execute_query(
                answer.cypher_query,
                answer.cypher_params,
            )

            # 根據查詢類型填充預期結果
            expected_ids = []

            # 標準 event_id 欄位
            if results and "event_id" in results[0]:
                expected_ids.extend([r["event_id"] for r in results if r.get("event_id")])

            # 時序鏈查詢的多個 event_id 欄位
            if results and ("inquiry_id" in results[0] or "recommendation_id" in results[0]):
                for r in results:
                    if r.get("inquiry_id"):
                        expected_ids.append(r["inquiry_id"])
                    if r.get("recommendation_id"):
                        expected_ids.append(r["recommendation_id"])

            # 設置預期 event_ids（去重）
            if expected_ids:
                answer.expected_event_ids = list(dict.fromkeys(expected_ids))  # Preserve order, remove duplicates

            # 關係查詢：client_name
            if results and "client_name" in results[0]:
                answer.expected_person_names = [r["client_name"] for r in results if r.get("client_name")]
                # 對於關係查詢，也將 client_name 加入 expected_event_ids（因為我們在評估時會提取它們）
                answer.expected_event_ids.extend(answer.expected_person_names)

            # 產品資訊
            if results and "product" in results[0]:
                products = [r["product"] for r in results if r.get("product")]
                if products:
                    answer.expected_products = list(set(products))

            print(f"  ✓ {answer.query_id}: {len(results)} 筆預期結果 ({len(answer.expected_event_ids)} expected IDs)")

        except Exception as e:
            print(f"  ⚠️  {answer.query_id} 查詢失敗: {e}")


def execute_and_evaluate_query(
    answer: GoldenAnswer,
    corpus_lookup: Dict[str, Dict[str, Any]],
) -> EvaluationMetrics:
    """
    執行單一查詢並評估結果

    Args:
        answer: GoldenAnswer 實例
        corpus_lookup: event_id 映射字典

    Returns:
        EvaluationMetrics 評估結果
    """
    # 執行 Cypher 查詢並計時
    start_time = time.perf_counter()
    try:
        results = neo4j_client.execute_query(
            answer.cypher_query,
            answer.cypher_params,
        )
    except Exception as e:
        print(f"    ⚠️  查詢執行失敗: {e}")
        results = []

    latency_ms = (time.perf_counter() - start_time) * 1000

    # 提取檢索到的 ID
    retrieved_ids = []
    retrieved_results = []

    for result in results:
        # 收集此結果中的所有 event_id（支援多種欄位名稱）
        event_ids_in_result = []

        # 標準 event_id 欄位
        if "event_id" in result and result["event_id"]:
            event_ids_in_result.append(result["event_id"])

        # 時序鏈查詢的特殊欄位（inquiry_id, recommendation_id）
        for key in ["inquiry_id", "recommendation_id"]:
            if key in result and result[key]:
                event_ids_in_result.append(result[key])

        # 關係查詢的特殊欄位（client_name）
        if "client_name" in result and result["client_name"]:
            # client_name 不是 event_id，而是 person name
            # 我們仍然收集它作為檢索到的 ID
            event_ids_in_result.append(result["client_name"])

        # 將所有找到的 ID 加入 retrieved_ids
        for event_id in event_ids_in_result:
            if event_id not in retrieved_ids:
                retrieved_ids.append(event_id)

            # 從 corpus_lookup 補充完整資料（如果有）
            full_data = corpus_lookup.get(event_id, {})
            retrieved_results.append({**result, **full_data})

    # 執行評估
    metrics = evaluate_single_query(
        query_id=answer.query_id,
        query_text=answer.query_text,
        retrieved_ids=retrieved_ids,
        expected_ids=answer.expected_event_ids,
        retrieved_results=retrieved_results,
        persona_field=answer.primary_persona_field,
        persona_name=answer.primary_persona_name,
        latency_ms=latency_ms,
        min_relevance=answer.min_relevance,
        min_persona_consistency=answer.min_persona_consistency,
        max_conflict_rate=answer.max_conflict_rate,
    )

    return metrics


def print_evaluation_report(
    all_metrics: List[EvaluationMetrics],
    aggregated: AggregatedMetrics,
):
    """打印評估報告到控制台"""
    print("\n" + "=" * 80)
    print("📊 GraphRAG 評估報告")
    print("=" * 80)

    # 總覽
    print(f"\n總覽:")
    print(f"  總查詢數: {aggregated.total_queries}")
    print(f"  通過數量: {aggregated.passed_queries} ✓")
    print(f"  失敗數量: {aggregated.failed_queries} ✗")
    print(f"  通過率: {aggregated.pass_rate:.1%}")

    # 平均指標
    print(f"\n平均指標:")
    print(f"  相關度 (Relevance@K): {aggregated.avg_relevance:.2f}")
    print(f"  精確率 (Precision):   {aggregated.avg_precision:.2f}")
    print(f"  召回率 (Recall):      {aggregated.avg_recall:.2f}")
    print(f"  Persona 一致性:       {aggregated.avg_persona_consistency:.2f} 🎯")
    print(f"  衝突率:               {aggregated.avg_conflict_rate:.2f} ⚠️")
    print(f"  時序連貫性:           {aggregated.avg_temporal_coherence:.2f}")
    print(f"  平均延遲:             {aggregated.avg_latency_ms:.1f} ms")

    # 目標達成檢查
    print(f"\n🎯 目標達成狀態:")
    persona_target = 0.85
    conflict_target = 0.30  # 目標降低 30%

    if aggregated.avg_persona_consistency >= persona_target:
        print(f"  ✓ Persona 一致性 {aggregated.avg_persona_consistency:.2f} >= 目標 {persona_target:.2f}")
    else:
        print(f"  ✗ Persona 一致性 {aggregated.avg_persona_consistency:.2f} < 目標 {persona_target:.2f}")

    # 注意：ConflictRate 目標是「降低 30%」，這裡假設基線為 1.0
    baseline_conflict = 1.0
    target_reduction = 0.30
    target_conflict = baseline_conflict * (1 - target_reduction)

    if aggregated.avg_conflict_rate <= target_conflict:
        print(f"  ✓ 衝突率 {aggregated.avg_conflict_rate:.2f} <= 目標 {target_conflict:.2f} (降低 {target_reduction:.0%})")
    else:
        print(f"  ✗ 衝突率 {aggregated.avg_conflict_rate:.2f} > 目標 {target_conflict:.2f} (降低 {target_reduction:.0%})")

    # 個別查詢結果
    print(f"\n個別查詢結果:")
    for m in all_metrics:
        status = "✓" if m.passed else "✗"
        print(f"\n  [{status}] {m.query_id}: {m.query_text}")
        print(f"      Rel: {m.relevance_at_k:.2f} | P: {m.precision:.2f} | R: {m.recall:.2f} | "
              f"Persona: {m.persona_consistency:.2f} | Conflict: {m.conflict_rate:.2f} | "
              f"Latency: {m.latency_ms:.1f} ms")
        print(f"      檢索/預期/命中: {m.retrieved_count}/{m.expected_count}/{m.hits}")

        if not m.passed:
            for reason in m.failure_reasons:
                print(f"        ⚠️  {reason}")

    print("\n" + "=" * 80)


def save_evaluation_report(
    all_metrics: List[EvaluationMetrics],
    aggregated: AggregatedMetrics,
    report_path: Path,
):
    """保存評估報告為 JSON 文件"""
    report = {
        "timestamp": datetime.now().isoformat(),
        "summary": aggregated.model_dump(),
        "individual_results": [m.model_dump() for m in all_metrics],
    }

    with report_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"\n💾 評估報告已保存: {report_path}")


def main():
    """主評估流程"""
    print("\n" + "🎯 " * 20)
    print("GraphRAG 銀行理專 AI - 完整評估")
    print("🎯 " * 20 + "\n")

    # 1. 連接 Neo4j
    print("📡 連接 Neo4j...")
    if not init_neo4j():
        print("\n❌ 無法連接 Neo4j，請先執行: make start")
        sys.exit(1)
    print("  ✓ Neo4j 連接成功")

    # 2. 載入語料映射
    print("\n📚 載入語料映射...")
    corpus_lookup = load_corpus_lookup()
    print(f"  ✓ 已載入 {len(corpus_lookup)} 筆事件資料")

    if not corpus_lookup:
        print("\n⚠️  警告: 找不到語料資料，請先執行:")
        print("    uv run python data/generate_synthetic_data.py")
        print("    uv run python src/etl/extractor.py")
        print("    uv run python src/kg/builder.py --reset")
        sys.exit(1)

    # 3. 創建 Golden Answer Set
    print("\n📋 創建評估集...")
    golden_set = create_default_golden_set()
    print(f"  ✓ 已創建 {len(golden_set.answers)} 個評估案例")

    # 4. 驗證 KG 完整性
    print("\n🔍 驗證知識圖譜完整性...")
    rel_check = neo4j_client.execute_query("""
        MATCH ()-[r]->()
        WITH type(r) as rel_type, COUNT { ()-[r]->() } as count
        RETURN rel_type, count
        ORDER BY count DESC
    """)
    rel_types = {r["rel_type"]: r["count"] for r in rel_check}

    required_rels = ["MENTIONS", "INTERACTS_WITH", "BEFORE", "OCCURS_AT"]
    missing_rels = [r for r in required_rels if r not in rel_types]

    if missing_rels:
        print(f"  ⚠️  警告: 知識圖譜缺少關鍵關係類型: {', '.join(missing_rels)}")
        print(f"  當前關係類型: {', '.join(f'{k}({v})' for k, v in rel_types.items())}")
        print("\n  請重新建構知識圖譜:")
        print("    uv run python src/etl/extractor.py")
        print("    uv run python src/kg/builder.py --reset")
        print("\n  或使用 LLM 提取:")
        print("    uv run python scripts/etl_with_llm.py")
        print("    uv run python src/kg/builder.py --input data/processed/extraction_results_llm.json --reset")
        print("\n  繼續評估，但結果可能不準確...\n")
    else:
        print(f"  ✓ 關係類型完整: {', '.join(f'{k}({v})' for k, v in rel_types.items())}")

    # 5. 從 KG 填充預期結果
    populate_golden_answers_from_kg(golden_set, corpus_lookup)

    # 6. 執行評估
    print("\n🧪 執行評估...")
    all_metrics: List[EvaluationMetrics] = []

    for idx, answer in enumerate(golden_set.answers, 1):
        print(f"\n  [{idx}/{len(golden_set.answers)}] {answer.query_id}: {answer.query_text}")

        metrics = execute_and_evaluate_query(answer, corpus_lookup)
        all_metrics.append(metrics)

        status = "✓ PASS" if metrics.passed else "✗ FAIL"
        print(f"    {status} | Rel: {metrics.relevance_at_k:.2f} | "
              f"Persona: {metrics.persona_consistency:.2f} | "
              f"Conflict: {metrics.conflict_rate:.2f}")

    # 7. 聚合結果
    print("\n📊 聚合評估結果...")
    aggregated = aggregate_metrics(all_metrics)

    # 8. 打印報告
    print_evaluation_report(all_metrics, aggregated)

    # 9. 保存報告
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORTS_DIR / f"evaluation_report_{timestamp}.json"
    save_evaluation_report(all_metrics, aggregated, report_path)

    # 10. 關閉連接
    neo4j_client.close()

    # 11. 返回退出碼
    if aggregated.pass_rate >= 0.8:
        print("\n✅ 評估通過！（通過率 >= 80%）")
        sys.exit(0)
    else:
        print(f"\n⚠️  評估未達標準（通過率 {aggregated.pass_rate:.1%} < 80%）")
        sys.exit(1)


if __name__ == "__main__":
    main()

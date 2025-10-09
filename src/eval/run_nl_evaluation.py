"""運行完整的自然語言 RAG 評估"""
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import List

sys.path.append(str(Path(__file__).parent.parent.parent))

from src.eval.nl_golden_answers import create_default_nl_golden_set
from src.eval.nl_rag_evaluator import NLRAGEvaluator, NLRAGResult
from src.utils.neo4j_client import init_neo4j, neo4j_client
from pydantic import BaseModel, Field


ROOT = Path(__file__).resolve().parent.parent.parent
REPORTS_DIR = ROOT / "reports"
REPORTS_DIR.mkdir(exist_ok=True)


class AggregatedNLMetrics(BaseModel):
    """聚合的 NL-RAG 評估指標"""

    total_queries: int = Field(default=0)
    passed_queries: int = Field(default=0)
    failed_queries: int = Field(default=0)
    pass_rate: float = Field(default=0.0)

    # Cypher 生成指標
    cypher_generation_success_rate: float = Field(default=0.0)
    avg_cypher_generation_time_ms: float = Field(default=0.0)

    # 查詢執行指標
    cypher_execution_success_rate: float = Field(default=0.0)
    avg_neo4j_query_time_ms: float = Field(default=0.0)
    avg_result_count: float = Field(default=0.0)

    # 答案生成指標
    answer_generation_success_rate: float = Field(default=0.0)
    avg_answer_generation_time_ms: float = Field(default=0.0)

    # 答案品質指標
    avg_answer_quality_score: float = Field(default=0.0)
    avg_factual_correctness_score: float = Field(default=0.0)
    avg_completeness_score: float = Field(default=0.0)

    # 整體時間
    avg_total_time_ms: float = Field(default=0.0)


def aggregate_nl_results(results: List[NLRAGResult]) -> AggregatedNLMetrics:
    """聚合 NL-RAG 評估結果"""
    if not results:
        return AggregatedNLMetrics()

    metrics = AggregatedNLMetrics()
    metrics.total_queries = len(results)
    metrics.passed_queries = sum(1 for r in results if r.passed)
    metrics.failed_queries = metrics.total_queries - metrics.passed_queries
    metrics.pass_rate = metrics.passed_queries / metrics.total_queries if metrics.total_queries > 0 else 0.0

    # Cypher 生成
    successful_cypher_gen = [r for r in results if r.generated_cypher]
    metrics.cypher_generation_success_rate = len(successful_cypher_gen) / metrics.total_queries

    if successful_cypher_gen:
        metrics.avg_cypher_generation_time_ms = sum(
            r.cypher_generation_time_ms for r in successful_cypher_gen
        ) / len(successful_cypher_gen)

    # Cypher 執行
    successful_executions = [r for r in results if r.cypher_execution_success]
    metrics.cypher_execution_success_rate = len(successful_executions) / metrics.total_queries

    if successful_executions:
        metrics.avg_neo4j_query_time_ms = sum(
            r.neo4j_query_time_ms for r in successful_executions
        ) / len(successful_executions)
        metrics.avg_result_count = sum(
            r.result_count for r in successful_executions
        ) / len(successful_executions)

    # 答案生成
    with_answers = [r for r in results if r.generated_answer]
    metrics.answer_generation_success_rate = len(with_answers) / metrics.total_queries

    if with_answers:
        metrics.avg_answer_generation_time_ms = sum(
            r.answer_generation_time_ms for r in with_answers
        ) / len(with_answers)

    # 答案品質
    metrics.avg_answer_quality_score = sum(r.answer_quality_score for r in results) / metrics.total_queries
    metrics.avg_factual_correctness_score = sum(r.factual_correctness_score for r in results) / metrics.total_queries
    metrics.avg_completeness_score = sum(r.completeness_score for r in results) / metrics.total_queries

    # 整體時間
    metrics.avg_total_time_ms = sum(r.total_time_ms for r in results) / metrics.total_queries

    return metrics


def print_nl_evaluation_report(results: List[NLRAGResult], aggregated: AggregatedNLMetrics):
    """打印 NL-RAG 評估報告"""
    print("\n" + "=" * 80)
    print("🤖 自然語言 RAG 端到端評估報告")
    print("=" * 80)

    # 總覽
    print(f"\n總覽:")
    print(f"  總查詢數: {aggregated.total_queries}")
    print(f"  通過數量: {aggregated.passed_queries} ✓")
    print(f"  失敗數量: {aggregated.failed_queries} ✗")
    print(f"  通過率: {aggregated.pass_rate:.1%}")

    # 各階段成功率
    print(f"\n階段成功率:")
    print(f"  Cypher 生成: {aggregated.cypher_generation_success_rate:.1%}")
    print(f"  Cypher 執行: {aggregated.cypher_execution_success_rate:.1%}")
    print(f"  答案生成:   {aggregated.answer_generation_success_rate:.1%}")

    # 平均指標
    print(f"\n平均指標:")
    print(f"  答案品質分數:   {aggregated.avg_answer_quality_score:.2f}")
    print(f"  事實正確性:     {aggregated.avg_factual_correctness_score:.2f}")
    print(f"  完整性:         {aggregated.avg_completeness_score:.2f}")
    print(f"  平均結果數:     {aggregated.avg_result_count:.1f} 筆")

    # 時間統計
    print(f"\n時間統計:")
    print(f"  Cypher 生成:  {aggregated.avg_cypher_generation_time_ms:.1f} ms")
    print(f"  Neo4j 查詢:   {aggregated.avg_neo4j_query_time_ms:.1f} ms")
    print(f"  答案生成:     {aggregated.avg_answer_generation_time_ms:.1f} ms")
    print(f"  總耗時:       {aggregated.avg_total_time_ms:.1f} ms")

    # 個別查詢結果
    print(f"\n個別查詢結果:")
    for r in results:
        status = "✓" if r.passed else "✗"
        print(f"\n  [{status}] {r.query_id}: {r.question}")
        print(f"      生成 Cypher: {r.generated_cypher[:80]}...")
        print(f"      查詢結果: {r.result_count} 筆")
        print(f"      品質: {r.answer_quality_score:.2f} | 正確性: {r.factual_correctness_score:.2f} | 耗時: {r.total_time_ms:.0f} ms")

        if r.generated_answer:
            print(f"      答案: {r.generated_answer[:100]}...")

        if not r.passed:
            for reason in r.failure_reasons:
                print(f"        ⚠️  {reason}")

    print("\n" + "=" * 80)


def save_nl_evaluation_report(
    results: List[NLRAGResult],
    aggregated: AggregatedNLMetrics,
    report_path: Path,
):
    """保存 NL-RAG 評估報告為 JSON"""
    report = {
        "timestamp": datetime.now().isoformat(),
        "evaluation_type": "nl_rag_end_to_end",
        "summary": aggregated.model_dump(),
        "individual_results": [r.model_dump() for r in results],
    }

    with report_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"\n💾 評估報告已保存: {report_path}")


def main():
    """主評估流程"""
    print("\n" + "🤖 " * 20)
    print("自然語言 RAG 端到端評估")
    print("🤖 " * 20 + "\n")

    # 1. 連接 Neo4j
    print("📡 連接 Neo4j...")
    if not init_neo4j():
        print("\n❌ 無法連接 Neo4j，請先執行: make start")
        sys.exit(1)
    print("  ✓ Neo4j 連接成功")

    # 2. 創建評估集
    print("\n📋 創建自然語言評估集...")
    golden_set = create_default_nl_golden_set()
    print(f"  ✓ 已創建 {len(golden_set.answers)} 個評估案例")

    # 3. 初始化評估器
    print("\n🔧 初始化 NL-RAG 評估器...")
    evaluator = NLRAGEvaluator()
    print("  ✓ 評估器已就緒")

    # 4. 執行評估
    print("\n🧪 執行端到端評估...")
    all_results: List[NLRAGResult] = []

    for idx, answer in enumerate(golden_set.answers, 1):
        print(f"\n  [{idx}/{len(golden_set.answers)}] {answer.query_id}: {answer.question}")

        try:
            result = evaluator.evaluate_single_query(answer)
            all_results.append(result)

            status = "✓ PASS" if result.passed else "✗ FAIL"
            print(f"      {status} | 品質: {result.answer_quality_score:.2f} | 耗時: {result.total_time_ms:.0f} ms")

        except Exception as e:
            print(f"      ✗ 評估異常: {e}")
            # 創建失敗結果
            failed_result = NLRAGResult(
                query_id=answer.query_id,
                question=answer.question,
                passed=False,
                failure_reasons=[f"評估異常: {e}"]
            )
            all_results.append(failed_result)

    # 5. 聚合結果
    print("\n📊 聚合評估結果...")
    aggregated = aggregate_nl_results(all_results)

    # 6. 打印報告
    print_nl_evaluation_report(all_results, aggregated)

    # 7. 保存報告
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORTS_DIR / f"nl_rag_evaluation_report_{timestamp}.json"
    save_nl_evaluation_report(all_results, aggregated, report_path)

    # 8. 關閉連接
    neo4j_client.close()

    # 9. 返回退出碼
    if aggregated.pass_rate >= 0.8:
        print("\n✅ NL-RAG 評估通過！（通過率 >= 80%）")
        sys.exit(0)
    else:
        print(f"\n⚠️  NL-RAG 評估未達標準（通過率 {aggregated.pass_rate:.1%} < 80%）")
        sys.exit(1)


if __name__ == "__main__":
    main()

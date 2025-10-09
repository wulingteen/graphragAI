"""評估指標計算模組"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class EvaluationMetrics(BaseModel):
    """單一查詢的評估結果"""

    query_id: str
    query_text: str

    # 基本檢索指標
    relevance_at_k: float = Field(ge=0.0, le=1.0, description="Relevance@K: 相關結果命中率")
    precision: float = Field(ge=0.0, le=1.0, description="Precision: 精確率")
    recall: float = Field(ge=0.0, le=1.0, description="Recall: 召回率")

    # GraphRAG 特有指標
    persona_consistency: float = Field(ge=0.0, le=1.0, description="Persona 一致性")
    conflict_rate: float = Field(ge=0.0, le=1.0, description="背景衝突率")
    temporal_coherence: float = Field(default=0.0, ge=0.0, le=1.0, description="時序連貫性")

    # 性能指標
    latency_ms: float = Field(default=0.0, description="查詢延遲（毫秒）")

    # 中間結果
    retrieved_count: int = Field(default=0, description="檢索結果數量")
    expected_count: int = Field(default=0, description="預期結果數量")
    hits: int = Field(default=0, description="命中數量")

    # 通過狀態
    passed: bool = Field(default=False, description="是否通過評估")
    failure_reasons: List[str] = Field(default_factory=list, description="失敗原因")


class AggregatedMetrics(BaseModel):
    """聚合評估指標"""

    total_queries: int
    passed_queries: int
    failed_queries: int
    pass_rate: float = Field(ge=0.0, le=1.0)

    # 平均指標
    avg_relevance: float
    avg_precision: float
    avg_recall: float
    avg_persona_consistency: float
    avg_conflict_rate: float
    avg_temporal_coherence: float
    avg_latency_ms: float

    # 分類統計
    metrics_by_type: Dict[str, Dict[str, float]] = Field(default_factory=dict)


def calculate_relevance_at_k(
    retrieved_ids: List[str],
    expected_ids: List[str],
    k: int = 10,
) -> float:
    """
    計算 Relevance@K（相關結果命中率）

    Args:
        retrieved_ids: 檢索到的 ID 列表
        expected_ids: 預期的 ID 列表
        k: Top-K 截斷

    Returns:
        Relevance@K 分數 (0.0 - 1.0)
    """
    if not expected_ids:
        return 0.0

    retrieved_set = set(retrieved_ids[:k])
    expected_set = set(expected_ids)

    hits = len(retrieved_set & expected_set)
    denominator = min(k, len(expected_set))

    return hits / denominator if denominator > 0 else 0.0


def calculate_precision_recall(
    retrieved_ids: List[str],
    expected_ids: List[str],
) -> tuple[float, float]:
    """
    計算精確率與召回率

    Args:
        retrieved_ids: 檢索到的 ID 列表
        expected_ids: 預期的 ID 列表

    Returns:
        (precision, recall) 元組
    """
    if not retrieved_ids and not expected_ids:
        return 1.0, 1.0

    if not retrieved_ids:
        return 0.0, 0.0

    if not expected_ids:
        return 0.0, 0.0

    retrieved_set = set(retrieved_ids)
    expected_set = set(expected_ids)

    true_positives = len(retrieved_set & expected_set)

    precision = true_positives / len(retrieved_set) if retrieved_set else 0.0
    recall = true_positives / len(expected_set) if expected_set else 0.0

    return precision, recall


def calculate_persona_consistency(
    retrieved_results: List[Dict[str, Any]],
    persona_field: Optional[str],
    persona_name: Optional[str],
) -> float:
    """
    計算 Persona 一致性（檢索結果中主要人格的比例）

    Args:
        retrieved_results: 檢索結果列表（需包含人格字段）
        persona_field: 人格字段名稱（如 'advisor', 'client'）
        persona_name: 主要人格名稱

    Returns:
        Persona 一致性分數 (0.0 - 1.0)
    """
    if not persona_field or not persona_name or not retrieved_results:
        return 0.0

    matches = 0
    for result in retrieved_results:
        if result.get(persona_field) == persona_name:
            matches += 1

    return matches / len(retrieved_results)


def calculate_conflict_rate(
    persona_consistency: float,
) -> float:
    """
    計算背景衝突率（1 - Persona 一致性）

    Args:
        persona_consistency: Persona 一致性分數

    Returns:
        衝突率 (0.0 - 1.0)
    """
    return 1.0 - persona_consistency


def calculate_temporal_coherence(
    retrieved_results: List[Dict[str, Any]],
) -> float:
    """
    計算時序連貫性（檢索結果中 BEFORE/AFTER 鏈的完整度）

    Args:
        retrieved_results: 檢索結果列表

    Returns:
        時序連貫性分數 (0.0 - 1.0)

    Note:
        當前為簡化實現，未來可擴展為檢查 BEFORE/AFTER 邊的完整性
    """
    # 簡化實現：檢查是否包含時間戳字段
    if not retrieved_results:
        return 0.0

    has_time = sum(1 for r in retrieved_results if r.get("ts") or r.get("時間"))
    return has_time / len(retrieved_results)


def evaluate_single_query(
    query_id: str,
    query_text: str,
    retrieved_ids: List[str],
    expected_ids: List[str],
    retrieved_results: List[Dict[str, Any]],
    persona_field: Optional[str] = None,
    persona_name: Optional[str] = None,
    latency_ms: float = 0.0,
    min_relevance: float = 0.8,
    min_persona_consistency: float = 0.85,
    max_conflict_rate: float = 0.15,
) -> EvaluationMetrics:
    """
    評估單一查詢的所有指標

    Args:
        query_id: 查詢 ID
        query_text: 查詢文本
        retrieved_ids: 檢索到的 ID 列表
        expected_ids: 預期的 ID 列表
        retrieved_results: 完整檢索結果（用於 Persona 分析）
        persona_field: Persona 字段名稱
        persona_name: 主要 Persona 名稱
        latency_ms: 查詢延遲
        min_relevance: 最小相關度閾值
        min_persona_consistency: 最小 Persona 一致性閾值
        max_conflict_rate: 最大衝突率閾值

    Returns:
        EvaluationMetrics 評估結果
    """
    # 計算基本檢索指標
    relevance = calculate_relevance_at_k(retrieved_ids, expected_ids, k=10)
    precision, recall = calculate_precision_recall(retrieved_ids, expected_ids)

    # 計算 GraphRAG 特有指標
    persona_consistency = calculate_persona_consistency(
        retrieved_results, persona_field, persona_name
    )
    conflict_rate = calculate_conflict_rate(persona_consistency)
    temporal_coherence = calculate_temporal_coherence(retrieved_results)

    # 判斷是否通過
    failure_reasons = []
    if relevance < min_relevance:
        failure_reasons.append(f"相關度 {relevance:.2f} < 閾值 {min_relevance:.2f}")

    if persona_field and persona_consistency < min_persona_consistency:
        failure_reasons.append(
            f"Persona 一致性 {persona_consistency:.2f} < 閾值 {min_persona_consistency:.2f}"
        )

    if persona_field and conflict_rate > max_conflict_rate:
        failure_reasons.append(
            f"衝突率 {conflict_rate:.2f} > 閾值 {max_conflict_rate:.2f}"
        )

    passed = len(failure_reasons) == 0

    return EvaluationMetrics(
        query_id=query_id,
        query_text=query_text,
        relevance_at_k=relevance,
        precision=precision,
        recall=recall,
        persona_consistency=persona_consistency,
        conflict_rate=conflict_rate,
        temporal_coherence=temporal_coherence,
        latency_ms=latency_ms,
        retrieved_count=len(retrieved_ids),
        expected_count=len(expected_ids),
        hits=len(set(retrieved_ids) & set(expected_ids)),
        passed=passed,
        failure_reasons=failure_reasons,
    )


def aggregate_metrics(
    all_metrics: List[EvaluationMetrics],
) -> AggregatedMetrics:
    """
    聚合多個查詢的評估結果

    Args:
        all_metrics: 所有查詢的評估結果列表

    Returns:
        AggregatedMetrics 聚合指標
    """
    if not all_metrics:
        return AggregatedMetrics(
            total_queries=0,
            passed_queries=0,
            failed_queries=0,
            pass_rate=0.0,
            avg_relevance=0.0,
            avg_precision=0.0,
            avg_recall=0.0,
            avg_persona_consistency=0.0,
            avg_conflict_rate=0.0,
            avg_temporal_coherence=0.0,
            avg_latency_ms=0.0,
        )

    total = len(all_metrics)
    passed = sum(1 for m in all_metrics if m.passed)
    failed = total - passed

    return AggregatedMetrics(
        total_queries=total,
        passed_queries=passed,
        failed_queries=failed,
        pass_rate=passed / total if total > 0 else 0.0,
        avg_relevance=sum(m.relevance_at_k for m in all_metrics) / total,
        avg_precision=sum(m.precision for m in all_metrics) / total,
        avg_recall=sum(m.recall for m in all_metrics) / total,
        avg_persona_consistency=sum(m.persona_consistency for m in all_metrics) / total,
        avg_conflict_rate=sum(m.conflict_rate for m in all_metrics) / total,
        avg_temporal_coherence=sum(m.temporal_coherence for m in all_metrics) / total,
        avg_latency_ms=sum(m.latency_ms for m in all_metrics) / total,
    )


if __name__ == "__main__":
    # 測試：模擬評估
    print("✓ 測試評估指標計算")

    # 測試案例 1: 完美匹配
    retrieved = ["evt_001", "evt_002", "evt_003"]
    expected = ["evt_001", "evt_002", "evt_003"]
    relevance = calculate_relevance_at_k(retrieved, expected)
    precision, recall = calculate_precision_recall(retrieved, expected)
    print(f"  完美匹配 → Rel: {relevance:.2f}, P: {precision:.2f}, R: {recall:.2f}")

    # 測試案例 2: 部分匹配
    retrieved = ["evt_001", "evt_004", "evt_005"]
    expected = ["evt_001", "evt_002", "evt_003"]
    relevance = calculate_relevance_at_k(retrieved, expected)
    precision, recall = calculate_precision_recall(retrieved, expected)
    print(f"  部分匹配 → Rel: {relevance:.2f}, P: {precision:.2f}, R: {recall:.2f}")

    # 測試案例 3: Persona 一致性
    results = [
        {"advisor": "陳俊宏"},
        {"advisor": "陳俊宏"},
        {"advisor": "王大明"},  # 衝突
    ]
    persona_consistency = calculate_persona_consistency(results, "advisor", "陳俊宏")
    conflict_rate = calculate_conflict_rate(persona_consistency)
    print(f"  Persona 一致性 → {persona_consistency:.2f}, 衝突率 → {conflict_rate:.2f}")

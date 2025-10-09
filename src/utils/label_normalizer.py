"""標籤收斂工具：將 LLM 產生的標籤限制在可控的語意集合"""
from __future__ import annotations

from typing import Iterable, List, Optional

# 核心標籤集合（人員 15 類、事件 20 類）
ALLOWED_PERSON_LABELS = [
    "資深理專",
    "基金推薦專家",
    "風險敏感型投資人",
    "保守型投資人",
    "高資產客戶",
    "服務回饋",
    "中年投資人",
    "年輕投資人",
    "退休規劃需求",
    "潛在投資者",
    "積極投資者",
    "關注投資績效",
    "外匯投資興趣",
    "市場分析師",
    "其他客戶特徵",
]

ALLOWED_EVENT_LABELS = [
    "產品推薦",
    "投資建議",
    "資產配置建議",
    "投資策略",
    "投資決策",
    "投資意向",
    "風險揭露",
    "風險評估",
    "客戶滿意度",
    "客戶關懷",
    "市場波動關注",
    "市場趨勢詢問",
    "投資機會",
    "投資風險評估",
    "財務規劃需求",
    "退休規劃諮詢",
    "資金流動管理",
    "資金配置",
    "利率關注",
    "合規要求",
    "其他事件",
]


def _deduplicate(labels: Iterable[Optional[str]]) -> List[str]:
    seen = set()
    result: List[str] = []
    for label in labels:
        if not label:
            continue
        if label not in seen:
            seen.add(label)
            result.append(label)
    return result


PERSON_EXACT_MAP = {
    "專業理財顧問": "資深理專",
    "投資顧問": "資深理專",
    "投資建議提供者": "資深理專",
    "投資建議專家": "資深理專",
    "專業建議提供者": "資深理專",
    "客戶需求分析": "資深理專",
    "客戶關係管理": "資深理專",
    "客戶關係管理專家": "資深理專",
    "金融產品推介": "資深理專",
    "產品推介者": "資深理專",
    "新產品推薦": "資深理專",
    "產品推薦專家": "基金推薦專家",
    "基金推薦專家": "基金推薦專家",
    "債券投資專家": "基金推薦專家",
    "結構型商品專家": "基金推薦專家",
    "市場分析師": "市場分析師",
    "服務滿意度反饋": "服務回饋",
    "服務質量肯定": "服務回饋",
    "對服務質量敏感": "服務回饋",
}

PERSON_SUBSTRING_RULES = [
    ("資深理專", ["理專", "顧問", "專業", "建議"]),
    ("基金推薦專家", ["基金", "商品"]),
    ("外匯投資興趣", ["外匯", "外幣"]),
    ("高資產客戶", ["高資產", "高淨值"]),
    ("保守型投資人", ["保守", "穩健"]),
    ("風險敏感型投資人", ["風險", "擔心", "顧慮"]),
    ("退休規劃需求", ["退休"]),
    ("潛在投資者", ["潛在", "首次"]),
    ("積極投資者", ["積極", "加碼"]),
    ("年輕投資人", ["年輕"]),
    ("中年投資人", ["中年"]),
    ("服務回饋", ["服務", "體驗"]),
    ("關注投資績效", ["績效", "回報", "表現"]),
]

EVENT_EXACT_MAP = {
    "客戶滿意": "客戶滿意度",
    "客戶滿意度提升": "客戶滿意度",
    "服務質量反饋": "客戶滿意度",
    "服務質量評價": "客戶滿意度",
    "服務品質評價": "客戶滿意度",
    "服務質量": "客戶滿意度",
    "良好服務體驗": "客戶滿意度",
    "專業服務認可": "客戶滿意度",
    "服務評價": "客戶滿意度",
    "客戶滿意度調查": "客戶滿意度",
    "客戶不滿": "客戶關懷",
    "溝通不足": "客戶關懷",
    "投訴處理": "客戶關懷",
    "風險提示": "風險揭露",
    "風險評估需求": "風險評估",
    "風險管理": "風險評估",
    "市場詢問": "市場趨勢詢問",
    "市場表現分析": "市場趨勢詢問",
    "市場利率關注": "利率關注",
    "市場波動關注": "市場波動關注",
    "收益潛力分析": "投資機會",
    "個性化投資建議": "投資建議",
    "資金投入": "資金配置",
    "資金配置行動": "資金配置",
    "投資意向確認": "投資意向",
    "投資調整": "投資策略",
    "投資行動": "投資決策",
    "投資成本揭露": "風險揭露",
    "投資成本考量": "投資風險評估",
}

EVENT_SUBSTRING_RULES = [
    ("風險評估", ["風險評估", "風險分析", "風險測試", "風險管理"]),
    ("風險揭露", ["風險揭露", "風險提示", "風險告知"]),
    ("客戶關懷", ["抱怨", "投訴", "不滿", "溝通"]),
    ("客戶滿意度", ["滿意", "服務", "體驗", "肯定", "認可"]),
    ("產品推薦", ["產品", "推薦", "介紹"]),
    ("投資建議", ["建議"]),
    ("資產配置建議", ["資產配置", "資金配置"]),
    ("投資策略", ["策略", "調整"]),
    ("投資決策", ["決策", "行動"]),
    ("投資意向", ["意向"]),
    ("投資機會", ["機會", "收益"]),
    ("投資風險評估", ["風險評估"]),
    ("市場波動關注", ["市場波動"]),
    ("市場趨勢詢問", ["市場趨勢", "市場詢問", "市場表現"]),
    ("財務規劃需求", ["財務", "規劃", "理財需求"]),
    ("退休規劃諮詢", ["退休"]),
    ("利率關注", ["利率"]),
    ("資金流動管理", ["資金流", "流動"]),
    ("資金配置", ["資金配置"]),
    ("合規要求", ["合規"]),
]


def _normalize_label(label: str) -> str:
    return label.strip().replace("　", " ")


def _map_label(
    label: str,
    exact_map: dict,
    substring_rules: List[tuple[str, List[str]]],
    default_label: Optional[str],
) -> Optional[str]:
    if not label:
        return None
    label = _normalize_label(label)
    if not label:
        return None
    if label in exact_map:
        return exact_map[label]
    for canonical, keywords in substring_rules:
        if any(keyword in label for keyword in keywords):
            return canonical
    return default_label


def normalize_person_labels(labels: Iterable[str]) -> List[str]:
    normalized = _deduplicate(
        _map_label(label, PERSON_EXACT_MAP, PERSON_SUBSTRING_RULES, default_label="其他客戶特徵")
        for label in labels
    )
    filtered = [label for label in normalized if label in ALLOWED_PERSON_LABELS]
    return filtered or ["其他客戶特徵"]


def normalize_event_labels(labels: Iterable[str]) -> List[str]:
    normalized = _deduplicate(
        _map_label(label, EVENT_EXACT_MAP, EVENT_SUBSTRING_RULES, default_label="其他事件")
        for label in labels
    )
    filtered = [label for label in normalized if label in ALLOWED_EVENT_LABELS]
    return filtered or ["其他事件"]


def normalize_labels(base_label: str, labels: Iterable[str]) -> List[str]:
    """根據節點主標籤選擇適用的標籤收斂策略"""
    if base_label == "Person":
        return normalize_person_labels(labels)
    if base_label == "Event":
        return normalize_event_labels(labels)
    return _deduplicate((_normalize_label(label) for label in labels))

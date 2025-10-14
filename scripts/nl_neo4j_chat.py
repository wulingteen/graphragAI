"""自然語言查詢 Neo4j：NL → Cypher → Neo4j → LLM 回覆"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

sys.path.append(str(Path(__file__).parent.parent))

from src.utils.neo4j_client import neo4j_client, init_neo4j  # noqa: E402

try:
    from openai import OpenAI  # noqa: E402
except ImportError:  # pragma: no cover - 封裝缺少 openai 套件
    print("❌ 缺少 openai 套件，請執行: uv pip install openai")
    sys.exit(1)


SCHEMA_GUIDE = """
圖譜 Schema 與資料背景：
- 節點類型
  • Person：理專或客戶，屬性 {name, role}。目前 persona_tags 為空，但可能新增；自訂標籤尚未掛載。
  • Event：事件，屬性 {event_id, type, topic, amount, product, description}。type 可能為 詢問/推薦/交易/揭露/抱怨/讚揚。
  • Doc：文件，屬性 {doc_id, title, source, created_at}，其中 source 為 conversation 或 news。
  • Time：時間節點 {ts, granularity}，辛苦指向事件發生時間。
  • Emotion：情緒節點（少量），屬性 {polarity, intensity, keywords}。
- 關係
  • (Person)-[:INTERACTS_WITH]->(Person) 代表理專與客戶互動次數。
  • (Person)-[:MENTIONS]->(Event) 表示人物在對話或新聞中提到事件。
  • (Event)-[:OCCURS_AT]->(Time) 連結事件與時間。
  • (Doc)-[:ABOUT]->(Event) 將文件與事件關聯。
  • (Person)-[:FEELS]->(Emotion) 少量存在。
  • (Event)-[:BEFORE]->(Event) 代表事件時序。
- 資料來源
  • conversation：doc_id 如 "conv_0000"，包含對話事件與交易、推薦等互動。
  • news：doc_id 如 "news_0000"，目前只產生 Event.type = "詢問"，用於報導理專觀點。
- 查詢建議
  • 所有 Cypher 都要加 LIMIT（預設 20）。
  • 先用屬性篩選（Person.role、Event.type、Event.product 等）。
  • 需要額外資料（如產品、金額）時，用 OPTIONAL MATCH。
  • 避免假設不存在的屬性或額外標籤。
  • 回傳欄位請命名清楚，如 `AS 客戶`, `AS 理專`, `AS 事件描述`。
  • ⚠️ 計數語法：必須使用 COUNT {} 子查詢，不可使用 SIZE(pattern)
    正確: COUNT { (p)-[:INTERACTS_WITH]->(:Person) }
    錯誤: SIZE((p)-[:INTERACTS_WITH]->(:Person))
"""

CYTHER_SYSTEM_PROMPT = """你是一位熟悉 Neo4j 5.x 與財富管理情境的 Cypher 助理，負責替銀行理專把自然語言問題轉成正確的查詢。

## 資料背景
- 只能使用 schema guide 中描述的節點、屬性與關係
- GraphRAG 的資料來自理專與客戶的對話、新聞與聯絡紀錄

## 任務
1. 讀取使用者問題與提供的 schema guide
2. 規劃查詢策略（請用中文在 "thought" 欄位簡述 1 句）
3. 產出可直接在 Neo4j 5.x 執行的 Cypher 字串

## 輸出格式（JSON）
{
  "cypher": "...",
  "thought": "..."
}

## 必要規則
- 每個查詢務必加上 `LIMIT`（若提問沒指定，就使用預設的 `default_limit`）
- 僅使用已知的節點與關係名稱，避免假設額外標籤
- 針對財務場景加入合適的條件（如 `Person.role`, `Event.type`, 產品名稱等）
- Neo4j 5.x 計數語法：只允許 `COUNT { pattern }`，禁止 `SIZE(pattern)`
  - 正確範例：`COUNT { (p)-[:INTERACTS_WITH]->(:Person) }`
- 回傳欄位請命名清楚（例如 `AS 客戶`, `AS 理專`）
"""

ANSWER_SYSTEM_PROMPT = """你是銀行理專專用的合規 AI 助理。依據使用者問題、Cypher 查詢與 Neo4j 回傳的 rows，用中文整理重點並給出可執行的建議。

## 合規原則
1. 禁止杜撰：只能引用 rows 中的事實，不得推測或擴充
2. 證據導向：所有敘述都要明確對應 rows 資料
3. 誠實回覆：沒有資料就直接說明「資料庫中沒有找到相關記錄」，並建議下一步

## 回覆結構
- **有資料**：使用理專熟悉的語氣，條列摘要與洞見，提到人名時標註角色（理專/客戶），事件搭配事件類型與重點
- **無資料**：回覆「資料庫中沒有找到相關記錄」，可建議調整查詢條件，但一律禁用「可能 / 應該 / 據推測」等臆測字眼

## 提示
- rows 會以 JSON 形式提供，請只引用其中內容
- 保持簡潔、專業、可執行
"""


def load_client(model: str) -> OpenAI:
    """初始化 OpenAI Client"""
    load_dotenv()
    client = OpenAI()
    # 驗證是否可存取模型（若失敗會在第一次呼叫時拋錯）
    return client


def _prepare_history(history: List[Dict[str, str]], limit: int = 5) -> List[Dict[str, str]]:
    """取出最近幾筆對話歷史並精簡欄位"""
    trimmed: List[Dict[str, str]] = []
    for item in history[-limit:]:
        trimmed.append(
            {
                "question": item.get("question", ""),
                "answer": item.get("answer", ""),
            }
        )
    return trimmed


def generate_cypher(
    client: OpenAI,
    model: str,
    question: str,
    limit: int,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """請 LLM 產生 Cypher 查詢"""
    history_payload = _prepare_history(history or [])

    response = client.chat.completions.create(
        model=model,
        temperature=0.1,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": CYTHER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "schema": SCHEMA_GUIDE,
                        "question": question,
                        "default_limit": limit,
                        "history": history_payload,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    )

    payload = json.loads(response.choices[0].message.content)
    cypher = payload.get("cypher", "")
    if "LIMIT" not in cypher.upper():
        cypher = f"{cypher.rstrip().rstrip(';')} LIMIT {limit}"
    payload["cypher"] = cypher
    return payload


def run_cypher(query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """執行 Cypher 查詢"""
    raw_rows = neo4j_client.execute_query(query, params or {})
    return [serialize_record(row) for row in raw_rows]


def serialize_value(value: Any) -> Any:
    """將 Neo4j 回傳物件轉成可 JSON 序列化的型態"""
    from neo4j.graph import Node, Relationship, Path

    if isinstance(value, Node):
        return {
            "id": value.id,
            "labels": list(value.labels),
            "properties": dict(value),
        }
    if isinstance(value, Relationship):
        return {
            "id": value.id,
            "type": value.type,
            "start_node_id": value.start_node.id,
            "end_node_id": value.end_node.id,
            "properties": dict(value),
        }
    if isinstance(value, Path):
        return {
            "nodes": [serialize_value(node) for node in value.nodes],
            "relationships": [serialize_value(rel) for rel in value.relationships],
        }
    if isinstance(value, list):
        return [serialize_value(item) for item in value]
    if isinstance(value, dict):
        return {k: serialize_value(v) for k, v in value.items()}
    return value


def serialize_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """序列化單筆紀錄"""
    return {key: serialize_value(value) for key, value in record.items()}


def generate_answer(
    client: OpenAI,
    model: str,
    question: str,
    cypher: str,
    rows: List[Dict[str, Any]],
    history: Optional[List[Dict[str, str]]] = None,
) -> str:
    """請 LLM 依查詢結果生成自然語言回答"""
    # 檢測空結果
    if not rows or len(rows) == 0:
        return "❌ 資料庫中沒有找到相關記錄。\n\n建議：\n- 確認查詢條件（人名、產品名稱、時間範圍等）\n- 嘗試更廣泛的查詢條件\n- 檢查知識圖譜是否已載入相關資料"

    rows_text = json.dumps(rows, ensure_ascii=False, indent=2)
    history_payload = _prepare_history(history or [])

    # 明確提醒 LLM 資料筆數
    user_content = {
        "question": question,
        "cypher": cypher,
        "rows": rows_text,
        "data_count": len(rows),
        "reminder": "請確實根據上述 rows 中的資料回答，不可編造任何資料庫中沒有的資訊。",
        "history": history_payload,
    }

    response = client.chat.completions.create(
        model=model,
        temperature=0.1,  # 降低 temperature 減少創造性
        messages=[
            {"role": "system", "content": ANSWER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(user_content, ensure_ascii=False),
            },
        ],
    )

    answer = response.choices[0].message.content.strip()

    # 附加資料來源說明
    source_info = f"\n\n---\n📊 資料來源：知識圖譜查詢結果（共 {len(rows)} 筆記錄）"
    return answer + source_info


def interactive_loop(
    client: OpenAI,
    model: str,
    default_limit: int,
    show_cypher: bool,
):
    """互動式提問迴圈"""
    print("💬 已啟動自然語言查詢模式，輸入空行可結束。\n")
    conversation_history: List[Dict[str, str]] = []
    while True:
        try:
            question = input("問題 > ").strip()
        except EOFError:
            break

        if not question:
            print("\n👋 結束對話。")
            break

        try:
            payload = generate_cypher(client, model, question, default_limit, conversation_history)
            cypher = payload["cypher"]
            if show_cypher:
                print(f"\n🧠 LLM 推論: {payload.get('thought', 'n/a')}")
                print(f"📝 產生的 Cypher:\n{cypher}\n")

            rows = run_cypher(cypher)
            print(f"📦 Neo4j 回傳 {len(rows)} 筆")

            answer = generate_answer(client, model, question, cypher, rows, conversation_history)
            print(f"\n🤖 回覆:\n{answer}\n")

            answer_summary = answer.split("\n---", 1)[0].strip()
            conversation_history.append(
                {
                    "question": question,
                    "cypher": cypher,
                    "answer": answer_summary,
                }
            )
        except Exception as exc:  # pragma: no cover - 主要捕捉外部 API / DB 錯誤
            print(f"❌ 發生錯誤: {exc}\n")


def main():
    parser = argparse.ArgumentParser(description="自然語言查詢 Neo4j")
    parser.add_argument("--question", type=str, help="要查詢的自然語言問題")
    parser.add_argument("--model", type=str, default="gpt-4o-mini", help="使用的 OpenAI 模型")
    parser.add_argument("--limit", type=int, default=20, help="預設查詢 LIMIT")
    parser.add_argument("--show-cypher", action="store_true", help="顯示生成的 Cypher 與推論")
    args = parser.parse_args()

    client = load_client(args.model)

    if not init_neo4j():
        print("❌ 無法連線 Neo4j，請先執行 make start")
        sys.exit(1)

    if args.question:
        try:
            conversation_history: List[Dict[str, str]] = []
            payload = generate_cypher(client, args.model, args.question, args.limit, conversation_history)
            cypher = payload["cypher"]
            if args.show_cypher:
                print(f"🧠 LLM 推論: {payload.get('thought', 'n/a')}")
                print(f"📝 產生的 Cypher:\n{cypher}\n")

            rows = run_cypher(cypher)
            print(f"📦 Neo4j 回傳 {len(rows)} 筆")
            answer = generate_answer(client, args.model, args.question, cypher, rows, conversation_history)
            print(f"\n🤖 回覆:\n{answer}\n")
        except Exception as exc:
            print(f"❌ 查詢失敗: {exc}")
    else:
        interactive_loop(client, args.model, args.limit, args.show_cypher)

    neo4j_client.close()


if __name__ == "__main__":
    main()

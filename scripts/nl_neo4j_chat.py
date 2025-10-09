"""自然語言查詢 Neo4j：NL → Cypher → Neo4j → LLM 回覆"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
import re
from typing import Optional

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

CYTHER_SYSTEM_PROMPT = """你是一位熟悉 Neo4j 5.x 與財富管理業務的 Cypher 專家助理。使用者是銀行理專，想根據圖譜內容了解客戶互動、產品推薦、風險揭露等資訊。
請將理專的自然語言提問轉換成可以在下列圖譜上執行的 Cypher 查詢。
務必：
- 完整閱讀 schema 說明，僅使用其中提到的節點/屬性/標籤
- 提供 JSON 輸出，包含：
  - "cypher": 查詢字串
  - "thought": 你簡短的思考（中文）
- 每個查詢都要帶 LIMIT（若使用者沒指定就用預設值）
- 針對財務情境選擇合適的條件，例如 Person.role、Event.type 或產品名稱
- ⚠️ Neo4j 5.x 語法規則：
  - 計數必須用 COUNT {} 子查詢，例如: COUNT { (p)-[:REL]->(:Node) }
  - 絕對不可使用 SIZE(pattern)，這會導致語法錯誤
  - 範例正確寫法: MATCH (p:Person) RETURN p.name, COUNT { (p)-[:INTERACTS_WITH]->(:Person) } AS count
"""

ANSWER_SYSTEM_PROMPT = """你是一位支援銀行理專的 AI 助理。請根據使用者問題、Cypher 查詢與 Neo4j 回傳的資料，用中文總結重點並提供實務洞察。

⚠️ 嚴格遵守以下合規規則：
1. **禁止杜撰**：只能根據 Neo4j 回傳的實際資料回答，絕對不可編造、推測或補充資料庫中沒有的資訊
2. **證據導向**：每個陳述都必須有明確的資料來源支持
3. **誠實回應**：若查詢結果為空（rows 為空陣列或無相關資料），必須明確表示「資料庫中沒有相關記錄」，不可猜測或推論

回覆格式：
- **有資料時**：用理專聽得懂的語氣，著重客戶需求、產品建議、風險提醒等面向
  - 提及人物時附上角色（理專或客戶）
  - 事件說明包含事件類型
  - 若有多筆資料，條列重點讓理專快速掌握

- **無資料時**：直接回答「資料庫中沒有找到相關記錄」或「目前知識圖譜中沒有這方面的資訊」
  - 可建議調整查詢條件或時間範圍
  - 不可說「可能」、「應該」、「據推測」等臆測性詞彙

範例（無資料）：
問：「張三最近推薦了什麼產品？」
答：「資料庫中沒有找到名為『張三』的理專記錄。請確認姓名是否正確，或嘗試查詢其他理專。」

範例（有資料）：
問：「陳俊宏最近推薦了什麼？」
答：「根據記錄，理專陳俊宏最近推薦了以下產品：
1. 外幣基金（2025-07-12）
2. 債券型基金（2025-07-08）
建議關注客戶風險承受度與投資目標的匹配性。」
"""


def load_client(model: str) -> OpenAI:
    """初始化 OpenAI Client"""
    load_dotenv()
    client = OpenAI()
    # 驗證是否可存取模型（若失敗會在第一次呼叫時拋錯）
    return client


def generate_cypher(
    client: OpenAI,
    model: str,
    question: str,
    limit: int,
) -> Dict[str, Any]:
    """請 LLM 產生 Cypher 查詢"""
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
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    )

    payload = json.loads(response.choices[0].message.content)
    action = payload.get("action")
    cypher = payload.get("cypher", "")

    # Heuristic classifier: decide if question is data-oriented
    def is_data_question(q: str) -> bool:
        q = q.strip()
        patterns = [
            r"(幾個|幾位|多少|數量|總數)",
            r"(列出|有哪些|清單|全部|清單|名單)",
            r"(請查|查詢|查資料庫|資料庫|Neo4j|圖譜|節點|關係)",
            r"(最近|最新|近期)",
        ]
        targets = [r"客戶", r"理專", r"事件", r"新聞", r"Doc|Event|Person", r"Time|時間"]
        return any(re.search(p, q) for p in patterns) and any(re.search(t, q) for t in targets)

    # Fallback template generators
    def guess_list_cypher(q: str) -> Optional[str]:
        q = q.strip()
        if re.search(r"理專", q) and re.search(r"(有哪些|列出|清單|全部)", q):
            return "MATCH (p:Person {role: '理專'}) RETURN p.name AS 理專 ORDER BY 理專 LIMIT 100"
        if re.search(r"客戶", q) and re.search(r"(有哪些|列出|清單|全部)", q):
            return "MATCH (p:Person {role: '客戶'}) RETURN p.name AS 客戶 ORDER BY 客戶 LIMIT 100"
        if re.search(r"新聞|news", q) and re.search(r"(有哪些|列出|清單|全部|最近|最新)", q):
            return "MATCH (d:Doc {source: 'news'}) RETURN d.doc_id AS doc_id, d.title AS 標題 ORDER BY doc_id DESC LIMIT 20"
        # 抱怨/不爽的客戶
        if re.search(r"(不爽|不滿|抱怨|客訴)", q) and re.search(r"客戶", q):
            return (
                "MATCH (c:Person {role: '客戶'})-[:MENTIONS]->(e:Event {type:'抱怨'}) "
                "RETURN DISTINCT c.name AS 客戶, count(e) AS 次數 ORDER BY 次數 DESC LIMIT 20"
            )
        # 事件類型列出
        types = ["詢問", "推薦", "交易", "揭露", "抱怨", "讚揚"]
        for t in types:
            if t in q and re.search(r"(有哪些|列出|清單|全部|最近|最新)", q):
                return (
                    f"MATCH (e:Event {{type:'{t}'}}) RETURN e.event_id AS 事件, e.description AS 描述 ORDER BY 事件 DESC LIMIT 20"
                )
        return None

    def guess_count_cypher(q: str) -> Optional[str]:
        q = q.strip()
        if re.search(r"客戶", q) and re.search(r"(幾個|幾位|多少|數量|總數)", q):
            return "MATCH (p:Person {role: '客戶'}) RETURN count(p) AS 客戶數"
        if re.search(r"理專", q) and re.search(r"(幾個|幾位|多少|數量|總數)", q):
            return "MATCH (p:Person {role: '理專'}) RETURN count(p) AS 理專數"
        if re.search(r"新聞|news", q) and re.search(r"(幾則|幾個|多少|數量|總數)", q):
            return "MATCH (d:Doc {source: 'news'}) RETURN count(d) AS 新聞數"
        if re.search(r"事件", q) and re.search(r"(幾個|多少|數量|總數)", q):
            return "MATCH (e:Event) RETURN count(e) AS 事件數"
        if re.search(r"節點", q) and re.search(r"(幾個|多少|數量|總數)", q):
            return "MATCH (n) RETURN count(n) AS 節點數"
        if re.search(r"關係", q) and re.search(r"(幾個|多少|數量|總數)", q):
            return "MATCH ()-[r]->() RETURN count(r) AS 關係數"
        # 綜合總覽
        if re.search(r"請查|查資料庫|資料庫|圖譜|Neo4j", q):
            return (
                "CALL { MATCH (p:Person {role:'客戶'}) RETURN count(p) AS 客戶數 } "
                "CALL { MATCH (p:Person {role:'理專'}) RETURN count(p) AS 理專數 } "
                "CALL { MATCH (e:Event) RETURN count(e) AS 事件數 } "
                "CALL { MATCH (d:Doc {source:'news'}) RETURN count(d) AS 新聞數 } "
                "RETURN 客戶數, 理專數, 事件數, 新聞數"
            )
        return None

    # Normalize action
    if (not action) and (not cypher):
        action = "explain"

    # If LLM chose explain but this looks like a data question, synthesize a safe fallback Cypher
    if (action != "cypher" or not cypher) and is_data_question(question):
        fallback = guess_list_cypher(question) or guess_count_cypher(question)
        if fallback:
            cypher = fallback
            action = "cypher"

    # Finalize payload
    if action == "cypher" and cypher:
        if "LIMIT" not in cypher.upper():
            cypher = f"{cypher.rstrip().rstrip(';')} LIMIT {limit}"
        payload["cypher"] = cypher
        payload["action"] = "cypher"
    else:
        payload["action"] = "explain"
        payload["cypher"] = ""
    return payload


def run_cypher(query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """執行 Cypher 查詢"""
    return neo4j_client.execute_query(query, params or {})


def generate_answer(
    client: OpenAI,
    model: str,
    question: str,
    cypher: str,
    rows: List[Dict[str, Any]],
) -> str:
    """請 LLM 依查詢結果生成自然語言回答"""
    # 檢測空結果
    if not rows or len(rows) == 0:
        return "❌ 資料庫中沒有找到相關記錄。\n\n建議：\n- 確認查詢條件（人名、產品名稱、時間範圍等）\n- 嘗試更廣泛的查詢條件\n- 檢查知識圖譜是否已載入相關資料"

    rows_text = json.dumps(rows, ensure_ascii=False, indent=2)

    # 明確提醒 LLM 資料筆數
    user_content = {
        "question": question,
        "cypher": cypher,
        "rows": rows_text,
        "data_count": len(rows),
        "reminder": "請確實根據上述 rows 中的資料回答，不可編造任何資料庫中沒有的資訊。"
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
    while True:
        try:
            question = input("問題 > ").strip()
        except EOFError:
            break

        if not question:
            print("\n👋 結束對話。")
            break

        try:
            payload = generate_cypher(client, model, question, default_limit)
            action = payload.get("action", "cypher" if payload.get("cypher") else "explain")

            if action == "explain":
                if show_cypher:
                    print(f"\n🧠 LLM 推論: {payload.get('thought', 'n/a')}")
                    print("📝 本問題屬概念性解說，略過 Cypher 與 DB 查詢\n")
                # 概念解說：直接用 LLM 說明，不查資料庫
                response = client.chat.completions.create(
                    model=model,
                    temperature=0.2,
                    messages=[
                        {"role": "system", "content": "你是資深 GraphRAG 顧問，面向銀行理專做概念解說。請勿引用資料庫。"},
                        {"role": "user", "content": question},
                    ],
                )
                answer = response.choices[0].message.content.strip()
                print(f"\n🤖 回覆:\n{answer}\n")
                continue

            cypher = payload.get("cypher", "")
            if show_cypher:
                print(f"\n🧠 LLM 推論: {payload.get('thought', 'n/a')}")
                print(f"📝 產生的 Cypher:\n{cypher}\n")

            rows = run_cypher(cypher)
            print(f"📦 Neo4j 回傳 {len(rows)} 筆")

            answer = generate_answer(client, model, question, cypher, rows)
            print(f"\n🤖 回覆:\n{answer}\n")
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
            payload = generate_cypher(client, args.model, args.question, args.limit)
            action = payload.get("action", "cypher" if payload.get("cypher") else "explain")
            if action == "explain":
                if args.show_cypher:
                    print(f"🧠 LLM 推論: {payload.get('thought', 'n/a')}")
                    print("📝 本問題屬概念性解說，略過 Cypher 與 DB 查詢\n")
                response = client.chat.completions.create(
                    model=args.model,
                    temperature=0.2,
                    messages=[
                        {"role": "system", "content": "你是資深 GraphRAG 顧問，面向銀行理專做概念解說。請勿引用資料庫。"},
                        {"role": "user", "content": args.question},
                    ],
                )
                print(f"\n🤖 回覆:\n{response.choices[0].message.content.strip()}\n")
            else:
                cypher = payload.get("cypher", "")
                if args.show_cypher:
                    print(f"🧠 LLM 推論: {payload.get('thought', 'n/a')}")
                    print(f"📝 產生的 Cypher:\n{cypher}\n")
                rows = run_cypher(cypher)
                print(f"📦 Neo4j 回傳 {len(rows)} 筆")
                answer = generate_answer(client, args.model, args.question, cypher, rows)
                print(f"\n🤖 回覆:\n{answer}\n")
        except Exception as exc:
            print(f"❌ 查詢失敗: {exc}")
    else:
        interactive_loop(client, args.model, args.limit, args.show_cypher)

    neo4j_client.close()


if __name__ == "__main__":
    main()

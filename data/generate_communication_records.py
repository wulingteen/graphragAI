"""生成通訊記錄（電話錄音、Email）含情緒分析"""
import argparse
import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Tuple, Optional


class CommunicationRecordGenerator:
    """通訊記錄生成器"""

    def __init__(self, output_dir: Path = Path("data/raw")):
        self.output_dir = output_dir
        self.output_dir.mkdir(exist_ok=True, parents=True)

        # 台灣理專常見姓名
        self.advisor_names = ["林佳穎", "陳俊宏", "王雅婷", "張志明", "李淑芬"]
        self.client_names = [
            "劉先生", "陳太太", "王董", "李小姐", "張經理",
            "黃先生", "吳太太", "周小姐", "鄭先生", "謝太太",
        ]

        # 電話通話模板
        self.phone_templates = {
            "正向": [
                {
                    "subject": "定期追蹤客戶投資狀況",
                    "summary": "{advisor}致電{client}，詢問近期基金投資狀況。客戶表示很滿意目前的報酬率，感謝理專的專業建議。理專提醒客戶關注市場波動，並建議持續定期定額投資。",
                    "key_points": ["客戶滿意目前報酬", "理專提供市場分析", "建議持續定期定額"],
                    "action_items": ["下月初再次追蹤", "寄送最新市場報告"],
                    "sentiment_score": 0.7,
                },
                {
                    "subject": "新產品介紹",
                    "summary": "{advisor}向{client}介紹新推出的ESG永續基金。客戶對綠色投資理念非常認同，詢問詳細的投資標的和歷史績效。理專說明該基金的投資策略，客戶表示會認真考慮。",
                    "key_points": ["介紹ESG基金", "客戶認同理念", "說明投資策略"],
                    "action_items": ["寄送基金DM", "安排下週面談"],
                    "sentiment_score": 0.8,
                },
            ],
            "中性": [
                {
                    "subject": "帳戶餘額確認",
                    "summary": "{client}來電詢問帳戶餘額和最近一筆交易明細。{advisor}協助查詢並確認，客戶表示了解。理專同時提醒客戶下月有一筆定期定額將扣款。",
                    "key_points": ["查詢帳戶餘額", "確認交易明細", "提醒扣款"],
                    "action_items": ["確認扣款帳戶餘額充足"],
                    "sentiment_score": 0.1,
                },
                {
                    "subject": "文件補件通知",
                    "summary": "{advisor}致電{client}，通知風險評估問卷即將到期，需要重新填寫。客戶詢問是否可以線上填寫，理專說明可透過網銀完成，並提供操作步驟。",
                    "key_points": ["風險評估到期", "說明線上操作", "提供流程指引"],
                    "action_items": ["追蹤客戶是否完成填寫"],
                    "sentiment_score": 0.0,
                },
            ],
            "負向": [
                {
                    "subject": "客戶投訴處理",
                    "summary": "{client}來電表示不滿，投資的基金近期虧損超過10%。客戶語氣激動，質疑當初的投資建議。{advisor}耐心解釋市場波動原因，強調已事先告知風險，並提供後續因應策略。",
                    "key_points": ["基金虧損10%", "客戶情緒激動", "解釋市場原因", "提供因應策略"],
                    "action_items": ["安排面談討論", "提交主管審核", "追蹤客戶情緒"],
                    "sentiment_score": -0.7,
                },
                {
                    "subject": "服務效率抱怨",
                    "summary": "{client}致電抱怨上週申請的贖回至今未完成。客戶表示已經等了5個工作天，語氣不悅。{advisor}立即查詢系統，發現是後台作業延遲，向客戶道歉並承諾今日完成。",
                    "key_points": ["贖回延遲", "客戶不滿", "查明原因", "承諾改善"],
                    "action_items": ["加速處理贖回", "回報處理結果", "檢討作業流程"],
                    "sentiment_score": -0.5,
                },
            ],
        }

        # Email 模板
        self.email_templates = {
            "正向": [
                {
                    "subject": "感謝您的專業服務",
                    "summary": "{client}寄送Email感謝{advisor}過去一年的專業服務。信中提到在理專的建議下，投資組合表現穩健，達成了預期目標。客戶也推薦了一位朋友給理專服務。",
                    "key_points": ["感謝專業服務", "投資達標", "推薦新客戶"],
                    "action_items": ["回覆感謝信", "聯繫推薦客戶"],
                    "sentiment_score": 0.9,
                },
                {
                    "subject": "投資心得分享",
                    "summary": "{client}透過Email分享最近參加投資講座的心得，並詢問{advisor}對某檔科技股的看法。客戶對理專之前的建議表示認同，想進一步了解科技產業趨勢。",
                    "key_points": ["分享講座心得", "詢問科技股", "肯定理專建議"],
                    "action_items": ["提供科技股分析", "安排產業研討會"],
                    "sentiment_score": 0.6,
                },
            ],
            "中性": [
                {
                    "subject": "月度對帳單確認",
                    "summary": "{client}收到月度對帳單後，來信詢問幾筆交易的詳細資訊。{advisor}逐一說明各筆交易的日期、金額和手續費，客戶表示理解。",
                    "key_points": ["對帳單查詢", "交易明細確認", "手續費說明"],
                    "action_items": ["無"],
                    "sentiment_score": 0.0,
                },
                {
                    "subject": "聯絡資訊更新",
                    "summary": "{client}來信告知手機號碼和地址已更新，請{advisor}協助變更資料庫中的聯絡資訊。理專確認收到後，已完成資料更新。",
                    "key_points": ["聯絡資訊變更", "資料更新完成"],
                    "action_items": ["無"],
                    "sentiment_score": 0.1,
                },
            ],
            "負向": [
                {
                    "subject": "對於風險揭露不足的質疑",
                    "summary": "{client}寄送正式Email表達不滿，認為{advisor}在推薦結構型商品時，未充分說明下檔風險。客戶要求調閱當初的錄音檔，並考慮向金管會申訴。",
                    "key_points": ["質疑風險揭露", "要求調閱錄音", "考慮申訴"],
                    "action_items": ["調閱錄音檔", "通知法遵部門", "安排協調會議"],
                    "sentiment_score": -0.8,
                },
                {
                    "subject": "對手續費的異議",
                    "summary": "{client}來信質疑最近一筆交易的手續費過高，認為與當初說明的不符。客戶要求{advisor}提供詳細的費用計算方式和相關文件。語氣較為強硬。",
                    "key_points": ["手續費爭議", "要求詳細說明", "提供計算文件"],
                    "action_items": ["提供費用明細", "檢查當初說明", "必要時調整費用"],
                    "sentiment_score": -0.6,
                },
            ],
        }

        # 情緒標籤對應
        self.sentiment_labels = {
            "正向": "正向",
            "中性": "中性",
            "負向": "負向",
        }

    def _determine_sentiment(self, score: float) -> str:
        """根據情緒分數決定標籤"""
        if score >= 0.3:
            return "正向"
        elif score <= -0.3:
            return "負向"
        else:
            return "中性"

    def generate_phone_record(self, comm_id: int, client_names: List[str] = None) -> Dict:
        """生成電話通話記錄"""
        advisor = random.choice(self.advisor_names)
        client = random.choice(client_names if client_names else self.client_names)

        # 隨機選擇情緒類別
        sentiment_type = random.choice(["正向", "正向", "中性", "負向"])  # 正向機率較高
        template = random.choice(self.phone_templates[sentiment_type])

        # 隨機決定通話方向
        direction = random.choice(["來電", "去電"])
        duration = random.randint(180, 1200)  # 3-20分鐘

        timestamp = datetime.now() - timedelta(days=random.randint(1, 90))

        return {
            "comm_id": f"phone_{comm_id:04d}",
            "type": "電話",
            "direction": direction,
            "duration": duration,
            "subject": template["subject"],
            "summary": template["summary"].format(advisor=advisor, client=client),
            "sentiment_score": template["sentiment_score"],
            "sentiment_label": self.sentiment_labels[sentiment_type],
            "key_points": template["key_points"],
            "action_items": template["action_items"],
            "advisor": advisor,
            "client": client,
            "created_at": timestamp.isoformat(),
            "completed": random.choice([True, False]) if template["action_items"] != ["無"] else True,
        }

    def generate_email_record(self, comm_id: int, client_names: List[str] = None) -> Dict:
        """生成 Email 記錄"""
        advisor = random.choice(self.advisor_names)
        client = random.choice(client_names if client_names else self.client_names)

        # 隨機選擇情緒類別
        sentiment_type = random.choice(["正向", "中性", "中性", "負向"])  # 中性機率較高
        template = random.choice(self.email_templates[sentiment_type])

        # 隨機決定郵件方向
        direction = random.choice(["收件", "寄件"])

        timestamp = datetime.now() - timedelta(days=random.randint(1, 180))

        return {
            "comm_id": f"email_{comm_id:04d}",
            "type": "Email",
            "direction": direction,
            "duration": None,  # Email 沒有時長
            "subject": template["subject"],
            "summary": template["summary"].format(advisor=advisor, client=client),
            "sentiment_score": template["sentiment_score"],
            "sentiment_label": self.sentiment_labels[sentiment_type],
            "key_points": template["key_points"],
            "action_items": template["action_items"],
            "advisor": advisor,
            "client": client,
            "created_at": timestamp.isoformat(),
            "completed": random.choice([True, False]) if template["action_items"] != ["無"] else True,
        }

    def generate_dataset(
        self,
        n_phone: int = 30,
        n_email: int = 20,
        use_existing_clients: bool = True,
        client_names_override: Optional[List[str]] = None,
    ) -> Tuple[List[Dict], List[Dict]]:
        """生成完整通訊記錄資料集"""

        # 如果要使用現有客戶名單
        client_names = None
        if client_names_override:
            client_names = list({name for name in client_names_override if name})
            print(f"✓ 套用外部提供的 {len(client_names)} 位客戶名單")
        elif use_existing_clients:
            conversations_path = self.output_dir / "conversations.json"
            if conversations_path.exists():
                with open(conversations_path, "r", encoding="utf-8") as f:
                    conversations = json.load(f)
                client_names = list(set(conv["client"] for conv in conversations))
                print(f"✓ 使用現有 {len(client_names)} 位客戶")

        phone_records = [
            self.generate_phone_record(i, client_names) for i in range(n_phone)
        ]
        email_records = [
            self.generate_email_record(i, client_names) for i in range(n_email)
        ]

        # 合併並排序
        all_records = phone_records + email_records
        all_records.sort(key=lambda x: x["created_at"])

        # 儲存
        comm_path = self.output_dir / "communications.json"
        with open(comm_path, "w", encoding="utf-8") as f:
            json.dump(all_records, f, ensure_ascii=False, indent=2)

        print(f"✓ 已生成 {n_phone} 筆電話記錄")
        print(f"✓ 已生成 {n_email} 筆 Email 記錄")
        print(f"✓ 總計 {len(all_records)} 筆通訊記錄 -> {comm_path}")

        # 情緒統計
        sentiment_counts = {
            "正向": sum(1 for r in all_records if r["sentiment_label"] == "正向"),
            "中性": sum(1 for r in all_records if r["sentiment_label"] == "中性"),
            "負向": sum(1 for r in all_records if r["sentiment_label"] == "負向"),
        }
        print(f"📊 情緒分布: 正向 {sentiment_counts['正向']}, "
              f"中性 {sentiment_counts['中性']}, 負向 {sentiment_counts['負向']}")

        return phone_records, email_records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成通訊記錄（電話、Email）含情緒分析")
    parser.add_argument(
        "--phone",
        type=int,
        default=30,
        help="要生成的電話記錄筆數（預設 30）",
    )
    parser.add_argument(
        "--email",
        type=int,
        default=20,
        help="要生成的 Email 記錄筆數（預設 20）",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/raw"),
        help="輸出資料夾（預設 data/raw）",
    )
    parser.add_argument(
        "--use-existing-clients",
        action="store_true",
        default=True,
        help="使用現有 conversations.json 中的客戶名單",
    )

    args = parser.parse_args()

    generator = CommunicationRecordGenerator(output_dir=args.output_dir)
    generator.generate_dataset(
        n_phone=args.phone,
        n_email=args.email,
        use_existing_clients=args.use_existing_clients,
    )

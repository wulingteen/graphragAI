"""生成台灣理專語境合成對話資料"""
import argparse
import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict

sys.path.append(str(Path(__file__).parent))

from generate_communication_records import CommunicationRecordGenerator


class SyntheticDataGenerator:
    """合成資料生成器"""

    def __init__(self, output_dir: Path = Path("data/raw")):
        self.output_dir = output_dir
        self.output_dir.mkdir(exist_ok=True, parents=True)

        # 台灣理專常見姓名
        self.advisor_names = ["林佳穎", "陳俊宏", "王雅婷", "張志明", "李淑芬"]
        self.client_names = [
            "劉先生", "陳太太", "王董", "李小姐", "張經理",
            "黃先生", "吳太太", "周小姐", "鄭先生", "謝太太",
        ]

        # 金融產品
        self.products = [
            "高收益債券基金", "平衡型基金", "台股基金", "科技股基金",
            "美元定存", "結構型商品", "投資型保單", "ETF",
            "債券ETF", "黃金存摺", "外幣基金", "REITs基金"
        ]

        # 話題與情境
        self.topics = {
            "詢問": [
                "最近股市波動很大，有什麼穩健的投資建議嗎？",
                "我想了解一下高收益債券基金的風險",
                "定存利率好低，有沒有更好的理財方式？",
                "退休規劃應該怎麼做比較好？",
                "現在適合投資美元嗎？",
            ],
            "推薦": [
                "根據您的風險屬性，我建議配置30%在{product}",
                "目前{product}的表現不錯，符合您的需求",
                "考慮到您的年齡和目標，{product}會是較合適的選擇",
                "我們有一檔新的{product}，年化報酬約5-7%",
            ],
            "交易": [
                "那我先買個100萬試試看",
                "好，那就申購50萬的{product}",
                "這次想加碼200萬",
                "先贖回一半好了",
            ],
            "揭露": [
                "這個商品有匯率風險，需要特別注意",
                "依規定我必須告知您，這不是保本商品",
                "這檔基金的管理費是1.5%",
                "請注意，過去績效不代表未來表現",
            ],
            "抱怨": [
                "上次推薦的基金怎麼虧了這麼多？",
                "你們的服務效率有點慢耶",
                "為什麼沒提早告訴我要停扣？",
            ],
            "讚揚": [
                "謝謝你這麼細心解釋",
                "還好有你的建議，真的賺到了",
                "你們的服務真的很專業",
            ],
        }

        # 情緒關鍵字
        self.emotions = {
            "正向": ["滿意", "感謝", "不錯", "很好", "太棒了"],
            "中性": ["了解", "知道了", "好的", "可以"],
            "負向": ["擔心", "不滿", "失望", "虧損", "風險太高"],
        }

        self.locations = [
            {"branch": "台北信義分行", "region": "北區", "address": "台北市信義區松高路100號"},
            {"branch": "台北大安分行", "region": "北區", "address": "台北市大安區仁愛路四段200號"},
            {"branch": "桃園藝文分行", "region": "北區", "address": "桃園市桃園區中正路500號"},
            {"branch": "新竹光復分行", "region": "中區", "address": "新竹市光復路二段300號"},
            {"branch": "台中公益分行", "region": "中區", "address": "台中市西屯區公益路118號"},
            {"branch": "台中逢甲分行", "region": "中區", "address": "台中市西屯區文華路66號"},
            {"branch": "台南永康分行", "region": "南區", "address": "台南市永康區中正路200號"},
            {"branch": "高雄漢神分行", "region": "南區", "address": "高雄市前鎮區中山二路777號"},
            {"branch": "高雄美術館分行", "region": "南區", "address": "高雄市鼓山區青海路50號"},
            {"branch": "花蓮中正分行", "region": "東區", "address": "花蓮市中正路300號"},
        ]

        # 客戶畫像配置
        self.age_ranges = ["30-40", "40-50", "50-60", "60+"]
        self.risk_tolerances = ["保守型", "穩健型", "積極型"]
        self.investment_experiences = ["新手", "1-3年", "3年以上"]
        self.asset_ranges = ["<100萬", "100-500萬", "500-1000萬", "1000萬+"]
        self.investment_goals_pool = [
            "退休規劃", "子女教育", "財富增值", "資產保值",
            "被動收入", "短期獲利", "長期投資", "風險分散"
        ]
        self.life_events_pool = [
            "結婚", "生子", "購屋", "創業", "退休",
            "子女留學", "繼承遺產", "事業轉換"
        ]
        self.occupations = [
            "科技業", "金融業", "醫療業", "教育業", "製造業",
            "服務業", "自營商", "退休人士", "家庭主婦"
        ]

    def generate_conversation(self, conv_id: int) -> Dict:
        """生成單一對話"""
        advisor = random.choice(self.advisor_names)
        client = random.choice(self.client_names)
        product = random.choice(self.products)

        # 隨機選擇對話類型組合
        conversation_types = random.choice([
            ["詢問", "推薦", "揭露"],
            ["詢問", "推薦", "交易"],
            ["抱怨", "推薦", "讚揚"],
            ["詢問", "推薦", "揭露", "交易", "讚揚"],
        ])

        turns = []
        timestamp = datetime.now() - timedelta(days=random.randint(1, 180))

        for i, conv_type in enumerate(conversation_types):
            if conv_type in ["詢問", "交易", "抱怨", "讚揚"]:
                speaker = client
                role = "客戶"
            else:
                speaker = advisor
                role = "理專"

            template = random.choice(self.topics[conv_type])
            text = template.format(product=product) if "{product}" in template else template

            turns.append({
                "turn": i + 1,
                "speaker": speaker,
                "role": role,
                "type": conv_type,
                "text": text,
                "timestamp": (timestamp + timedelta(minutes=i * 2)).isoformat(),
            })

        location = random.choice(self.locations)

        return {
            "doc_id": f"conv_{conv_id:04d}",
            "title": f"{client}與{advisor}的理財諮詢",
            "source": "conversation",
            "advisor": advisor,
            "client": client,
            "product": product,
            "location": location,
            "turns": turns,
            "created_at": timestamp.isoformat(),
        }

    def generate_news_article(self, news_id: int) -> Dict:
        """生成金融新聞"""
        templates = [
            {
                "title": "台股震盪，理專建議分散投資",
                "content": "近期台股受國際情勢影響波動加劇，多位理專建議投資人應分散風險，配置部分資金於債券基金或平衡型基金。{advisor}表示，在不確定的市場環境下，穩健的資產配置更為重要。",
            },
            {
                "title": "高收益債基金受青睞，專家提醒注意風險",
                "content": "{advisor}指出，雖然高收益債券基金報酬率誘人，但投資人仍需留意信用風險與匯率波動。建議{client}等保守型投資人，配置比例不宜過高。",
            },
            {
                "title": "退休理財正夯，ETF成為新寵",
                "content": "隨著人口老化，退休理財規劃成為熱門話題。{advisor}建議，ETF具備低成本、分散風險的優勢，適合作為長期投資工具。{client}也表示，已開始定期定額投資台股ETF。",
            },
        ]

        advisor = random.choice(self.advisor_names)
        client = random.choice(self.client_names)
        template = random.choice(templates)

        timestamp = datetime.now() - timedelta(days=random.randint(1, 365))

        location = random.choice(self.locations)

        return {
            "doc_id": f"news_{news_id:04d}",
            "title": template["title"],
            "source": "news",
            "content": template["content"].format(advisor=advisor, client=client),
            "mentions": [advisor, client],
            "location": location,
            "created_at": timestamp.isoformat(),
        }

    def generate_client_profile(self, client_name: str) -> Dict:
        """生成客戶畫像"""
        # 根據風險承受度自動推斷相關屬性
        risk_tolerance = random.choice(self.risk_tolerances)

        # 保守型傾向年長、資產較多、經驗豐富
        if risk_tolerance == "保守型":
            age_range = random.choices(
                self.age_ranges,
                weights=[0.1, 0.2, 0.4, 0.3]  # 偏向年長
            )[0]
            asset_range = random.choices(
                self.asset_ranges,
                weights=[0.1, 0.3, 0.4, 0.2]  # 偏向中高資產
            )[0]
            preferred_products = random.sample(
                ["債券基金", "定存", "投資型保單", "平衡型基金"],
                k=random.randint(1, 3)
            )
            goals = random.sample(
                ["退休規劃", "資產保值", "被動收入", "風險分散"],
                k=random.randint(1, 3)
            )
        # 積極型傾向年輕、願意承擔風險
        elif risk_tolerance == "積極型":
            age_range = random.choices(
                self.age_ranges,
                weights=[0.4, 0.3, 0.2, 0.1]  # 偏向年輕
            )[0]
            asset_range = random.choice(self.asset_ranges)
            preferred_products = random.sample(
                ["台股基金", "科技股基金", "ETF", "結構型商品"],
                k=random.randint(1, 3)
            )
            goals = random.sample(
                ["財富增值", "短期獲利", "長期投資"],
                k=random.randint(1, 2)
            )
        # 穩健型居中
        else:
            age_range = random.choice(self.age_ranges)
            asset_range = random.choice(self.asset_ranges)
            preferred_products = random.sample(
                ["平衡型基金", "債券ETF", "高收益債券基金", "REITs基金"],
                k=random.randint(1, 3)
            )
            goals = random.sample(
                self.investment_goals_pool,
                k=random.randint(2, 3)
            )

        investment_experience = random.choices(
            self.investment_experiences,
            weights=[0.2, 0.4, 0.4]
        )[0]

        # 隨機選擇 0-2 個人生事件
        life_events = random.sample(
            self.life_events_pool,
            k=random.randint(0, 2)
        )

        occupation = random.choice(self.occupations)

        timestamp = datetime.now() - timedelta(days=random.randint(1, 365))

        return {
            "client_id": f"profile_{client_name}",
            "name": client_name,
            "age_range": age_range,
            "risk_tolerance": risk_tolerance,
            "investment_experience": investment_experience,
            "asset_range": asset_range,
            "investment_goals": goals,
            "preferred_products": preferred_products,
            "life_events": life_events,
            "occupation": occupation,
            "created_at": timestamp.isoformat(),
        }

    def generate_dataset(self, n_conversations: int = 100, n_news: int = 30):
        """生成完整資料集"""
        conversations = [self.generate_conversation(i) for i in range(n_conversations)]
        news = [self.generate_news_article(i) for i in range(n_news)]

        # 收集所有客戶名稱並生成畫像
        client_names = set()
        for conv in conversations:
            client_names.add(conv["client"])

        client_profiles = [
            self.generate_client_profile(name) for name in sorted(client_names)
        ]

        # 儲存
        conv_path = self.output_dir / "conversations.json"
        news_path = self.output_dir / "news.json"
        profiles_path = self.output_dir / "client_profiles.json"

        with open(conv_path, "w", encoding="utf-8") as f:
            json.dump(conversations, f, ensure_ascii=False, indent=2)

        with open(news_path, "w", encoding="utf-8") as f:
            json.dump(news, f, ensure_ascii=False, indent=2)

        with open(profiles_path, "w", encoding="utf-8") as f:
            json.dump(client_profiles, f, ensure_ascii=False, indent=2)

        print(f"✓ 已生成 {n_conversations} 筆對話 -> {conv_path}")
        print(f"✓ 已生成 {n_news} 筆新聞 -> {news_path}")
        print(f"✓ 已生成 {len(client_profiles)} 筆客戶畫像 -> {profiles_path}")
        print(f"✓ 總計 {n_conversations + n_news + len(client_profiles)} 筆文件")

        return conversations, news, client_profiles


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成台灣理專語境的合成資料集")
    parser.add_argument(
        "--conversations",
        type=int,
        default=100,
        help="要產生的對話筆數（預設 100）",
    )
    parser.add_argument(
        "--news",
        type=int,
        default=30,
        help="要產生的新聞筆數（預設 30）",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/raw"),
        help="輸出資料夾（預設 data/raw）",
    )
    parser.add_argument(
        "--phone-communications",
        type=int,
        default=30,
        help="要產生的電話紀錄筆數（預設 30；設為 0 可跳過）",
    )
    parser.add_argument(
        "--email-communications",
        type=int,
        default=20,
        help="要產生的 Email 紀錄筆數（預設 20；設為 0 可跳過）",
    )

    args = parser.parse_args()

    generator = SyntheticDataGenerator(output_dir=args.output_dir)
    conversations, news, client_profiles = generator.generate_dataset(
        n_conversations=args.conversations,
        n_news=args.news,
    )

    if args.phone_communications > 0 or args.email_communications > 0:
        comm_generator = CommunicationRecordGenerator(output_dir=args.output_dir)
        client_names = sorted({conv["client"] for conv in conversations})
        comm_generator.generate_dataset(
            n_phone=args.phone_communications,
            n_email=args.email_communications,
            use_existing_clients=False,
            client_names_override=client_names,
        )
        total_docs = (
            len(conversations)
            + len(news)
            + len(client_profiles)
            + args.phone_communications
            + args.email_communications
        )
        print(f"✓ 全部資料共 {total_docs} 筆（含通訊紀錄）")
    else:
        print("⚠️  已跳過通訊記錄生成（電話與 Email 筆數皆為 0）")

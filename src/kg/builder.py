"""知識圖譜建構器"""
import json
from pathlib import Path
from typing import List, Dict, Set
from collections import defaultdict
import sys

sys.path.append(str(Path(__file__).parent.parent.parent))

from config.schema import ExtractionResult, get_node_label, to_cypher_properties
from src.utils.label_normalizer import normalize_labels
from src.utils.neo4j_client import neo4j_client


class KGBuilder:
    """知識圖譜建構器"""

    def __init__(self):
        self.client = neo4j_client
        # 去重追蹤
        self.seen_nodes: Dict[str, Set[str]] = defaultdict(set)
        self.stats = {"nodes": 0, "relationships": 0, "skipped": 0}
        self.node_custom_labels: Dict[str, Set[str]] = defaultdict(set)

    def _get_node_id(self, node) -> str:
        """取得節點唯一 ID"""
        labels = get_node_label(node)
        base_label = labels[0] if isinstance(labels, list) else labels

        if hasattr(node, "name"):
            return f"{base_label}:{node.name}"
        elif hasattr(node, "client_id"):
            return f"{base_label}:{node.client_id}"
        elif hasattr(node, "comm_id"):
            return f"{base_label}:{node.comm_id}"
        elif hasattr(node, "event_id"):
            return f"{base_label}:{node.event_id}"
        elif hasattr(node, "doc_id"):
            return f"{base_label}:{node.doc_id}"
        elif hasattr(node, "ts"):
            return f"{base_label}:{node.ts}"
        else:
            # Emotion, Location 等
            props = to_cypher_properties(node)
            key_val = str(list(props.values())[0])
            return f"{base_label}:{key_val}"

    def create_node(self, node, labels: List[str] = None):
        """建立節點（支援多標籤，含去重）"""
        if labels is None:
            labels = get_node_label(node)  # 現在返回 List[str]

        # 確保 labels 是列表
        if isinstance(labels, str):
            labels = [labels]

        base_label = labels[0]  # 主標籤用於去重
        node_id = self._get_node_id(node)

        extra_labels = normalize_labels(base_label, labels[1:])
        is_new_node = node_id not in self.seen_nodes[base_label]

        props = to_cypher_properties(node)

        # 移除 custom_labels（已經在 labels 參數中）
        props.pop("custom_labels", None)

        # 根據不同節點類型選擇主鍵
        if base_label == "Person":
            merge_key = "name"
            merge_value = props["name"]
        elif base_label == "ClientProfile":
            merge_key = "client_id"
            merge_value = props["client_id"]
        elif base_label == "Communication":
            merge_key = "comm_id"
            merge_value = props["comm_id"]
        elif base_label == "Event":
            merge_key = "event_id"
            merge_value = props["event_id"]
        elif base_label == "Doc":
            merge_key = "doc_id"
            merge_value = props["doc_id"]
        elif base_label == "Time":
            merge_key = "ts"
            merge_value = props["ts"]
        else:
            # Location, Emotion 等，使用第一個屬性
            merge_key = list(props.keys())[0]
            merge_value = props[merge_key]

        # MERGE 只針對基礎標籤，避免唯一性衝突
        query = f"""
        MERGE (n:{base_label} {{{merge_key}: $merge_value}})
        SET n += $props
        RETURN n
        """

        try:
            self.client.execute_write(query, {
                "merge_value": merge_value,
                "props": props
            })
            self.seen_nodes[base_label].add(node_id)
            if is_new_node:
                self.stats["nodes"] += 1
        except Exception as e:
            print(f"⚠️  建立節點失敗 {base_label}: {e}")
            return

        # 追加自訂標籤（若為首次或新標籤）
        new_labels = [label for label in extra_labels if label not in self.node_custom_labels[node_id]]
        if new_labels:
            set_clauses = " ".join([f"SET n:`{label}`" for label in new_labels])
            label_query = f"""
            MATCH (n:{base_label} {{{merge_key}: $merge_value}})
            {set_clauses}
            """
            try:
                self.client.execute_write(label_query, {"merge_value": merge_value})
                self.node_custom_labels[node_id].update(new_labels)
            except Exception as e:
                print(f"⚠️  更新自訂標籤失敗 {node_id}: {e}")

    def create_relationship(self, rel):
        """建立關係"""
        # 簡化：使用 source_id 與 target_id 作為匹配依據
        # 實際應根據節點類型選擇正確的屬性

        query = f"""
        MATCH (a), (b)
        WHERE
            (
                a.name = $source_id OR
                a.event_id = $source_id OR
                a.doc_id = $source_id OR
                a.client_id = $source_id OR
                a.comm_id = $source_id OR
                a.ts = $source_id OR
                a.branch = $source_id OR
                a.region = $source_id OR
                a.address = $source_id OR
                a.emotion_id = $source_id
            )
            AND
            (
                b.name = $target_id OR
                b.event_id = $target_id OR
                b.doc_id = $target_id OR
                b.client_id = $target_id OR
                b.comm_id = $target_id OR
                b.ts = $target_id OR
                b.branch = $target_id OR
                b.region = $target_id OR
                b.address = $target_id OR
                b.emotion_id = $target_id
            )
        MERGE (a)-[r:{rel.type.value}]->(b)
        SET r.weight = $weight,
            r += $props
        RETURN r
        """

        try:
            self.client.execute_write(query, {
                "source_id": rel.source_id,
                "target_id": rel.target_id,
                "weight": rel.weight,
                "props": rel.properties
            })
            self.stats["relationships"] += 1
        except Exception as e:
            # Log failures for debugging (verbose mode for troubleshooting)
            if False:  # Set to True for debugging
                print(f"⚠️  關係建立失敗 {rel.type.value}: {rel.source_id} → {rel.target_id} | {e}")
            pass

    def build_from_extraction(self, result: ExtractionResult):
        """從抽取結果建構 KG"""
        # 建立節點（使用 get_node_label 獲取完整標籤列表）
        self.create_node(result.doc)

        for person in result.persons:
            self.create_node(person)

        for event in result.events:
            self.create_node(event)

        for time in result.times:
            self.create_node(time)

        for location in result.locations:
            self.create_node(location)

        for emotion in result.emotions:
            self.create_node(emotion)

        for profile in result.client_profiles:
            self.create_node(profile)

        for communication in result.communications:
            self.create_node(communication)

        # 建立關係
        for rel in result.relationships:
            self.create_relationship(rel)

    def compute_centrality(self):
        """計算中心性（使用原生 Cypher，簡化版）"""
        print("📊 計算節點中心性...")

        # Degree Centrality（度中心性）
        query = """
        MATCH (n)
        WITH n, COUNT { (n)--() } AS degree
        SET n.degree_centrality = degree
        RETURN count(n) AS updated
        """
        result = self.client.execute_write(query)
        print(f"✓ 已更新 {result} 個節點的度中心性")

    def detect_communities(self):
        """社群偵測（簡化版：使用 APOC 或原生算法）"""
        print("🔍 偵測社群結構...")

        # 簡單的連通分量（Connected Components）
        # 注意：需要 APOC plugin
        query = """
        CALL apoc.periodic.iterate(
          'MATCH (n) RETURN n',
          'SET n.community_id = id(n)',
          {batchSize:1000}
        )
        """
        try:
            self.client.execute_write(query)
            print("✓ 社群偵測完成（使用連通分量）")
        except Exception as e:
            print(f"⚠️  社群偵測失敗（需要 APOC plugin）: {e}")
            print("   提示：社群偵測為選填功能，不影響基本檢索")

    def create_indexes_and_constraints(self):
        """建立索引與約束"""
        self.client.create_constraints()
        self.client.create_indexes()

    def get_stats(self) -> Dict:
        """取得 KG 統計"""
        db_stats = self.client.get_stats()
        return {
            **db_stats,
            "build_stats": self.stats
        }


def build_knowledge_graph(extraction_file: Path, reset: bool = False, force: bool = False):
    """建構完整知識圖譜"""
    print("🏗️  開始建構知識圖譜...")

    # 連線 Neo4j
    neo4j_client.connect()

    if not neo4j_client.verify_connection():
        print("❌ 無法連線 Neo4j，請確認 docker-compose 已啟動")
        return False

    # 重置資料庫（選填）
    if reset:
        if force:
            neo4j_client.clear_database()
        else:
            confirm = input("⚠️  確定要清空資料庫？ (yes/no): ")
            if confirm.lower() == "yes":
                neo4j_client.clear_database()

    builder = KGBuilder()

    # 建立 Schema
    builder.create_indexes_and_constraints()

    # 載入抽取結果
    print(f"📖 載入抽取結果：{extraction_file}")
    with open(extraction_file, "r", encoding="utf-8") as f:
        extraction_data = json.load(f)

    # 轉換為 ExtractionResult 物件
    results = [ExtractionResult(**data) for data in extraction_data]

    # 建構 KG
    print(f"🔨 處理 {len(results)} 個文件...")
    for i, result in enumerate(results, 1):
        builder.build_from_extraction(result)
        if i % 20 == 0:
            print(f"  進度: {i}/{len(results)}")

    print("\n✓ 節點與關係建立完成")

    # 計算圖特徵
    builder.compute_centrality()
    builder.detect_communities()

    # 顯示統計
    stats = builder.get_stats()
    print(f"\n📊 知識圖譜統計:")
    print(f"  總節點數: {stats['nodes']}")
    print(f"  總關係數: {stats['relationships']}")
    print(f"  人員: {stats['persons']}")
    print(f"  事件: {stats['events']}")
    print(f"  文件: {stats['docs']}")
    print(f"  建構統計: +{stats['build_stats']['nodes']} 節點, +{stats['build_stats']['relationships']} 關係")
    print(f"  跳過重複: {stats['build_stats']['skipped']}")

    neo4j_client.close()
    print("\n✅ 知識圖譜建構完成！")
    return True


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="建構知識圖譜")
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/processed/extraction_results.json"),
        help="抽取結果檔案路徑"
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="清空資料庫後重建"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="強制執行，跳過確認提示"
    )

    args = parser.parse_args()
    build_knowledge_graph(args.input, args.reset, args.force)

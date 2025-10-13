"""Neo4j 客戶端封裝"""
from pathlib import Path
from typing import List, Dict, Any, Optional
import sys

from neo4j import GraphDatabase, Driver, Session

try:
    from .config import config
except ImportError:
    # 當以腳本方式執行時，補上 src 到 sys.path 以支援絕對匯入
    sys.path.append(str(Path(__file__).resolve().parent.parent))
    from utils.config import config  # type: ignore # noqa: E402


class Neo4jClient:
    """Neo4j 客戶端"""

    def __init__(self):
        self.driver: Optional[Driver] = None

    def connect(self):
        """建立連線"""
        if self.driver is None:
            self.driver = GraphDatabase.driver(
                config.neo4j.uri,
                auth=(config.neo4j.user, config.neo4j.password)
            )
        return self

    def close(self):
        """關閉連線"""
        if self.driver:
            self.driver.close()
            self.driver = None

    def verify_connection(self) -> bool:
        """驗證連線"""
        try:
            with self.driver.session() as session:
                result = session.run("RETURN 1 AS num")
                return result.single()["num"] == 1
        except Exception as e:
            print(f"❌ Neo4j 連線失敗: {e}")
            return False

    def execute_query(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """執行 Cypher 查詢"""
        with self.driver.session() as session:
            result = session.run(query, parameters or {})
            return [dict(record) for record in result]

    def execute_write(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> Any:
        """執行寫入操作"""
        with self.driver.session() as session:
            def work(tx):
                result = tx.run(query, parameters or {})
                # Consume result to ensure transaction commits
                return [record for record in result]
            return session.execute_write(work)

    def create_constraints(self):
        """建立 Schema 約束"""
        constraints = [
            "CREATE CONSTRAINT person_name IF NOT EXISTS FOR (p:Person) REQUIRE p.name IS UNIQUE",
            "CREATE CONSTRAINT event_id IF NOT EXISTS FOR (e:Event) REQUIRE e.event_id IS UNIQUE",
            "CREATE CONSTRAINT doc_id IF NOT EXISTS FOR (d:Doc) REQUIRE d.doc_id IS UNIQUE",
            "CREATE CONSTRAINT time_ts IF NOT EXISTS FOR (t:Time) REQUIRE t.ts IS UNIQUE",
            "CREATE CONSTRAINT client_profile_id IF NOT EXISTS FOR (cp:ClientProfile) REQUIRE cp.client_id IS UNIQUE",
            "CREATE CONSTRAINT comm_id IF NOT EXISTS FOR (c:Communication) REQUIRE c.comm_id IS UNIQUE",
        ]

        for constraint in constraints:
            try:
                self.execute_write(constraint)
                print(f"✓ 建立約束: {constraint.split('FOR')[1].split('REQUIRE')[0].strip()}")
            except Exception as e:
                print(f"⚠ 約束已存在或建立失敗: {e}")

    def create_indexes(self):
        """建立索引"""
        indexes = [
            "CREATE INDEX person_role IF NOT EXISTS FOR (p:Person) ON (p.role)",
            "CREATE INDEX event_type IF NOT EXISTS FOR (e:Event) ON (e.type)",
            "CREATE INDEX event_topic IF NOT EXISTS FOR (e:Event) ON (e.topic)",
            "CREATE INDEX doc_source IF NOT EXISTS FOR (d:Doc) ON (d.source)",
            "CREATE INDEX client_profile_risk IF NOT EXISTS FOR (cp:ClientProfile) ON (cp.risk_tolerance)",
            "CREATE INDEX client_profile_asset IF NOT EXISTS FOR (cp:ClientProfile) ON (cp.asset_range)",
            "CREATE INDEX comm_type IF NOT EXISTS FOR (c:Communication) ON (c.type)",
            "CREATE INDEX comm_sentiment IF NOT EXISTS FOR (c:Communication) ON (c.sentiment_label)",
        ]

        for index in indexes:
            try:
                self.execute_write(index)
                print(f"✓ 建立索引: {index.split('FOR')[1].split('ON')[0].strip()}")
            except Exception as e:
                print(f"⚠ 索引已存在或建立失敗: {e}")

    def clear_database(self):
        """清空資料庫（危險操作！）"""
        print("⚠️  正在清空資料庫...")
        self.execute_write("MATCH (n) DETACH DELETE n")
        print("✓ 資料庫已清空")

    def get_stats(self) -> Dict[str, int]:
        """取得資料庫統計"""
        queries = {
            "nodes": "MATCH (n) RETURN count(n) AS count",
            "relationships": "MATCH ()-[r]->() RETURN count(r) AS count",
            "persons": "MATCH (p:Person) RETURN count(p) AS count",
            "events": "MATCH (e:Event) RETURN count(e) AS count",
            "docs": "MATCH (d:Doc) RETURN count(d) AS count",
            "communications": "MATCH (c:Communication) RETURN count(c) AS count",
        }

        stats = {}
        for key, query in queries.items():
            result = self.execute_query(query)
            stats[key] = result[0]["count"] if result else 0

        return stats


# 全域客戶端實例
neo4j_client = Neo4jClient()


def init_neo4j():
    """初始化 Neo4j（連線 + Schema）"""
    print("🔌 正在連線 Neo4j...")
    neo4j_client.connect()

    if neo4j_client.verify_connection():
        print("✓ Neo4j 連線成功")
        neo4j_client.create_constraints()
        neo4j_client.create_indexes()

        stats = neo4j_client.get_stats()
        print(f"\n📊 資料庫狀態:")
        for key, value in stats.items():
            print(f"  {key}: {value}")

        return True
    else:
        print("❌ Neo4j 連線失敗，請檢查 docker-compose 是否啟動")
        return False


if __name__ == "__main__":
    # 測試連線
    init_neo4j()
    neo4j_client.close()

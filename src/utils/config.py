"""配置管理模組"""
import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# 載入環境變數
env_path = Path(__file__).parent.parent.parent / ".env"
load_dotenv(env_path)


class Neo4jConfig(BaseModel):
    """Neo4j 連線配置"""
    uri: str = Field(default_factory=lambda: os.getenv("NEO4J_URI", "bolt://localhost:7687"))
    user: str = Field(default_factory=lambda: os.getenv("NEO4J_USER", "neo4j"))
    password: str = Field(default_factory=lambda: os.getenv("NEO4J_PASSWORD", "graphrag2024"))


class LLMConfig(BaseModel):
    """LLM 配置"""
    api_key: str = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    embedding_model: str = Field(default_factory=lambda: os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"))
    llm_model: str = Field(default_factory=lambda: os.getenv("LLM_MODEL", "gpt-4-turbo-preview"))
    temperature: float = Field(default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.1")))


class RetrievalConfig(BaseModel):
    """檢索配置"""
    subgraph_hop_limit: int = Field(default_factory=lambda: int(os.getenv("SUBGRAPH_HOP_LIMIT", "2")))
    vector_top_k: int = Field(default_factory=lambda: int(os.getenv("VECTOR_TOP_K", "10")))
    rerank_top_k: int = Field(default_factory=lambda: int(os.getenv("RERANK_TOP_K", "5")))
    alpha_type_weight: float = Field(default_factory=lambda: float(os.getenv("ALPHA_TYPE_WEIGHT", "0.3")))
    beta_semantic_weight: float = Field(default_factory=lambda: float(os.getenv("BETA_SEMANTIC_WEIGHT", "0.4")))
    gamma_topo_weight: float = Field(default_factory=lambda: float(os.getenv("GAMMA_TOPO_WEIGHT", "0.3")))


class PathsConfig(BaseModel):
    """路徑配置"""
    data_dir: Path = Field(default_factory=lambda: Path(os.getenv("DATA_DIR", "./data")))
    reports_dir: Path = Field(default_factory=lambda: Path(os.getenv("REPORTS_DIR", "./reports")))


class Config(BaseModel):
    """全域配置"""
    neo4j: Neo4jConfig = Field(default_factory=Neo4jConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)


# 全域配置實例
config = Config()

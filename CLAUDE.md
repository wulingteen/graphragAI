# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a **GraphRAG (Graph Retrieval-Augmented Generation)** system for banking financial advisors in Taiwan. It combines Neo4j knowledge graphs with semantic retrieval to provide context-aware responses with traceable evidence chains.

**Core Value**: Compared to vector-only RAG, GraphRAG ensures:
- Person consistency (binding customer-advisor-event relationships)
- Temporal clarity (BEFORE/AFTER chains restore dialogue context)
- Conflict reduction (30%+ target decrease in background conflicts)
- Evidence traceability (compliance-ready audit trails)

## Development Environment

This project uses **`uv`** for package management, not pip or venv directly.

### Essential Commands

```bash
# Initial setup
uv venv                                    # Create virtual environment
uv pip install pydantic python-dotenv neo4j  # Install core deps

# Data pipeline (sequential order matters)
uv run python data/generate_synthetic_data.py     # Generate 130 synthetic docs
uv run python src/etl/extractor.py                # Extract entities/relations
uv run python src/kg/builder.py --reset           # Build knowledge graph

# Neo4j management
make start                                 # Start Neo4j (wait 10s)
make stop                                  # Stop Neo4j
make clean                                 # Clean DB + remove volumes

# Running demos and tests
make demo                                  # Run interactive demo
uv run python src/utils/neo4j_client.py   # Test Neo4j connection
```

### Running Single Tests
```bash
# When tests are implemented
uv run pytest tests/test_etl.py -v
uv run pytest tests/test_etl.py::test_extract_conversation -v
```

## Architecture Overview

### Data Flow (Critical Sequence)
```
Raw JSON (conversations/news)
  ↓
ETL: SimpleExtractor (rules-based NER/RE)
  ↓
extraction_results.json (260 persons + 382 events + 1592 relations)
  ↓
KG Builder: Neo4j writer with MERGE deduplication
  ↓
Neo4j Graph Database
  ↓
Retrieval: Cypher queries / Subgraph retrieval (future: + vector hybrid)
  ↓
Evidence chains + Response generation
```

### Core Schema (config/schema.py)

**6 Node Types**:
- `Person{name, role[客戶/理專/經理], persona_tags}`
- `Event{event_id, type[詢問/推薦/交易/揭露/抱怨/讚揚], topic, amount, product}`
- `Time{ts, granularity}` - ISO 8601 timestamps
- `Location{branch, region}` - Optional physical locations
- `Emotion{polarity[正向/中性/負向], intensity}` - Sentiment analysis
- `Doc{doc_id, title, source, spans[]}` - Source documents

**7 Relationship Types**:
- `INTERACTS_WITH`: Person ↔ Person (advisor-client interactions)
- `MENTIONS`: Person/Event → Event/Person (references)
- `OCCURS_AT`: Event → Time/Location (temporal/spatial grounding)
- `ABOUT`: Doc → Event/Person (document linkage)
- `FEELS`: Person → Emotion (sentiment connection)
- `BEFORE/AFTER`: Event → Event (temporal chains - **critical for context reconstruction**)

**Edge Weight Formula**: `final_weight = α*type + β*semantic + γ*topo`
- Configured in `.env`: `ALPHA_TYPE_WEIGHT=0.3`, `BETA_SEMANTIC_WEIGHT=0.4`, `GAMMA_TOPO_WEIGHT=0.3`

### Configuration Management (src/utils/config.py)

All configs are Pydantic models loaded from `.env`:
- `Neo4jConfig`: Connection settings (default: bolt://localhost:7687, neo4j/graphrag2024)
- `LLMConfig`: OpenAI API settings (optional for basic functionality)
- `RetrievalConfig`: r-hop limits, TopK, weight coefficients
- Access via singleton: `from src.utils import config; config.neo4j.uri`

### ETL Pipeline (src/etl/extractor.py)

**SimpleExtractor** uses rule-based extraction (upgradeable to LLM-based):
- `extract_conversation()`: Parses multi-turn dialogues with role detection
- `extract_news()`: Simplified single-event extraction for articles
- Key methods:
  - `detect_emotion()`: Keyword matching → (polarity, intensity)
  - `detect_event_type()`: Prioritizes turn_type labels, falls back to keyword scoring
  - `extract_amount()`: Regex `(\d+)萬` → float conversion
  - `extract_product()`: Pattern matching for financial products

**Important**: Run ETL before KG building - the pipeline expects `extraction_results.json` to exist.

### Knowledge Graph Builder (src/kg/builder.py)

**KGBuilder** class handles Neo4j operations:
- `create_node()`: MERGE-based insertion with deduplication tracking
- `create_relationship()`: Polymorphic matching across node types
- `compute_centrality()`: Degree centrality calculation (native Cypher)
- `detect_communities()`: APOC-based (optional, fails gracefully if unavailable)

**Critical**: Always use `--reset` flag first time to establish schema constraints:
```bash
uv run python src/kg/builder.py --reset
```

Without reset, you'll get constraint violations on duplicate keys.

### Neo4j Client (src/utils/neo4j_client.py)

Wrapper around `neo4j.GraphDatabase`:
- `verify_connection()`: Returns bool, prints errors
- `execute_query()`: Returns List[Dict], auto-converts records
- `create_constraints()`: Establishes UNIQUE constraints on Person.name, Event.event_id, Doc.doc_id
- `create_indexes()`: Adds indexes on role, type, topic fields
- `get_stats()`: Returns node/relationship counts by type

**Usage Pattern**:
```python
from src.utils import neo4j_client, init_neo4j

init_neo4j()  # Connect + verify + create schema
results = neo4j_client.execute_query("""
    MATCH (p:Person {role: '理專'})-[:MENTIONS]->(e:Event {type: '推薦'})
    RETURN p.name, e.product
""")
neo4j_client.close()
```

## Subgraph Retrieval Concept (Future Implementation)

**Current State**: Basic Cypher queries demonstrated in `src/demo.py`
**Target Architecture** (see IMPLEMENTATION_REPORT.md §6.2):
```python
def subgraph_retrieval(query, r=2):
    # 1. NER + Entity Linking → seed_nodes
    # 2. r-hop expansion via MATCH path = ()-[*1..r]-()
    # 3. Community boundary filtering (Louvain/Label Propagation)
    # 4. Hybrid scoring: type*α + semantic*β + topo*γ
    # 5. Rerank with CrossEncoder
    # 6. Return TopK subgraph + evidence chain
```

**Evidence Chain Format** (compliance requirement):
```
[doc_id: conv_0001] → [Person:陳俊宏] -MENTIONS-> [Event:推薦_evt_003] -ABOUT-> [Product:外幣基金] -OCCURS_AT-> [Time:2025-07-12]
```

## Common Cypher Patterns

```cypher
-- 2-hop relationship exploration (critical for indirect connections)
MATCH path = (client:Person {role: '客戶'})-[:MENTIONS]->(:Event)-[:BEFORE*0..2]->
             (:Event)<-[:MENTIONS]-(advisor:Person {role: '理專'})
WHERE client.name = '張經理'
RETURN path

-- Temporal chain reconstruction (BEFORE/AFTER edges)
MATCH path = (e1:Event {type: '詢問'})-[:BEFORE]->(e2:Event {type: '推薦'})
             -[:BEFORE]->(e3:Event {type: '交易'})
RETURN e1.description, e2.description, e3.description

-- Evidence chain tracing
MATCH path = (d:Doc)-[:ABOUT]->(e:Event)-[:OCCURS_AT]->(t:Time)
WHERE d.doc_id = 'conv_0001'
RETURN [node in nodes(path) | labels(node)[0] + ':' + coalesce(node.name, node.event_id, node.ts)]
```

## Data Versioning

Graph snapshots should be versioned in `data/graphs/v1`, `v2`, etc.
Incremental updates (future): `python src/kg/incremental_update.py --version v2`

## Important Constraints

1. **No Fabrication**: All responses must trace back to source docs (compliance)
2. **Evidence Chains Required**: Every answer needs `[doc_id] → [node] -[edge]-> [node]` path
3. **Run Order**: Data generation → ETL → KG build → Demo/Query
4. **Neo4j Dependency**: Most functionality requires Neo4j running (except data generation/ETL)
5. **APOC Optional**: Community detection degrades gracefully without APOC plugin

## Extending the System

### Adding New Node Types
1. Define Pydantic model in `config/schema.py`
2. Add to `get_node_label()` type map
3. Update `KGBuilder._get_node_id()` with ID extraction logic
4. Add constraint in `Neo4jClient.create_constraints()`

### Adding New Relationship Types
1. Add to `RelationType` enum in `config/schema.py`
2. Update ETL extractor to emit new relationships
3. No DB schema changes needed (Neo4j is schema-free for relationships)

### Implementing LLM-based Extraction
Replace `SimpleExtractor` rule-based logic with:
```python
from llama_index import OpenAI
llm = OpenAI(api_key=config.llm.api_key)
entities = llm.extract_entities(text, schema=Person | Event)
```
Requires `OPENAI_API_KEY` in `.env`.

## Neo4j Access

- Browser: http://localhost:7474
- Credentials: neo4j / graphrag2024 (see docker-compose.yml)
- Ports: 7474 (HTTP), 7687 (Bolt)

## Testing Strategy (To Be Implemented)

When writing tests:
1. Use pytest fixtures for Neo4j test database
2. Mock `neo4j_client` for unit tests of business logic
3. Integration tests should use `make start` + test data subset
4. Evaluation metrics (PersonaConsistency ≥0.85, ConflictRate ↓≥30%) require golden answer set

## File Locations

- Synthetic data generator: `data/generate_synthetic_data.py`
- ETL extractor: `src/etl/extractor.py`
- KG builder: `src/kg/builder.py`
- Schema definitions: `config/schema.py`
- Config management: `src/utils/config.py`
- Neo4j client: `src/utils/neo4j_client.py`
- Demo script: `src/demo.py`

## Key Documentation

- `README.md`: Project overview and quick start
- `QUICKSTART.md`: Step-by-step setup (5 minutes)
- `IMPLEMENTATION_REPORT.md`: Technical details and future roadmap
- `CHEATSHEET.md`: Cypher query examples and common commands
- `🎉_READY_TO_USE.md`: Immediate usage guide

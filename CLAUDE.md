# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a **GraphRAG (Graph Retrieval-Augmented Generation)** system for banking financial advisors in Taiwan. It combines Neo4j knowledge graphs with semantic retrieval to provide context-aware responses with traceable evidence chains.

**Core Value**: Compared to vector-only RAG, GraphRAG ensures:
- Person consistency (binding customer-advisor-event relationships)
- Temporal clarity (BEFORE/AFTER chains restore dialogue context)
- Conflict reduction (30%+ target decrease in background conflicts)
- Evidence traceability (compliance-ready audit trails)

**Current Version**: v1.4 (supports real financial news + LLM labels + client profiles + communication logs)

## Development Environment

This project uses **`uv`** for package management, not pip or venv directly.

### Essential Commands

```bash
# Initial setup
make setup                                 # Create .env + venv
uv pip install -r requirements.txt         # Install all dependencies
uv run python -m spacy download zh_core_web_sm  # Download Chinese NLP model

# Neo4j management (Docker-based)
make start                                 # Start Neo4j (waits 10s automatically)
make stop                                  # Stop Neo4j
make clean                                 # Clean DB + remove volumes + clear processed data

# Data pipeline (sequential order matters)
uv run python data/generate_synthetic_data.py     # Generate 190 synthetic docs (100 conv + 30 news + 50 comms + 10 profiles)
uv run python scripts/fetch_financial_news.py     # OR fetch real news from NewsAPI (requires NEWSAPI_KEY)
uv run python src/etl/extractor.py                # Extract entities/relations (rule-based + profiles + communications)
uv run python scripts/etl_with_llm.py             # OR use LLM extraction (requires OPENAI_API_KEY)
uv run python src/kg/builder.py --reset           # Build knowledge graph (use --reset first time)

# Advanced tools (v1.2+)
uv run python scripts/nl_neo4j_chat.py            # Natural language query interface for advisors
uv run python scripts/verify_labels.py            # Verify LLM-generated labels
uv run python scripts/etl_with_llm_sample.py      # Test LLM extraction on first 5 docs
uv run python scripts/test_client_profiles.py     # Test client profile feature (v1.4+)
uv run python scripts/test_communication_records.py  # Test communication records feature (v1.4+)

# Running demos and tests
make demo                                  # Run interactive demo (5 query examples)
uv run python src/utils/neo4j_client.py   # Test Neo4j connection
make test                                  # Run pytest suite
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
Raw JSON (conversations/news/client_profiles/communications)
  ↓ [Option A: Synthetic]
data/generate_synthetic_data.py → data/raw/*.json (100 conv + 30 news + 50 communications + 10 profiles)
  ↓ [Option B: Real News]
scripts/fetch_financial_news.py → data/raw/news.json (覆寫)
  ↓
ETL: SimpleExtractor (rules-based) OR LLMExtractor (GPT-4o-mini)
  ↓
extraction_results.json OR extraction_results_llm.json
  ↓
LabelNormalizer (收斂標籤至受控詞彙: 15 person + 20 event)
  ↓
KG Builder: Neo4j writer with MERGE deduplication + multi-label support
  ↓
Neo4j Graph Database (8 node types + 10 relationship types)
  ↓
Retrieval: Cypher queries / NL-to-Cypher (scripts/nl_neo4j_chat.py)
  ↓
Evidence chains + Response generation
```

### Core Schema (config/schema.py)

**8 Node Types**:
- `Person{name, role[客戶/理專/經理], persona_tags[], custom_labels[]}` - Multi-label support
- `Event{event_id, type[詢問/推薦/交易/揭露/抱怨/讚揚], topic, amount, product, custom_labels[]}`
- `Time{ts, granularity}` - ISO 8601 timestamps
- `Location{branch, region}` - Optional physical locations
- `Emotion{polarity[正向/中性/負向], intensity, keywords}` - Sentiment analysis
- `Doc{doc_id, title, source[conversation/news/client_profile], spans[], created_at}` - Source documents
- `ClientProfile{client_id, name, age_range, risk_tolerance, investment_experience, asset_range, investment_goals[], preferred_products[], life_events[], occupation}` - **✨ v1.4+ Client persona enrichment**
- `Communication{comm_id, type[電話/Email/...], direction, duration, subject, summary, sentiment_score, sentiment_label, key_points[], action_items[], created_at, completed}` - **✨ v1.4+ Omni-channel logs with sentiment**

**10 Relationship Types**:
- `INTERACTS_WITH`: Person ↔ Person (advisor-client interactions)
- `MENTIONS`: Person/Event → Event/Person (references)
- `OCCURS_AT`: Event → Time/Location (temporal/spatial grounding)
- `ABOUT`: Doc → Event/Person (document linkage)
- `FEELS`: Person → Emotion (sentiment connection)
- `BEFORE/AFTER`: Event → Event (temporal chains - **critical for context reconstruction**)
- `HAS_PROFILE`: Person → ClientProfile (**✨ v1.4+ Links clients to their profiles**)
- `INITIATED_BY`: Communication → Person (outbound actor)
- `RECEIVED_BY`: Communication → Person (recipient)

**Edge Weight Formula**: `final_weight = α*type + β*semantic + γ*topo`
- Configured in `.env`: `ALPHA_TYPE_WEIGHT=0.3`, `BETA_SEMANTIC_WEIGHT=0.4`, `GAMMA_TOPO_WEIGHT=0.3`

### Configuration Management (src/utils/config.py)

All configs are Pydantic models loaded from `.env`:
- `Neo4jConfig`: Connection settings (default: bolt://localhost:7687, neo4j/graphrag2024)
- `LLMConfig`: OpenAI API settings (OPENAI_API_KEY - optional for basic functionality)
- `RetrievalConfig`: r-hop limits, TopK, weight coefficients
- Access via singleton: `from src.utils import config; config.neo4j.uri`

**Environment Setup**:
```bash
cp .env.sample .env
# Edit .env to add:
# - OPENAI_API_KEY (for LLM extraction + nl_neo4j_chat)
# - NEWSAPI_KEY (for real news fetching)
```

### ETL Pipeline

#### Option A: Rule-based Extractor (src/etl/extractor.py)
**SimpleExtractor** uses pattern matching:
- `extract_conversation()`: Parses multi-turn dialogues with role detection
- `extract_news()`: Simplified single-event extraction for articles
- Key methods:
  - `detect_emotion()`: Keyword matching → (polarity, intensity)
  - `detect_event_type()`: Prioritizes turn_type labels, falls back to keyword scoring
  - `extract_amount()`: Regex `(\d+)萬` → float conversion
  - `extract_product()`: Pattern matching for financial products

#### Option B: LLM-based Extractor (src/etl/llm_extractor.py) ✨ v1.1+
**LLMExtractor** uses OpenAI GPT-4o-mini:
- `extract_with_labels()`: LLM generates entities + semantic labels
- **Controlled vocabulary**: Labels constrained to 15 person + 20 event categories
- **Cost**: ~$0.025 USD for 130 documents
- **Label normalization**: `src/utils/label_normalizer.py` merges similar labels
- Enables queries like: `MATCH (p:資深理專) RETURN p` or `MATCH (e:客戶不滿) RETURN e`

**Usage Pattern**:
```bash
# Full LLM extraction
uv run python scripts/etl_with_llm.py
# Outputs to: data/processed/extraction_results_llm.json

# Build KG with LLM results
uv run python src/kg/builder.py --input data/processed/extraction_results_llm.json --reset --force
```

**Important**: Run ETL before KG building - the pipeline expects `extraction_results.json` to exist.

### Label Normalizer (src/utils/label_normalizer.py) ✨ v1.2

Ensures label consistency across LLM-generated annotations:
- `ALLOWED_PERSON_LABELS`: 15 controlled categories (e.g., 資深理專, 高資產客戶, 風險評估專家)
- `ALLOWED_EVENT_LABELS`: 20 controlled categories (e.g., 客戶不滿, 資產配置建議, 投資決策)
- `normalize_person_labels()` / `normalize_event_labels()`: Maps similar labels → canonical form
- Prevents label explosion and semantic duplication in knowledge graph

### Knowledge Graph Builder (src/kg/builder.py)

**KGBuilder** class handles Neo4j operations:
- `create_node()`: MERGE-based insertion with deduplication tracking + **multi-label support** (v1.1+)
- `create_relationship()`: Polymorphic matching across node types
- `compute_centrality()`: Degree centrality calculation (native Cypher)
- `detect_communities()`: APOC-based (optional, fails gracefully if unavailable)

**Critical**: Always use `--reset` flag first time to establish schema constraints:
```bash
uv run python src/kg/builder.py --reset
# Use --force to skip confirmation prompts
uv run python src/kg/builder.py --reset --force
```

Without reset, you'll get constraint violations on duplicate keys.

**Multi-label Example** (v1.1+):
```cypher
// Node created with custom_labels: ["資深理專", "風險評估專家"]
CREATE (p:Person:資深理專:風險評估專家 {name: "陳俊宏", role: "理專"})
```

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

### Data Sources

#### Synthetic Data (data/generate_synthetic_data.py)
- **Default**: Generates 100 conversations + 30 news articles + 50 communication logs + client profiles
- Taiwan financial advisor context (Chinese names, local products)
- Covers 6 event types: 詢問/推薦/交易/揭露/抱怨/讚揚
- **✨ v1.4+**: Automatically generates client profiles from unique client names + omnichannel communication records with sentiment
- Outputs: `data/raw/conversations.json`, `data/raw/news.json`, `data/raw/communications.json`, `data/raw/client_profiles.json`

**Client Profile Generation** (v1.4+):
- Extracts unique client names from conversations
- Intelligently generates profiles based on risk tolerance:
  - **保守型**: Older (60+), mid-high assets, prefers bonds/deposits
  - **積極型**: Younger (30-40), risk-taking, prefers stocks/ETFs
  - **穩健型**: Balanced approach, mixed portfolio
- Includes: age_range, risk_tolerance, investment_experience, asset_range, investment_goals, preferred_products, life_events, occupation

**Communication Record Generation** (v1.4+):
- Telephone + Email templates covering positive/neutral/negative scenarios
- Auto sentiment scores (`sentiment_score`, `sentiment_label`) + key points + action items
- Supports advisor/client direction (`來電/去電`, `寄件/收件`) and completion tracking
- Reuses existing client roster from conversations to maintain persona continuity

#### Real Financial News (scripts/fetch_financial_news.py) ✨ v1.2
```bash
# Fetch 30 recent financial news articles via NewsAPI
uv run python scripts/fetch_financial_news.py --page-size 30

# Overwrites: data/raw/news.json
# Requires: NEWSAPI_KEY in .env
# After fetching, re-run ETL + KG builder
```

**Important**: Comply with NewsAPI terms of service and original media licenses.

### Natural Language Query Interface (scripts/nl_neo4j_chat.py) ✨ v1.2

Enables financial advisors to query Neo4j using natural language:
```bash
uv run python scripts/nl_neo4j_chat.py

# Example queries:
# "陳理專最近推薦了什麼產品給客戶？"
# "有哪些客戶對基金表示不滿？"
# "過去30天有多少筆交易事件？"
```

**Architecture**:
1. User question → LLM generates Cypher query (using schema guide)
2. Execute Cypher on Neo4j
3. Results → LLM synthesizes natural language response
4. Includes evidence chain tracing

**No-Fabrication Policy** ⚠️ (v1.2.1+):
- **Strict evidence-based responses**: LLM can ONLY answer based on actual Neo4j query results
- **Empty results handling**: If no data found, explicitly states "資料庫中沒有找到相關記錄"
- **No speculation**: Forbidden to use words like "可能", "應該", "據推測"
- **Temperature reduced**: Set to 0.1 to minimize creativity
- **Source citation**: Every response includes data count and source information

**Requirements**: OPENAI_API_KEY in `.env`

## Common Cypher Patterns

⚠️ **Neo4j 5.x Syntax**: Use `COUNT {}` subquery for pattern counting, NOT `SIZE(pattern)`

```cypher
-- 2-hop relationship exploration (critical for indirect connections)
MATCH path = (client:Person {role: '客戶'})-[:MENTIONS]->(:Event)-[:BEFORE*0..2]->
             (:Event)<-[:MENTIONS]-(advisor:Person {role: '理專'})
WHERE client.name = '張經理'
RETURN path LIMIT 20

-- Temporal chain reconstruction (BEFORE/AFTER edges)
MATCH path = (e1:Event {type: '詢問'})-[:BEFORE]->(e2:Event {type: '推薦'})
             -[:BEFORE]->(e3:Event {type: '交易'})
RETURN e1.description, e2.description, e3.description LIMIT 10

-- Evidence chain tracing
MATCH path = (d:Doc)-[:ABOUT]->(e:Event)-[:OCCURS_AT]->(t:Time)
WHERE d.doc_id = 'conv_0001'
RETURN [node in nodes(path) | labels(node)[0] + ':' + coalesce(node.name, node.event_id, node.ts)]

-- Query by LLM-generated labels (v1.1+)
MATCH (p:資深理專)-[:MENTIONS]->(e:客戶不滿)
RETURN p.name, e.description, e.topic

-- Count nodes by custom label
MATCH (p:Person)
WHERE '高資產客戶' IN p.custom_labels
RETURN count(p)

-- ✅ Correct: Count relationships using COUNT {} subquery (Neo4j 5.x)
MATCH (p:Person {role: '理專'})
RETURN p.name AS 理專, COUNT { (p)-[:INTERACTS_WITH]->(:Person) } AS 客戶數
ORDER BY 客戶數 DESC

-- ✅ Correct: Calculate node degree centrality
MATCH (n)
WITH n, COUNT { (n)--() } AS degree
RETURN labels(n)[0] AS type, n.name, degree
ORDER BY degree DESC
LIMIT 10

-- ❌ Wrong: SIZE(pattern) will cause syntax error in Neo4j 5.x
-- MATCH (p:Person) RETURN p.name, SIZE((p)-[:INTERACTS_WITH]->()) AS count  -- DO NOT USE

-- ✨ Client Profile queries (v1.4+)
-- Query client profiles with risk tolerance
MATCH (p:Person)-[:HAS_PROFILE]->(cp:ClientProfile)
WHERE cp.risk_tolerance = '保守型'
RETURN p.name, cp.age_range, cp.asset_range, cp.preferred_products

-- Risk mismatch detection: Conservative clients asking about high-risk products
MATCH (client:Person)-[:HAS_PROFILE]->(cp:ClientProfile {risk_tolerance: '保守型'})
MATCH (client)-[:MENTIONS]->(e:Event {type: '詢問'})
WHERE e.product CONTAINS '股票' OR e.product CONTAINS '科技股'
RETURN client.name, cp.risk_tolerance, e.product, '⚠ 風險不匹配' AS warning

-- Retirement planning: Find clients approaching retirement
MATCH (cp:ClientProfile)
WHERE '退休' IN cp.life_events AND cp.age_range = '60+'
RETURN cp.name, cp.risk_tolerance, cp.asset_range, cp.preferred_products

-- High-net-worth client segmentation
MATCH (cp:ClientProfile)
WHERE cp.asset_range IN ['1000萬+', '500-1000萬']
RETURN cp.name, cp.risk_tolerance, cp.investment_goals, cp.occupation
```

**Important**:
- Always add `LIMIT` clause to prevent performance issues on large graphs
- Use `COUNT {}` subquery syntax for pattern counting in Neo4j 5.x
- Avoid deprecated `SIZE(pattern)` - it will throw syntax errors
- **v1.4+**: Use ClientProfile for personalized queries and risk management

## Evaluation Framework (src/eval/) ✨ v1.3

### Overview

Complete evaluation system to measure GraphRAG performance against baseline metrics.

**Core Components**:
- `golden_answers.py`: Golden Answer Set definition and management
- `metrics.py`: Evaluation metrics calculation (PersonaConsistency, ConflictRate, Relevance, etc.)
- `run_evaluation.py`: Main evaluation pipeline

### Evaluation Metrics

**Primary Metrics** (GraphRAG-specific):
- **PersonaConsistency ≥0.85**: Measures how well retrieved results maintain persona coherence (e.g., all results from same advisor)
- **ConflictRate ≤0.70**: Background conflict rate (1 - PersonaConsistency), target: reduce by 30% from baseline
- Formula: `ConflictRate = 1.0 - PersonaConsistency`

**Secondary Metrics** (Standard IR):
- **Relevance@K**: Hit rate of relevant results in top-K (default K=10)
- **Precision**: True positives / Retrieved results
- **Recall**: True positives / Expected results
- **TemporalCoherence**: Completeness of BEFORE/AFTER chains in results
- **Latency**: Query execution time in milliseconds

### Golden Answer Set

Located in `src/eval/golden_answers.py`, defines standard test cases with expected outputs.

**Default Evaluation Set** (v1.0):
- **Q001**: Advisor recommendation query (tests persona consistency for advisors)
- **Q002**: Client complaint query (tests persona consistency for clients)
- **Q003**: Transaction query (tests relevance without persona requirements)
- **Q004**: Relationship query (tests graph topology traversal)
- **Q005**: Temporal chain query (tests BEFORE/AFTER edge utilization)

Each `GoldenAnswer` includes:
- `query_id`, `query_text`, `query_type`
- `cypher_query`, `cypher_params`: Standard Cypher query
- `expected_event_ids`, `expected_person_names`, `expected_products`: Ground truth
- `primary_persona_field`, `primary_persona_name`: Persona validation
- `min_relevance`, `min_persona_consistency`, `max_conflict_rate`: Thresholds

**Dynamic Population**:
Golden answers are dynamically filled from Neo4j KG at evaluation time to reflect actual data state.

### Running Evaluation

```bash
# Execute full evaluation
make eval

# Manual execution
uv run python src/eval/run_evaluation.py

# View latest report
ls -lt reports/evaluation_report_*.json | head -1
cat reports/evaluation_report_YYYYMMDD_HHMMSS.json | jq
```

**Prerequisites**:
1. Neo4j must be running (`make start`)
2. Knowledge graph must be built (`uv run python src/kg/builder.py --reset`)
3. Raw data must exist (`data/raw/conversations.json`, `data/raw/news.json`)

### Evaluation Report

**Console Output**:
- Summary: Total/Passed/Failed queries, pass rate
- Average metrics across all queries
- Target achievement status (Persona ≥0.85, Conflict ↓30%)
- Individual query results with pass/fail reasons

**JSON Report** (`reports/evaluation_report_*.json`):
```json
{
  "timestamp": "2025-10-09T12:00:00",
  "summary": {
    "total_queries": 5,
    "passed_queries": 4,
    "failed_queries": 1,
    "pass_rate": 0.8,
    "avg_relevance": 0.75,
    "avg_persona_consistency": 0.88,
    "avg_conflict_rate": 0.12,
    ...
  },
  "individual_results": [...]
}
```

### Pass/Fail Criteria

A query **passes** if:
1. `Relevance@K >= min_relevance` (default 0.8)
2. `PersonaConsistency >= min_persona_consistency` (default 0.85, if persona required)
3. `ConflictRate <= max_conflict_rate` (default 0.15, if persona required)

Overall evaluation **passes** if:
- Pass rate ≥ 80% (exit code 0)
- Otherwise fails (exit code 1)

### Extending the Evaluation Set

**Adding New Test Cases**:
Edit `src/eval/golden_answers.py` → `create_default_golden_set()`:

```python
GoldenAnswer(
    query_id="Q006",
    query_text="新查詢問題",
    query_type="custom_type",
    cypher_query="MATCH ... RETURN ...",
    cypher_params={"param": "value"},
    expected_event_ids=[],  # Will be filled dynamically
    primary_persona_field="advisor",
    primary_persona_name="王大明",
    min_relevance=0.7,
    min_persona_consistency=0.85,
)
```

**Creating Custom Evaluation Sets**:
```python
from src.eval.golden_answers import GoldenAnswerSet, GoldenAnswer

custom_set = GoldenAnswerSet(
    version="custom_1.0",
    description="Custom test scenarios",
    answers=[...]
)
```

### Metric Calculation Examples

```python
from src.eval.metrics import (
    calculate_relevance_at_k,
    calculate_persona_consistency,
    evaluate_single_query,
)

# Relevance@K
relevance = calculate_relevance_at_k(
    retrieved_ids=["evt_001", "evt_002", "evt_003"],
    expected_ids=["evt_001", "evt_002", "evt_004"],
    k=10
)  # Returns: 0.67 (2 hits out of 3 expected)

# Persona consistency
results = [
    {"advisor": "陳俊宏"},
    {"advisor": "陳俊宏"},
    {"advisor": "王大明"},  # Conflict
]
consistency = calculate_persona_consistency(
    results, "advisor", "陳俊宏"
)  # Returns: 0.67 (2/3 match)
```

### Performance Benchmarks

**Expected Performance** (130 documents, ~1600 relationships):
- Single query latency: < 50ms (graph), < 100ms (with LLM)
- Full evaluation (5 queries): < 5 seconds
- PersonaConsistency: ≥0.85 for persona-specific queries
- ConflictRate: ≤0.70 (30% reduction from baseline 1.0)

## Data Versioning

Graph snapshots should be versioned in `data/graphs/v1`, `v2`, etc.
Incremental updates (future): `python src/kg/incremental_update.py --version v2`

## Important Constraints

1. **No Fabrication** ⚠️ CRITICAL: All responses must trace back to source docs (compliance)
   - Natural language query tool enforces strict evidence-based responses (v1.2.1+)
   - Empty query results trigger explicit "no data found" messages
   - LLM forbidden from speculation, guessing, or using probabilistic language
   - Every response includes source citation (data count + query method)

2. **Evidence Chains Required**: Every answer needs `[doc_id] → [node] -[edge]-> [node]` path

3. **Run Order**: Data generation → ETL → KG build → Demo/Query

4. **Neo4j Dependency**: Most functionality requires Neo4j running (except data generation/ETL)

5. **APOC Optional**: Community detection degrades gracefully without APOC plugin

6. **Label Normalization**: LLM-generated labels automatically merged to prevent explosion (v1.2+)

7. **Cypher Syntax**: Must use Neo4j 5.x syntax (`COUNT {}` not `SIZE(pattern)`) (v1.2.1+)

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
Already implemented in v1.1! See `src/etl/llm_extractor.py`.

To switch from rule-based to LLM:
```bash
# Use LLM extraction instead of rule-based
uv run python scripts/etl_with_llm.py
uv run python src/kg/builder.py --input data/processed/extraction_results_llm.json --reset
```

### Adding New Custom Labels
Edit `src/utils/label_normalizer.py`:
```python
ALLOWED_PERSON_LABELS = {
    "資深理專", "新進理專", "高資產客戶", # ... add new label
}

ALLOWED_EVENT_LABELS = {
    "客戶不滿", "資產配置建議", # ... add new label
}
```

Then verify:
```bash
uv run python scripts/verify_labels.py
```

## Neo4j Access

- Browser: http://localhost:7474
- Credentials: neo4j / graphrag2024 (see docker-compose.yml)
- Ports: 7474 (HTTP), 7687 (Bolt)
- Data persistence: `./neo4j_data` directory (gitignored)

## Testing Strategy

### Unit Tests (To Be Implemented)
When writing tests:
1. Use pytest fixtures for Neo4j test database
2. Mock `neo4j_client` for unit tests of business logic
3. Integration tests should use `make start` + test data subset

### Evaluation Tests ✨ v1.3 (Implemented)
**Comprehensive evaluation framework** with golden answer sets:
- Run `make eval` to execute full evaluation suite
- Metrics: PersonaConsistency ≥0.85, ConflictRate ≤0.70 (30% reduction)
- 5 test scenarios covering persona queries, transactions, relationships, temporal chains
- See **Evaluation Framework** section above for details

## File Locations

### Core Modules
- Synthetic data generator: `data/generate_synthetic_data.py`
- Rule-based ETL extractor: `src/etl/extractor.py`
- LLM-based ETL extractor: `src/etl/llm_extractor.py` (v1.1+)
- Label normalizer: `src/utils/label_normalizer.py` (v1.2+)
- KG builder: `src/kg/builder.py`
- Schema definitions: `config/schema.py`
- Config management: `src/utils/config.py`
- Neo4j client: `src/utils/neo4j_client.py`
- Demo script: `src/demo.py`

### Evaluation Framework (src/eval/) ✨ v1.3
- Golden answer set: `src/eval/golden_answers.py`
- Metrics calculation: `src/eval/metrics.py`
- Main evaluation runner: `src/eval/run_evaluation.py`

### Utility Scripts (scripts/)
- `fetch_financial_news.py`: Download real news from NewsAPI (v1.2+)
- `nl_neo4j_chat.py`: Natural language query interface (v1.2+)
- `etl_with_llm.py`: Full LLM extraction pipeline
- `etl_with_llm_sample.py`: Test LLM extraction on 5 docs
- `verify_labels.py`: Validate custom label coverage
- `test_client_profiles.py`: Test client profile feature (v1.4+)
- `test_communication_records.py`: Test communication records feature (v1.4+)

### Data Directories
- `data/raw/`: Original JSON files (conversations.json, news.json, communications.json, client_profiles.json)
- `data/processed/`: ETL outputs (extraction_results.json, extraction_results_llm.json)
- `data/graphs/`: Versioned KG snapshots (future use)
- `data/indexes/`: Vector indexes (future LlamaIndex integration)
- `reports/`: Evaluation reports (evaluation_report_*.json) ✨ v1.3

## Key Documentation

- `README.md`: Project overview and quick start
- `QUICKSTART.md`: Step-by-step setup (5 minutes)
- `IMPLEMENTATION_REPORT.md`: Technical details and future roadmap
- `CHEATSHEET.md`: Cypher query examples and common commands
- `CHANGELOG.md`: Version history (v1.0 → v1.1 → v1.2 → v1.3 → v1.4)
- `docs/LLM_LABEL_EXTRACTION.md`: LLM label extraction guide (v1.1+)
- `docs/CLIENT_PROFILE_USAGE.md`: Client profile usage guide (v1.4+)
- `🎉_READY_TO_USE.md`: Immediate usage guide

## Version History

- **v1.4** (2025-10-13): Client profiles + communication logs (ClientProfile/Communication nodes, HAS_PROFILE/INITIATED_BY/RECEIVED_BY relationships, personalized + omnichannel insights)
- **v1.3** (2025-10-09): Complete evaluation framework (PersonaConsistency, ConflictRate, Golden Answers)
- **v1.2.1** (2025-10-09): Neo4j 5.x syntax fixes + No-Fabrication policy
- **v1.2** (2025-10-09): Real news fetching + NL query interface + label normalization
- **v1.1** (2025-10-08): LLM-based extraction + multi-label support
- **v1.0** (2025-10-08): Initial GraphRAG prototype (rule-based ETL, 6 node types, 7 relationships)

## Common Issues & Solutions

### Neo4j Connection Failed
```bash
# Check if Neo4j is running
docker compose ps

# Restart Neo4j
make stop && make start

# Verify connection
uv run python src/utils/neo4j_client.py
```

### Constraint Violations
```bash
# Reset database with constraints
uv run python src/kg/builder.py --reset --force
```

### LLM Extraction Costs
- GPT-4o-mini: ~$0.025 USD per 130 documents
- For budget control, test with `scripts/etl_with_llm_sample.py` first
- Alternative: Use rule-based extraction (`src/etl/extractor.py`)

### Label Explosion
- v1.2+ automatically normalizes labels via `label_normalizer.py`
- Check merged labels: `uv run python scripts/verify_labels.py`
- Edit allowed labels in `src/utils/label_normalizer.py`

## Development Workflow & Git Policy

### Core Development Principles ⚠️ CRITICAL

#### 1. Generalization First - No Ad-Hoc Solutions 🎯

**ALL feature requests and bug fixes MUST use generalized, reusable solutions. Avoid special-case implementations. Codex agents must always prioritize solutions that generalize; do not accept a special-case fix unless you can prove it generalizes across scenarios or the maintainer signs off.**

This principle ensures:
- **Maintainability**: Solutions work for current and future use cases
- **Scalability**: Code can handle new requirements without major refactoring
- **Consistency**: Similar problems solved in similar ways
- **Reduced Technical Debt**: No accumulation of special-case code

**Decision Framework**:
```
When implementing a feature, ask:
1. Can this solution handle similar cases in the future?
2. Is this configurable/extensible without code changes?
3. Would this require duplication for similar features?
4. Does this introduce coupling to specific data/logic?

If any answer is "No" → Redesign for generalization
```

**Examples**:

❌ **Bad (Ad-Hoc Solution)**:
```python
# Hard-coded special case for one specific query
def answer_customer_count_question(question: str):
    if "客戶數" in question:
        return "MATCH (p:Person) RETURN COUNT { (p)-[:INTERACTS_WITH]->() }"
    # What about other count queries? Copy-paste this?
```

✅ **Good (Generalized Solution)**:
```python
# Configurable schema guide + LLM generation
SCHEMA_GUIDE = """
計數語法：必須使用 COUNT {} 子查詢
範例：COUNT { (p)-[:REL]->(:Node) }
"""
# LLM learns pattern, handles all count queries
def generate_cypher(question: str, schema: str):
    return llm.generate(question, schema)
```

❌ **Bad (Special Case)**:
```python
# Only handles one specific label
def find_senior_advisors():
    return neo4j.query("MATCH (p:資深理專) RETURN p")

# Now what? Add find_junior_advisors()? find_vip_clients()?
```

✅ **Good (Generalized)**:
```python
# Generic label-based search
def find_by_custom_label(label: str, node_type: str = "Person"):
    return neo4j.query(f"MATCH (n:{node_type}:{label}) RETURN n")

# Works for all labels: 資深理專, 高資產客戶, etc.
```

❌ **Bad (Hard-Coded Logic)**:
```python
# Special handling for empty results per query type
if query_type == "customer_count":
    return "沒有客戶資料"
elif query_type == "product_recommendation":
    return "沒有推薦記錄"
# ... add 100 more elif?
```

✅ **Good (Unified Handling)**:
```python
# Generic empty result handler
def handle_empty_result(question: str):
    return f"資料庫中沒有找到關於「{extract_topic(question)}」的相關記錄。"
# Works for all query types
```

#### 2. Immediate Git Version Control After Edits ✅

- **After every file modification, capture the change in Git immediately.**  
  - Stage and commit (with descriptive message) before moving on to the next change.  
  - Never stack multiple unrelated edits into a single uncommitted state; keep history granular and reviewable.
- Push frequently so teammates and CI can react quickly.
- If a change is experimental, either commit to a feature branch or stash before continuing—never leave local edits undocumented.

> Rationale: frequent commits make rollbacks safer, keep code review focused, and ensure we never lose track of work in progress.

**Refactoring Trigger**:
If you find yourself:
- Writing `if specific_case:` for individual scenarios
- Copy-pasting code with minor modifications
- Hard-coding values that could be parameters
- Adding special cases to handle new requirements

→ **STOP and redesign for generalization**

#### 2. Documentation Update Rule

**Every code change MUST be accompanied by documentation updates and committed to GitHub.**

This is a mandatory workflow rule:

1. **Make Code Changes**: Implement new features, fix bugs, or refactor code
2. **Update Documentation**: Update ALL relevant documentation files:
   - `CLAUDE.md`: Architecture, commands, file locations
   - `README.md`: Project overview, quick start
   - `QUICKSTART.md`: Step-by-step setup guide
   - `CHEATSHEET.md`: Query examples, common commands
   - `CHANGELOG.md`: Version history and changes
   - `IMPLEMENTATION_REPORT.md`: Technical details (if architecture changes)
   - Inline code comments and docstrings

3. **Commit to GitHub**: Always commit both code and documentation together

### Git Commit Guidelines

```bash
# Check what files changed
git status
git diff

# Stage code and documentation together
git add src/ config/ scripts/ *.md docs/

# Commit with descriptive message
git commit -m "$(cat <<'EOF'
feat: add feature X with full documentation

Changes:
- Added feature X in src/module.py
- Updated CLAUDE.md with usage examples
- Updated README.md with new commands
- Added CHANGELOG.md entry for vX.Y

🤖 Generated with [Claude Code](https://claude.com/claude-code)

Co-Authored-By: Claude <noreply@anthropic.com>
EOF
)"

# Push to remote
git push origin main
```

### When to Update Which Docs

| Change Type | Update Files |
|-------------|--------------|
| **New Feature** | CLAUDE.md, README.md, CHANGELOG.md, relevant guides |
| **New Command/Script** | CLAUDE.md (Essential Commands), CHEATSHEET.md |
| **Architecture Change** | CLAUDE.md (Architecture), IMPLEMENTATION_REPORT.md |
| **Bug Fix** | CHANGELOG.md, inline comments |
| **New Config Option** | CLAUDE.md (Configuration), README.md, .env.sample |
| **New Dependencies** | README.md, requirements.txt, QUICKSTART.md |
| **Schema Change** | CLAUDE.md (Core Schema), config/schema.py docstrings |

### Documentation Standards

1. **Keep CLAUDE.md as Single Source of Truth**: For architectural decisions and development workflow
2. **Version Markers**: Use `✨ vX.Y+` to indicate when features were added
3. **Code Examples**: Always include working code snippets, not pseudocode
4. **Update Dates**: Maintain version history with dates in CHANGELOG.md
5. **Cross-References**: Link between related documentation files

### Pre-Commit Checklist

Before every commit, verify:
- [ ] Code changes work as expected
- [ ] All relevant `.md` files updated
- [ ] CHANGELOG.md has new entry (if applicable)
- [ ] Code has docstrings and comments
- [ ] Examples in documentation are tested
- [ ] Version numbers updated (if releasing)
- [ ] No secrets or API keys in code

### Example: Adding a New Script

```bash
# 1. Create the script
touch scripts/new_feature.py
# ... implement the feature ...

# 2. Update documentation
# - Add to CLAUDE.md under "Essential Commands" or "Utility Scripts"
# - Add usage example to CHEATSHEET.md
# - Add entry to CHANGELOG.md
# - Update README.md if it's a major feature

# 3. Commit everything together
git add scripts/new_feature.py CLAUDE.md CHEATSHEET.md CHANGELOG.md README.md
git commit -m "feat: add new_feature.py with documentation

- Implements new_feature functionality
- Updated CLAUDE.md with command reference
- Added examples to CHEATSHEET.md
- Updated CHANGELOG.md for v1.3

🤖 Generated with [Claude Code](https://claude.com/claude-code)

Co-Authored-By: Claude <noreply@anthropic.com>
"
```

**Remember**: Documentation is not optional. Undocumented code creates technical debt and makes future development harder. Always commit code and docs together!

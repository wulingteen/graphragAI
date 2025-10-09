.PHONY: help setup start stop clean install test demo eval eval-nl

help:
	@echo "GraphRAG 銀行理專專案指令："
	@echo "  make setup    - 初始化環境（複製 .env、安裝套件）"
	@echo "  make start    - 啟動 Neo4j"
	@echo "  make stop     - 停止 Neo4j"
	@echo "  make install  - 安裝 Python 套件"
	@echo "  make test     - 執行測試"
	@echo "  make demo     - 執行 Demo（vector vs graph 對比）"
	@echo "  make eval     - 執行圖結構評估（預定義 Cypher）"
	@echo "  make eval-nl  - 執行自然語言 RAG 評估（端到端，使用 LLM）"
	@echo "  make clean    - 清理資料與容器"

setup:
	@if [ ! -f .env ]; then cp .env.sample .env; echo "✓ .env 已建立，請編輯填入 API keys"; fi
	@python3 -m venv .venv || true
	@echo "✓ 虛擬環境已建立，請執行: source .venv/bin/activate"

install:
	uv pip install -r requirements.txt
	uv run python -m spacy download zh_core_web_sm

start:
	docker compose up -d
	@echo "✓ Neo4j 啟動中... 請等待 10 秒後前往 http://localhost:7474"
	@sleep 10

stop:
	docker compose down

clean:
	docker compose down -v
	rm -rf data/processed/* data/graphs/* data/indexes/* reports/*
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

test:
	pytest tests/ -v

demo:
	uv run python src/demo.py

eval:
	uv run python src/eval/run_evaluation.py

eval-nl:
	uv run python src/eval/run_nl_evaluation.py

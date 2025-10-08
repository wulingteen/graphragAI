#!/bin/bash
# 專案設置驗證腳本

echo "🔍 GraphRAG 專案設置驗證"
echo "======================================"

# 1. 檢查目錄結構
echo ""
echo "[1/6] 檢查目錄結構..."
DIRS=("data/raw" "data/processed" "src/etl" "src/kg" "src/utils" "config")
for dir in "${DIRS[@]}"; do
    if [ -d "$dir" ]; then
        echo "  ✓ $dir"
    else
        echo "  ✗ $dir (缺少)"
    fi
done

# 2. 檢查資料檔案
echo ""
echo "[2/6] 檢查資料檔案..."
if [ -f "data/raw/conversations.json" ]; then
    count=$(uv run python -c "import json; print(len(json.load(open('data/raw/conversations.json'))))")
    echo "  ✓ conversations.json ($count 筆)"
else
    echo "  ✗ conversations.json (請執行: uv run python data/generate_synthetic_data.py)"
fi

if [ -f "data/raw/news.json" ]; then
    count=$(uv run python -c "import json; print(len(json.load(open('data/raw/news.json'))))")
    echo "  ✓ news.json ($count 筆)"
else
    echo "  ✗ news.json"
fi

if [ -f "data/processed/extraction_results.json" ]; then
    count=$(uv run python -c "import json; print(len(json.load(open('data/processed/extraction_results.json'))))")
    echo "  ✓ extraction_results.json ($count 份文件)"
else
    echo "  ✗ extraction_results.json (請執行: uv run python src/etl/extractor.py)"
fi

# 3. 檢查環境變數
echo ""
echo "[3/6] 檢查環境配置..."
if [ -f ".env" ]; then
    echo "  ✓ .env 已建立"
    if grep -q "OPENAI_API_KEY=your_openai_api_key_here" .env; then
        echo "  ⚠️  OPENAI_API_KEY 尚未設置（進階功能需要）"
    fi
else
    echo "  ⚠️  .env 不存在（執行: cp .env.sample .env）"
fi

# 4. 檢查 Python 依賴
echo ""
echo "[4/6] 檢查 Python 依賴..."
DEPS=("pydantic" "neo4j" "python-dotenv")
for dep in "${DEPS[@]}"; do
    if uv run python -c "import $dep" 2>/dev/null; then
        echo "  ✓ $dep"
    else
        echo "  ✗ $dep (請執行: uv pip install $dep)"
    fi
done

# 5. 檢查 Docker
echo ""
echo "[5/6] 檢查 Docker 與 Neo4j..."
if command -v docker &> /dev/null; then
    echo "  ✓ Docker 已安裝"

    if docker ps | grep -q "graphrag-neo4j"; then
        echo "  ✓ Neo4j 容器運行中"
    else
        echo "  ⚠️  Neo4j 容器未運行（執行: make start）"
    fi
else
    echo "  ✗ Docker 未安裝"
fi

# 6. 檢查核心腳本
echo ""
echo "[6/6] 檢查核心腳本..."
SCRIPTS=("src/etl/extractor.py" "src/kg/builder.py" "src/demo.py" "src/utils/neo4j_client.py")
for script in "${SCRIPTS[@]}"; do
    if [ -f "$script" ]; then
        echo "  ✓ $script"
    else
        echo "  ✗ $script"
    fi
done

# 總結
echo ""
echo "======================================"
echo "✅ 驗證完成！"
echo ""
echo "📝 下一步："
echo "  1. 如果 Neo4j 未運行: make start"
echo "  2. 如果缺少資料: uv run python data/generate_synthetic_data.py"
echo "  3. 如果未抽取: uv run python src/etl/extractor.py"
echo "  4. 建構 KG: uv run python src/kg/builder.py --reset"
echo "  5. 執行 Demo: make demo"
echo ""

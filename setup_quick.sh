#!/bin/bash
# 快速設置腳本（不需完整虛擬環境）

echo "🔧 安裝核心依賴（使用 pip3）..."

pip3 install --user pydantic python-dotenv neo4j 2>/dev/null || {
    echo "⚠️  部分套件安裝失敗，請手動執行："
    echo "  pip3 install pydantic python-dotenv neo4j"
    exit 1
}

echo "✓ 核心依賴已安裝"
echo ""
echo "📝 下一步："
echo "  1. 複製 .env: cp .env.sample .env"
echo "  2. 編輯 .env 填入 OPENAI_API_KEY（選填）"
echo "  3. 啟動 Neo4j: make start"
echo "  4. 測試連線: python3 src/utils/neo4j_client.py"

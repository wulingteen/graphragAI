#!/bin/bash
# Neo4j 狀態檢查腳本

echo "🔍 檢查 Neo4j 狀態..."
echo "================================"

# 檢查容器狀態
if docker ps --filter "name=graphrag-neo4j" --format "{{.Names}}" | grep -q "graphrag-neo4j"; then
    echo "✅ 容器運行中"
    docker ps --filter "name=graphrag-neo4j" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

    echo ""
    echo "🌐 連線資訊："
    echo "  Browser: http://localhost:7474"
    echo "  帳號: neo4j / graphrag2024"

    echo ""
    echo "📊 容器日誌（最後 10 行）："
    docker logs graphrag-neo4j --tail 10

    echo ""
    echo "✅ 可以執行: uv run python src/utils/neo4j_client.py"

elif docker ps -a --filter "name=graphrag-neo4j" --format "{{.Names}}" | grep -q "graphrag-neo4j"; then
    echo "⚠️  容器存在但未運行"
    docker ps -a --filter "name=graphrag-neo4j" --format "table {{.Names}}\t{{.Status}}"
    echo ""
    echo "嘗試啟動: docker start graphrag-neo4j"

else
    echo "⏳ 容器尚未建立"

    # 檢查下載進度
    if [ -f /tmp/neo4j-start.log ]; then
        echo ""
        echo "📥 下載進度（最後 5 行）："
        tail -5 /tmp/neo4j-start.log
        echo ""
        echo "完整日誌: tail -f /tmp/neo4j-start.log"
    else
        echo ""
        echo "請執行: make start"
    fi
fi

echo "================================"

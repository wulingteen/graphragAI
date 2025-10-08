# Neo4j 啟動狀態

## 🔄 當前狀態

Neo4j 映像檔（143.7MB）正在背景下載與啟動中...

## 📊 檢查進度

```bash
# 查看下載日誌
tail -f /tmp/neo4j-start.log

# 檢查容器狀態
docker ps -a | grep neo4j

# 檢查映像下載
docker images | grep neo4j

# 測試連線（容器啟動後）
docker logs graphrag-neo4j

# 快速驗證（容器運行後）
uv run python src/utils/neo4j_client.py
```

## ⏰ 預計等待時間

- **映像下載**: 2-5 分鐘（視網速而定）
- **容器啟動**: 10-20 秒
- **Neo4j 初始化**: 10 秒

**總計**: 約 3-6 分鐘

## ✅ 啟動成功指標

```bash
# 應該看到這樣的輸出
$ docker ps --filter "name=graphrag-neo4j"
CONTAINER ID   IMAGE                     STATUS         PORTS
abc123...      neo4j:5.15-community     Up 30 seconds  0.0.0.0:7474->7474/tcp, 0.0.0.0:7687->7687/tcp
```

## 🌐 連線資訊

啟動成功後前往：
- **Neo4j Browser**: http://localhost:7474
- **使用者名稱**: neo4j
- **密碼**: graphrag2024

## 🐛 故障排除

### 如果容器無法啟動

```bash
# 查看詳細日誌
docker logs graphrag-neo4j

# 重新啟動
make stop
make start

# 或手動操作
docker compose down
docker compose up -d
```

### 如果埠被佔用

```bash
# 檢查 7474/7687 埠
lsof -i :7474
lsof -i :7687

# 停止佔用的程序或修改 docker-compose.yml 的埠設定
```

## 📝 修正記錄

- ✅ 修正 `docker-compose` → `docker compose`（V2 語法）
- ✅ 移除 `version: '3.8'`（已過時）
- ✅ 新增 `name: graphrag-banking`（專案名稱）
- ✅ 修正 `data/generate_synthetic_data.py` 路徑

## 🔜 下一步

等待 Neo4j 完全啟動後：

```bash
# 1. 生成資料（如果還沒有）
uv run python data/generate_synthetic_data.py

# 2. 執行 ETL
uv run python src/etl/extractor.py

# 3. 建構知識圖譜
uv run python src/kg/builder.py --reset

# 4. 執行 Demo
make demo
```

---

**最後更新**: 2025-10-08 13:00
**狀態**: 🔄 下載中

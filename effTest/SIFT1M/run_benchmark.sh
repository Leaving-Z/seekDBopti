#!/bin/bash

# ==========================================
# 极简自动化压测流水线 (适配 SeekDB 参数版)
# ==========================================
OBSERVER_BIN="../observer"
DATA_DIR="./tmp_seekdb_data"
LOG_FILE="./observer.log"
PYTHON_SCRIPT="my_benchmark.py"

# 1. 定义清理函数
cleanup() {
    echo -e "\n🧹 收到终止信号或任务结束，正在清理现场..."
    if [ -n "$OBSERVER_PID" ]; then
        kill -9 $OBSERVER_PID 2>/dev/null || true
    fi
    echo "✨ 进程和数据目录已清理。日志保留在 $LOG_FILE"
    exit 0 
}

trap cleanup EXIT INT TERM

# 2. 启动环境
echo "🚀 正在后台启动 observer..."
rm -rf $DATA_DIR && mkdir -p $DATA_DIR

# 【关键修改】：使用 SeekDB 专属的启动参数
# --nodaemon: 保持在前台运行（通过最后的 & 放入后台），方便脚本抓取准确的 PID
# --parameter: 限制初始数据文件和日志文件大小，防止撑爆本地磁盘
$OBSERVER_BIN -P 2881 \
              --base-dir $DATA_DIR \
              --data-dir $DATA_DIR/store \
              --redo-dir $DATA_DIR/redo \
              --parameter datafile_size=2G \
              --parameter log_disk_size=2G \
              --nodaemon > $LOG_FILE 2>&1 &
OBSERVER_PID=$!

# 3. 智能轮询等待数据库就绪
echo "⏳ 等待数据库端口就绪 (初次建库可能需要 10-30 秒)..."
while ! mysql -h 127.0.0.1 -P 2881 -u root -e "SELECT 1;" > /dev/null 2>&1; do
    if ! kill -0 $OBSERVER_PID 2>/dev/null; then
        echo -e "\n❌ 致命错误：observer 进程启动失败或已崩溃！"
        echo "💡 请立刻查看日志寻找原因: cat $LOG_FILE"
        exit 1 
    fi
    sleep 1
done
echo "✅ 数据库已就绪！"

# 初始化数据库
mysql -h 127.0.0.1 -P 2881 -u root -e "CREATE DATABASE IF NOT EXISTS test;"

# 4. 执行你的压测逻辑
echo "⚡ 开始执行 Python 压测脚本: $PYTHON_SCRIPT"
echo "--------------------------------------------------"
python3 $PYTHON_SCRIPT
echo "--------------------------------------------------"
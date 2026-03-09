import struct
import numpy as np
import pymysql
import time
import sys

def read_fvecs(file_path):
    print(f"正在读取数据集: {file_path} ...")
    vectors = []
    with open(file_path, 'rb') as f:
        while True:
            dim_bytes = f.read(4)
            if not dim_bytes: break
            dim = struct.unpack('i', dim_bytes)[0]
            vec = struct.unpack('f' * dim, f.read(4 * dim))
            vectors.append(list(vec))
    return np.array(vectors)

def run_benchmark():
    # 数据集路径（根据你的 run_test.sh 下载路径对齐）
    BASE_PATH = 'siftsmall/siftsmall_base.fvecs'
    QUERY_PATH = 'siftsmall/siftsmall_query.fvecs'
    
    try:
        base_vectors = read_fvecs(BASE_PATH)
        query_vectors = read_fvecs(QUERY_PATH)
    except FileNotFoundError:
        print("❌ 错误: 找不到数据集，请确保已经运行了下载步骤。")
        return

    # 连接数据库
    conn = pymysql.connect(
        host='127.0.0.1', port=2881, user='root', password='', 
        database='test', autocommit=True
    )
    cursor = conn.cursor()


    create_sql = """
    CREATE TABLE sift_table (
        id INT PRIMARY KEY,
        emb VECTOR(128),
        VECTOR INDEX idx_vec (emb) WITH(DISTANCE=l2, TYPE=hnsw, LIB=vsag)
    ) ORGANIZATION = HEAP;
    """
    cursor.execute(create_sql)

    # 2. 批量插入压测
    print(f"🚀 开始插入 {len(base_vectors)} 条向量...")
    start_insert = time.time()
    for i, vec in enumerate(base_vectors):
        # 转换为官方要求的字符串格式: [0.1, 0.2, ...]
        vec_str = "[" + ",".join(map(str, vec)) + "]"
        sql = f"INSERT INTO sift_table (id, emb) VALUES ({i}, '{vec_str}')"
        cursor.execute(sql)
        if (i + 1) % 1000 == 0:
            print(f"已完成: {i + 1}/{len(base_vectors)}...")
    
    insert_duration = time.time() - start_insert
    print(f"✅ 插入耗时: {insert_duration:.2f} 秒 (TPS: {len(base_vectors)/insert_duration:.2f})")

    # 3. 检索压测 (Top-10)
    print(f"🔎 开始执行 {len(query_vectors)} 次向量检索...")
    latencies = []
    for q_vec in query_vectors:
        q_str = "[" + ",".join(map(str, q_vec)) + "]"
        # 使用 APPROXIMATE 关键字启用 HNSW 索引查询
        sql = f"SELECT id FROM sift_table ORDER BY L2_DISTANCE(emb, '{q_str}') APPROXIMATE LIMIT 10;"
        
        t_start = time.time()
        cursor.execute(sql)
        cursor.fetchall()
        latencies.append(time.time() - t_start)

    # 4. 输出成绩单
    avg_latency = (sum(latencies) / len(latencies)) * 1000
    qps = 1.0 / (sum(latencies) / len(latencies))
    
    print("\n" + "="*40)
    print("📊 SeekDB 基准测试结果报告")
    print("="*40)
    print(f"底库规模: {len(base_vectors)}")
    print(f"插入吞吐: {len(base_vectors)/insert_duration:.2f} rows/sec")
    print(f"平均查询延迟: {avg_latency:.2f} ms")
    print(f"查询吞吐量 (QPS): {qps:.2f}")
    print("="*40)

    cursor.close()
    conn.close()

if __name__ == "__main__":
    run_benchmark()
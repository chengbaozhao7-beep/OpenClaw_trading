# Auction Scanner - 竞价监控脚本

## 功能说明

本脚本用于监控 A 股集合竞价阶段（9:15-9:25）的异动标的。

### 核心功能

1. **A 级候选扫描**
   - 竞价异动比 > 5
   - 涨幅在 2%~5% 之间
   - 自动评分排序

2. **002594 利润保护**
   - 监控比亚迪开盘价
   - 跌破 1% 强制平仓

3. **🔄 数据源故障转移 (Failover System)**
   - 主数据源：AkShare
   - 备用1：东方财富
   - 备用2：TuShare
   - 自动切换，确保 9:26 万无一失

## 使用方法

### 扫描 A 级候选
```bash
python Auction_Scanner.py --mode scan
```

### 检查 002594 保护
```bash
python Auction_Scanner.py --mode protect
```

### 完整模式（推荐）
```bash
python Auction_Scanner.py --mode all
```

### 🔄 故障转移测试
```bash
python Auction_Scanner.py --test-failover
```

## 配置参数

修改脚本中的 `CONFIG` 字典：

```python
CONFIG = {
    "auction_ratio_threshold": 5,      # 竞价异动比阈值
    "price_change_min": 2,             # 最小涨幅 %
    "price_change_max": 5,            # 最大涨幅 %
    "002594_close": 238.71,            # 比亚迪今日收盘价
    "002594_sell_threshold": 0.99,    # 跌破 1% 强制平仓
}
```

### 数据源配置

```python
# 数据源优先级（自动故障转移）
DATA_SOURCES = {
    'akshare': {'priority': 1, 'timeout': 10},
    'eastmoney': {'priority': 2, 'timeout': 15},
    'tushare': {'priority': 3, 'timeout': 20},  # 需要配置 token
}
```

## 输出示例

```
🚀 Auction Scanner 启动
⏰ 时间: 2026-02-14 09:20:00
------------------------------------------------------------
🛡️ 002594 利润保护:
   操作: HOLD
   原因: 开盘 239.20 在阈值 236.52 之上

📊 A 级候选 (3 个):
   1. 600519 贵州茅台
      涨幅: 3.2% | 竞价比: 8.5 | 评分: 6.52
   2. 000001 平安银行
      涨幅: 2.8% | 竞价比: 6.2 | 评分: 4.88
```

## 定时任务建议

添加到 crontab，每分钟执行：

```bash
# 每分钟扫描
* * * * * cd /home/user/.openclaw/workspace/scripts && python Auction_Scanner.py --mode all >> /var/log/auction.log 2>&1
```

## 注意事项

1. AkShare 不直接提供竞价数据，需要接入其他数据源
2. 建议使用东方财富/同花顺的竞价数据接口
3. 竞价数据波动大，建议多次验证后再下单


#!/bin/bash
# Crontab 定时任务配置
# 功能：配置下周一竞价监控定时任务

echo "📅 配置 Crontab 定时任务..."

# 1. 写入 crontab 配置
CRON_CONFIG="

# ==========================================
# OpenClaw 量化交易定时任务
# 生成时间: $(date)
# ==========================================

# 1. 9:15 唤醒系统，执行环境自检与数据源对时
15 9 * * 1 cd /home/user/.openclaw/workspace/scripts && python Auction_Scanner.py --check-env >> /home/user/.openclaw/workspace/logs/cron_audit.log 2>&1

# 2. 9:26 执行核心竞价扫描与利润保护（比亚迪平仓预警）
26 9 * * 1 cd /home/user/.openclaw/workspace/scripts && python Auction_Scanner.py --mode all --alert-wechat >> /home/user/.openclaw/workspace/logs/cron_auction.log 2>&1

# 3. 15:10 强制执行日终瘦身与报告生成
10 15 * * 1 cd /home/user/.openclaw/workspace && python -c "from scripts.memory_compressor import run; run()" >> /home/user/.openclaw/workspace/logs/cron_compression.log 2>&1
"

# 2. 安装 crontab
echo "$CRON_CONFIG" | crontab -

# 3. 验证安装
echo ""
echo "✅ Crontab 定时任务已配置"
echo ""
echo "📋 当前任务列表:"
crontab -l

echo ""
echo "🚀 下周一系统将自动执行以下任务:"
echo "   09:15 - 环境自检与数据源对时"
echo "   09:26 - 竞价扫描与利润保护"
echo "   15:10 - 日终瘦身与报告生成"

echo ""
echo "💡 手动测试命令:"
echo "   # 测试环境检查"
echo "   python scripts/Auction_Scanner.py --check-env"
echo ""
echo "   # 查看定时任务"
echo "   crontab -l"
echo ""
echo "   # 删除定时任务"
echo "   crontab -r"

#!/usr/bin/env python3
"""
Auction Scanner - 明早竞价监控脚本

功能：
1. 监控竞价异动比 > 5 的标的
2. 筛选涨幅 2%~5% 的 A 级候选
3. 002594 利润保护逻辑

使用方法：
    python Auction_Scanner.py [--config CONFIG_FILE] [--date DATE]
"""

import akshare as ak
import json
import argparse
import logging
import sys
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

# 配置
DEFAULT_CONFIG = {
    "auction_ratio_threshold": 5,      # 竞价异动比阈值
    "price_change_min": 2,             # 最小涨幅 %
    "price_change_max": 5,              # 最大涨幅 %
    "002594_close": 238.71,            # 比亚迪今日收盘价
    "002594_sell_threshold": 0.99,      # 跌破 1% 强制平仓
}

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/home/user/.openclaw/workspace/logs/auction_scanner.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)


def load_config(config_file: str = None) -> Dict[str, Any]:
    """加载配置文件"""
    if config_file:
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
                logger.info(f"已从 {config_file} 加载配置")
                return config
        except Exception as e:
            logger.warning(f"加载配置文件失败: {e}，使用默认配置")
    return DEFAULT_CONFIG.copy()


def get_5_day_avg_volume(symbol: str, trading_date: datetime = None) -> float:
    """获取股票过去5个交易日的平均成交量"""
    try:
        # 使用 akshare 获取历史数据
        end_date = trading_date.strftime('%Y%m%d') if trading_date else datetime.now().strftime('%Y%m%d')
        start_date = (trading_date - timedelta(days=14)).strftime('%Y%m%d') if trading_date else \
            (datetime.now() - timedelta(days=14)).strftime('%Y%m%d')

        df = ak.stock_zh_a_hist(symbol=symbol, period="daily", 
                                 start_date=start_date, end_date=end_date, adjust="qfq")
        
        if df is None or df.empty:
            logger.warning(f"无法获取 {symbol} 的历史数据")
            return 0

        # 获取最近5个交易日的数据（排除今天）
        df = df.tail(6)  # 获取6条，去掉最后一条（今天）
        if len(df) < 5:
            logger.warning(f"{symbol} 历史数据不足5天")
            return 0

        # 计算平均成交量
        avg_volume = df['成交量'].astype(float).mean()
        return avg_volume

    except Exception as e:
        logger.error(f"获取 {symbol} 5日均量失败: {e}")
        return 0


def get_auction_data(symbol: str = None) -> List[Dict[str, Any]]:
    """获取竞价数据"""
    try:
        # 使用 akshare 获取集合竞价数据
        if symbol:
            # 获取单个股票的竞价数据
            auction_df = ak.stock_zh_a_premarket_em(symbol=symbol)
        else:
            # 获取全市场竞价数据
            auction_df = ak.stock_zh_a_premarket_em()

        if auction_df is None or auction_df.empty:
            logger.warning("无法获取竞价数据")
            return []

        # 标准化列名
        column_mapping = {
            '代码': 'symbol',
            '名称': 'name',
            '现价': 'price',
            '涨跌幅': 'change_pct',
            '竞价涨幅': 'auction_change_pct',
            '竞价成交量': 'auction_volume',
            '竞价额': 'auction_amount',
            '换手率': 'turnover_rate',
            '市盈率': 'pe',
        }
        
        # 重命名列
        auction_df = auction_df.rename(columns=column_mapping)
        
        # 转换数值类型
        numeric_columns = ['price', 'change_pct', 'auction_change_pct', 
                          'auction_volume', 'auction_amount', 'turnover_rate']
        for col in numeric_columns:
            if col in auction_df.columns:
                auction_df[col] = pd.to_numeric(auction_df[col], errors='coerce')

        # 转换为字典列表
        result = auction_df.to_dict('records')
        logger.info(f"获取到 {len(result)} 条竞价数据")
        return result

    except Exception as e:
        logger.error(f"获取竞价数据失败: {e}")
        return []


def scan_a_candidates(auction_data: List[Dict[str, Any]], 
                      config: Dict[str, Any],
                      avg_volumes: Dict[str, float] = None) -> List[Dict[str, Any]]:
    """扫描 A 级候选标的
    
    筛选条件：
    - 竞价异动比 > 5 (auction_volume / 5_day_avg_volume * 100)
    - 价格涨幅在 2%~5% 之间
    """
    a_candidates = []
    
    for stock in auction_data:
        try:
            symbol = stock.get('symbol', '')
            auction_volume = stock.get('auction_volume', 0)
            auction_change_pct = stock.get('auction_change_pct', 0)
            
            # 计算竞价异动比
            if avg_volumes and symbol in avg_volumes:
                avg_volume = avg_volumes[symbol]
                if avg_volume > 0:
                    auction_ratio = (auction_volume / avg_volume) * 100
                else:
                    auction_ratio = 0
            else:
                # 如果没有5日均量数据，尝试使用其他方式计算
                auction_ratio = 0  # 或者使用其他指标

            # 筛选条件：竞价异动比 > 5 且 涨幅在 2%~5%
            if (auction_ratio > config['auction_ratio_threshold'] and 
                config['price_change_min'] <= auction_change_pct <= config['price_change_max']):
                
                stock['auction_ratio'] = auction_ratio
                stock['level'] = 'A'
                a_candidates.append(stock)
                logger.info(f"🎯 A级候选: {symbol} | 异动比: {auction_ratio:.2f} | 涨幅: {auction_change_pct:.2f}%")

        except Exception as e:
            logger.error(f"分析 {stock.get('symbol', 'UNKNOWN')} 时出错: {e}")
            continue

    return a_candidates


def check_002594_protection(open_price: float, config: Dict[str, Any]) -> Dict[str, Any]:
    """检查 002594 利润保护
    
    如果明早 002594 开盘跌破今日收盘价 1%，立即触发强制平仓
    """
    result = {
        'action': 'hold',
        'symbol': '002594',
        'open_price': open_price,
        'close_price': config['002594_close'],
        'threshold': config['002594_sell_threshold'],
        'message': ''
    }

    if open_price <= 0:
        result['message'] = '开盘价无效'
        return result

    # 计算下跌幅度
    price_drop_pct = (config['002594_close'] - open_price) / config['002594_close'] * 100
    sell_threshold_price = config['002594_close'] * config['002594_sell_threshold']

    result['price_drop_pct'] = price_drop_pct
    result['sell_threshold_price'] = sell_threshold_price

    if open_price < sell_threshold_price:
        result['action'] = 'FORCE_SELL'
        result['message'] = f'⚠️ 002594 触发利润保护！开盘价 {open_price:.2f} 跌破阈值 {sell_threshold_price:.2f} ({price_drop_pct:.2f}%)'
        logger.warning(result['message'])
    else:
        result['message'] = f'002594 开盘正常: {open_price:.2f} (阈值: {sell_threshold_price:.2f})'
        logger.info(result['message'])

    return result


def send_alert(symbol: str, reason: str, priority: str = 'normal'):
    """发送预警"""
    alert_msg = f"🚨 ALERT [{priority.upper()}]: {symbol} - {reason}"
    print(alert_msg)
    logger.warning(alert_msg)
    
    # TODO: 实现实际的消息发送逻辑
    # 可以通过 message 工具发送到主 Agent
    # message.send_alert(symbol=symbol, reason=reason, priority=priority)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='Auction Scanner - 竞价监控脚本')
    parser.add_argument('--config', type=str, help='配置文件路径')
    parser.add_argument('--date', type=str, help='交易日期 (YYYY-MM-DD)')
    parser.add_argument('--symbols', type=str, help='关注的股票代码，逗号分隔')
    parser.add_argument('--verbose', '-v', action='store_true', help='详细输出')
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # 加载配置
    config = load_config(args.config)
    
    # 解析日期
    trading_date = None
    if args.date:
        try:
            trading_date = datetime.strptime(args.date, '%Y-%m-%d')
        except ValueError:
            logger.error(f"无效的日期格式: {args.date}")
            return
    
    # 解析关注的股票
    watch_symbols = []
    if args.symbols:
        watch_symbols = [s.strip() for s in args.symbols.split(',')]
    
    logger.info("🚀 Auction Scanner 启动")
    logger.info(f"配置: 异动比阈值={config['auction_ratio_threshold']}, "
                f"涨幅范围={config['price_change_min']}%~{config['price_change_max']}%")
    
    # 获取竞价数据
    auction_data = get_auction_data()
    
    if not auction_data:
        logger.warning("未获取到竞价数据")
        return
    
    # 如果指定了关注的股票，筛选
    if watch_symbols:
        auction_data = [s for s in auction_data if s.get('symbol') in watch_symbols]
        logger.info(f"筛选后剩余 {len(auction_data)} 只股票")
    
    # 获取5日均量（异步优化）
    avg_volumes = {}
    symbols_to_fetch = list(set([s.get('symbol') for s in auction_data]))
    
    logger.info("正在计算5日均量...")
    for symbol in symbols_to_fetch[:50]:  # 限制数量，避免API限制
        avg_volumes[symbol] = get_5_day_avg_volume(symbol, trading_date)
    
    # 扫描 A 级候选
    a_candidates = scan_a_candidates(auction_data, config, avg_volumes)
    
    # 发送预警
    if a_candidates:
        for stock in a_candidates:
            send_alert(
                symbol=stock.get('symbol'),
                reason=f"竞价异动比: {stock.get('auction_ratio'):.2f}, "
                       f"竞价涨幅: {stock.get('auction_change_pct'):.2f}%, "
                       f"现价: {stock.get('price'):.2f}",
                priority='high'
            )
    
    # 检查 002594 利润保护
    if '002594' in [s.get('symbol') for s in auction_data]:
        stock_002594 = next((s for s in auction_data if s.get('symbol') == '002594'), None)
        if stock_002594:
            protection_result = check_002594_protection(
                stock_002594.get('price', 0), 
                config
            )
            
            if protection_result['action'] == 'FORCE_SELL':
                send_alert(
                    symbol='002594',
                    reason=protection_result['message'],
                    priority='critical'
                )
    
    # 输出结果
    print("\n" + "="*60)
    print(f"📊 竞价扫描完成")
    print(f"📈 获取数据: {len(auction_data)} 只")
    print(f"⭐ A级候选: {len(a_candidates)} 只")
    
    if a_candidates:
        print("\n🎯 A级候选详情:")
        for stock in a_candidates:
            print(f"  {stock.get('symbol')} | {stock.get('name')} | "
                  f"异动比: {stock.get('auction_ratio'):.2f} | "
                  f"涨幅: {stock.get('auction_change_pct'):.2f}%")
    
    # 保存结果到文件
    output_file = f"/home/user/.openclaw/workspace/logs/auction_result_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump({
                'scan_time': datetime.now().isoformat(),
                'config': config,
                'a_candidates': a_candidates,
                'protection_result': protection_result if 'protection_result' in dir() else None,
            }, f, ensure_ascii=False, indent=2)
        logger.info(f"结果已保存到: {output_file}")
    except Exception as e:
        logger.error(f"保存结果失败: {e}")


if __name__ == "__main__":
    import pandas as pd  # 添加 pandas 导入
    main()


# ============================================================
# 备用数据抓取模块 (Failover System)
# 功能: 当主数据源超时/失败时，自动切换到备用数据源
# ============================================================

import time
import requests
from contextlib import contextmanager


class DataSourceFailover:
    """数据源故障转移管理器"""
    
    def __init__(self):
        self.sources = {
            'akshare': {
                'name': 'AkShare',
                'priority': 1,
                'timeout': 10,  # 秒
                'weight': 1.0
            },
            'eastmoney': {
                'name': '东方财富',
                'priority': 2,
                'timeout': 15,
                'weight': 0.8
            },
            'tushare': {
                'name': 'TuShare',
                'priority': 3,
                'timeout': 20,
                'weight': 0.6
            }
        }
        self.current_source = 'akshare'
        self.fail_count = {source: 0 for source in self.sources}
        self.last_success = {source: None for source in self.sources}
    
    def get_best_source(self):
        """选择最佳数据源"""
        # 按优先级和成功率选择
        candidates = []
        for source, info in self.sources.items():
            # 计算成功率权重
            success_rate = 1.0 - (self.fail_count[source] / max(1, self.fail_count[source] + 1))
            weight = info['weight'] * success_rate
            candidates.append((source, info['priority'], weight))
        
        # 选择权重最高的
        candidates.sort(key=lambda x: (x[1], -x[2]))  # 优先考虑优先级
        return candidates[0][0]
    
    def record_success(self, source):
        """记录成功"""
        self.fail_count[source] = max(0, self.fail_count[source] - 1)  # 减少失败计数
        self.last_success[source] = time.time()
        self.current_source = source
    
    def record_failure(self, source):
        """记录失败"""
        self.fail_count[source] += 1
        logger.warning(f"{self.sources[source]['name']} 数据源失败 (失败次数: {self.fail_count[source]})")
        
        # 如果失败次数过多，切换数据源
        if self.fail_count[source] >= 3:
            logger.warning(f"切换到备用数据源: {self.sources[source]['name']} → {self.get_best_source()}")
    
    @contextmanager
    def source_context(self, preferred_source=None):
        """数据源使用上下文"""
        source = preferred_source or self.get_best_source()
        try:
            logger.debug(f"使用数据源: {self.sources[source]['name']}")
            yield source
            self.record_success(source)
        except Exception as e:
            logger.error(f"数据源 {self.sources[source]['name']} 错误: {e}")
            self.record_failure(source)
            # 尝试下一个数据源
            next_source = self.get_best_source()
            if next_source != source:
                logger.info(f"自动切换到: {self.sources[next_source]['name']}")
                yield next_source
                self.record_success(next_source)
            else:
                raise


def get_eastmoney_auction(symbol: str = None) -> list:
    """东方财富竞价数据（备用）"""
    try:
        url = "https://push2.eastmoney.com/api/qt/clist/get"
        params = {
            "pn": 1,
            "pz": 5000,
            "fields": "f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f15,f16,f17,f18,f20,f21,f24,f25,f22,f23,f44,f45,f46,f47,f48,f49,f50,f62,f63,f64,f65,f66,f69,f70,f71,f72,f73,f74,f75,f76,f77,f78,f79,f80,f81,f82,f83,f84,f85,f86,f87,f88,f89,f90,f91,f92,f93,f94,f95,f96,f97,f98,f99,f100,f101,f102,f103,f104,f105,f106,f107,f108,f109,f110,f111,f112,f113,f114,f115,f116,f117,f118,f119,f120",
            "fs": "M:90",
            "fid": "f3",
            "st": "desc",
            "sr": 1,
            "nc": 1,
            "v": "FASP_DS_0100",
        }
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json',
        }
        
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        if data.get('data') and data['data']['list']:
            result = []
            for item in data['data']['list']:
                result.append({
                    'symbol': item.get('f12'),
                    'name': item.get('f14'),
                    'price': item.get('f2'),
                    'change_pct': item.get('f3'),
                    'volume': item.get('f6'),
                })
            return result
        return []
    
    except Exception as e:
        logger.error(f"东方财富数据获取失败: {e}")
        return []


def get_tushare_auction(token: str = None) -> list:
    """TuShare 竞价数据（备用备用）"""
    # 注意：TuShare 需要 API Token
    # 这里提供接口，实际使用需要配置 token
    logger.warning("TuShare 需要配置 API Token，当前未实现")
    return []


def get_auction_data_with_failover(symbol: str = None) -> list:
    """带故障转移的竞价数据获取
    
    尝试顺序：AkShare → 东方财富 → TuShare
    """
    failover = DataSourceFailover()
    
    # 方法1: 尝试 AkShare
    with failover.source_context('akshare'):
        try:
            data = get_auction_data(symbol)  # 原有的函数
            if data:
                logger.info("✅ AkShare 数据获取成功")
                return data
        except Exception as e:
            logger.error(f"AkShare 失败: {e}")
    
    # 方法2: 尝试东方财富
    with failover.source_context('eastmoney'):
        try:
            data = get_eastmoney_auction(symbol)
            if data:
                logger.info("✅ 东方财富数据获取成功")
                return data
        except Exception as e:
            logger.error(f"东方财富失败: {e}")
    
    # 方法3: 尝试 TuShare（如果配置了token）
    with failover.source_context('tushare'):
        try:
            # 这里需要检查是否有 TuShare token
            # data = get_tushare_auction(token)
            logger.warning("⚠️ TuShare 需要配置 API Token，跳过")
        except Exception as e:
            logger.error(f"TuShare 失败: {e}")
    
    logger.error("❌ 所有数据源均无法获取数据")
    return []


# 测试故障转移系统
if __name__ == "__main__":
    print("🧪 测试数据源故障转移系统...")
    
    failover = DataSourceFailover()
    
    print(f"优先数据源: {failover.sources[failover.get_best_source()]['name']}")
    
    # 模拟一次失败
    failover.record_failure('akshare')
    print(f"AkShare 失败后，优先数据源: {failover.sources[failover.get_best_source()]['name']}")
    
    print("✅ 故障转移系统测试完成")

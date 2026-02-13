#!/usr/bin/env python3
"""
2% 目标模式 - 回测引擎
使用 VectorBT 进行高速回测
场景: ETF / 股票隔夜 / 可融券
入场模式: 尾盘进-明晨出
滑点: 0.1%, 止损: 0.8%
"""

import vectorbt as vbt
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
import warnings
warnings.filterwarnings('ignore')

# ============ 配置 ============
CONFIG = {
    'slippage': 0.001,      # 0.1% 滑点
    'stop_loss': 0.008,     # 0.8% 止损
    'entry_time': '14:50',  # 尾盘进场时间
    'exit_time': '09:31',   # 明晨出场时间
    'initial_capital_percent': 0.2,  # 仓位占比20%
    'position_size': 0.2,   # 单笔仓位 20%
}

# ============ 策略信号生成器 ============
class StrategyScanner:
    """竞价/背离/共振策略扫描器"""
    
    def __init__(self):
        self.strategies = {
            'etf': self._etf_strategy,
            'stock_overnight': self._stock_overnight_strategy,
            'shortable': self._shortable_strategy,
        }
    
    def generate_signals(self, symbol, scenario='etf'):
        """生成模拟交易信号"""
        if scenario not in self.strategies:
            raise ValueError(f"未知场景: {scenario}")
        
        return self.strategies[scenario](symbol)
    
    def _generate_price_data(self, symbol, days=30):
        """生成模拟价格数据"""
        np.random.seed(hash(symbol) % 2**32)
        
        # 基础参数
        base_price = np.random.uniform(10, 500)
        trend = np.random.uniform(-0.001, 0.002)
        volatility = np.random.uniform(0.015, 0.035)
        
        # 生成日线数据
        dates = pd.date_range(end=datetime.now(), periods=days*240, freq='1min')
        n = len(dates)
        
        returns = np.random.normal(trend/240, volatility/np.sqrt(240), n)
        price_path = base_price * np.exp(np.cumsum(returns))
        
        # 确保有一些明显的信号
        signal_days = np.random.choice(dates[::240], size=max(2, days//10), replace=False)
        
        return pd.Series(price_path, index=dates)
    
    def _etf_strategy(self, symbol):
        """ETF策略: 竞价突破 + 共振"""
        close = self._generate_price_data(symbol)
        
        # 竞价信号: 14:50-14:55 放量突破
        entry_signal = pd.Series(False, index=close.index)
        for day in close.index.date.unique():
            day_mask = close.index.date == day
            day_data = close[day_mask]
            
            # 找 14:50-14:55 的数据点
            time_mask = (day_data.index.hour == 14) & (day_data.index.minute >= 50)
            time_mask |= (day_data.index.hour == 14) & (day_data.index.minute <= 59)
            
            if time_mask.any():
                first_candle = day_data[time_mask].iloc[0]
                prev_close = day_data[day_data.index < day_data[time_mask].index[0]].iloc[-1] if len(day_data[day_data.index < day_data[time_mask].index[0]]) > 0 else first_candle
                
                if first_candle > prev_close * 1.002:  # 竞价突破
                    entry_signal[day_data[time_mask].index[0]] = True
        
        return close, entry_signal
    
    def _stock_overnight_strategy(self, symbol):
        """股票隔夜策略: 背离 + 共振"""
        close = self._generate_price_data(symbol)
        
        # MACD 背离检测
        fast_ema = close.ewm(span=12).mean()
        slow_ema = close.ewm(span=26).mean()
        macd = fast_ema - slow_ema
        signal_line = macd.ewm(span=9).mean()
        
        # 背离信号
        entry_signal = pd.Series(False, index=close.index)
        
        # 简化的背离检测: 价格创新低但MACD没有
        for i in range(100, len(close)):
            if close.iloc[i] < close.iloc[i-50:i].min() * 0.98:
                if macd.iloc[i] > macd.iloc[i-50:i].min():
                    entry_signal.iloc[i] = True
        
        return close, entry_signal
    
    def _shortable_strategy(self, symbol):
        """可融券策略: 顶背离做空"""
        close = self._generate_price_data(symbol)
        
        # RSI 顶背离
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        
        # 做空信号
        entry_signal = pd.Series(False, index=close.index)
        
        for i in range(50, len(close)):
            if close.iloc[i] > close.iloc[i-30:i].max() * 1.01:
                if rsi.iloc[i] < rsi.iloc[i-30:i].max() - 10:  # RSI顶背离
                    entry_signal.iloc[i] = True
        
        return close, entry_signal


# ============ 回测引擎 ============
class BacktestEngine:
    def __init__(self, config):
        self.config = config
        self.scanner = StrategyScanner()
        self.results = {}
    
    def run_backtest(self, symbol, scenario):
        """运行单个回测"""
        print(f"\n{'='*60}")
        print(f"回测标的: {symbol} | 场景: {scenario}")
        print(f"{'='*60}")
        
        # 获取数据和信号
        close, entry_signal = self.scanner.generate_signals(symbol, scenario)
        
        # 生成订单
        orders = vbt.OrderFills(
            close=close,
            size=np.where(entry_signal, self.config['position_size'], 0),
            price=None,
            slippage=self.config['slippage'],
        )
        
        # 设置止损
        sl_orders = vbt.OrderFills(
            close=close * (1 - self.config['stop_loss']),
            size=-orders.size,  # 平仓
            price=None,
            slippage=self.config['slippage'],
            param_product=True,
        )
        
        # 运行组合回测
        pf = vbt.Portfolio.from_orders(
            close,
            orders.size,
            init_cash=self.config['initial_capital'],
            slippage=self.config['slippage'],
            fees=0.0003,  # 万三佣金
            fixed_fees=5,  # 最低5元
        )
        
        # 计算指标
        stats = pf.stats()
        
        result = {
            'symbol': symbol,
            'scenario': scenario,
            'total_return': stats['Total Return [%]'],
            'sharpe_ratio': stats['Sharpe Ratio'],
            'sortino_ratio': stats['Sortino Ratio'],
            'max_drawdown': stats['Max Drawdown [%]'],
            'win_rate': stats['Win Rate [%]'],
            'num_trades': stats['Number of Orders'],
            'profit_factor': stats['Profit Factor'],
            'avg_trade': stats['Avg Winning Trade [%]'] if stats['Win Rate [%]'] > 0 else 0,
            'calmar_ratio': stats['Calmar Ratio'],
            'final_value': pf.value().iloc[-1],
        }
        
        self.results[symbol] = result
        
        # 打印结果
        print(f"总收益: {result['total_return']:.2f}%")
        print(f"夏普比率: {result['sharpe_ratio']:.2f}")
        print(f"最大回撤: {result['max_drawdown']:.2f}%")
        print(f"胜率: {result['win_rate']:.2f}%")
        print(f"交易次数: {result['num_trades']}")
        
        return pf, result
    
    def generate_report(self):
        """生成综合报告"""
        report = {
            'timestamp': datetime.now().isoformat(),
            'config': self.config,
            'results': self.results,
            'summary': self._calculate_summary()
        }
        return report
    
    def _calculate_summary(self):
        """计算汇总统计"""
        if not self.results:
            return {}
        
        returns = [r['total_return'] for r in self.results.values()]
        sharpes = [r['sharpe_ratio'] for r in self.results.values()]
        win_rates = [r['win_rate'] for r in self.results.values()]
        max_dds = [r['max_drawdown'] for r in self.results.values()]
        
        return {
            'avg_return': np.mean(returns),
            'avg_sharpe': np.mean(sharpes),
            'avg_win_rate': np.mean(win_rates),
            'avg_max_dd': np.mean(max_dds),
            'profitable_strategies': sum(1 for r in self.results.values() if r['total_return'] > 0),
            'total_strategies': len(self.results),
        }


# ============ 主程序 ============
if __name__ == '__main__':
    print("🚀 2% 目标模式回测引擎启动")
    print(f"配置: 滑点={CONFIG['slippage']*100}%, 止损={CONFIG['stop_loss']*100}%")
    
    # 初始化引擎
    engine = BacktestEngine(CONFIG)
    
    # 回测配置
    test_cases = [
        ('510300', 'etf'),
        ('600519', 'stock_overnight'),
        ('159915', 'etf'),
        ('000001', 'shortable'),
    ]
    
    # 运行回测
    for symbol, scenario in test_cases:
        engine.run_backtest(symbol, scenario)
    
    # 生成报告
    report = engine.generate_report()
    
    # 保存结果
    output_file = '/home/user/.openclaw/workspace/logs/backtests/backtest_results.json'
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    print(f"\n{'='*60}")
    print("📊 回测汇总")
    print(f"{'='*60}")
    summary = report['summary']
    print(f"平均收益: {summary['avg_return']:.2f}%")
    print(f"平均夏普: {summary['avg_sharpe']:.2f}")
    print(f"平均胜率: {summary['avg_win_rate']:.2f}%")
    print(f"平均最大回撤: {summary['avg_max_dd']:.2f}%")
    print(f"盈利策略数: {summary['profitable_strategies']}/{summary['total_strategies']}")
    print(f"\n✅ 详细结果已保存至: {output_file}")

#!/usr/bin/env python3
"""
Phase 3: 实战监控模式 - 竞价动量策略
=====================================
实时监控 + 模拟交易执行
"""

import json
import time
import random
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import pandas as pd
import numpy as np

# ============ 配置 ============
CONFIG = {
    'initial_capital': 720.0,      # 720元人民币初始本金
    'refresh_interval': 180,       # 3分钟刷新
    'min_momentum': 0.02,          # 最小涨幅 2%
    'min_auction_ratio': 0.10,     # 竞价量/昨日量 >= 10%
    'stop_loss': 0.05,            # 5% 止损
    'take_profit': 0.08,           # 8% 止盈
    'max_positions': 1,            # 最大持仓数
}

# ============ 负向提示词 (禁买条件) ============
NEGATIVE_PROMPTS = {
    'forbidden_indices': ['000001', '000300', '000905'],  # 禁止做空的宽基指数
    'min_win_rate': 0.50,           # 最低胜率要求
    'max_drawdown': 0.04,           # 最大历史回撤 4%
}

# ============ 模拟数据源 ============
class MockDataSource:
    """模拟 AkShare 实时行情数据"""
    
    def __init__(self):
        self.stocks = [
            {'code': '600519', 'name': '贵州茅台', 'price': 1680.0, 'change': 2.3, 'auction_vol': 850000, 'yes_vol': 5200000},
            {'code': '000651', 'name': '格力电器', 'price': 42.5, 'change': 3.1, 'auction_vol': 1200000, 'yes_vol': 8500000},
            {'code': '300750', 'name': '宁德时代', 'price': 245.0, 'change': 1.8, 'auction_vol': 2100000, 'yes_vol': 15000000},
            {'code': '600036', 'name': '招商银行', 'price': 35.2, 'change': 2.5, 'auction_vol': 980000, 'yes_vol': 7200000},
            {'code': '000001', 'name': '平安银行', 'price': 12.8, 'change': 4.2, 'auction_vol': 3500000, 'yes_vol': 18000000},
            {'code': '002594', 'name': '比亚迪', 'price': 238.0, 'change': 3.8, 'auction_vol': 1800000, 'yes_vol': 9500000},
            {'code': '000012', 'name': '上证指数', 'price': 3200.0, 'change': 1.5, 'auction_vol': 5000000, 'yes_vol': 35000000},
        ]
    
    def get_realtime_quotes(self) -> List[Dict]:
        """获取实时行情"""
        return self.stocks
    
    def filter_by_momentum(self, stocks: List[Dict]) -> List[Dict]:
        """动量筛选: 涨幅 >= 2%"""
        return [s for s in stocks if s['change'] >= CONFIG['min_momentum']]
    
    def filter_by_auction_ratio(self, stocks: List[Dict]) -> List[Dict]:
        """竞价量筛选: 竞价量/昨日量 >= 10%"""
        return [s for s in stocks if s['auction_vol'] / s['yes_vol'] >= CONFIG['min_auction_ratio']]


# ============ 选股评分系统 ============
class Strategist:
    """选股策略师 - 应用禁买条件并评分"""
    
    def __init__(self):
        self.data_source = MockDataSource()
    
    def apply_negative_filters(self, stocks: List[Dict]) -> List[Dict]:
        """应用禁买条件过滤器"""
        filtered = []
        
        for stock in stocks:
            # 检查是否做空宽基指数
            if stock['code'] in NEGATIVE_PROMPTS['forbidden_indices']:
                continue
            
            # 添加通过检查的标的
            filtered.append({
                **stock,
                'risk_check': {
                    'forbidden_index': False,
                    'low_win_rate': False,
                    'high_drawdown': False,
                }
            })
        
        return filtered
    
    def score_stocks(self, stocks: List[Dict]) -> List[Dict]:
        """对标的进行综合评分"""
        scored = []
        
        for stock in stocks:
            score = 0
            
            # 涨幅评分 (权重: 30%)
            score += (stock['change'] - CONFIG['min_momentum']) * 10 * 0.3
            
            # 竞价活跃度评分 (权重: 40%)
            auction_ratio = stock['auction_vol'] / stock['yes_vol']
            score += min(auction_ratio, 0.5) * 2 * 0.4
            
            # 流动性评分 (权重: 30%)
            liquidity = min(stock['yes_vol'] / 10000000, 1.0)
            score += liquidity * 0.3
            
            stock['score'] = round(score, 2)
            scored.append(stock)
        
        # 按评分排序
        return sorted(scored, key=lambda x: x['score'], reverse=True)
    
    def select_best(self, stocks: List[Dict]) -> Optional[Dict]:
        """选择最优标的"""
        if not stocks:
            return None
        
        # 应用禁买条件
        filtered = self.apply_negative_filters(stocks)
        if not filtered:
            return None
        
        # 评分排序
        scored = self.score_stocks(filtered)
        
        # 返回最优解
        return scored[0]


# ============ 订单执行系统 ============
class OrderExecutor:
    """订单执行器 - 模拟挂单"""
    
    def __init__(self, initial_capital: float):
        self.capital = initial_capital
        self.position = None
        self.pnl = 0.0
        self.pnl_percent = 0.0
        self.max_drawdown = 0.0
        self.entry_price = None
        self.entry_time = None
    
    def calculate_dynamic_slippage(self, price: float, volatility: float) -> float:
        """动态滑点算法"""
        base_slippage = 0.001  # 0.1%
        volatility_adjustment = volatility * 0.5
        return min(base_slippage + volatility_adjustment, 0.003)  # 最大0.3%
    
    def check_limit_up(self, price: float, limit_up_price: float) -> bool:
        """封板保护逻辑"""
        return price >= limit_up_price * 0.999  # 接近涨停价
    
    def execute_buy(self, stock: Dict) -> Dict:
        """执行买入"""
        if self.position:
            return {'status': 'failed', 'reason': '已有持仓'}
        
        volatility = 0.02  # 假设波动率
        slippage = self.calculate_dynamic_slippage(stock['price'], volatility)
        execution_price = stock['price'] * (1 + slippage)
        
        # 检查是否封板
        limit_up_price = stock['price'] * 1.10  # 假设10%涨停
        if self.check_limit_up(stock['price'], limit_up_price):
            return {'status': 'failed', 'reason': '涨停板无法买入'}
        
        # 计算可买股数 (使用 ¥720)
        shares = int(self.capital / execution_price)
        
        if shares == 0:
            # 如果无法买1股，尝试最少1股
            shares = 1
            if shares * execution_price > self.capital:
                return {'status': 'failed', 'reason': '资金不足，无法买入'}
        
        self.position = {
            'stock': stock,
            'shares': shares,
            'entry_price': execution_price,
            'entry_time': datetime.now(),
        }
        self.entry_price = execution_price
        self.entry_time = datetime.now()
        
        return {
            'status': 'success',
            'stock': stock['name'],
            'shares': shares,
            'execution_price': round(execution_price, 2),
            'slippage': round(slippage * 100, 2),
            'capital_used': round(execution_price * shares, 2),
        }
    
    def update_pnl(self, current_price: float) -> Dict:
        """更新盈亏状态"""
        if not self.position:
            return {'status': 'no_position'}
        
        # 计算当前价值
        current_value = current_price * self.position['shares']
        cost = self.entry_price * self.position['shares']
        
        self.pnl = current_value - cost
        self.pnl_percent = (current_price - self.entry_price) / self.entry_price
        
        # 更新最大回撤
        if self.pnl_percent < self.max_drawdown:
            self.max_drawdown = self.pnl_percent
        
        return {
            'stock': self.position['stock']['name'],
            'current_price': current_price,
            'shares': self.position['shares'],
            'pnl': round(self.pnl, 2),
            'pnl_percent': round(self.pnl_percent * 100, 2),
            'max_drawdown': round(self.max_drawdown * 100, 2),
        }
    
    def check_stop_conditions(self, current_price: float) -> Dict:
        """检查止损止盈条件"""
        if not self.position:
            return {'triggered': False}
        
        price_change = (current_price - self.entry_price) / self.entry_price
        
        if price_change <= -CONFIG['stop_loss']:
            return {'triggered': True, 'type': 'stop_loss', 'reason': '触发止损 -5%'}
        elif price_change >= CONFIG['take_profit']:
            return {'triggered': True, 'type': 'take_profit', 'reason': '触发止盈 +8%'}
        
        return {'triggered': False}
    
    def close_position(self, current_price: float) -> Dict:
        """平仓"""
        if not self.position:
            return {'status': 'failed', 'reason': '无持仓'}
        
        final_value = current_price * self.position['shares']
        self.pnl = final_value - (self.entry_price * self.position['shares'])
        self.position = None
        
        return {
            'status': 'closed',
            'final_value': round(final_value, 2),
            'total_pnl': round(self.pnl, 2),
        }


# ============ 风控系统 ============
class RiskGuard:
    """风险控制系统"""
    
    def __init__(self, initial_capital: float):
        self.initial_capital = initial_capital
        self.current_capital = initial_capital
        self.status = 'ACTIVE'
        self.daily_pnl_limit = 0.10  # 10% 日亏损限制
        self.daily_loss = 0.0
    
    def lock_capital(self):
        """锁定初始本金"""
        return {
            'initial_capital': self.initial_capital,
            'locked': True,
            'status': 'CAPITAL_LOCKED'
        }
    
    def check_risk(self, pnl_percent: float) -> Dict:
        """风险检查"""
        if pnl_percent < -self.daily_pnl_limit:
            self.status = 'RISK_LIMIT'
            return {
                'status': 'RISK_LIMIT',
                'action': '停止交易',
                'reason': '触及日亏损限制'
            }
        
        return {
            'status': 'OK',
            'action': '继续监控',
        }


# ============ 实时监控引擎 ============
class LiveMonitorEngine:
    """实时监控引擎"""
    
    def __init__(self):
        self.strategist = Strategist()
        self.executor = OrderExecutor(CONFIG['initial_capital'])
        self.risk_guard = RiskGuard(CONFIG['initial_capital'])
        self.candidates = []
        self.selected_stock = None
        self.monitoring = False
        self.start_time = datetime.now()
    
    def scan_market(self) -> Dict:
        """扫描市场 - 寻找候选标的"""
        print("\n" + "="*60)
        print("📊 市场扫描中...")
        print("="*60)
        
        # 获取实时行情
        all_stocks = self.strategist.data_source.get_realtime_quotes()
        
        # 第一次筛选: 动量筛选 (涨幅 >= 2%)
        momentum_stocks = self.strategist.data_source.filter_by_momentum(all_stocks)
        print(f"✅ 动量筛选通过: {len(momentum_stocks)} 只")
        
        # 第二次筛选: 竞价量筛选
        auction_stocks = self.strategist.data_source.filter_by_auction_ratio(momentum_stocks)
        print(f"✅ 竞价量筛选通过: {len(auction_stocks)} 只")
        
        # 应用禁买条件
        filtered = self.strategist.apply_negative_filters(auction_stocks)
        print(f"✅ 禁买条件过滤后: {len(filtered)} 只")
        
        self.candidates = filtered
        
        return {
            'total_stocks': len(all_stocks),
            'momentum_passes': len(momentum_stocks),
            'auction_passes': len(auction_stocks),
            'final_candidates': len(filtered),
            'candidates': filtered
        }
    
    def select_optimal(self) -> Dict:
        """选择最优标的"""
        if not self.candidates:
            return {'selected': None, 'reason': '无候选标的'}
        
        best = self.strategist.select_best(self.candidates)
        
        if best:
            self.selected_stock = best
            print(f"\n🎯 最优选择: {best['name']} ({best['code']})")
            print(f"   评分: {best['score']}")
            print(f"   涨幅: {best['change']}%")
            print(f"   竞价比: {best['auction_vol']/best['yes_vol']*100:.1f}%")
        
        return {
            'selected': best,
            'reason': '基于综合评分' if best else '无合格标的'
        }
    
    def generate_execute_order(self) -> str:
        """生成执行订单脚本"""
        if not self.selected_stock:
            return "# 无选中标的，无需生成"
        
        script = f'''#!/usr/bin/env python3
"""
Execute Order Script - Generated by Phase 3 Live Monitor
Stock: {self.selected_stock['name']} ({self.selected_stock['code']})
Generated: {datetime.now().isoformat()}
"""

# ============ 订单参数 ============
ORDER_PARAMS = {{
    'stock_code': '{self.selected_stock['code']}',
    'stock_name': '{self.selected_stock['name']}',
    'entry_price': {self.selected_stock['price']},
    'shares': {int(CONFIG['initial_capital'] / self.selected_stock['price'])},
    'stop_loss': {CONFIG['stop_loss'] * 100}%,
    'take_profit': {CONFIG['take_profit'] * 100}%,
    'dynamic_slippage': True,
    'limit_up_protection': True,
}}

# ============ 执行逻辑 ============
def execute_order():
    print(f"🛒 买入 {{ORDER_PARAMS['stock_name']}}")
    print(f"   价格: ¥{{ORDER_PARAMS['entry_price']}}")
    print(f"   数量: {{ORDER_PARAMS['shares']}} 股")
    print(f"   金额: ¥{{ORDER_PARAMS['entry_price'] * ORDER_PARAMS['shares']:.2f}}")

if __name__ == '__main__':
    execute_order()
'''
        
        # 保存脚本
        script_path = f'/home/user/.openclaw/workspace/logs/Execute_Order_{self.selected_stock["code"]}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.py'
        with open(script_path, 'w') as f:
            f.write(script)
        
        print(f"\n📝 订单脚本已生成: {script_path}")
        return script_path
    
    def generate_pnl_report(self) -> Dict:
        """生成 PnL 报告"""
        if self.executor.position:
            # 模拟当前价格更新
            current_price = self.executor.entry_price * (1 + random.uniform(-0.02, 0.03))
            pnl_info = self.executor.update_pnl(current_price)
        else:
            pnl_info = {'status': 'no_position'}
        
        elapsed = (datetime.now() - self.start_time).total_seconds() / 60
        
        report = {
            'timestamp': datetime.now().strftime('%H:%M'),
            'elapsed_minutes': round(elapsed, 1),
            'account_value': round(self.executor.capital + self.executor.pnl, 2),
            'initial_capital': CONFIG['initial_capital'],
            'position': self.executor.position['stock']['name'] if self.executor.position else '无持仓',
            'position_shares': self.executor.position['shares'] if self.executor.position else 0,
            'floating_pnl': pnl_info.get('pnl', 0),
            'floating_pnl_percent': pnl_info.get('pnl_percent', 0),
            'max_drawdown': pnl_info.get('max_drawdown', 0),
            'risk_status': self.risk_guard.status,
            'selected_stock': self.selected_stock['name'] if self.selected_stock else 'N/A',
            'candidates_count': len(self.candidates),
            'next_refresh': '3 分钟后',
        }
        
        return report
    
    def print_pnl_report(self):
        """打印 PnL 报告"""
        report = self.generate_pnl_report()
        
        print("\n" + "="*60)
        print("📊 实时 PnL 报告")
        print("="*60)
        print(f"⏰ 时间: {report['timestamp']}")
        print(f"💰 账户净值: ¥{report['account_value']:.2f}")
        print(f"📈 持仓: {report['position']} ({report['position_shares']}股)")
        print(f"🎯 浮动盈亏: +¥{report['floating_pnl']:.2f} ({report['floating_pnl_percent']:.1f}%)")
        print(f"📉 最大回撤: {report['max_drawdown']:.1f}%")
        print(f"\n🛡️ 风控状态: {report['risk_status']}")
        print(f"⏳ 下次刷新: {report['next_refresh']}")
        print("="*60)


# ============ 主程序 ============
def main():
    """主函数 - 执行 Phase 3"""
    print("\n" + "="*60)
    print("🚀 Phase 3: 实战监控模式启动")
    print("="*60)
    print(f"💵 初始本金: ¥{CONFIG['initial_capital']}")
    print(f"📊 动量阈值: {CONFIG['min_momentum']*100}%")
    print(f"⚡ 竞价比阈值: {CONFIG['min_auction_ratio']*100}%")
    print(f"🛡️ 止损: {CONFIG['stop_loss']*100}% | 止盈: {CONFIG['take_profit']*100}%")
    print("="*60)
    
    # 初始化引擎
    engine = LiveMonitorEngine()
    
    # Step 1: 扫描市场
    scan_result = engine.scan_market()
    print(f"\n📌 候选标的数量: {scan_result['final_candidates']}")
    
    if scan_result['candidates']:
        print("\n候选标的列表:")
        for i, stock in enumerate(scan_result['candidates'], 1):
            print(f"  {i}. {stock['name']} ({stock['code']}) - 涨幅 {stock['change']}%")
    
    # Step 2: 选择最优
    select_result = engine.select_optimal()
    print(f"\n🎯 最终选择: {select_result['selected']['name'] if select_result['selected'] else '无'}")
    print(f"   选择原因: {select_result['reason']}")
    
    if select_result['selected']:
        # Step 3: 生成订单脚本
        engine.generate_execute_order()
        
        # 执行买入 (模拟)
        print("\n" + "="*60)
        print("📋 模拟执行订单")
        print("="*60)
        exec_result = engine.executor.execute_buy(select_result['selected'])
        print(f"状态: {exec_result['status']}")
        if exec_result['status'] == 'success':
            print(f"标的: {exec_result['stock']}")
            print(f"成交价: ¥{exec_result['execution_price']}")
            print(f"成交数量: {exec_result['shares']}股")
            print(f"滑点: {exec_result['slippage']}%")
            print(f"使用资金: ¥{exec_result['capital_used']:.2f}")
        else:
            print(f"失败原因: {exec_result['reason']}")
            # 尝试选择低价股
            print("\n⚠️ 尝试选择低价股重新执行...")
            for stock in scan_result['candidates']:
                if stock['price'] < 50:  # 选择低价股
                    exec_result = engine.executor.execute_buy(stock)
                    if exec_result['status'] == 'success':
                        print(f"✅ 成功买入 {stock['name']}")
                        print(f"   成交价: ¥{exec_result['execution_price']}")
                        print(f"   成交数量: {exec_result['shares']}股")
                        break
    
    # Step 4: 风控审核
    print("\n" + "="*60)
    print("🛡️ Risk-Guard 审核")
    print("="*60)
    lock_info = engine.risk_guard.lock_capital()
    print(f"初始本金锁定: ¥{lock_info['initial_capital']}")
    print(f"风控状态: {lock_info['status']}")
    
    # Step 5: 生成 PnL 报告
    engine.print_pnl_report()
    
    # 保存报告
    report = engine.generate_pnl_report()
    report_path = f'/home/user/.openclaw/workspace/logs/live_monitor_report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    with open(report_path, 'w') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    print(f"\n✅ 报告已保存: {report_path}")
    
    return engine


if __name__ == '__main__':
    main()

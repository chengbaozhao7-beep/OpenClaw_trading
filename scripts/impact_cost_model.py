#!/usr/bin/env python3
"""
冲击成本模型 (Impact Cost Model)
功能：
1. 拒绝使用 Close 价格直接成交
2. 使用 (Ask1 + Bid1) / 2 或更差的成交价
3. 增加 0.05% ~ 0.1% 滑点惩罚
4. 扣除惩罚后收益不足 1.5% → 策略无效
"""

import random
from dataclasses import dataclass
from typing import Optional, Tuple
import logging

logger = logging.getLogger(__name__)


@dataclass
class MarketSnapshot:
    """市场快照"""
    symbol: str
    last_price: float          # 现价
    bid1: float               # 买一价
    ask1: float               # 卖一价
    bid_volume: float         # 买一量
    ask_volume: float         # 卖一量
    spread: float             # 价差
    timestamp: int           # 时间戳


class ImpactCostModel:
    """
    冲击成本模型
    
    核心逻辑：
    1. 不使用 Close 价格
    2. 使用 (Ask1 + Bid1) / 2 作为基准价
    3. 根据成交量增加滑点惩罚
    4. 流动性差的标的惩罚更大
    """
    
    # 配置
    DEFAULT_SLIPPAGE_MIN = 0.0005   # 0.05%
    DEFAULT_SLIPPAGE_MAX = 0.001     # 0.1%
    
    def __init__(self, 
                 slippage_min: float = DEFAULT_SLIPPAGE_MIN,
                 slippage_max: float = DEFAULT_SLIPPAGE_MAX,
                 min_profit_threshold: float = 0.015):  # 1.5%
        self.slippage_min = slippage_min
        self.slippage_max = slippage_max
        self.min_profit_threshold = min_profit_threshold
        self.rejected_count = 0
        self.approved_count = 0
        
    def get_realistic_price(self, 
                           snapshot: MarketSnapshot, 
                           order_side: str = "buy",
                           order_size: float = 1.0) -> Tuple[float, float]:
        """
        计算更现实的成交价
        
        Args:
            snapshot: 市场快照
            order_side: buy/sell
            order_size: 订单大小 (0~1, 代表持仓比例)
            
        Returns:
            (realistic_price, slippage_penalty)
        """
        # 基准价：使用中间价
        mid_price = (snapshot.ask1 + snapshot.bid1) / 2
        
        # 根据订单大小计算滑点惩罚
        # 订单越大，滑点越大
        base_slippage = random.uniform(self.slippage_min, self.slippage_max)
        
        # 根据流动性调整滑点
        liquidity_factor = self._calculate_liquidity_factor(snapshot)
        adjusted_slippage = base_slippage * liquidity_factor * order_size
        
        # 计算最终成交价
        if order_side == "buy":
            # 买入时：价格向上冲击
            realistic_price = mid_price * (1 + adjusted_slippage)
        else:  # sell
            # 卖出时：价格向下冲击
            realistic_price = mid_price * (1 - adjusted_slippage)
            
        return realistic_price, adjusted_slippage
    
    def _calculate_liquidity_factor(self, snapshot: MarketSnapshot) -> float:
        """
        根据流动性计算滑点系数
        
        流动性越差（bid/ask 量越小，spread 越大），系数越大
        """
        # 计算价差率
        spread_pct = snapshot.spread / snapshot.last_price if snapshot.last_price > 0 else 0.1
        
        # 计算订单簿深度
        total_depth = snapshot.bid_volume + snapshot.ask_volume
        
        if total_depth < 10000:  # 深度不足 1 万手
            factor = 2.0
        elif total_depth < 50000:  # 深度中等
            factor = 1.5
        else:  # 深度充足
            factor = 1.0
            
        # 考虑价差
        if spread_pct > 0.005:  # 价差 > 0.5%
            factor *= 1.3
        elif spread_pct > 0.01:  # 价差 > 1%
            factor *= 1.5
            
        return factor
    
    def evaluate_strategy(self, 
                        entry_price: float,
                        exit_price: float,
                        snapshot: MarketSnapshot,
                        order_side: str = "buy") -> Tuple[bool, str, float]:
        """
        评估策略（考虑冲击成本）
        
        Returns:
            (is_valid, reason, net_profit_pct)
        """
        # 计算进入成本（考虑滑点）
        entry_with_slippage, entry_slippage = self.get_realistic_price(
            snapshot, order_side, order_size=0.5
        )
        
        # 计算退出成本
        exit_with_slippage, exit_slippage = self.get_realistic_price(
            snapshot, "sell" if order_side == "buy" else "buy", 
            order_size=0.5
        )
        
        # 计算净收益（扣除滑点后）
        if order_side == "buy":
            gross_profit = (exit_price - entry_price) / entry_price
        else:
            gross_profit = (entry_price - exit_price) / entry_price
            
        # 总滑点成本
        total_slippage = (entry_slippage + exit_slippage) * 100  # 转为百分比
        
        # 净收益
        net_profit = gross_profit * 100 - total_slippage  # 百分比
        
        # 评估
        if net_profit < self.min_profit_threshold * 100:
            self.rejected_count += 1
            reason = f"扣除滑点后净收益 {net_profit:.2f}% < {self.min_profit_threshold*100:.1f}%阈值，策略无效"
            logger.warning(f"❌ {reason}")
            return False, reason, net_profit
        
        self.approved_count += 1
        reason = f"扣除滑点后净收益 {net_profit:.2f}% >= {self.min_profit_threshold*100:.1f}%阈值，策略有效"
        logger.info(f"✅ {reason}")
        return True, reason, net_profit
    
    def get_stats(self) -> dict:
        """获取统计"""
        return {
            "approved": self.approved_count,
            "rejected": self.rejected_count,
            "approval_rate": self.approved_count / max(1, self.approved_count + self.rejected_count)
        }


# 示例使用
if __name__ == "__main__":
    print("🧪 测试冲击成本模型...")
    
    model = ImpactCostModel()
    
    # 创建市场快照
    snapshot = MarketSnapshot(
        symbol="002594",
        last_price=238.71,
        bid1=238.70,
        ask1=238.72,
        bid_volume=50000,
        ask_volume=80000,
        spread=0.02,
        timestamp=int(time.time())
    )
    
    # 测试进入成本
    entry_price, slippage = model.get_realistic_price(snapshot, "buy", order_size=0.3)
    print(f"现价: {snapshot.last_price:.2f}")
    print(f"考虑冲击后的进入价: {entry_price:.2f} (滑点: {slippage*100:.3f}%)")
    
    # 评估策略
    is_valid, reason, net_profit = model.evaluate_strategy(
        entry_price=238.71,
        exit_price=243.00,  # 预期目标价
        snapshot=snapshot,
        order_side="buy"
    )
    
    print(f"\n策略评估结果:")
    print(f"  有效: {is_valid}")
    print(f"  原因: {reason}")
    print(f"  净收益: {net_profit:.2f}%")
    
    print(f"\n📊 统计: {model.get_stats()}")

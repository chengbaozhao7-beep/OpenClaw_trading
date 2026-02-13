#!/usr/bin/env python3
"""
数据时间戳校验模块
功能：
1. 强制校验 AkShare/备用源返回数据的 server_time
2. 时差超过60秒视为"脏数据"
3. 禁止用于交易决策
"""

import time
from datetime import datetime
from typing import Optional, Dict, Any, Tuple
import logging

logger = logging.getLogger(__name__)

# 配置
TIME_THRESHOLD = 60  # 秒


class DataTimestampValidator:
    """数据时间戳校验器"""
    
    def __init__(self, threshold: int = TIME_THRESHOLD):
        self.threshold = threshold
        self.dirty_data_count = 0
        self.clean_data_count = 0
        
    def validate(self, data: Dict[str, Any], source: str = "unknown") -> Tuple[bool, str]:
        """
        校验数据时间戳
        
        Args:
            data: 包含 server_time 的数据字典
            source: 数据源名称
            
        Returns:
            (is_valid, message)
        """
        # 提取时间戳
        server_time = data.get('server_time') or data.get('timestamp')
        local_time = time.time()
        
        if not server_time:
            logger.warning(f"⚠️ {source}: 缺少时间戳，视为脏数据")
            self.dirty_data_count += 1
            return False, f"{source}: 缺少时间戳"
        
        # 计算时差
        time_diff = abs(local_time - server_time)
        
        if time_diff > self.threshold:
            logger.error(f"❌ {source}: 时差 {time_diff:.1f}秒 > {self.threshold}秒，标记为脏数据")
            self.dirty_data_count += 1
            return False, f"{source}: 时差 {time_diff:.1f}秒超时"
        
        # 校验通过
        server_dt = datetime.fromtimestamp(server_time)
        logger.info(f"✅ {source}: 时间戳校验通过 ({server_dt.strftime('%H:%M:%S')})")
        self.clean_data_count += 1
        return True, f"{source}: OK ({server_dt.strftime('%H:%M:%S')})"
    
    def get_stats(self) -> Dict[str, int]:
        """获取校验统计"""
        return {
            "clean": self.clean_data_count,
            "dirty": self.dirty_data_count
        }


def validate_price_data(price_data: Dict[str, Any], source: str = "AkShare") -> Tuple[bool, str, Dict[str, Any]]:
    """
    校验价格数据（带时间戳）
    
    Returns:
        (is_valid, message, cleaned_data)
    """
    validator = DataTimestampValidator()
    
    is_valid, message = validator.validate(price_data, source)
    
    if not is_valid:
        return False, message, {}
    
    # 提取清洗后的数据
    cleaned_data = {
        'symbol': price_data.get('symbol'),
        'price': price_data.get('price'),
        'change_pct': price_data.get('change_pct'),
        'volume': price_data.get('volume'),
        'server_time': price_data.get('server_time'),
        'source': source,
        'is_clean': True
    }
    
    return True, message, cleaned_data


# 示例使用
if __name__ == "__main__":
    print("🧪 测试时间戳校验...")
    
    validator = DataTimestampValidator()
    
    # 测试脏数据
    dirty_data = {
        'symbol': '002594',
        'price': 238.71,
        'timestamp': time.time() - 100  # 100秒前的时间戳
    }
    is_valid, msg, _ = validator.validate(dirty_data, "测试脏数据")
    print(f"脏数据测试: {msg}")
    
    # 测试干净数据
    clean_data = {
        'symbol': '002594',
        'price': 238.71,
        'timestamp': time.time()  # 当前时间戳
    }
    is_valid, msg, _ = validator.validate(clean_data, "测试干净数据")
    print(f"干净数据测试: {msg}")
    
    # 统计
    stats = validator.get_stats()
    print(f"\n📊 校验统计: {stats}")

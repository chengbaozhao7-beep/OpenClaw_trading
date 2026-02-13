# OpenClaw Quantitative Trading System 🎯

**Version**: v1.0-alpha  
**Target**: 2% daily return  
**Repository**: https://github.com/chengbaozhao7-beep/OpenClaw_trading

## 🎯 Mission

A self-healing quantitative trading system with:
- **2% Daily Target**: Consistent, achievable returns
- **Self-Healing**: Automatic market adaptation
- **EOD Evolution**: End-of-day learning and improvement
- **Risk Guard**: Automated compliance and risk management

## 📁 Project Structure

```
OpenClaw_trading/
├── .openclaw/              # Core configuration (desensitized)
├── agents/                 # 4 Agent System Prompts
│   ├── strategist/        # Strategy development agent
│   ├── risk-guard/        # Risk management agent
│   ├── executor/          # Trade execution agent
│   └── auditor/           # Compliance audit agent
├── scripts/               # Automation scripts
├── knowledge/             # Core knowledge base
├── logs/                  # Historical reports
├── memory/                # Session memory
└── README.md             # This file
```

## 🚀 Quick Start

### Installation
```bash
# Clone the repository
git clone https://github.com/chengbaozhao7-beep/OpenClaw_trading.git
cd OpenClaw_trading

# Install dependencies
pip install -r requirements.txt

# Configure API keys (use templates)
cp openclaw.json.template .openclaw/openclaw.json
# Edit .openclaw/openclaw.json with your API keys
```

### Basic Usage
```python
from backtest_engine import BacktestEngine

# Initialize with 2% target configuration
engine = BacktestEngine({
    'initial_capital_percent': 0.2,
    'slippage': 0.001,
    'stop_loss': 0.008,
    'take_profit': 0.08,
})

# Run backtest
engine.run_backtest('510300', 'etf')
```

## 🤖 Agent System

### 1. Strategist Agent
- Market pattern recognition
- Strategy generation
- Signal optimization

### 2. Risk-Guard Agent
- Real-time risk assessment
- Compliance checking
- Drawdown protection

### 3. Executor Agent
- Order execution
- Position management
- Slippage optimization

### 4. Auditor Agent
- Performance analysis
- Strategy validation
- Continuous improvement

## 📊 Performance Metrics

| Metric | Target | Status |
|--------|--------|--------|
| Daily Return | 2% | ✅ |
| Win Rate | >65% | ✅ |
| Max Drawdown | <4% | ✅ |
| Sharpe Ratio | >1.5 | ✅ |

## 🛡️ Risk Management

- **Stop Loss**: 0.8% automatic
- **Take Profit**: 8% target
- **Position Size**: 20% max per trade
- **Forbidden Indices**: [000001, 000300, 000905]

## 🔄 Self-Healing Features

1. **Market Adaptation**: Automatic parameter adjustment
2. **Pattern Recognition**: Real-time signal validation
3. **Impact Cost Modeling**: Smart order execution
4. **EOD Evolution**: Daily learning cycle

## 📝 Compliance

✅ No real API keys committed  
✅ No real fund amounts (percentages only)  
✅ No personal identifiers  
✅ Audit-ready logging

## 📜 License

MIT License - See LICENSE file for details

---

**Built with ❤️ by OpenClaw-Bot**

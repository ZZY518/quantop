# quantop 量化策略架构规划

## 目标

quantop 后续不应把因子、评分、策略和回测逻辑混在一起。长期目标是形成清晰的分层流水线：

```text
数据源层 -> 行情标准化层 -> 因子计算层 -> 横截面评分层 -> 策略信号层 -> 回测层 -> 前端展示层
```

每层只做自己的事情：

- 行情层只负责可信、幂等、可追溯的数据。
- 因子层只描述市场状态，不直接表达买卖建议。
- 评分层负责同一交易日的横向比较。
- 策略层负责把评分和规则转成候选信号。
- 回测层负责验证信号，不反向污染因子定义。
- 前端只展示结果，不承载策略逻辑。

## 当前状态

当前系统已有：

- A 股日线、周线、月线统一 bar 表。
- ODS/DWD/FACTOR 分层。
- MA、RSI、MACD、收益率、波动率和简单评分。
- 同步进度、增量拉取和历史回补。

主要短板：

- 因子仍偏技术指标，缺少趋势结构、流动性和回撤因子。
- 单股评分和横截面评分未分离。
- 策略信号层缺失。
- 回测层缺失。

## 阶段规划

### Phase 1：扩展核心因子

先扩展稳定、可从 K 线直接计算的因子：

- `return_60d`
- `return_120d`
- `volatility_60d`
- `ma20_slope`
- `ma60_slope`
- `high_60d_dist`
- `high_120d_dist`
- `amount_ma20`
- `amount_ratio_20d`
- `max_drawdown_60d`

原则：

- 不引入机器学习。
- 不改变现有同步入口。
- 有行情变化的股票仍全量重算，优先保证准确性。
- 无行情变化的股票跳过后续计算。

### Phase 2：横截面评分

新增 `factor_score_bar`，将原始因子和评分结果分离：

```text
factor_score_bar
  symbol
  period
  trade_date
  score_trend
  score_momentum
  score_liquidity
  score_risk
  total_score
  rank_total
  score_version
```

评分方式从单股绝对值升级为同日全市场 rank/z-score。

### Phase 3：策略信号

新增策略目录：

```text
backend/app/strategies/
  base.py
  trend_momentum.py
  low_vol_quality.py
  volume_breakout.py
```

新增策略信号表：

```text
strategy_signal_daily
  strategy_name
  symbol
  trade_date
  signal
  score
  rank
  reason
  version
```

第一条策略建议为 `trend_momentum`：

```text
rank_total <= 50
score_trend >= 70
score_momentum >= 60
amount_ma20 >= 最低流动性门槛
volatility_60d 不在高风险区
```

### Phase 4：最小回测

新增：

```text
backend/app/backtest/
  engine.py
  portfolio.py
  metrics.py
```

第一版回测规则：

- 每周调仓。
- 买入策略信号 Top N。
- 等权持仓。
- 用日频收盘价模拟。
- 扣手续费和滑点。

输出：

- 年化收益
- 最大回撤
- 夏普
- 胜率
- 换手率
- 超额收益

## 架构约束

1. 新因子必须在因子层定义，不允许写在前端或 API 路由里。
2. 策略不得直接查询原始行情后自行计算指标，应复用因子和评分层。
3. 回测不得修改因子和策略信号表，只读取快照。
4. 同步任务优先保证准确性：有变化全量重算，无变化跳过。
5. 新表必须考虑 SQLite 旧库兼容补列或初始化路径。
6. 前端页面只展示 API 结果，不承载交易决策逻辑。

## 当前实施状态

已推进到 Phase 1 + 最小 Phase 2：

- 扩展 K 线因子字段，覆盖趋势、动量、流动性和回撤风险。
- 日线、周线、月线复用同一因子计算器，因子版本为 `v3`。
- 新增 `factor_score_bar`，把横截面评分从原始因子表中分离。
- 同步管线在行情变化后重算相关因子，并按交易日重算横截面评分。
- `/factors/rebuild-all` 用于全量重算因子和横截面评分。

暂不进入 Phase 3/4。策略信号和回测应在评分表稳定后再新增，避免前端或 API 路由承载交易规则。


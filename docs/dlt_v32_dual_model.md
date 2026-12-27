# 大乐透 V3.2 双模型并行验证系统

V3.2 是验证与审计层：V3.0 为基准模型，V3.1 为实验对照。两者对同一期独立评分，开奖前冻结预测，开奖后单独结算。

## 文件
- `scripts/dlt_v32_dual_model.py`：预测、结算、滚动回测。
- `config/dlt_v32_dual_model.json`：固定模型口径及验收要求。
- `data/predictions/dlt_v32_predictions.jsonl`：只追加的预测快照。
- `data/predictions/dlt_v32_settlements.jsonl`：只追加的结算记录。

## 使用
开奖前冻结目标期（目标期必须晚于CSV最新开奖期）：
```bash
python scripts/dlt_v32_dual_model.py predict --target-period 2026148
```
开奖数据同步到 `data/processed/dlt_draws.csv` 后结算：
```bash
python scripts/dlt_v32_dual_model.py settle
```
逐期滚动回测：
```bash
python scripts/dlt_v32_dual_model.py backtest --start-period 2023000
```

CSV要求字段：`lottery_type,period_id,front_1...front_5,back_1,back_2`。脚本不会修改开奖CSV。

## 模型定义
- V3.0：100/50/20期频率Z均值、半衰期20期时间衰减、近50期加权共现PageRank；三项分别Borda排序后相加。
- V3.1前区：100期频率Z百分位70% + PageRank百分位30%。
- V3.1后区：100期频率Z百分位70% + 时间衰减百分位20% + PageRank百分位10%。
- PageRank边权按近50期年龄分段5/3/2/1，阻尼0.85，迭代50轮。并列时小号码优先。

## 审计约束
预测记录保存截止期、时间、数据SHA-256、完整排名和候选池；同一期不能重复冻结。结算与预测分开追加，结算保留预测记录哈希。历史回测每个目标期仅使用此前100期数据。更改模型必须另立版本，不能覆盖既有记录。

## 验收
至少积累100期真正前瞻预测，再判断模型取舍。报告前区Top5/Top10、后区Top2/Top4、前区Top22/后区Top9覆盖率、5+2全覆盖期数，并按时间段比较。历史表现不保证未来开奖结果。

# 路径价值分数的概率校准（论文 4.3 节）

本目录补充了论文 4.3 节的实验：路径价值分类器的原始概率存在过度自信/尺度偏移，使用少量带标签状态做 Platt 校准后，ECE 明显下降。

## 运行

在仓库根目录：

```bash
python src/calibration/path_score_calibration.py
```

依赖：`numpy`、`matplotlib`，并直接复用 `src/ai-kg-search` 的图谱、问答、特征与逻辑回归实现。

## 结果（与论文一致）

- 路径价值分类器：验证集 AUC = 0.9373
- 未校准：ECE = 0.170，Brier = 0.099
- Platt 校准（20 次随机划分均值）：

| 校准样本数 | ECE | Brier |
|---:|---:|---:|
| 50 | 0.074 | 0.073 |
| 100 | 0.074 | 0.073 |
| 200 | 0.065 | 0.074 |
| 500 | 0.066 | 0.071 |

- 输出：`results/path_score_calibration.json` 与 `results/path_score_calibration.png`。
- 图 5 的可靠性曲线展示其中一次 200 样本划分；表 5 是 20 次划分均值。

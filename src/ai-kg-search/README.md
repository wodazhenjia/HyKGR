# AI 学术知识图谱多跳问答搜索（论文主实验 / 报告三）

## 数据

- `data/kg/ai_kg.jsonl`：1242 个实体、6174 条三元组的 AI 学术知识图谱（OpenAlex 420 篇论文构建）。
- `data/qa/{train,val,test}.jsonl`：886 道 2/3/4 跳问题，split = 531/177/178。
- `data/cache/transe.npy`：TransE 嵌入缓存。

## 运行

```bash
python src/kgbuild.py      # 可选：重新构建图谱（需联网）
python src/qa.py           # 可选：重新生成问答集
python src/run.py          # 主实验、消融、分类器、GA、MCTS
python src/viz.py          # 图表
python src/demo.py trace   # 单题搜索过程演示
```

依赖：Python 3.12 + numpy + matplotlib。实验的 LLM 部分为可注入噪声的 `SimulatedLLM`；`core.py` 同时预留了 `RealLLM`（OpenAI-compatible）接口，替换 base_url/model/key 即可启用。

## 主要代码

- `src/core.py`：图结构、TransE、特征、逻辑回归/GBDT、SimulatedLLM、RealLLM、RuleEngine。
- `src/search.py`：BFS / DFS / A* / MCTS / GA。
- `src/run.py`：实验驱动、消融与结果落盘。
- `src/viz.py` / `src/analyze.py`：图表与失败分析。
- `src/demo.py`：命令行演示（stats / trace / ga / halluc / list）。

# HyKGR

**面向知识图谱多跳推理的语义引导混合搜索与幻觉抑制方法**

《人工智能》2026 秋期末课程项目  
作者：蓝晟毓（202425310109）  
指导教师：王美华（通讯作者，wangmeihua@scau.edu.cn）

- 论文：[paper/final_paper.pdf](paper/final_paper.pdf)（Word 版：`paper/final_paper.docx`）
- 演示视频：[demo/DEMO_HyKGR_60s_字幕版.mp4](demo/DEMO_HyKGR_60s_字幕版.mp4)（59 秒，含旁白与中文字幕）
- 字幕文件：[demo/DEMO_HyKGR_60s.srt](demo/DEMO_HyKGR_60s.srt)

## 项目概述

HyKGR 把课程五次课堂报告组织为“**知识表示—混合搜索—小样本校准—证据校验**”四层：

1. **知识表示层**：属性图 + RDF 三元组 + 产生式规则；在变电设备知识图谱（181 个实体、233 条初始关系、18 条规则）上实现可追溯的前向链诊断。
2. **混合搜索层**：A* 风格最佳优先搜索 / MCTS + 遗传算法优化启发函数 + 受限 LLM 软先验 + 路径价值分类器 + 规则约束；主实验在 AI 学术知识图谱（1242 个实体、6174 条三元组、886 道 2–4 跳问题）上完成。
3. **小样本校准层**：路径价值分类器（6 维特征）+ Platt 校准；另以 mini-ImageNet 5-way 5-shot 视觉小样本作为方法边界（报告四）。
4. **证据校验层**：类型/锚点/环检测、正证据/反证、低置信拒答；低资源语言 RAG 方案与本地试点（报告五）。

五次报告与四层框架的对应关系、主实验设置、消融、校准和边界讨论见论文第 1–5 节。

## 主要结果

主实验（AI 学术知识图谱，test 集 178 题，统一 120 次扩展预算）：

| 方法 | 准确率 / % | 平均扩展节点 |
|---|---:|---:|
| BFS | 90.5 | 35.5 |
| A*（手工 h） | 93.8 | 16.0 |
| A* + GA | **100.0** | **3.0** |
| 完整混合（A*+GA+LLM+分类器+规则） | **100.0** | **3.0** |
| MCTS | 100.0 | 957.6 |
| A* 仅靠 LLM（压力测试） | 92.1 | 26.0 |

其他关键结果：

- 路径价值分数未校准 ECE = **0.170**；200 个校准样本的 Platt 校准后 **0.065**（20 次随机划分均值；图 5 为其中一次划分）。AUC 保持 0.937。
- 视觉小样本 5-shot：ProtoNet 47.20%，FCPN 49.25%（+2.05 个百分点）；完整协方差白化反向降到 45.67%，逐类协方差 39.85%。
- 领域案例：变电设备 10 条缺陷 + 5 条 DGA 用例全部通过，全库推理约 7–13 ms；网络安全 6/6 查询正确，AWCR 0.6850 vs Dempster 0.6217，噪声 0.3 时 CRHF 比纯贝叶斯高 7.3 个百分点。

## 仓库结构

```text
.
├─ paper/                    期末论文（PDF / DOCX）
├─ demo/                     59 秒字幕版 DEMO 与 SRT
├─ docs/                     论文图表（框架、主结果、校准、系统界面、搜索树）
├─ src/
│  ├─ ai-kg-search/          报告三：多跳问答搜索内核（主实验）
│  ├─ domain-kg-web/         报告一：变电设备知识图谱 Web 系统
│  ├─ netrisk-crhf/          报告二：一阶归结 + 贝叶斯 + D-S/AWCR + CRHF
│  ├─ fewshot-calibration/   报告四：小样本特征校准（PyTorch/ONNX）
│  ├─ lowres-rag/            报告五：低资源对比式 RAG 方案与试点文档
│  └─ calibration/           4.3 节路径价值分数 Platt 校准脚本与结果
├─ README.md
├─ LICENSE
├─ requirements.txt
└─ .gitignore
```

## 快速开始

环境：Python 3.12 + numpy/matplotlib；Node.js 24（领域 Web）；报告四另需 PyTorch/ONNX Runtime。

```bash
# 主实验（BFS/DFS/A*/MCTS/GA/LLM/分类器/规则）
cd src/ai-kg-search
python src/run.py

# 4.3 节：路径价值分类器的小样本 Platt 校准
cd ../..
python src/calibration/path_score_calibration.py

# 领域知识图谱 Web 系统
cd src/domain-kg-web
node src/evaluate.js
node src/server.js            # http://127.0.0.1:3100

# 报告四小样本校准
cd ../fewshot-calibration
# 见 module 内“运行说明.md”

# 报告二网络安全混合推理
cd ../netrisk-crhf
# 见 module 内 README.md
```

各模块的详细说明见其目录下的 README/运行说明。

## 说明与边界

- **LLM 部分**：报告三主实验使用可注入噪声的 LLM 模拟器，以控制幻觉率、保证可复现；系统预留了 OpenAI-compatible 真实 API 接口。论文摘要、4.1、5.3 已如实说明。
- **跨任务模块验证**：报告四（mini-ImageNet）和报告五（Swahili–English Belebele 试点）不是知识图谱多跳问答，本文把它们作为模块级验证而非主实验结论；论文 4.3/4.4 和 5.3 已注明边界。
- **报告五**：为实验方案 + 本地小样本 pilot，没有完整训练代码；`src/lowres-rag/` 提供方案与试点文档。
- **报告二**：KDDTrain+/KDDTest+ 原始数据未随仓库提交，`data/processed` 与 `data/cache` 已保留；原始数据可按模块 README 获取。
- **课程协作**：五次前期课堂报告中部分报告为课程小组共同完成；本仓库与论文由蓝晟毓整理、统一和补充，论文 1.2 节已注明“课程实践成果”。
- **数据许可**：代码采用 MIT License；AI 学术知识图谱来自 OpenAlex，mini-ImageNet、KDD、Belebele 等数据遵循各自原始许可。

## 引用

```bibtex
@misc{lan2026hykgr,
  author = {蓝晟毓 and 王美华},
  title = {HyKGR: 面向知识图谱多跳推理的语义引导混合搜索与幻觉抑制方法},
  year = {2026},
  howpublished = {\url{https://github.com/wodazhenjia/HyKGR}}
}
```

项目地址：https://github.com/wodazhenjia/HyKGR

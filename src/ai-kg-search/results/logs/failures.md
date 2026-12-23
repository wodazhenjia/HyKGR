# 失败案例汇编（自动生成）

## 各方法失败率
- dfs_random: 44/178 = 24.7%
- bfs: 17/178 = 9.6%
- astar_ga_noanchor: 17/178 = 9.6%
- astar_llm_only: 14/178 = 7.9%
- astar_uniform: 11/178 = 6.2%
- astar_hand: 11/178 = 6.2%
- astar_ga: 0/178 = 0.0%
- astar_ga_llm: 0/178 = 0.0%
- astar_full: 0/178 = 0.0%
- mcts: 0/178 = 0.0%
- mcts_llm: 0/178 = 0.0%
- mcts_full: 0/178 = 0.0%
- astar_full_noanchor: 0/178 = 0.0%

## 失败类型计数
- F1_预算耗尽: 114
- F2_前沿枯竭: 0
- F3_步数偏离: 0
- F4_答案选错: 0

## F1_预算耗尽
- [bfs] q913（4 跳 / T8_cited_author_country）
  - 问题：论文《Focal Loss for Dense Object Detection》引用的论文《Faster R-CNN: Towards Real-Time Object Detection with Region Proposal Networks》的作者 Kaiming He 所在机构位于哪个国家？
  - 标准答案：美国；预测：None
  - 扩展 120 节点 / 0 步；标准路径 ['Focal Loss for Dense Object Detection', 'Faster R-CNN: Towards Real-Time Object Detection with Region Proposal Networks', 'Kaiming He', 'Meta (United States)', '美国']
- [bfs] q914（4 跳 / T8_cited_author_country）
  - 问题：论文《Focal Loss for Dense Object Detection》引用的论文《Faster R-CNN: Towards Real-Time Object Detection with Region Proposal Networks》的作者 Kaiming He 所在机构位于哪个国家？
  - 标准答案：美国；预测：None
  - 扩展 120 节点 / 0 步；标准路径 ['Focal Loss for Dense Object Detection', 'Faster R-CNN: Towards Real-Time Object Detection with Region Proposal Networks', 'Kaiming He', 'Microsoft (United States)', '美国']
- [bfs] q916（4 跳 / T8_cited_author_country）
  - 问题：论文《Focal Loss for Dense Object Detection》引用的论文《Faster R-CNN: Towards Real-Time Object Detection with Region Proposal Networks》的作者 Ross Girshick 所在机构位于哪个国家？
  - 标准答案：美国；预测：None
  - 扩展 120 节点 / 0 步；标准路径 ['Focal Loss for Dense Object Detection', 'Faster R-CNN: Towards Real-Time Object Detection with Region Proposal Networks', 'Ross Girshick', 'University of California, Berkeley', '美国']
- [bfs] q921（4 跳 / T8_cited_author_country）
  - 问题：论文《Focal Loss for Dense Object Detection》引用的论文《You Only Look Once: Unified, Real-Time Object Detection》的作者 Ross Girshick 所在机构位于哪个国家？
  - 标准答案：美国；预测：None
  - 扩展 120 节点 / 0 步；标准路径 ['Focal Loss for Dense Object Detection', 'You Only Look Once: Unified, Real-Time Object Detection', 'Ross Girshick', 'University of California, Berkeley', '美国']

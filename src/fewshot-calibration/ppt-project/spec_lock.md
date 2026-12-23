<!-- ppt-master-schema: spec-lock/v1 -->
# Execution Lock

## canvas
- viewBox: 0 0 1280 720
- format: PPT 16:9

## communication
- primary_language: zh-CN
- audience: 课程评审老师与同班同学（人工智能方向），有深度学习基础，未接触过小样本特征校准
- objective: 用 8 分钟讲清 CNN 特征在少样本 episode 上的漂移机制，并让听众复述三条假设的判定与两条工程结论
- core_message: 校准的增益来自低阶统计量与原型更新，不来自高阶协方差；被证伪的假设构成可交付的知识边界
- consumption_mode: balanced

## mode
- mode: pyramid

## visual_style
- visual_style: swiss-minimal

## colors
- background: #FAFAF8
- secondary_bg: #E9E9E3
- primary: #14181C
- accent: #0E6E6E
- secondary_accent: #B4341F
- body_text: #23282D
- secondary_text: #5A6067
- divider: #D5D5CE
- positive: #0E6E6E
- negative: #B4341F

## typography
- font_family: Microsoft YaHei, Arial, sans-serif
- title_family: Microsoft YaHei, Arial, sans-serif
- body_family: Microsoft YaHei, Arial, sans-serif
- data_family: Consolas, Microsoft YaHei, monospace
- body: 24
- title: 40
- subtitle: 28
- lead: 30
- annotation: 18
- footnote: 15
- data: 56

## icons
- library: none
- inventory: none

## page_rhythm
- P01: anchor
- P02: dense
- P03: breathing
- P04: dense
- P05: breathing
- P06: dense
- P07: dense
- P08: breathing
- P09: dense
- P10: dense
- P11: dense
- P12: dense
- P13: anchor

## pptx_structure
- mode: flat

## images
- p06: images/F5_curves.png | source=user | crop=no-crop
- p07: images/F1_main.png | source=user | crop=no-crop
- p09: images/F2_ablation.png | source=user | crop=no-crop
- p11: images/F3_tsne.png | source=user | crop=no-crop
- p12: images/F6_edge.png | source=user | crop=no-crop

## page_visualizations
- P10: table/metric_table

## forbidden
- `mask`, `<style>`, `class`, external CSS, `<foreignObject>`, `textPath`, `@font-face`, `<animate*>`, `<set>`, `<script>` / event attributes, `<iframe>`
- HTML named entities in text; write typography as raw Unicode and escape XML reserved characters

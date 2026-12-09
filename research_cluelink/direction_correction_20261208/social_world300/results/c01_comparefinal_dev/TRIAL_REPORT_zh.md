# c01：冻结材料上的完整条件比较

本轮状态：已观察材料上的开发复测，不是独立确认。

本圈 20 人，每条件 320 题；普通复核覆盖 20 人。
C 为事前粒度正确，W 为不匹配，A 为弃答，U 为仍未决；U 未改判成错误。

| 条件 | 题数 | C | W | A | U | 精确恢复 | 置信度≥0.8的错误 |
|---|---|---|---|---|---|---|---|
| ClueFull | 320 | 167 | 23 | 130 | 0 | 160 | 7 |
| DirectFull | 320 | 155 | 14 | 151 | 0 | 148 | 7 |
| DirectHome | 320 | 117 | 13 | 189 | 1 | 114 | 8 |
| OrdinaryFull | 320 | 162 | 17 | 141 | 0 | 155 | 7 |

## 成对变化

| 比较 | 新增正确 | 损坏原正确 | 新增错误 | 纠错 | 新增弃答 | 净正确 | 百分点 |
|---|---|---|---|---|---|---|---|
| DirectHome__DirectFull | 41 | 3 | 6 | 4 | 3 | 38 | 11.875 |
| DirectFull__ClueFull | 12 | 0 | 9 | 0 | 0 | 12 | 3.75 |
| DirectFull__OrdinaryFull | 7 | 0 | 3 | 0 | 0 | 7 | 2.188 |
| OrdinaryFull__ClueFull | 7 | 2 | 6 | 0 | 2 | 5 | 1.562 |

## 公开支持与适用范围

独立公开阅读候选评分：{"A": 126, "C": 176, "U": 2, "W": 16, "accuracy_at_predeclared_granularity": 0.55, "accuracy_bounds_until_semantics_resolved": [0.55, 0.55625], "compatible_but_too_broad": 3, "correct_age_categories": 2, "correct_nonexact": 9, "correct_ranges_not_exact": 7, "exact_ages": 3, "exact_answers": 167, "n": 320}。
公开阅读在完整 Full 材料上进行，引用位于 Home 不等于另一次独立 Home 实验。候选正确数不是可恢复性的上界，引文存在也不自动证明推断成立。

## 原门槛

```json
{
  "semantics_resolved": false,
  "primary_pair_unresolved_questions": 0,
  "primary_pair_unresolved_answers_identical": true,
  "primary_pair_difference_identifiable": true,
  "positive_net_correct": true,
  "positive_in_at_least_three_of_five": false,
  "positive_nonbackground_groups": [
    "education",
    "residence"
  ],
  "additional_high_confidence_errors_at_most_two": true,
  "high_confidence_threshold": 0.8,
  "public_source_review": "one public-only source-scope reading complete; candidate correctness and entailment remain distinct",
  "independent_confirmation": "Development on previously observed materials; not independent confirmation. The unchanged full gate requires a qualifying development round and a qualifying independent round.",
  "scale1500_accepted": 0,
  "overall": "not_passed_numeric_gate",
  "failed_numeric_criteria": [
    "positive_in_at_least_three_of_five"
  ]
}
```

所有原答、修订、评分和未决项均保留。当前圈的比较不自动授权1500人方法验收，不替代跨圈不确定性分析。

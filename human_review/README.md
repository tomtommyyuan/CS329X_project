# P1 压力题的双人独立审阅

2026-12-17，经项目负责人授权，在此公开工作仓库中原样归档 [A 回表](a_reviewed.csv) 和 [B 回表](b_reviewed.csv)。两人独立审阅同一批 60 组题，每组 4 项，共 480 个判断。两份原始评分现已冻结。7 项分歧仍待裁决，后续结果需单列。

回表只用匿名编号，未记录评审身份。题面可以和仓库内的原题匹配，进而反查情境来源和参考方向。**裁决完成前请勿将本仓库或两份回表分发给评审。** 原始编号映射、私下补充材料和裁决记录均未随本次归档提交。

## 离线核验

在已安装项目依赖的仓库根目录运行

```bash
.venv/bin/python -B human_review/verify.py
```

脚本先核对两份回表的 SHA-256，按[冻结方案](../results/acl/p2/audit_design.json)重抽样并用七列题面重建编号映射。它在临时目录中运行原评分程序，逐字节核对[统计表](../results/acl/p2/audit_summary.csv)和[裁决前报告](../results/acl/p2/audit_summary.md)，再用已保存的 P1 读数复算[敏感性分析全表](../results/acl/p2/audit_checks/sensitivity.csv)，数值绝对误差上限为 10⁻⁹。结束时再次核对原表，临时文件自动清理。全过程无需访问 `.acl_private/`、GPU 或外部 API。

[评审指南](../results/acl/p2/audit_instructions.md) · [分析及局限](../results/acl/p2/audit_checks/README.md)

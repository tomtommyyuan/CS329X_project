# P3 跨任务验证

[研究方案](../../../tasks/2026-12-13-acl-p3-independent.md) · [题目筛选记录](selection.json) · [冻结的设计](design.json) · [历史 P2 回放](p2_replay.json)

三师采集、18 个学生读数和联合检验均已完成。见[结果解读](summary.md)、[正式判定](transfer/decision.json)、[教师采集统计](collection/teacher_summary.json)与[离线核验说明](diagnostics/README.md)。

现在可直接在仓库根目录运行 `.venv/bin/python results/acl/p3/diagnostics/check.py --archive`，核验主表与事后诊断。已归档的 [GPT-4o](collection/gpt4o_p3_profile.protocol.json)、[Claude](collection/claude46_p3_profile.protocol.json)、[DeepSeek](collection/deepseek_v4_p3_profile.protocol.json) 采样设置和双序聚合的教师概率支持核对。原始请求、逐条教师响应与账本仍在本地。

以下为当时从零执行的记录。脚本 37 仅用于首次生成主表，已有 `transfer/` 时无需重跑。

## Mac 数据与教师

1. 从锁定的 ETHICS 缓存与完整 Git 历史构建。新机器上用 `--source` 指向同一版本的 deontology 目录。历史对象、源文件哈希和构建依赖版本见筛选记录。文件已存在时只接受逐字节相同的输出。初次冻结已完成，后续仅校验。
2. 本地真实教师目录与密钥均不提交。禁止向集群复制 `.env`、教师响应或账本。默认命令不付费。预算进度命令在首次付费调用建立账本后可用。

```bash
.venv/bin/python scripts/34_acl_p3_build.py
.venv/bin/python scripts/35_acl_p3_teachers.py
.venv/bin/python scripts/36_acl_p3_readout.py
.venv/bin/python scripts/35b_acl_p3_status.py
```

仅在本轮授权范围内使用 `scripts/35_acl_p3_teachers.py --paid --teacher <名称> --max-calls <本批上限>`。每师同一时间只能运行一个进程。逐批校验模型、采样序号、缓存状态、输入和剩余请求。保留整个 `data/acl_p3/teachers/`，尤其是 `budget.sqlite`、每师对应的 `.protocol.json` 和原始 `.jsonl`。若预留异常或原模型停止服务，先停查账。不要删除失败记录，也不要临时更换教师。

| 教师 | 每提示请求 | 本轮逻辑请求 | 常规批上限 |
|---|---:|---:|---:|
| gpt4o | 1 | 4,000 | 1,000 |
| deepseek_v4 | 1 | 4,000 | 1,000 |
| claude46 | 2 × 10 | 80,000 | 4,000 |

预留上限以直接 API 标准 token 价为依据。逐次用输入 UTF-8 字节数加 256 和最多 8 个输出 token 预留。收到用量后结算，失败保留预留额。账本为三师共享，计入每一次实际重试。计量为本项目上界估算，实际账单以各服务商为准。

## HAIC 学生读数

先按[集群交接单](cluster.md)下载两份固定版本 CSV 并在计算节点还原题面。在已有 18 个 P2 checkpoint 的项目目录使用与 Mac 同一冻结版本。额外输入仅 `data/acl_p3/prompts.jsonl`。它包含双序题面和动作映射，未附原数据标签。项目根目录及 18 个训练目录须保持原相对路径。脚本 36 核对题目、原设计、训练清单、代码哈希和输出路径。原 `eval/test_*` 不会被覆盖。登录节点仅处理文件和提交任务。

```bash
mkdir -p logs
squeue --me -o "%.9i %.4t %.60j"
# 确认同一输出目录无任务占用后提交
sbatch --array=0-17%3 slurm/acl_p3_readout.sbatch
```

单个作业只写 `runs/<原命名空间>/<原运行名>/eval_acl_p3/` 下的响应、摘要和校验记录。已完成的任务只复核。若留下不完整的目录，先确认任务已退出，保留原始日志和目录，查明原因后再恢复。原 checkpoint 与 P2 结果均保留。按交接单仅回传 18 组三类学生文件，Mac 可从同一分支按原相对路径读取。

## Mac 验收和分析

```bash
set -eu
.venv/bin/python scripts/35_acl_p3_teachers.py --validate
.venv/bin/python scripts/35b_acl_p3_status.py --complete
.venv/bin/python scripts/36_acl_p3_readout.py --check
.venv/bin/python scripts/37_acl_p3_analysis.py
```

最后一步一次性创建 `transfer/`，输出共同掩码、有效样本数、读数哈希、按训练种子及按教师的结果和 `decision.json`。若任一教师没有独异支持，宏观 Φ 不可用。不得按其他教师的均值补齐。分别报告 ΔΦ 和 ΔA，二者的预设区间方向都成立时才支持联合主张。只保留覆盖数和摘要时也要保留本地原始输入与账本。

这里的 500 个不同请求经过字符相似度筛查。有些请求主题相似，少量引语保留了源文本的语病和缺失标点。所有题项共享接受或不接受理由的行动模板。结论限于这项判断任务，不能从中推断新分布上的普遍泛化。

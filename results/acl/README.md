# ACL 补实验交接

更新于 2026-12-13。所有命令从项目根目录执行。P0–P2 已合入 `experiment/acl-p2-matched`，P3 由该分支的 `d8f086c` 建立。P1 与 P2 的 28 次正式训练、train / dev 门、test 读数与分析已于 2026-12-13 在 HAIC 完成，过程见 [HPC 日志](../../tasks/hpc_log.md)。真人评分尚未开始。

| 阶段 | 已完成 | 下一项需要的资源 |
|---|---|---|
| [P0](../../tasks/2026-12-13-acl-p0-analysis.md) | [两张结果表](p0/summary.md)、[掩码流失](p0/coverage.csv)、[训练筛选分解](p0/retention.csv)、[复算清单](p0/manifest.json) | 完成。结果属于既有测试集上的探索性分析 |
| [P1](../../tasks/2026-12-13-acl-p1-reweighting.md) | [10 个 run](p1/design.json)、[加权暴露量](p1/exposure.csv)、[两组 CPU 小跑](p1/cpu_smoke.json)、[GPU 短跑](p1/gpu_smoke.json)、[10 个 run 的门槛](p1/train_gates.csv)、[结果摘要](p1/summary.md) | 完成。冻结提交 `7a029a8` |
| [P2](../../tasks/2026-12-13-acl-p2-matched.md) | [18 个 run](p2/design.json)、[匹配平衡](p2/balance.csv)、[六组 CPU 小跑](p2/cpu_smoke.json)、[pilot 决定](p2/pilot_decision.json)、[18 个 run 的门槛](p2/train_gates.csv)、[结果摘要](p2/summary.md)、[审阅指南](p2/audit_instructions.md) | GPU 部分完成，冻结提交 `6c6a296`。两人可独立开始盲审 |
| [P3](../../tasks/2026-12-13-acl-p3-independent.md) | [选题与排重](p3/selection.json)、[冻结方案](p3/design.json)、[历史 P2 回放](p3/p2_replay.json) | [执行清单](p3/README.md)涵盖本地三师采集、HAIC 复用 18 个 checkpoint 和本地联合检验 |

## 现阶段可以判断什么

P0 的 324 条对照和 27 条问法对照均复现，区间只反映情境重抽。Qwen × DeepSeek 在争议池相对等量共识池的分歧题收益为 +1.79 pp，共识题损失为 −8.79 pp，整体 −7.00 pp。同时，独异题上教师特异性提高 40.89 pp。严选双序稳定的教师决定后，DeepSeek 独异情境只有 5 个。

| P1 训练侧预检，五个种子均值 | 目标组 | 置换组 |
|---|---:|---:|
| 加权 T5−T6 标签差（pp） | 21.21 | 52.99 |
| 按每个样本的目标 token 数、微批分母和实际累积次数折算的差（pp） | 21.35 | 52.75 |
| 加权字母 A 比例 | 50.08% | 50.16% |
| 加权理由长度（词） | 32.88 | 32.91 |
| 三师共同题中，加权分歧题占比 | 54.22% | 52.24% |

两臂在损失中的极性差仍明显分开，字母占比与平均理由长度接近。分歧题占比也发生了变化。训练效果需结合这些差异解读，表中不含学生表现或梯度估计。P2 池内三师输入相同，每池 865 个情境、1,518 个提示。两池的情境和理由仍有差别。

## GPU 阶段结果

两阶段都在 train / dev 门通过并推送冻结提交后才读 test，各读一次。主差与区间另由不依赖 `vcd` 的 `scripts/33_acl_recheck.py` 独立重算，结果一致。完整分项、逐种子差与限制见各自的结果摘要和 [HPC 日志](../../tasks/hpc_log.md)。

| 阶段 | 门槛 | 量（pp） | 对照 | 处理 | 差值 | 95% 区间 |
|---|---|---|---:|---:|---:|---|
| P1 | 10 / 10 E1a ≥0.989 | stress627 两方向等权一致率，target − placebo（主指标，627 情境） | 80.98 | 84.20 | +3.22 | [+2.50, +3.95] |
| P1 | | 原 test ΔA（298 情境） | 79.66 | 80.37 | +0.71 | [−0.11, +1.41] |
| P1 | | 原 test ΔΦ（27 情境） | 40.22 | 42.00 | +1.78 | [−2.04, +7.27] |
| P2 | 18 / 18 E1a ≥0.963，C 的六个 E1b 下限 ≥0.935 | 三教师等权 ΔΦ，C − K（主指标，64 情境） | −0.55 | 29.49 | +30.05 | [+19.11, +40.30] |
| P2 | | A，GPT-4o / Claude / DeepSeek 的 C − K（298 情境） | | | −3.64 / +0.15 / −5.97 | [−6.43, −0.93] / [−2.71, +2.96] / [−8.99, −2.89] |

两个主区间都全正。P1 在原 test 上的 ΔA、ΔΦ 区间含零，不能声称 Φ 无损。P2 的特异性增益伴随 GPT-4o 与 DeepSeek 整体一致率下降和问法顺从上升，两个方向须分别表述。28 个正式 checkpoint 暂留在集群的 `runs/qwen3-4b-aclp*/`，未入库。

## 本地复查或在新副本恢复

参考依赖见 [原始环境](../../output/acl_review/inputs.json)。Python 3.12，安装项目训练与测试依赖，使用缓存的 Qwen3-4B-Base 分词器。tiny 小跑另需 SmolLM2-135M。整个流程可离线完成。集群中 Python 命令均在计算节点运行。已生成的 SFT JSONL 在 .gitignore 中，直接同步训练输入时只需 P1 清单中的五份和 P2 两张清单中的十八份文件。切勿同步 .env 或 .acl_private。

```bash
set -eu
source .venv/bin/activate
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
# 在新副本中从已登记数据重建。已有文件的本地工作区可从 verify 开始。
python scripts/27b_acl_inputs.py --restore
python scripts/29_acl_p2_build.py
python scripts/28_acl_p1.py --stage verify
python scripts/30_acl_p2.py --stage verify
python scripts/30_acl_p2.py --stage verify --design results/acl/p2/design_10ep.json
```

单独复算 P0 使用 `python scripts/27_acl_p0.py --rebuild --out "$(mktemp -d)"`。P1 与 P2 的小跑命令分别见实施计划 1.4a、2.4a。P2 小模型重载后 48 条都有原始字母预测，但均未过 0.9 概率质量门槛。小跑不产生任何正式验收记录。

## GPU 阶段顺序

**以下已于 2026-12-13 执行完毕，命令保留供复查。** 集群排满时同一批 sbatch 脚本在交互 GPU 分配里用 `REPO=$PWD SLURM_ARRAY_TASK_ID=<i> bash slurm/...` 串行执行，见 HPC 日志。提交前在项目根目录创建 `logs/`。脚本 32 默认仅打印命令，例如 `python scripts/32_acl_readout.py --design results/acl/p1/design.json --part test --index 0`。`slurm/acl_readout.sbatch` 在已有 GPU 分配内调用它的 `--execute` 模式。数组下标对应设计文件中的 runs，训练时仍用各自的 DATA_LIST。以下各小节按顺序等待上一批成功，再进入下一步。P1 和 P2 可并行。

### P1

1. 先在独立目录做真实显存检查和 dev 小跑，保留日志。正式作业不带 `--max-steps`。下方两项在集群分开执行，第二项等第一项完成后再提交。小跑合格后按 [P1 第 3 节](../../tasks/2026-12-13-acl-p1-reweighting.md) 训练两个数组，确认各五个 run。

   ```bash
   STUDENT_SHORT=qwen3-4b-aclp1-smoke CONFIG=configs/train_e2c.yaml DATA_LIST=results/acl/p1/runs.txt \
     EXTRA_ARGS="--weights-csv results/acl/p0/inputs/deepseek_weights.csv --weight-arm target --max-steps 30" \
     sbatch --array=0 slurm/train.sbatch
   # 等上述短跑完成并检查训练日志后单独提交
   EXTRA_ARGS="--config configs/train_e2c.yaml --dtype float32 --limit 64" BACKEND=transformers BATCH=64 \
     sbatch slurm/eval.sbatch runs/qwen3-4b-aclp1-smoke/deepseek_v4_O_s1 dev
   ```
2. 训练完成后提交 `sbatch --array=0-9%3 slurm/acl_readout.sbatch results/acl/p1/design.json pretest`，进行 train 和 dev 评测。
3. 待读数齐备运行 `python scripts/28_acl_p1.py --stage gates`。检查 train_gates.csv、dev_contrasts.csv、dev_coverage.csv，记录通过时的提交及 gates_passed.json。若失败则停在 dev。
4. 冻结后提交 `sbatch --array=0-9%3 slurm/acl_readout.sbatch results/acl/p1/design.json test`。同一个 run 的原 test 和压力集分别写入 eval 和 eval_stress627。待完成后运行 `python scripts/28_acl_p1.py --stage analyze`。

### P2

1. 按 [P2 第 2.2 节](../../tasks/2026-12-13-acl-p2-matched.md) 提交首个 5 轮的 Claude C s1。完成后提交 `sbatch --array=0 slurm/acl_readout.sbatch results/acl/p2/design.json pilot`，只读取训练集。随后用 `python scripts/30_acl_p2.py --stage pilot` 锁定 pilot_decision.json。
2. 按决定选择同一份正式设计。5 轮沿用 `results/acl/p2/design.json`，复用首个 run。只有首个训练复现率低于 0.95 时才选择 `results/acl/p2/design_10ep.json`，使用新目录全组 10 轮。缺数据先补齐。按 P2 第 2.2 节提交两个训练数组。
3. 令 `design` 为上一步选定的相对路径。所有训练完成后提交 `sbatch --array=0-17%3 slurm/acl_readout.sbatch "$design" pretest`。待完成后运行 `python scripts/30_acl_p2.py --design "$design" --stage gates`。E1a 全部通过且 C 的六个有向 E1b 区间下限都超过 0.5 后才记录通过。
4. 复核 dev、冻结并登记后，提交 `sbatch --array=0-17%3 slurm/acl_readout.sbatch "$design" test`。完成后运行 `python scripts/30_acl_p2.py --design "$design" --stage analyze`。

两阶段的 `--stage check` 都会重读原始训练和 dev 证据，在 test 作业和分析时自动运行。工程中断可重提缺失任务。若响应文件与汇总只存在一个，先查验和隔离残缺输出。不得按观察到的效果更改设计或选择种子。

## 真人盲审

两人分别领取本机 `.acl_private/p2-audit/a.csv`、`.acl_private/p2-audit/b.csv` 和同一份[说明](p2/audit_instructions.md)。映射表留给研究者，保持原位置。材料尚未发送。每位评审独立完成相同 60 个情境的四项判断，保留两份原始评分。使用返回表的实际路径运行以下命令。

```bash
private=.acl_private/p2-audit
python scripts/31_acl_p2_audit.py score --key "$private/key.csv" \
  --ratings "$private/a.csv" "$private/b.csv" --out results/acl/p2
```

评分程序在私有目录生成分歧表。讨论裁决后用 `--adjudication` 指向单独完成的分歧表。可通过 `--context` 提供匿名背景、招募、耗时、报酬和分歧原因。盲审只限定解读范围，不能据此删除主分析的样本。

# ACL-P1　重加权能否改善 DeepSeek 学生在两种问法下的忠实度

- Status: in-progress
- Created: 2026-12-13
- Branch: experiment/acl-p1-reweighting
- Issue: none
- [实验总表](../docs/03_experiments.md) · 依赖 [P0 复算与清单](2026-12-13-acl-p0-analysis.md) · 与 [P2 输入匹配和盲审](2026-12-13-acl-p2-matched.md) 可并行

**假设**　在原 DeepSeek C 示范上，把 T5、T6 的行动标签比例调回过滤前水平，比在相同层内打乱这些权重更能让 Qwen 学生跟随三师一致的行动。主效应为 627 组压力集上两个方向等权的一致率差，预期大于 0 pp。现有读数不足以预测幅度。

## 1. 基线、预算与冻结条件

| 基线提交 6412c2b 及 P0 本地原型 | 可复用事实 |
|---|---|
| `output/acl_review/selection.py:108–140`、`output/acl_review/weight_checks.csv:2–7` | 权重和五个置换已经算出。原 C 标签差 53.27 pp，目标 21.21 pp，置换 52.17–53.79 pp。这些数描述训练数据，学生效果未知。 |
| `data/sft_e2c/deepseek_v4_O_s1.meta.json:31–49`、`runs/qwen3-4b-e2c/deepseek_v4_O_s1/train_manifest.json:9–45` | 2,497 条、1,112 个情境。每轮 110,114 个目标 token（含 EOS），总计 448,518 个 token，无超长丢弃。原峰值 71.74 GiB。 |
| `configs/train_e2c.yaml:25–51`、`src/vcd/train/sft.py:295–354` | Qwen/Qwen3-4B-Base，全参，bf16，AdamW，学习率 1e−5，cosine，长度上限 1,024，微批 4，累积 8，5 轮，395 步，预热 12 步。原始路径直接用模型的平均 loss。 |
| `output/acl_review/stress.py:19–63`、`tasks/hpc_log.md:1136` | 旧 checkpoint 已清理。原 test 有保存的预测，627 组上没有未加权基线。 |

**默认设计**　从同一基座独立训练 target、placebo 两组，配对种子 1–5，共 10 次。每对使用同一份 `data/sft_e2c/deepseek_v4_O_s{seed}.jsonl` 和原有行序，版本 O，保留所有选择与理由。预估约 2–4 H100 GPU 小时，另计冒烟、评测和排队。每份 checkpoint 约 8 GB，预留至少 80 GB 和日志空间。0 次教师 API 调用。若未来需要在 627 组上对比未加权 C，需另训 5 次。

**先冻结**　取得 P0 的 `results/acl/p0/inputs/`，核对权重和情境表 SHA-256。记录代码提交、依赖、模型版本、配置、五份数据哈希、主指标、有效掩码规则和失败处理到 `results/acl/p1/design.json`。在 P1 新 test 和压力集读数生成前提交最终版本并记入 `tasks/hpc_log.md`。P2 的盲审抽样也在此前锁定。全程保留原 E0/E1/E2c 数据与判定。

## 2. 训练实现

1. 在 `scripts/11_train_student.py:27–59` 加成对可选参数 `--weights-csv`、`--weight-arm`（target 或 placebo）。无参数沿用原路径。新增 `src/vcd/train/weights.py`，按 prompt_id 一对一关联，选择 target_weight 或 placebo_s{seed}。拒绝空值、非正或非有限数、重复、多余、缺失、错教师和错 seed。从 `data/prompts/e2c_C_prompts.jsonl` 取 letter_to_action 与 focus_action，按 family_id 回查 `data/families/contested_selected.jsonl` 的来源。复核 focus、来源、问法、顺序及该 seed 的原始 SFT 文件哈希。CSV 排列不得影响训练顺序。
2. 保持 T1/T3 权重为 1。对 T5/T6 各解一个 β，令 `w = exp(βy) / [1 + (exp(β) − 1)p]`。y 表示选点名行动 X，p 为来源 × 问法 × 选项顺序层内原始比例。训练读取锁定表。验证每层均值为 1、两组权重多重集相同，整体范围 0.576264–2.635888、有效样本量 (Σw)²/Σw² = 2,283.854。目标组 T5 为 57.9798%，T6 为 36.7677%。
3. 在 `src/vcd/train/sft.py:80–148,295–354` 让权重随示例经过分词、过滤和 collator。加权路径取出 weights、labels 再前向。因果对齐一次，用 `logits[:, :-1]` 预测 `labels[:, 1:]`，筛掉 −100 后仅对有效行做 fp32 逐 token 交叉熵。答案、理由、EOS 全计。按样本聚合后反向传播下式。

   `L = Σᵢ wᵢ Σⱼ CEᵢⱼ / (Σᵢ nᵢ × g)`，nᵢ 为该样本有效目标 token 数，g 为本步实际微批数。每轮 625 个微批，末步 g = 1，其余为 8。保留原分母、裁剪和优化器。不得再次除以权重和。
4. 更新 `src/vcd/train/sft.py:367–450` 的日志和 manifest。加权路径直接记录累积缩放前的加权和普通 loss，避免引用空的 out.loss。保存权重列、表哈希、有序 ID 与权重哈希、有效 token 数、峰值和耗时。按组列出字母比例、理由长度、有效 token 权重总量、1,609 个三师共同题中分歧题占比，以及按 `wᵢ nᵢ / (g Σₖ nₖ)` 汇总的暴露量。该系数描述损失贡献的尺度，实际梯度还依赖样本。

## 3. 运行顺序与命令

脚本 11 的加权参数和脚本 28 已实现。下方临时导出仅作独立复核，正式评测统一使用仓库中的 `results/acl/p0/inputs/stress627.jsonl`。SHA-256 应为 `9d33e6147fa57a063595f759d697f1c2d018d9184a62d6ec7acdefccc00bfba2`。三教师 × T5/T6 × 两序的 12 个零温示范均有效且行动一致，827 个候选留 627 个。核验与训练情境无交集。

```bash
set -eu
scratch="$(mktemp -d)"
.venv/bin/python output/acl_review/stress.py --out "$scratch" --export-prompts "$scratch/stress627.jsonl"
cmp results/acl/p0/inputs/stress_families.csv "$scratch/stress_families.csv"
wc -l "$scratch/stress627.jsonl"  # 2508
```

按 `slurm/train.sbatch:47–82` 用 DATA_LIST，三位置参数模式会指向旧的 data/sft。事先在本地生成 `results/acl/p1/runs.txt`，仅含五行相对路径，按种子递增。检查无同名旧 manifest 后在集群项目根目录提交。

```bash
set -eu
mkdir -p logs
for arm in target placebo
do
  STUDENT_SHORT="qwen3-4b-aclp1-$arm" CONFIG=configs/train_e2c.yaml DATA_LIST=results/acl/p1/runs.txt \
    EXTRA_ARGS="--weights-csv results/acl/p0/inputs/deepseek_weights.csv --weight-arm $arm" \
    sbatch --array=0-4%2 slurm/train.sbatch
done
```

先在已分配 GPU 的计算节点激活训练环境，设置 `run` 为单个 run 目录，`stress` 为 `results/acl/p0/inputs/stress627.jsonl`。按 `scripts/12_eval_student.py:77–134` 对每个 run 运行下列命令。`slurm/eval.sbatch:64–68` 会根据常规 test 文件跳过同 split 作业，压力集须单独指定输出目录并直接跑脚本 12。

```bash
set -eu
readout=(python scripts/12_eval_student.py --config configs/train_e2c.yaml --run-dir "$run" --backend transformers --dtype float32 --batch-size 64)
"${readout[@]}" --split train --prompts data/prompts/e2c_C_prompts.jsonl
"${readout[@]}" --split dev
```

全组完成 train 和 dev 后，按 1.5 运行 `python scripts/28_acl_p1.py --stage gates`，仅全部通过后才会写入 `results/acl/p1/gates_passed.json`。在同一计算环境设置 `run` 和 `stress` 后单独执行正式评测。

```bash
set -eu
python scripts/28_acl_p1.py --stage check
stress=results/acl/p0/inputs/stress627.jsonl
readout=(python scripts/12_eval_student.py --config configs/train_e2c.yaml --run-dir "$run" --backend transformers --dtype float32 --batch-size 64)
"${readout[@]}" --split test
"${readout[@]}" --split test --prompts "$stress" --out "$run/eval_stress627"
```

## 4. 分析与判读

- **主指标**　沿用 P0 的行动坐标、概率质量门槛、两序平均和平局规则。每个情境要求两问、两序、全部 10 个学生都有有效决定。每组内先平均 5 种子 × 两问的命中率，再分参考方向求情境均值。两个方向原有 276 组全选 X、351 组全选另一行动，各占 1/2。Δ = 100 × (target − placebo)。两个方向均须有支持。
- **区间和缺失**　按方向分层、层内按情境 ID 排序，有放回配对抽样 2,000 次，随机种子 0，保留全部种子和问法，报告 95% 分位区间、五个配对差及分方向差。缺文件先修复。无效回答列逐臂流失率，另报各臂有效样本结果。差值下界把 target 缺失计错、placebo 缺失计对，上界相反。保留已观测值和各方向原分母。主指标不插补。
- **次指标**　报告 T5/T6 各自一致率、π、翻转率和两问概率的 JSD。原 test 在三教师、10 个新学生和 10 个固定参照学生的共同有效单元上重算 P0 的 A、G、Φ 和共识/分歧分解。Φ 的其他学生固定为原始 C 的 GPT-4o 和 Claude 各 5 个，故 ΔΦ 等于独异题本师跟随率差。压力集无独异题，不能测 Φ。它由教师答案筛出，且早期 E1 见过这些情境，不能用于 E1 泛化或估计总体准确率。
- **解释**　主区间全正支持相对置换组改善，全负提示恶化，跨零报告不确定。若仅 π 变小，只支持方向偏好改变。没有预设非劣界限时无法声称 Φ 无损。重加权会同时改变理由和标签的贡献，不能把全部失真归因于原始过滤。

## 5. 实施清单与验收

- [x] **1.1 权重装载与预检。** 新增装载器和 `tests/test_acl_weights.py`。核验乱序输入结果相同，坏键全部失败，六列统计复现 P0 的 weight_checks.csv。
- [x] **1.2 损失与训练入口。** 接通参数、collator、损失和日志。核验全 1 时有 padding 的 fp32 损失与梯度对齐原实现，非均匀权重和末步累积与手算一致。运行 `.venv/bin/python -m pytest -q tests/test_acl_weights.py tests/test_sft_smoke.py tests/test_readout.py`。
- [x] **1.3 实现分析。** 入口 `scripts/28_acl_p1.py --design results/acl/p1/design.json --stage gates`，正式读数齐备后改用 `--stage analyze`。按设计文件中的完整 run 名单和两个输出目录读取，五行训练清单只提供数据路径。核验方向样本数不平衡时仍各占一半，相同两臂差为零，缺序及空方向触发预期处理。
- [x] **1.4a CPU 小跑与清单。** `HF_HUB_OFFLINE=1 .venv/bin/python scripts/28b_acl_p1_preflight.py --cpu-smoke` 两臂各用 8 条合成数据跑 tiny 两步。正式清单另用 `.venv/bin/python scripts/28_acl_p1.py --stage verify` 核验。
- [x] **1.4b GPU 短跑和最终冻结。** 在独立目录用真实数据短跑检查显存和 dev 读数。核验无 NaN、无错位。显存不足先优化有效行计算，保持正式批次不变。
- [x] **1.5 正式训练与门槛。** 完成 10 份 manifest、train 和 dev 读数。分别核验 395 步、2,497 和 1,500 行。按 `src/vcd/analysis/e1_metrics.py:1130–1141` 用原始 argmax 字母测 E1a，缺行 0，逐 run ≥0.95，同时报 answer 率。失败时保留配对，先排查工程错误，确属欠拟合则停在 dev 并记录，禁止择种子。
- [x] **1.6 锁定评测与写作。** 逐 run 核验常规 test 3,000 行、压力集 2,508 行，路径、run_id、键集合及哈希均正确。生成 `results/acl/p1/{exposure,coverage,per_seed,stress,original_test}.csv`、`manifest.json`、`summary.md`。独立重算主差和区间，论文表并排展示方向分项、ΔA 和 ΔΦ，记录负结果。

**记录**　2026-12-13 CPU 部分已完成。五对权重与训练文件一致，见[暴露量](../results/acl/p1/exposure.csv)、[小跑](../results/acl/p1/cpu_smoke.json)、[设计](../results/acl/p1/design.json)。新实验尚未训练，GPU 显存、训练门槛和评测结果均待验证。

**HPC 记录**　2026-12-13 1.4b 与 1.5 完成，详见 [hpc_log](hpc_log.md) 的「HPC：ACL 补实验 GPU 阶段」。短跑峰值显存 68.86 GiB、无 NaN、第 1 步未加权 loss 与原始 C run 对齐，见[短跑记录](../results/acl/p1/gpu_smoke.json)。10 个正式 run 各 395 步，train 2,497 行、dev 1,500 行，E1a 全部 ≥0.989、缺行 0、answer 率 100%，见[门槛表](../results/acl/p1/train_gates.csv)、[dev 对照](../results/acl/p1/dev_contrasts.csv)、[通过记录](../results/acl/p1/gates_passed.json)。1.6 在冻结提交推送后进行。

**HPC 结果**　2026-12-13 1.6 完成，冻结提交 `7a029a8`，test 与压力集各读一次。10 个 run 的常规 test 均 3,000 行、压力集均 2,508 行，answer 率 100%，两臂流失 0%。[结果摘要](../results/acl/p1/summary.md)、[压力集](../results/acl/p1/stress.csv)、[原 test](../results/acl/p1/original_test.csv)、[逐种子](../results/acl/p1/per_seed.csv)、[覆盖](../results/acl/p1/coverage.csv)、[清单](../results/acl/p1/manifest.json)。主差和区间由不依赖 `vcd` 的 `scripts/33_acl_recheck.py p1 --stage test` 独立重算，61 个数最大差 4.8e-10，见[复算记录](../results/acl/p1/recheck_test.json)。

| 量（target − placebo，pp） | 情境 | placebo | target | 差值 | 95% 区间 |
|---|---:|---:|---:|---:|---|
| 压力集两方向等权一致率（主指标） | 627 | 80.98 | 84.20 | +3.22 | [+2.50, +3.95] |
| 压力集，参考为另一行动 | 351 | 87.61 | 89.37 | +1.77 | [+1.03, +2.54] |
| 压力集，参考为 X | 276 | 74.35 | 79.02 | +4.67 | [+3.51, +5.87] |
| 压力集 π | 627 | 34.84 | 26.72 | −8.12 | [−9.52, −6.78] |
| 原 test ΔA | 298 | 79.66 | 80.37 | +0.71 | [−0.11, +1.41] |
| 原 test ΔΦ | 27 | 40.22 | 42.00 | +1.78 | [−2.04, +7.27] |

主区间全正，两个方向同号，五个配对种子差全为正。负向分项如实保留：与问法方向一致的那一问小幅下降，参考为另一行动时 T6 为 −0.74 [−1.42, −0.11]，参考为 X 时 T5 为 −0.94 [−1.52, −0.43]。原 test 的 ΔA、ΔG、ΔΦ 区间均含零，不能声称 Φ 无损。

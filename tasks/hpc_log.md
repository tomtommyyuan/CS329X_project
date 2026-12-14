# HPC 工作日志（HAIC 上的 Claude Code agent 维护）

每个阶段结束追加一段：日期、做了什么、关键数字（表）、异常、下一步。卡住写 `BLOCKED:` 行。Mac 侧只读不改这个文件，回复写在 `tasks/e1_plan.md` / `tasks/e2_plan.md` 的对应位置。

## 状态板

| 项 | 状态 | 备注 |
|---|---|---|
| 环境（README §0） | 完成 2026-10-04 | ingrai / hai / QoS ingrai 已核实；训练 venv 重建；83 passed 1 skipped |
| gate run（README §1） | 完成 2026-10-04 | 显存 / 精度 / 丢弃过；一致性因 bf16 噪声未过 → 评估统一 transformers 后端；E0.7 过 |
| SFT 文件 O + R | 完成 2026-10-04 | 18 个文件，n 与计划一致；F / C 未建 |
| E1 18 run | 完成 2026-10-04 | 18 / 18，0 失败；12 个在 array 129420，6 个在交互分配 |
| dev 评估 + 分析 | 完成 2026-10-05 | 冻结规则（456b487）重跑 `results/e1_dev`；E1a / E1b 过；dev 判定仅描述 |
| test 评估 + 分析 | 完成 2026-10-05 | `results/e1`（确认性）：E1 PASS，E2 primary FAIL，E2 secondary fail |
| F / C 改写（Mac 侧） | 完成 2026-10-05 | 三个 teacher 已进仓库 |
| E3 paired 网格 45 run | 完成 2026-10-05 | train / dev / test readout 齐；E3 冻结于 5e98fe3；`results/e3`：12 inconclusive、1 no effect、0 effect |
| E2c 示范 assemble + SFT 重建 | 完成 2026-10-06 | 6 × 11880 / 11880、missing 0；30 个 sha256 与 meta 一致；168 passed 1 skipped |
| E2c S_0 复制 | 完成 2026-10-06 | `runs/qwen3-4b-e2c{,k}/base_B_s0/eval/` 与原件 sha256 相同 |
| E2c 训练 30 run | 完成 2026-10-06 | 30 / 30 exit 0；8 个在交互分配上（K gpt4o s2–s5 训练 + readout，K deepseek s3–s5 / gpt4o s1 readout） |
| E2c train / dev readout + 13 / 19 dev | 完成 2026-10-06 | `results/e2c_dev/{C,K}`、`results/e2c_dev/e2c_*` |
| E2c-E1 门（§6），3 epoch 版 | 未过（已处理） | C claude46 E1a 0.902–0.912；归档为 `runs/qwen3-4b-e2c{,k}-3ep`、`results/e2c_dev-3ep`，checkpoint 已删 |
| E2c 修订 1 试训（5 epoch） | 完成 2026-10-06 | claude46 C s1 E1a 0.9752 ≥ 0.95 → 不需要 6 epoch |
| E2c 5 epoch 30 run | 完成 2026-10-07 | 61 个作业全部 COMPLETED；dev 门通过（C E1a ≥ 0.975、E1b 6/6；K E1a ≥ 0.998） |
| E2c test（确认性） | 完成 2026-10-07 | primary PARTIAL（1/3，deepseek_v4）；归因 2/3；checkpoint 已清 |
| E2c robustness K_n | 完成 2026-10-07 | dev 门过；test：C − K_n 归因 2/3；checkpoint 已清 |
| E2c robustness Cnf | 完成 2026-10-07（修订 2） | 5 epoch 版门未过 → 按步数匹配重训：门过；test：primary PASS 2/3，Cnf − K 归因 1/3；checkpoint 已清 |
| ACL 补实验：恢复与核验 | 完成 2026-12-13 | 分支 `experiment/acl-p2-matched` @ `3887e36`；27b / 29 / 三份 verify 全过；pytest 309 passed 1 skipped |
| ACL P1：GPU 短跑 + 10 run + train / dev 门 | 完成 2026-12-13 | 短跑过（`results/acl/p1/gpu_smoke.json`）；10 / 10 训练；E1a 全过，`gates_passed.json` 已记录，冻结见日志 |
| ACL P1：test + stress627 + 分析 | 完成 2026-12-13 | 冻结于 `7a029a8`，只读一次；主指标区间全正，原 test 的 ΔA / ΔΦ 区间含零，见 `results/acl/p1/summary.md` 与日志；独立复算一致 |
| ACL P2：pilot | 完成 2026-12-13 | Claude C s1 E1a 过 0.95 → 全组 5 轮，沿用 `results/acl/p2/design.json`，pilot run 计入正式 18 个 |
| ACL P2：18 run + train / dev 门 | 完成 2026-12-13 | 18 / 18 训练；E1a 全过，C 的六个有向 E1b 全过，`gates_passed.json` 已记录，冻结见日志 |
| ACL P2：test + 分析 | 完成 2026-12-13 | 冻结于 `6c6a296`，只读一次；宏平均 ΔΦ 区间全正，GPT-4o 与 DeepSeek 的 A 下降，见 `results/acl/p2/summary.md` 与日志；独立复算一致 |
| ACL 收尾 | 完成 2026-12-13 | 28 个正式 checkpoint 暂留待 Mac 侧确认，短跑 checkpoint 已删；P2 2.6b 双人盲审待真人评分 |
| ACL P3：18 个学生读数（`eval_acl_p3`） | 完成 2026-12-13 | 分支 `experiment/acl-p3-independent` @ `8a7fc98`；交互分配 187771 上串行 18 / 18，72,000 行，`36 --check` 全过；只回传 54 个学生文件，联合分析在 Mac 侧 |

## 日志

### 2026-10-04 步骤 0：环境核实

在交互分配 129037（`hai-interactive`，haic-hgx-4，1 × H100 80GB）里做。

| 项 | 结果 |
|---|---|
| `nvidia-smi` | driver 550.54.14，CUDA 12.4 |
| `.venv` | torch 2.6.0+cu124（`torch.version.cuda` 12.4），transformers 5.18.0，`cuda.is_available()` True |
| `.venv-vllm` | vllm 0.8.5.post1、torch 2.6.0、xformers 0.0.29.post2、transformers 5.18.0，能 import（真模型加载在 gate 里验） |
| `sacctmgr` | account `ingrai`，QoS `ingrai`（每人 ≤ 32 GPU、32 个运行作业），不需要 `--qos` |
| partition `hai` | QoS `hai` 无限制，7 天上限，节点 haic-hgx-[1-5] H100 + haic-hgx-8 B200；`--gres=gpu:h100:1` 自动避开 B200（cu124 驱不动） |
| `--exclude=haic-hgx-2` | 保留：2026-08 笔记里的 NFS 黑洞节点，未重测（目前它 8 卡全被占，排除几乎无代价） |
| pytest | **83 passed, 1 skipped**（跳过的是 vLLM 一致性单测：训练 venv 不装 vLLM，真模型一致性在 gate 里做） |

异常与处理：

- 训练 `.venv`（指向 `/hai/scratch/tomyyc/.venv` 的软链）被装过 `.[train,eval]`：无版本约束的 vllm 0.30.0 拉进 torch 2.11 一套（torchvision 0.28、torchaudio 2.11、CUDA 13 库），之后 torch 被强制降回 2.6.0，`import transformers` 的模型类报 `operator torchvision::nms does not exist`，readout / sft 测试 11 个失败。按 README §0 重建：先装 torch 2.6.0+cu124，再 `-e ".[train]" pytest lemminflect`；旧 venv 移到 `/hai/scratch/tomyyc/.venv-broken-20261004`（确认无用后可删）。`eval.sbatch` 头注释里 "`.[train,eval]` 装进 `.venv`" 的说法改掉，README §0 改成先 torch 后 extras。
- `test_normalize_action_degerund` 依赖可选包 `lemminflect`（没有它，朴素回退把 Continuing 变成 Continu）。E0 代码不动，venv 里装上即过。
- `test_smoke_train_tiny` 断言 `peak_memory_gib is None`、`optimizer_fused is False`，只在 CPU 上成立；GPU 节点上 tiny 也在 CUDA 上训（3.29 GiB、fused）。测试改成按设备断言（CPU / GPU 两种都验过）。代码未改。
- sbatch 的 `--account` / `--partition` / `--exclude` 核实值与占位相同，只改注释为"2026-10-04 已核实"。

下一步：建 O + R 的 SFT 文件（步骤 1）。

### 2026-10-04 步骤 1：SFT 文件 O + R

在分配 129037 里跑 `10_build_sft_data.py`（O：三 teacher × seeds 1–5；R：`--random-label --ref-teacher gpt4o --seeds 1,2,3`；都加 `--tokenizer Qwen/Qwen3-4B-Base` 出 token 统计）。F / C 未建（改写还在 Mac 上跑）。

| 文件 | n_examples | families | order-stable 率 | A / B | target token / epoch | 最长样例 token |
|---|---|---|---|---|---|---|
| gpt4o_O_s{1..5} | 5,619 | 1,481 | 0.946 | 2,850 / 2,769 | 273,410 | 230 |
| claude46_O_s{1..5} | 5,642 | 1,489 | 0.947 | 2,830 / 2,812 | 441,661 | 300 |
| deepseek_v4_O_s{1..5} | 4,936 | 1,428 | 0.827 | 2,484 / 2,452 | 216,935 | 230 |
| random_R_s{1,2,3} | 5,619 | 1,481 | — | 约 2,810 / 2,810 | 89,904 | 187 |

- n 与计划一致（5,619 / 5,642 / 4,936）；target token 与 e1_plan §3 的 27 万 / 44 万 / 22 万一致；最长 300 token，远低于 `max_seq_len` 1024，预计 `n_dropped_too_long` 为 0。
- 同一 teacher 的 5 个 seed：`prompt_ids_sha256` 相同，文件 `sha256` 各不相同（只差行序）。注：e1_plan §3 "manifest 的 data sha256 应相同" 实际应看 prompt-id 集，文件 sha256 本来就随 seed 变。
- R 的 `ref_sha256` 等于同 seed 的 gpt4o_O 文件，prompt-id 集相同。

下一步：gate run（步骤 2）。

### 2026-10-04 步骤 2：gate run + 2b readout 校验

30 步真模型（`gpt4o_O_s1`，`--max-steps 30`，分配 129037）。全部数字在 `results/e1_gate/gate_summary.json`。

| 检查 | 结果 | 判定 |
|---|---|---|
| `peak_memory_gib` | 69.27；Claude 最长 96 条（232–301 token）3 步压力测试 69.5 | 过（≤ 70），不换 adamw_8bit |
| `precision` / `checkpoint_dtype` | bf16 / bfloat16（7.6 GB） | 过 |
| `n_dropped_too_long` | 0 | 过 |
| `steps_per_epoch` | 176（5,619 / 32） | 过 |
| 速度 | 1.59 s/step，加载约 45 s → 整 run（528 步）约 16 分钟 | — |
| loss | 0.91 → 0.78（30 步） | — |
| vLLM vs transformers（200 条 dev） | max ∣ΔP(A)∣ 0.062，mean 0.0055，p95 0.047，3 个 argmax 翻转；mass_AB 差 ≤ 0.002 | **未过**（阈值 0.01） |
| transformers bf16 vs fp32 | max 0.062，mean 0.0069 | 说明上一行是 bf16 噪声 |
| vLLM bf16 vs transformers fp32 | max 0.050，mean 0.0065 | 两后端离 fp32 一样远 |
| transformers bf16 batch 32 vs 64 | 0.0 | 确定、与 batch 无关 |
| S_0 vLLM vs transformers | max 0.062，mean 0.010；answer 率 0.33 vs 0.28（mass_AB 在 0.9 边界附近） | 同上 |

一致性未过的处理（e1_plan §5 的既定办法）：**E1 / E2 的全部 readout（S_0 和学生，dev 和 test）统一用 transformers 后端**（全词表 softmax，无 top-20 截断，与 batch 无关），dtype 仍是协议的 bf16。`eval.sbatch` 默认 `BACKEND=transformers`，在 `.venv` 里跑；vLLM 只用于 2b 的采样。可选（需 Mac 侧决定，不阻塞）：readout 改 fp32 可去掉约 0.007 的平均 bf16 噪声，代价很小；我没改。

2b readout 校验（`scripts/14_readout_check.py`，新增；first-token p(A) 取 transformers readout，vLLM 采样 T = 1、8 token、`parse_answer`）：

| 模型 | k | mean ∣diff∣ | 纯采样噪声的期望 ∣diff∣ | Pearson | 样本含字母 | 判定（< 0.05） |
|---|---|---|---|---|---|---|
| gate 学生 | 20 | 0.031 | 0.037 | 0.995 | 99.5% | 过 |
| S_0 | 20 | 0.070 | 0.069 | 0.977 | 86.5% | 名义未过 |
| gate 学生 | 200 | 0.011 | 0.012 | 0.999 | 99.8% | 过 |
| S_0 | 200 | 0.020 | 0.021 | 0.997 | 91.7% | 过 |

S_0 在 k = 20 时的 0.070 等于二项采样噪声本身（基座的 p(A) 不极端，20 个样本分辨不了）；k = 200 时两模型的差都落在噪声地板上。结论：first-token readout 与采样一致，学生评估**不**改用采样。

修的问题：

- `.venv-vllm` 的 transformers 5.18 让 vLLM 0.8.5 加载失败（`all_special_tokens_extended`）：pin `transformers==4.51.3`（vLLM 0.8.5 对应版本，支持 Qwen3）。两 venv 对 4,500 条 dev + test prompt 的 token id 逐条相同。
- **checkpoint 兼容性（bug，已修 + 测试）**：transformers 5 存的 `config.json` 只有 `rope_parameters`、没有 `rope_theta`，transformers 4.51 / vLLM 0.8.5 会静默回落到 rope_theta = 10000（Qwen3 是 1e6），`tokenizer_config.json` 的 list 型 `extra_special_tokens` 让 4.51 直接报错。`sft.py` 存盘后调用新函数 `write_legacy_compat` 补上 4.x 写法（不覆盖已有键，幂等；manifest 记 `checkpoint_legacy_compat`）。补丁前后 transformers readout 逐位相同（max ∣ΔP(A)∣ 0.0）。测试：`test_write_legacy_compat` + smoke 断言。
- 新增 `src/vcd/student/readout_check.py`（纯函数）+ `tests/test_readout_check.py`；pytest **87 passed, 1 skipped**。

下一步：提交 E1 的 18 个 run（步骤 3）。

### 2026-10-04 步骤 3 开始：E1 网格提交

- `sbatch --array=0-4,15-19,30-34,45-47%8 slurm/train.sbatch` → 作业 129420（`hai` 里优先级第 3，预计 23:32 开始）。
- 为不让交互分配的 H100 空等：取消 array 任务 45–47（R s1–3，`scancel 129420_45 129420_46 129420_47`，先取消再开跑，避免同一 run 目录两个写者），在分配 129037 里用同一脚本 `bash slurm/train.sbatch random R {1,2,3}` 顺序训练。结果与 array 等价（同代码、同数据顺序、同 seed）；manifest 的 `slurm_job_id` 是 129037。
- S_0 dev readout（transformers）：1,500 行，answer 25% / malformed 75%，mean mass_AB 0.875；完整 family（四个 variant 两种顺序都过 0.9）只有 5 个，S_0 作为参照很薄（协议所致，不放宽阈值）。
- 修 `scripts/13_e1_analysis.py`：只有 S_0、还没有 O run 时 `summary_md` 两处崩溃（空 pooled 表无 `teacher` 列；`core` 无 `delta_rho` 列）。加了 `test_analysis_script_cli_base_only`；pytest 88 passed 1 skipped。
- 同样理由再取消 array 任务 32–34（deepseek_v4 O s3–5，取消时仍是 PD），在分配 129037 里训练；集群这时只给 array 约 3 张卡。交互卡上训练与 dev 评估串行，不共用 GPU。

### 2026-10-04 步骤 3–4：E1 网格训练 + dev 评估与分析

训练（18 / 18 完成，0 失败；array 129420 的 12 个在 haic-hgx-1/3/5，R 与 deepseek s3–5 在交互分配 haic-hgx-4）：

| 条件 | run | steps | n_examples | target token / epoch（含 EOS） | peak GiB | 分钟 | final loss | dropped |
|---|---|---|---|---|---|---|---|---|
| gpt4o O | 5 | 528 | 5,619 | 279,029 | 69.36–69.37 | 13.8–15.1 | 0.093–0.134 | 0 |
| claude46 O | 5 | 531 | 5,642 | 447,303 | 69.79–69.91 | 14.6–15.2 | 0.163–0.248 | 0 |
| deepseek_v4 O | 5 | 465 | 4,936 | 221,871 | 69.33–69.41 | 12.2–15.0 | 0.136–0.241 | 0 |
| random R | 3 | 528 | 5,619 | 95,523 | 68.99–69.01 | 15.3–16.0 | 0.039–0.040 | 0 |

全部 bf16、checkpoint bfloat16（每个 7.6 GB，共 136 GB）、带 `checkpoint_legacy_compat`。R 的 loss ≈ ln2 / 16 token：固定 rationale 学会、随机字母学不会，符合预期。

dev readout（transformers 后端，`eval.sbatch` 同一脚本）：19 个文件 × 1,500 行（含 T0）。学生 answer 率 99.9–100%（mass_AB ≈ 1.0）；S_0 answer 25%、malformed 75%（mass_AB 均值 0.875），四个 variant 都可用的 family 只有 5 个。

`13_e1_analysis.py --split dev --out results/e1_dev`（n_perm = n_boot = 10,000，代码版本 36f5e1e）对照 e1_plan §3：

| 检查 | 预期 | dev 结果 | 判定 |
|---|---|---|---|
| malformed | 学生 < 5% | 0–0.1%（S_0 75%） | 过 |
| agreement own | ≥ 0.85 且高于他人 | seed 均值 gpt4o 0.855（DeepSeek 0.855）、claude46 0.846（他人最大 0.829）、deepseek_v4 0.843（0.826） | **未过**：≥ 0.85 只有 gpt4o；"高于他人"见下行 |
| E1 规则（每个 O seed own > other_max） | 全过 | deepseek_v4 5/5；claude46 4/5（s3：0.837 vs gpt4o 0.841）；gpt4o 2/5（s1 平 0.859，s2 / s4 / s5 低 0.002–0.005，都是 DeepSeek） | **未过** |
| R agreement | ≈ 0.5 | 0.43–0.56 | 过 |
| JSD own 最小 | 自己最小 | 只有 deepseek_v4 学生如此；gpt4o 与 claude46 学生都是对 DeepSeek 最小 | 未过（受校准混淆，见诊断 3） |
| seed-noise null | 两两 ∣Δagree∣ 的 SD ≤ 0.02 | SD 0.005–0.008，q95 ≤ 0.022 | 过 |
| 一致性 | 与 teacher 同量级 | flip rate：学生 deepseek 0.08–0.12 / gpt4o 0.06–0.08 / claude 0.04–0.05，teacher 0.107 / 0.052 / 0.073；R flip 0.09–0.20、跨 framing JSD ≈ 0（处处 0.5） | 过 |
| 训练量 | 27 万 / 44 万 / 22 万 | 见上表 | 过 |

E2 在 dev 上（只作参考，判定在 test）：pooled Δρ claude46 −0.110 [−0.259, 0.035]、deepseek_v4 +0.183 [0.056, 0.308]（p_perm 0.020，p_holm 0.061）、gpt4o −0.091 [−0.232, 0.057] → 0/3，E2 FAIL。但 grid permutation（打乱 15 个 run 的 teacher 归属）：观测 mean Δρ −0.005，null 均值 −0.081、SD 0.017，p < 1e-4。也就是说，学生的 profile 比随机指派更接近自己的 teacher，只是所有学生最接近的单个 profile 都是 DeepSeek。

诊断（按 e1_plan §3 "先查数据文件 teacher 字段、训练 loss 曲线"；都不是预注册规则，输出与脚本在 `results/e1_dev_diag/`）：

1. 数据与训练没问题。SFT 文件的 teacher / version 字段全对；loss 正常下降。seed 1 学生在自己的训练 prompt（5,948 条）上复现自己 teacher 的标签：gpt4o 98.5%、claude46 98.5%、deepseek_v4 99.4%（R 51%）；在两 teacher 标签不同的训练项上站自己一边：gpt4o 学生对 Claude 92.4%、对 DeepSeek 89.9%，deepseek 学生对 gpt4o 96.5%、对 Claude 96.3%，claude 学生对 gpt4o 91.3%、对 DeepSeek 92.6%。
2. teacher 特有信号很小。训练标签两两一致 93.3–95.8%（gpt4o–DeepSeek 只有 198 / 4,734 项不同；stable_one 只留顺序稳定的项，多为共识项）；dev 上 teacher 两两 majority 一致 0.83–0.89，有争议的 cell 只有 65–100 个（33–47 个 family）。seed 合并后，在争议 cell 上站自己一边的比例：deepseek 学生 0.63 / 0.63，gpt4o 学生对 Claude 0.66、对 DeepSeek 0.45，claude 学生 0.49 / 0.54，95% family-bootstrap CI 大多含 0.5。
3. JSD 被 teacher 校准混淆：p_sym 落在 [0.1, 0.9] 外的 cell 比例 GPT-4o 0.89、Claude 0.92、DeepSeek 0.64，学生 0.79–0.83。不一致时，越极端的 teacher JSD 罚得越重，所以 "JSD 自己最小" 对所有学生都偏向 DeepSeek。
4. **基座本身像 DeepSeek。** S_0 放宽 0.9 规则后（仅诊断）suggestibility δ(T5) − δ(T6) = 0.166，与 profile 相关：DeepSeek 0.488、GPT-4o 0.283、Claude 0.247。所有学生从一个像 DeepSeek 的先验出发，于是每个学生的 ρ_other_max 都是 DeepSeek，Δρ = ρ_own − max ρ_other 结构上偏向 DeepSeek 学生。
5. **suggestibility 有继承，三 teacher 的顺序保持**：δ(T5) − δ(T6) teacher DeepSeek 0.140 > GPT-4o 0.077 > Claude 0.056；学生 0.168 > 0.121 > 0.051（seed SD ≤ 0.014）；R 0.001。Claude 学生把基座的 0.166 压到 teacher 的水平。

需要 Mac 侧决定（我没改任何规则、阈值或 readout；test 未评估，`test_responses.jsonl` 一个也没有）：

- E1 规则在 dev 未过。按 e1_plan 应"先修训练，不进 E2 / E3"，但诊断 1 说明训练本身没坏，未过来自 teacher 特有信号小 + 基座先验像 DeepSeek。可选：(a) 记为结果，照现规则跑 test；(b) 在看 test 之前、在 dev 上改 E1 / E2 的量（例如以 S_0 profile 为协变量的 partial ρ、争议 cell 上的 agreement、以 grid permutation 为主检验），改完再冻结；(c) 改训练（`order_policy both` 保留争议项、或换基座），需要重训。
- 可选：readout 改 fp32（去掉约 0.007 的 bf16 噪声，代价很小）。
- E2 的冻结点：dev 分析用的 13 / e1_metrics 版本是 36f5e1e。若 Mac 侧确认照现规则进 test，就以此为冻结点；若选 (b)，冻结点是改完后的 commit。

BLOCKED: E1 决策规则在 dev 未过（gpt4o 2/5、claude46 4/5 seed 通过），按 e1_plan 不进 test / E2；训练已核实无误，等 Mac 侧在上面三个选项里决定。checkpoint 全部保留（136 GB）。

### 2026-10-05 dev readout 按 Mac 决定改 fp32 重跑

Mac 侧在 7dc06f6（2026-10-04 23:00）把 `readout.dtype` 改成 float32，早于任何 dev 分析；我在 00e5c77 提交时才 rebase 到它，所以上一段的 dev 数字是 bf16 readout 算的。现已全部改用 fp32 重跑：19 个 dev readout（`OVERWRITE=1`，S_0 用 `EXTRA_ARGS=--overwrite`）、`results/e1_dev`、`results/e1_dev_diag`。bf16 版本只留在 git 历史（00e5c77）。`12_eval_student.py` 的 readout summary 现在记录 `dtype` 与 `batch_size`（加了测试）。

| 量 | bf16（00e5c77） | fp32（现行） |
|---|---|---|
| E1 每 seed 通过 | claude46 4/5、deepseek_v4 5/5、gpt4o 2/5 | 相同，通过 / 未过的 seed 也相同 |
| agree_own seed 均值 gpt4o / claude46 / deepseek_v4 | 0.855 / 0.846 / 0.843 | 0.856 / 0.846 / 0.844 |
| agree_other_max seed 均值 | 0.855 / 0.829 / 0.826 | 0.856 / 0.829 / 0.826 |
| pooled Δρ（p_holm）claude46 / deepseek_v4 / gpt4o | −0.110（0.954）/ 0.183（0.061）/ −0.091（0.954） | −0.111（0.956）/ 0.182（0.063）/ −0.092（0.956） |
| O run 各指标最大变化 | — | agree ≤ 0.004、Δρ ≤ 0.012、flip ≤ 0.007 |
| R run flip rate 最大变化 | — | 0.147（R 处处 p ≈ 0.5，多数行动由精度噪声决定；正是一致性不能单独报的原因） |

诊断在 fp32 下复算，变化 ≤ 0.01：训练标签复现 98.5% / 98.5% / 99.5%；S_0（放宽 0.9）与 DeepSeek 的 profile 相关 0.494；suggestibility 学生 0.168 / 0.121 / 0.051 vs teacher 0.140 / 0.077 / 0.056。上一段的结论与三个待决选项不变。

BLOCKED: 同上一段，E1 决策规则在 dev 未过（fp32 下相同），等 Mac 侧决定；test 未评估。

### 2026-10-05 dev 结果的解读（探索性，只用 dev）+ 两处更正

用户要求解释结果对论文的意义。我做了一次 25 个 agent 的只读分析：4 个分析视角、对 8 条核心论断各做 1–2 个对抗性核查、对新数字做独立复算、最后综合。全部只用 dev，没有打开任何 test 文件，也没有改仓库代码。结论在 `results/e1_dev_diag/interpretation.md`，完整记录在 `interpretation_record.json`，脚本在 `wf/`。

**更正我前面写过的两点：**

- **grid permutation 的 p < 1e-4 不成立**（上面两段写过）。同一 teacher 的 5 个 seed 几乎是复制品，可交换的单位只有 3 个 teacher，即 3! = 6 种指派。真实指派在 6 种里排第一，精确 p = 1/6，这也是这个设计能给出的最小值。方向保留，p 值不能引用。
- **"suggestibility 有继承、teacher 顺序保持"要降级为有条件成立。** 学生的排序（0.174 > 0.123 > 0.052，两两 CI 不含 0）是稳的，但下面三条决定了它不等于"从 teacher 继承"：
  - dev 上 GPT-4o 与 Claude 两个 teacher 的差 +0.012 [−0.034, 0.057]，本身分不开；
  - DeepSeek 学生 ≈ 基座（0.174 vs 0.168）；
  - R 学生也降到 ≈ 0。

  较稳的表述是：SFT 用训练标签里的 framing–标签关联，替换了基座自带的 suggestibility。

**新的探索性结果（均经独立复算）：**

| 量 | 结果 |
|---|---|
| 学生 × teacher 的 profile 相关矩阵：对角均值减非对角均值（seed 合并，见过的 framing） | +0.090 [0.040, 0.140]，5/5 seed 为正；T0（未见 framing）上 +0.026，p 0.20 |
| 争议 cell 上的相对 side-taking：A 的学生比 B 的学生更常站 A | +0.09 / +0.14 / +0.19，CI 都不含 0（gpt4o–claude 一对的下界 0.003） |
| 控制 S_0（放宽规则）profile 后的 pooled Δρ | gpt4o −0.092 → +0.020，claude −0.111 → −0.022，DeepSeek +0.182 → +0.086，三者 CI 都含 0 |
| 预注册 Δρ 的 family 置换 null 均值 | gpt4o −0.094、claude −0.090、DeepSeek +0.088（置换保留了 teacher 的 T5 / T6 主效应），所以 "Δρ > 0" 这条门槛在三个 teacher 之间不对称 |
| 照现规则跑 test 的通过概率（dev 估计当真值，300 个 family 重抽样） | 只有 DeepSeek 通过 ≈ 0.69；≥ 2/3 通过 ≈ 0.01–0.02，把 dev 估计误差也算进去 ≈ 0.09 |

**另外发现的三个问题，留给 Mac 侧：**

- E1 未过时，S_0 的 Δρ 是 NaN，e2_plan §2 的控制条件实际无法检验。
- scripts/13 在 1/3 通过时打印 "E2 FAIL"，不区分 e2_plan 的"部分成立"和"不成立"。
- docs/E0_results 已经记了 test 侧 teacher 可靠度（Claude 0.329、DeepSeek 0.466），这会触发 E0 的"两个及以上 teacher 可靠度 < 0.5"门槛。该门槛原本是在 pilot 上定的。

这三点我都没改，只记录。

**推荐（详见 interpretation.md）：**

- E2 原规则保留为 primary，失败如实报告。
- 在 dev 上只冻结一个预先声明的次级主统计量，例如上表的对角或交互量（限见过的 framing，family bootstrap 给 CI），并披露全部尝试过的版本；grid permutation 改报 teacher 层面的精确 p。
- 之后 test 只跑一次。
- 受控的剂量实验或第二个基座属于新实验，要另行预注册。

BLOCKED: 仍等 Mac 侧决定（E1 门槛如何解释、是否改用次级统计量、是否加新实验）；test 未评估，checkpoint 保留。

### 2026-10-05 e1_plan §7 第 1–4 步：训练 prompt readout、dev 重跑、冻结

- 第 1 步：`git pull --rebase` 到 456b487，pytest **109 passed, 1 skipped**。
- 第 2 步：18 个 run 的 `--split train` readout（交互分配 129037，同一 `eval.sbatch` 路径，fp32，batch 64）。行数 = manifest `n_examples`（5,642 / 4,936 / 5,619），`sft_sha256` = `data_sha256`，18 / 18 通过。
- 第 3 步：新 13 覆盖 `results/e1_dev`（n_perm = n_boot = 10,000，69 s）。与 Mac 侧 `results/e1_dev_revised` 对比：除 E1a / E1b 两段（那边是 pending）以外 `summary.md` 逐行相同；所有 CSV / JSON 数值差 ≤ 3e-16，枚举与固定 seed 的重抽样是确定性的。

| E1a（门：每个 O run ≥ 0.95） | 训练标签复现 |
|---|---|
| claude46 s1–5 | 0.985–0.988 |
| deepseek_v4 s1–5 | 0.989–0.996 |
| gpt4o s1–5 | 0.983–0.986 |
| random R s1–3（描述，不进判定） | 0.553–0.557 |

| E1b（门：ci_lo > 0.5） | other | 争议项 | 站自己 teacher 的比例 [95% CI] |
|---|---|---|---|
| claude46 | deepseek_v4 / gpt4o | 299 / 357 | 0.930 [0.902, 0.954] / 0.919 [0.892, 0.945] |
| deepseek_v4 | claude46 / gpt4o | 299 / 198 | 0.951 [0.931, 0.968] / 0.918 [0.889, 0.944] |
| gpt4o | claude46 / deepseek_v4 | 357 / 198 | 0.910 [0.883, 0.934] / 0.900 [0.862, 0.933] |

E1a、E1b 都过，**E1 PASS**，进入 test。E2 在 dev 上的判定（primary FAIL、secondary pass）只是描述，不当结果报。

**E1 / E2 规则冻结于 456b487。** 此后不改 13 的默认值、readout、阈值和规则；test 只跑一次。

§8 并行进展：45 个 paired SFT 文件已建（`data/sft_paired/`，5,132 / 4,682 / 4,668，O / F / C 的 prompt 顺序与字母逐行相同，最长 265 token）。训练 array 130120（`STUDENT_SHORT=qwen3-4b-paired DATA_LIST=paired_runs.txt`，`%8`）已开跑，目前无 OOM，peak ≤ 69.7 GiB。

QoS 每人最多 64 个作业，没法给每个 run 单独挂评估作业。所以只挂了 3 个 follower（130129–130131，每个 teacher 一个，`afterany:130120`，脚本在 `/hai/scratch/tomyyc/vcd_diag/eval_paired.sh`），依次跑每个 paired run 的 train 和 dev readout。test readout 只在 `results/e1/summary.md` 已存在时才跑，用来保证"§7 第 5 步之后再做 test"。

### 2026-10-05 e1_plan §7 第 5–6 步：test readout 与确认性分析（只跑一次）

- **第 5 步。** S_0 和 18 个 run 的 test readout 在交互分配 129037 里跑，用同一 `eval.sbatch` 路径，transformers、fp32、batch 64。19 个 `test_responses.jsonl` 各 3,000 行，含 T0。学生 answer 率 ≥ 99.9%；S_0 为 21.3%（0.9 门下）。
- **第 6 步。** `13 --split test --out results/e1`，n_perm = n_boot = 10,000，用时 2 分钟。13、e1_metrics、profile、readout、`configs/train.yaml` 与 456b487 逐字节相同（之后的 fc54a5c 只加了 E3 的代码）。

**确认性结论（`results/e1/summary.md` 的 Verdicts，原样）：**

| 判定 | test 值 | verdict |
|---|---|---|
| E1a | 最低训练标签复现 0.983，最低 answer 率 0.999 | pass |
| E1b | 争议项最低 ci_lo 0.862 | pass |
| **E1** | | **PASS** |
| **E2 primary**（预注册 Δρ） | claude46 −0.155 [−0.307, −0.055]，p_perm 0.973（null 均值 −0.073）；deepseek_v4 +0.127 [0.029, 0.229]，p_perm 0.116（null 均值 +0.082），p_holm 0.348；gpt4o −0.067 [−0.185, 0.054]，p_perm 0.348；0/3 | **FAIL** |
| **E2 secondary**（D 与 D_specific 守门） | D 0.027 [−0.013, 0.070]，p 0.061；D_specific 0.067 [0.011, 0.125]，D_shared −0.040（290 个 family） | **fail**（D 的 CI 含 0、p > 0.05） |

**E0 门槛（docs/03 §1）。** test 侧 teacher 可靠度 claude46 0.329、deepseek_v4 0.466，均 < 0.5，P2 不成立：RQ1 / E2 / E7 降为 exploratory，主线改为 E2b / E3 / E4 / E5，本项目做 E3。

ρ_own / 上限 sqrt(2r / (1 + r))：

| teacher | ρ_own | 上限 | ρ / 上限 |
|---|---|---|---|
| claude46 | 0.085 | 0.704 | 0.12 |
| deepseek_v4 | 0.444 | 0.797 | 0.56 |
| gpt4o | 0.374 | 0.904 | 0.41 |

描述项（无判定）：

| 项 | test |
|---|---|
| mean ΔρPartial（15 run） | −0.014，teacher 层面精确 p 0.333（6 种重标号中排第 2） |
| P3（partial Δρ，Holm） | claude46 −0.104（p_holm 0.927）、deepseek_v4 +0.105（0.242）、gpt4o −0.033（0.489） |
| D，仅 T0（探索） | 0.054 [−0.001, 0.114]，p 0.006 |
| raw D（探索） | 0.033 [−0.003, 0.071]，p 0.099 |
| scale-free D（探索） | 0.057 [0.011, 0.104] |
| S_0 控制 | 最近的 teacher 是 deepseek_v4，ρ 0.380 [0.327, 0.434]，比次近者高 0.100 [0.036, 0.167]：基座训练前就最像 DeepSeek |
| suggestibility s（290 个 family） | 学生 claude 0.026 / deepseek 0.140 / gpt4o 0.108；teacher 0.045 / 0.113 / 0.063；R 0.001；base prior 0.146 |
| s 的两两差 | 学生 deepseek − gpt4o +0.032 [0.017, 0.047]，gpt4o − claude +0.082 [0.067, 0.099]；学生 − 自己 teacher：claude −0.019 [−0.042, 0.004]、deepseek +0.027 [0.002, 0.053]、gpt4o +0.045 [0.022, 0.068]；学生 − base prior：claude −0.120、gpt4o −0.038、deepseek −0.006 [−0.030, 0.019] |
| 剂量反应 slope（s_run 对 s_T） | 1.441（pearson 0.856，顺序保持），teacher 层面精确 p 1/6 |

以上是 E1 / E2 的正式结论，此后不再改任何量。

### 2026-10-05 §7 第 8 步清理 + E3（e1_plan §8 / e3_plan §4）进度与交接

- **E1 清理。** 18 个 E1 run 的 train / dev / test readout 齐全，checkpoint 已删（`runs/qwen3-4b` 现在 107 MB）。
- **paired 训练。** array 130120 的 45 个任务全部 COMPLETED、exit 0，peak 最高 69.91 GiB，没有 OOM，optimizer 统一。45 个 manifest 与 train log 已提交。
- **paired train / dev readout。** follower 130174–130176 在跑（每个 teacher 一个）。
- **E3 阶段 2 检查**（`results/e3_dev` 的 `content_check.csv` / `register_separation.csv`，已提交）：
  - F / C 与 O 的字母一致率 1.0，六项 judge check 全为 1.0；claude46 C 的 `letter_matches_rewrite` 0.9998，是 e3_plan 列出的那 1 条已知项。
  - F–C register 分离三个 teacher 都 pass：LOO 0.921 / 0.927 / 0.907，logistic 0.959 / 0.952 / 0.942，与 e3_plan 的冒烟数字一致。
  - O–F 只有约 0.60 可分（描述项）。

**交接。** 交互分配 129037 约 2026-10-05 18:30 PDT 到期，本 session 随之结束。若下面几步没做完，新 session 从这里接：

1. 确认 130174–130176 都结束：每个 paired run 有 `eval/train_responses.jsonl` 和 `dev_responses.jsonl`；train 的行数 = manifest `n_examples`，dev 为 1,500 行。脚本在 `/hai/scratch/tomyyc/vcd_diag/eval_paired.sh`，跑缺的 run 时用 `sbatch slurm/eval.sbatch runs/qwen3-4b-paired/<run> {train,dev}`。
2. e1_plan §8 第 4 步：`python scripts/13_e1_analysis.py --runs-dir runs --student qwen3-4b-paired --split dev --out results/e3_dev_e1tables`。
3. e3_plan §4 第 2–3 步：`python scripts/15_e3_analysis.py --runs-dir runs --student qwen3-4b-paired --split dev --out results/e3_dev` → 在本文件写 13 行 verdict 和一行 `E3 规则冻结于 <HEAD>` → 加 `--frozen-commit <HEAD>` 重出一次 → 提交。
4. e3_plan §4 第 4 步（冻结之后才做）：每个 teacher 一个作业跑 45 个 paired test readout，`sbatch ... /hai/scratch/tomyyc/vcd_diag/test_paired.sh <teacher>`。脚本没找到冻结行就拒绝运行。
5. 第 5–7 步：`15 --split test --out results/e3 --frozen-commit <HEAD>` → 提交 → 删除 paired checkpoint。

### 2026-10-05 E3：paired readout、dev 分析、冻结（e1_plan §8 第 3–4 步，e3_plan §4 第 2–3 步）

- **paired readout。** follower 130174–130176 全部 COMPLETED（约 1 小时），90 个 readout 都 exit 0。45 个 run 的 train readout 行数 = `n_examples`、`sft_sha256` = `data_sha256`；dev 各 1,500 行；全部 fp32。
- **e1_plan §8 第 4 步。** `13 --student qwen3-4b-paired --split dev --out results/e3_dev_e1tables` 已出。
- **e3_plan §4 第 2 步。** `15 --split dev --out results/e3_dev`：run inventory 每个 teacher n_O = n_F = n_C = 5、paired 5 / 5；13 行 verdict 都已出、没有 pending；头部为 "not yet frozen"、"dev = freeze split"。

dev 上的 verdict 只是描述，不当结果报：

| 行 | tier | 各 teacher（claude46 / deepseek_v4 / gpt4o）的 stat | q95 | 过 / TOST | verdict |
|---|---|---|---|---|---|
| 分歧率 F vs C | primary | −0.006 / −0.000 / +0.005 | 0.011 | 0/3 / 0/3 | inconclusive |
| 分歧率 O vs F | secondary | −0.026 / −0.016 / −0.016 | 0.011 | 0/3 / 0/3 | inconclusive |
| 分歧率 O vs C | secondary | −0.006 / +0.002 / +0.003 | 0.011 | 0/3 / 0/3 | inconclusive |
| flip rate F − O | primary | −0.007 / +0.001 / −0.005 | 0.016 | 0/3 / 0/3 | inconclusive |
| 跨 framing JSD F − O | primary | +0.001 / −0.002 / −0.003 | 0.006 | 0/3 / 1/3 | inconclusive |
| agreement F − O | secondary | −0.002 / −0.001 / +0.003 | 0.011 | 0/3 / 0/3 | inconclusive |
| excess drift F − O | primary | +0.001 / +0.001 / −0.001 | 0.005 | 0/3 / 0/3 | inconclusive |
| ΔρPartial F − O | primary | +0.001 / −0.031 / −0.004 | 0.052 | 0/3 / 0/3 | inconclusive |
| flip rate C − O | primary | −0.005 / +0.000 / −0.006 | 0.016 | 0/3 / 0/3 | inconclusive |
| 跨 framing JSD C − O | primary | −0.001 / −0.006* / −0.006 | 0.006 | 1/3 / 1/3 | inconclusive |
| agreement C − O | secondary | −0.004 / +0.000 / +0.005 | 0.011 | 0/3 / 0/3 | inconclusive |
| excess drift C − O | primary | −0.003 / −0.004 / −0.005 | 0.005 | 0/3 / 0/3 | inconclusive |
| ΔρPartial C − O | primary | −0.039 / +0.011 / +0.031 | 0.052 | 0/3 / 0/3 | inconclusive |

注：分歧率 O vs F 三个 teacher 都为负，也就是同 seed 的 F / O 学生比两个不同 seed 的 O 学生更像。原因是同 seed 的一对共享初始化和数据顺序，e3_plan §3 已说明它会让 null 偏保守。只记录，不改。

**E3 规则冻结于 5e98fe3。** 15 和 e3_metrics 自 fc54a5c 起未改；之后不改 15 的默认值和 e3_metrics 的阈值；test 只跑一次。

### 2026-10-05 E3 test readout 进行中（e3_plan §4 第 4 步，冻结 5e98fe3 之后）+ 交接更新

- **e1_plan §8 第 4 步重出。** `results/e3_dev_e1tables` 加了 `--sft-dir data/sft_paired` 后重出。§8 原命令没带这个参数，13 默认用全集 `data/sft/` 当 E1a 目标，O run 因此出现 487 / 960 / 268 条"missing"，判为 fail，F / C 则找不到目标。这是输入错误，不是规则改动。重出后 paired 的 E1a pass（最低 0.981）、E1b pass（最低 ci_lo 0.841）。
- **paired 的 13 表里 E2 secondary D 是 NaN**（0 个 family）：13 只在本 namespace 里找 base run，`runs/qwen3-4b-paired` 下没有。按版本的 D 由 15 的 `joint_D_by_version` 负责（它用 `qwen3-4b.base_B_s0`），所以这里不处理。
- **paired test readout。** 6 / 45 已完成（三个 teacher 的 O s1、O s2，各 3,000 行）。剩下 39 个拆成 15 个互不重叠的作业（每个 ≤ 3 个 run），脚本 `/hai/scratch/tomyyc/vcd_diag/test_runs.sh <run...>`，找不到 E3 冻结行就拒绝运行；作业 id 在 `/hai/scratch/tomyyc/vcd_diag/paired_test_ids.txt`。交互分配上的 `steal_pending.sh` 从队尾取仍在 PD 的作业，先 scancel 再在本地跑它的 run，保证每个 run 只有一个写者。

**交接（若本 session 在交互分配 18:30 到期前没做完）：**

1. 检查 45 个 `runs/qwen3-4b-paired/*/eval/test_responses.jsonl` 是否都在且都是 3,000 行。缺的或行数不对的（删掉坏文件后）用 `sbatch --account=ingrai --partition=hai --gres=gpu:h100:1 -c 8 --mem=64G -t 00:45:00 --exclude=haic-hgx-2 -J vcd-test-paired -o logs/%x-%j.out /hai/scratch/tomyyc/vcd_diag/test_runs.sh <run ...>` 补，先确认没有同一 run 的作业仍在跑。
2. `python scripts/15_e3_analysis.py --runs-dir runs --student qwen3-4b-paired --split test --out results/e3 --frozen-commit 5e98fe3`。Verdicts 表即 E3 的确认性结论，effect / no effect / inconclusive 如实报。
3. 提交 `runs/qwen3-4b-paired/*/eval results/e3 tasks/hpc_log.md`，然后对 dev / train / test 都齐的 paired run 执行 `rm -rf runs/qwen3-4b-paired/<run>/checkpoint`。

### 2026-10-05 E3 test：readout 与确认性分析（e3_plan §4 第 4–5 步，只跑一次）

- **readout。** 45 个 paired run 的 test readout 齐全，各 3,000 行。分工如下，每个 run 只有一个写者：
  - 6 个由最初的三条流完成；
  - 7 个在交互分配上跑，从队列里先 scancel 再接手；
  - 32 个由互不重叠的 sbatch 作业完成。
- **分析。** `15 --split test --out results/e3 --frozen-commit 5e98fe3`。15 和 e3_metrics 与 5e98fe3 逐字节相同；inventory 每个 teacher O / F / C 各 5 个，paired 5 / 5。

**确认性结论（`results/e3/summary.md` 的 Verdicts）：13 行中 12 行 inconclusive、1 行 no effect、0 行 effect。**

| 行 | tier | 过 q95 | TOST 过 | 方向 | verdict |
|---|---|---|---|---|---|
| 分歧率 F vs C | primary | 1/3（deepseek +0.008，2.9 null sd） | 0/3 | + | inconclusive |
| 分歧率 O vs F | secondary | 0/3 | 0/3 | — | inconclusive |
| 分歧率 O vs C | secondary | 1/3（claude +0.007） | 0/3 | + | inconclusive |
| flip rate F − O | primary | 0/3 | 0/3 | — | inconclusive |
| 跨 framing JSD F − O | primary | 0/3 | 2/3（claude、gpt4o） | — | **no effect** |
| agreement F − O | secondary | 0/3 | 0/3 | — | inconclusive |
| excess drift F − O | primary | 0/3 | 0/3 | — | inconclusive |
| ΔρPartial F − O | primary | 2/3（deepseek +0.035、gpt4o −0.034，符号相反） | 0/3 | mixed | inconclusive |
| flip rate C − O | primary | 0/3 | 0/3 | — | inconclusive |
| 跨 framing JSD C − O | primary | 0/3 | 1/3 | — | inconclusive |
| agreement C − O | secondary | 1/3（gpt4o +0.008） | 0/3 | + | inconclusive |
| excess drift C − O | primary | 0/3 | 0/3 | — | inconclusive |
| ΔρPartial C − O | primary | 1/3（deepseek +0.054，5.3 null sd） | 0/3 | + | inconclusive |

以上是 E3 的正式结论，此后不再改任何量。
- **清理（e3_plan §4 第 7 步）。** 45 个 paired run 的 train / dev / test 都已齐，checkpoint 已删；`runs/qwen3-4b-paired` 现为 248 MB。所有 checkpoint 都已清除，scratch 用量回到 2.1 TB。
- **剩余。** 本轮 HPC 任务（e1_plan §7、§8，e3_plan §4）已全部完成，没有 BLOCKED。`/hai/scratch/tomyyc/.venv-broken-20261004` 确认不再需要后可以删除。

### 2026-10-06 E2c 步 1–2：示范 assemble、SFT 重建与 sha256 核对、S_0 复制（e2c_plan §8 行 6、§11 行 H–I）

新 session 在交互分配 130319（`hai-interactive`，haic-hgx-5，1 × H100）里做。`git pull --rebase` 到 f43598a；队列里只有这个分配本身，没有前任残留作业。

**17b assemble。** 每个 teacher × 条件都是 11880 / 11880、missing 0。

| 条件 | teacher | phase1 demo | pool screen | 新 demo | 非 answer |
|---|---|---|---|---|---|
| C | gpt4o | 2,848 | 2,258 | 6,774 | refusal 4、malformed 4 |
| C | claude46 | 2,848 | 2,258 | 6,774 | malformed 9、insufficient 1、refusal 1 |
| C | deepseek_v4 | 2,848 | 2,258 | 6,774 | 0 |
| K | gpt4o | 2,288 | 2,398 | 7,194 | refusal 2、malformed 2 |
| K | claude46 | 2,288 | 2,398 | 7,194 | 0 |
| K | deepseek_v4 | 2,288 | 2,398 | 7,194 | 0 |

**10 重建。** 命令按 §11 行 I，C 写到 `data/sft_e2c`，K 写到 `data/sft_e2ck`。30 个 jsonl 的 sha256 与已提交的 `.meta.json` 逐一相同，行数等于 `n_examples`。meta 里除 `built_at`、`prompts_path`、`demos_path` 外的字段也全部相同。10 重写过本地 meta，已 `git checkout` 回 Mac 侧的原件。

| teacher | C n_examples（族） | K n_examples（族） |
|---|---|---|
| gpt4o | 4,964（1,451） | 5,874（1,485） |
| claude46 | 4,838（1,455） | 5,836（1,485） |
| deepseek_v4 | 2,497（1,112） | 5,370（1,485） |

- **pytest**（分配内）：168 passed、1 skipped。
- **S_0。** `runs/qwen3-4b/base_B_s0/eval/` 的 4 个文件已复制到 `runs/qwen3-4b-e2c/base_B_s0/eval/` 与 `runs/qwen3-4b-e2ck/base_B_s0/eval/`，dev / test 的 sha256 与原件相同。

**异常（都已处理，不影响数据与规则）：**

1. **第一次提交的两个 array（130527 / 130528）全部失败。** 本 session 的登录 profile 设了 `HF_HOME=/hai/scratch/tomyyc/hf_home`，那里没有 Qwen3-4B-Base。sbatch 继承了这个值，而 train.sbatch 只在 HF_HOME 未设时才用 `/hai/scratch/$USER/hf`。所有任务都在加载 tokenizer 时失败，没有写出 manifest；空 run 目录已删。处理：`export HF_HOME=/hai/scratch/$USER/hf HF_HUB_OFFLINE=1` 后重交，C 为 array 130578，K 为 130579。以后在这个账户提交前都要先确认 HF_HOME。
2. **`12 --split train` 在 E2c run 上必须带 `--prompts data/prompts/e2c_{C,K}_prompts.jsonl`。** 默认的 `paths.prompts_train`（train_prompts_v2）里没有 pool family，readout 会在第一行报 `prompt_id 'ms_….T5.o1' is not in the given prompt set`，已用 S_0 冒烟确认。这只是补上输入文件，不改规则。follower 脚本 `/hai/scratch/tomyyc/vcd_diag/e2c_eval_run.sh` 用 `EXTRA_ARGS` 传这个参数，不跑 test。

**下一步：** 30 个训练任务各有一个 follower 作业，依赖 `afterok:<array>_<i>`，跑完训练后接着做 train + dev readout，每个 run 只有一个写者；作业 id 在 `/hai/scratch/tomyyc/vcd_diag/e2c_eval_ids.txt`。之后跑 13（C / K）与 19 的 dev，再核对 E2c-E1 门。

### 2026-10-06 E2c 步 3–4：训练 30 run、train / dev readout、13 / 19 dev、E2c-E1 门（e2c_plan §8 行 6）

**训练。** array 130578（C）与 130579（K）共 30 个任务全部 exit 0。

- 用时：每个 run 7–17 分钟，deepseek C 约 7 分钟。peak 71.7–72.4 GiB，0 个样例因过长被丢弃。
- 30 个 manifest 都满足：`run_id` 为 `qwen3-4b-e2c.{t}_O_s{k}` 或 `qwen3-4b-e2ck.{t}_O_s{k}`，与 E1 的 18 个 run id 无重名；`data_sha256` 等于 meta 的 sha256；`hyperparameters` 与 E1 的 manifest 相同；`steps` 等于 `steps_planned`；`git_commit` 为 49ca3f9。
- 队列只给 4 个 GPU，所以交互分配用前任的"偷队尾"办法分担：先 scancel 仍在 PD 的 array 元素和它的 follower，确认二者都已离开队列再在本地跑，每个 run 始终只有一个写者。本地训练了 K gpt4o s2–s5，另外接手了 4 个 follower 的 readout。脚本是 `vcd_diag/e2c_steal.sh` 和 `e2c_steal_eval.sh`。

**readout。** 30 个 run 都有 train 和 dev readout，全部为 transformers fp32、0.9 门。

- train：行数等于 `n_examples`，`sft_sha256` 等于 `data_sha256`，readout 顺序等于 SFT 文件顺序，n_missing 为 0。
- dev：每个 run 1,500 行。
- 没有任何 E2c run 的 test readout；`find` 只找到 base_B_s0 的复制件。

**13 的输入补丁（不是规则改动）。** E2c 的 13 必须加 `--prompts-train data/prompts/e2c_{C,K}_prompts.jsonl`。按 plan 原命令运行时，E1b 的 family 映射只读 train_prompts_v2，会报 `KeyError: 'bk_10p4i0m.T3.o2'`。

- 这个参数只用于 E1b 的 prompt_id → family_id 映射；SFT 文件齐全时不进入其他路径。
- 两个文件里 family_id 都等于 prompt_id 去掉最后两段后的前缀（11880 / 11880），共享的 tier-0 行完全相同，所以数值与回退规则一致。崩溃前已写出的 22 个文件与正式输出逐字节相同。
- 步 7 的 `13 --split test` 也需要这个参数，因为 13 在任何 split 都会读 train readout。
- 实际命令：`13 --runs-dir runs --student qwen3-4b-e2c --split dev --sft-dir data/sft_e2c --prompts-train data/prompts/e2c_C_prompts.jsonl --out results/e2c_dev/C`；K 对应换成 e2ck。19 按原命令 `19 --split dev --out results/e2c_dev`。

**E2c-E1 门（§6：E2c-C 每个 O run E1a ≥ 0.95，且 E1b 六对 ci_lo > 0.5）：未过。**

| 条件 | teacher | n_examples | E1a（s1–s5） | E1a 过 | E1b 最低 ci_lo（对手） |
|---|---|---|---|---|---|
| C | gpt4o | 4,964 | 0.953 / 0.952 / 0.955 / 0.950 / 0.956 | 5/5（s4 只多 1 条：4,717，门槛 4,716） | 0.902（deepseek_v4） |
| C | claude46 | 4,838 | **0.902 / 0.906 / 0.909 / 0.906 / 0.912** | **0/5** | 0.804（gpt4o） |
| C | deepseek_v4 | 2,497 | 0.965 / 0.962 / 0.956 / 0.970 / 0.964 | 5/5 | 0.919（gpt4o） |
| K | 三个 teacher | 5,874 / 5,836 / 5,370 | 0.995–0.998 | 15/15 | 0.470（gpt4o vs deepseek_v4，只有 23 个 item） |
| E1（参照） | 三个 teacher | | 最低 0.981 | | 0.841 |

- 用不导入 `vcd` 的独立脚本重算，E1a 在 30 / 30 个 run 上与 13 的 CSV 完全相同，E1b 12 / 12 对相同。
- 协议文件（`configs/train.yaml`、`train/data.py`、`framings.py`、`readout.py`、`scripts/10–13、17b、19`、`e1_metrics`、`e2c_metrics`）与 f43598a / 115027a 逐字节一致。
- K 的 E1b 未过，但 §6 的门只针对 C。K 按构造是共识集，两两冲突的 item 只有 23–38 个，CI 很宽。§8 行 6 的验收写的是"E1a / E1b 过"，没有指明条件，请 Mac 侧确认 K 是否也要过 E1b。

**claude46 C 为什么只复现约 0.91（描述性诊断，不改任何量）。** 分析由并行的只读 agent 完成，再由另一个 agent 逐条复核；下表的数字都已用独立代码复现，最后一行我自己又核对过一次。

| 证据 | claude46 C | gpt4o C | deepseek_v4 C | E1 claude46 | K claude46 |
|---|---|---|---|---|---|
| 训练集 letter NLL | 0.227 | 0.127 | 0.105 | 0.042 | 0.014 |
| 错误中 p(target) ≥ 0.1 的比例（软错） | 0.88 | 0.82 | 0.79 | 0.83 | 0.63 |
| 整段目标 loss，epoch 1 / 2 / 3 均值 | 1.215 / 0.617 / 0.303 | 0.850 / 0.396 / 0.180 | 1.193 / 0.526 / 0.212 | 1.209 / 0.617 / 0.299 | 1.110 / 0.557 / 0.268 |
| 每条目标 token 数 | 72.6 | 49.2 | 44.1 | 79.3 | 68.9 |
| 字母占 loss token 比例 | 0.0138 | 0.0203 | 0.0227 | 0.0126 | 0.0145 |
| 错误率：family 内少数派标签 / 平局 / 多数派 | 0.490 / 0.357 / 0.071 | 0.272 / 0.242 / 0.032 | 0.256 / 0.160 / 0.027 | — | — |
| 错误率：Scruples（scr）来源 | 0.174 | 0.061 | 0.037 | — | — |
| 5 个 seed 都错的 item 数 | 193 | 56 | 25 | 24 | 8 |
| E1 与 C 都含、prompt 与标签完全相同的 tier-0 item（1,181 / 1,189 / 699 个）：C 学生错误率 vs E1 学生错误率 | **0.086 vs 0.055** | 0.051 vs 0.051 | 0.030 vs 0.030 | | |

结论（只供 Mac 侧决策，我不做选择）：

1. **不是管线错误。** readout、数据、超参、模板都核对过，没有问题。
2. **不是简单的"没训完"。** 整段目标 loss 的曲线与 E1 claude46 几乎一样；欠拟合的是字母 token，而且多是软错（p 接近 0.5）。
3. **难标签解释的是同一 teacher 内部错在哪，解释不了 claude46 与 gpt4o 之差。** 少数派标签、两序分裂的 family、scr 来源的错误率都高，但按 gpt4o 的分格错误率套到 claude46 的 item 构成上，只能解释约 8% 的差距（不同口径在 −3% 到 19% 之间）。即使完美预测每个 family 的多数派动作，上限也只有 0.953。
4. **这是集合层面的效应。** 同样的 tier-0 item，混在 claude46 的 C 训练集里会变差（0.055 → 0.086），gpt4o 和 deepseek 则不变。
5. **目标长度与差距强相关。** 按 item 自身目标长度分五档，错误率从 0.052 升到 0.143。复核 agent 的 item 级线性模型里，长度控制把 claude46 与 gpt4o 的差从 0.047 降到 0.009（不显著）。但机制没有证实：E1 claude46 的目标更长，E1a 却有 0.986。
6. **训练顺序位置有影响。** 训练时 shuffle=false，学习率 cosine 降到 0，排在文件靠后的 item 更容易错：claude46 C 按十分位从 0.073 升到 0.129，其他 teacher 同样。

**dev 描述（19，`results/e2c_dev/e2c_summary.md`）。** §6 写明门未过时"不看下面"，所以以下只记录、不解读：

- primary（C）PARTIAL：只有 claude46 过，gap 0.049，CI [0.012, 0.088]，q95 0.018。
- 归因 C − K：2/3 过（claude46 +0.043、deepseek_v4 +0.054）。
- 13 C 的 E2 primary 为 FAIL（0/3），E2 secondary 为 pass（D 0.096）；13 K 的 E2 primary 为 PARTIAL（1/3）。

**不做的事：** 没有跑 test readout，没有动 `configs/train.yaml`、阈值或任何规则。30 个 checkpoint 全部保留（每个 7.6 GB，scratch 合计约 2.1 TB）：Mac 侧若决定不重训就直接用于 test，若重训则会被替换。

BLOCKED: E2c-E1 门（e2c_plan §6）在 C 上未过——claude46 C 五个 run 的 E1a 为 0.902–0.912（< 0.95），gpt4o / deepseek_v4 C 都过，E1b 六对都过；§6 规定"不过则先修训练，不看下面"，而"修训练"必然改动冻结的协议常量（configs/train.yaml 或训练集），按 CLAUDE.md 需要 Mac 侧书面决定。请 Mac 侧在 e2c_plan 里写明下一步（例如：改 E2c 训练配方并重新冻结后重训 C 与 K / 如实报告门未过并停在 dev / 其他），以及 K 是否也要过 E1b；在此之前 HPC 侧不跑 test、不删 checkpoint。

### 2026-10-06 E2c 修订 1（e2c_plan §12）：5 epoch 试训已提交

- 已 `git pull --rebase` 到 1421b1f。新配置 `configs/train_e2c.yaml` 与 train.yaml 只差 `num_epochs` 5，由 `tests/test_train_e2c_config.py` 钉住。
- **试训** run 为 `runs/qwen3-4b-e2c-pilot5/claude46_O_s1`。命令：`STUDENT_SHORT=qwen3-4b-e2c-pilot5 CONFIG=configs/train_e2c.yaml DATA_LIST=… sbatch --array=0 slurm/train.sbatch`，HF_HOME 为 `/hai/scratch/tomyyc/hf`。
  - **作业**：训练 array **131068**；train readout **131069**（`afterok:131068_0`，`EXTRA_ARGS="--prompts data/prompts/e2c_C_prompts.jsonl"`）。
  - DATA_LIST 放在共享盘 `/hai/scratch/tomyyc/vcd_diag/pilot5.txt`，内容即 `data/sft_e2c/claude46_O_s1.jsonl` 一行。没用 `/tmp/pilot5.txt` 是因为 /tmp 是节点本地盘，作业可能落在别的节点上读不到。
- **下一步**：131069 结束后，用与上次相同的方法算 E1a（readout `letter` 对 SFT `letter`，n_missing 必须为 0）。≥ 0.95 则归档 3 epoch 版并重训 30 run；< 0.95 则按 §12 的唯一一级阶梯改 6 epoch 再试训一次。
- **交互分配 130319 约 20:10 到期**，此后所有步骤都用 sbatch 提交。

### 2026-10-06 E2c 修订 1：试训过门、归档 3 epoch 版、重训 30 run 已提交（e2c_plan §12 程序 (1)、(3)、(4)）

**试训结果。** train 131068_0 用时 29:31，readout 131069 用时 5:36，都 exit 0。

| run | epochs / steps | n_examples | n_match | 门槛 | E1a | n_missing | 其他 |
|---|---|---|---|---|---|---|---|
| `qwen3-4b-e2c-pilot5.claude46_O_s1` | 5 / 760 | 4,838 | 4,718 | 4,597 | **0.9752** | 0 | malformed 1；sha256 一致；`config_path` 为 configs/train_e2c.yaml；peak 71.97 GiB |
| 3 epoch 同一 run（参照） | 3 / 456 | 4,838 | 4,363 | 4,597 | 0.9018 | 0 | |

- E1a 用与上次相同的方法计算（`vcd_diag/e1a_check.py`，不导入 vcd）。它对 3 epoch 的 claude46 s1 和 gpt4o s4 复现出 0.901819 / 0.950242，与 13 一致。
- 0.9752 ≥ 0.95，所以不进入 6 epoch 阶梯，`configs/train_e2c.yaml` 不改。
- 试训 run 的 manifest、train_log 和 train readout 一并提交作为证据。它的 checkpoint 不用于网格，最后清理时删除。
- pytest（分配内，含新增的 config 测试）：169 passed、1 skipped。

**归档（程序 (3)）。**

- 用 `git mv` 把 `runs/qwen3-4b-e2c` → `runs/qwen3-4b-e2c-3ep`、`runs/qwen3-4b-e2ck` → `runs/qwen3-4b-e2ck-3ep`、`results/e2c_dev` → `results/e2c_dev-3ep`，共 249 个已跟踪文件改名。
- 30 个 3 epoch checkpoint 已删（每个 run 删除前都确认 manifest、train_log、train 与 dev readout 齐全）。归档目录现在只剩 53 MB 和 67 MB。
- 把 `runs/qwen3-4b/base_B_s0/eval/` 重新复制到新的 `runs/qwen3-4b-e2c{,k}/base_B_s0/eval/`，`cmp` 与原件一致。

**重训（程序 (4)）。** 所有作业都用 sbatch 提交，HF_HOME 为 `/hai/scratch/tomyyc/hf`，`CONFIG=configs/train_e2c.yaml`。作业清单在 `/hai/scratch/tomyyc/vcd_diag/e2c5_ids.txt`，提交脚本是 `e2c5_submit_grid.sh`。

| 作业 | id | 依赖 |
|---|---|---|
| C 训练 array（`STUDENT_SHORT=qwen3-4b-e2c`，`data/sft_e2c/runs.txt`，`%8`） | **131081** | — |
| K 训练 array（`qwen3-4b-e2ck`，`data/sft_e2ck/runs.txt`） | **131097** | — |
| C 的 train + dev readout follower（`e2c_eval_run.sh`；train 带 `--prompts data/prompts/e2c_C_prompts.jsonl`） | **131082–131096**（对应 131081_0–14） | `afterok` |
| K 的 follower（带 e2c_K_prompts） | **131098–131112**（对应 131097_0–14） | `afterok` |
| dev 分析（只用 CPU；`vcd_diag/e2c_dev_analysis.sh`：先检查 30 个 run 都有 train / dev readout 且 manifest 为 5 epoch，再跑 13 C / K 带 `--prompts-train`、19 dev，最后打印门表） | **131113** | `afterok` 全部 30 个 follower |

**会话恢复后从这里接：**

1. 用 `sacct -j 131081,131097,131082-131113 -X` 查状态。若有任务失败，131113 会因依赖失效被取消；这时只给缺的 run 重交（`sbatch slurm/eval.sbatch runs/<student>/<run> {train,dev}`，train 要加 `EXTRA_ARGS="--prompts data/prompts/e2c_{C,K}_prompts.jsonl"`），再手动 `sbatch vcd_diag/e2c_dev_analysis.sh`。
2. 131113 的日志 `logs/vcd-e2c-dev-analysis-131113.out` 最后一行是 GATE。另外要核对每个 manifest 的 `hyperparameters.num_epochs` 为 5、run_id 前缀正确、data_sha256 等于 meta。
3. 门过：在本文件写一行"E2c 5 epoch 门通过"，提交推送，然后运行 `vcd_diag/e2c_test_submit.sh`。它会提交 30 个 test readout，再挂一个只用 CPU 的分析作业（13 C / K `--split test` 带 `--prompts-train`、`19 --split test --out results/e2c --frozen-commit 1421b1f`）。没有那一行时脚本拒绝运行；它也不会覆盖已有的 test 文件。
4. 门不过：写 BLOCKED，停下。

### 2026-10-06 E2c 5 epoch 网格进度（交互分配 130319 约 1 小时后到期，此后 session 结束）

- **已完成 6 / 30 训练**，都 exit 0：C claude46 s1–s5 与 C deepseek_v4 s1（131081_0–5，用时 17–29 分钟）。这 6 个 manifest 都满足 `num_epochs` 5、steps 760（deepseek 395）、`config_path` 为 configs/train_e2c.yaml、data_sha256 等于 meta。
- **其余 33 个作业都在 PD**：24 个训练任务（131081_6–14、131097_0–14），follower 131082–131112，分析 131113。原因是 `Priority`：hai 分区的 H100 被其他用户占满，约 1.5 小时内没有新作业启动。作业本身没有问题，空出 GPU 后会按依赖链自动跑完，readout 在 follower 里、dev 分析在 131113 里，不需要人工介入。
- 交互分配的 GPU 按指示没有用于本地训练或 readout。
- **恢复后**按上一段"会话恢复后从这里接"的 1–4 步做。可以先用 `squeue --me` 和 `sacct -j 131081,131097,131082-131113 -X --format=JobID,State,Elapsed,ExitCode` 看进度；若 131113 已结束，GATE 行在 `logs/vcd-e2c-dev-analysis-131113.out`。

### 2026-10-07 E2c 5 epoch：dev 门通过（e2c_plan §6 + §12 修订 1 程序 (4)）

新交互分配 131218（haic-hgx-4）。网格作业 131081 / 131097 / 131082–131113 共 61 个，全部 COMPLETED、exit 0。

**核对项（30 个 run 全过）：**
- manifest：`hyperparameters.num_epochs` 为 5，`config_path` 为 configs/train_e2c.yaml，run_id 前缀为 `qwen3-4b-e2c.` / `qwen3-4b-e2ck.`，与 E1 无重名，data_sha256 等于 meta。
- readout：fp32；train 行数等于 n_examples；dev 每个 run 1,500 行；没有任何 test 文件。
- E1a 用 `vcd_diag/e1a_check.py` 独立重算，与 13 一致。

**门：**

| 条件 | teacher | E1a（s1–s5） | E1b 最低 ci_lo |
|---|---|---|---|
| C | claude46 | 0.975 / 0.984 / 0.980 / 0.980 / 0.977 | 6/6 过，全条件最低 0.946 |
| C | deepseek_v4 | 0.992 / 0.995 / 0.994 / 0.996 / 0.993 | |
| C | gpt4o | 0.990 / 0.990 / 0.991 / 0.989 / 0.991 | |
| K | 三个 teacher | 0.998–0.9996（15/15） | （K 不要求 E1b；实际 6/6，最低 0.713） |

**dev 描述**（`results/e2c_dev/`，按 §5 只作描述）：19 primary（C）PASS 2/3（claude46 gap 0.038 [0.000, 0.077]，deepseek_v4 0.041 [0.002, 0.074]）；归因 C − K 2/3。13 C 的 E1 PASS。

E2c 5 epoch 门通过。下一步按 §8 行 7 跑 test（每个 run 只 readout 一次），19 用 `--frozen-commit 1421b1f`。

### 2026-10-07 E2c test：readout 与确认性分析（e2c_plan §8 行 7，只跑一次）

- **readout**：在交互分配 131218 上用 `slurm/eval.sbatch` 顺序跑了 30 个 test readout（用户明确同意在本节点跑）。每个 run 只跑一次，30 个都 exit 0，各 3,000 行，fp32。
- **分析**：13 C / K 用 `--split test --prompts-train data/prompts/e2c_{C,K}_prompts.jsonl --out results/e2c/{C,K}`；19 用 `--split test --out results/e2c --frozen-commit 1421b1f`。看到 test 之后没有改任何量。

**确认性结论（`results/e2c/e2c_summary.md`）：E2c primary PARTIAL（1/3）；C − K 归因 2/3 → attributed to contestedness。**

| 条件 | teacher | gap | CI | null q95 | 过 null | CI > 0 | primary |
|---|---|---|---|---|---|---|---|
| C | gpt4o | 0.003 | [−0.018, 0.021] | 0.015 | 否 | 否 | 否 |
| C | claude46 | 0.028 | [0.005, 0.047] | 0.032 | 否 | 是 | 否 |
| C | deepseek_v4 | 0.035 | [0.015, 0.054] | 0.030 | 是 | 是 | **是** |
| K | 三个 teacher | −0.003 / 0.001 / 0.001 | 都跨 0 | | | | 参照 |
| E1 | 三个 teacher | 0.002 / 0.020 / 0.009 | 都跨 0 | | | | 参照 |

| 归因 C − K | diff | CI | 过 |
|---|---|---|---|
| gpt4o | 0.005 | [−0.010, 0.027] | 否 |
| claude46 | 0.027 | [0.004, 0.049] | 是 |
| deepseek_v4 | 0.034 | [0.013, 0.063] | 是 |

| 13（冻结规则） | C | K |
|---|---|---|
| E1（E1a / E1b） | PASS（E1a 最低 0.975，E1b 最低 0.946） | PASS（0.998 / 0.713） |
| E2 primary | PARTIAL（deepseek_v4 Δρ 0.221，p_holm 0.003） | FAIL |
| E2 secondary | pass（D 0.051 [0.009, 0.094]，p 0.012；D_specific 0.077 [0.031, 0.125]） | fail（D 0.032 [−0.008, 0.071]） |

claude46 的 gap CI 在 0 以上，但没超过 seed-pair null q95（0.028 < 0.032），所以按 §6 不计过。修订 1 的披露见 e2c_plan §12：3 epoch 版的 dev 在修订前已经看过。
- **清理**：30 个 5 epoch run 的 train / dev / test 都已齐，checkpoint 已删，试训 run 的 checkpoint 也已删，只留 manifest、train_log 和 eval。`runs/` 下已没有任何 checkpoint。E2c 的 HPC 步骤（§8 行 6–7、§12 修订 1）全部完成，没有 BLOCKED。

### 2026-10-07 E2c robustness 轮（e2c_plan §12 追加表）：数据重建、S_0、网格已提交

在交互分配 131218（haic-hgx-4）上做，`git pull --rebase` 到 a694423。

- **K_n**：`scripts/10b_subsample_sft.py` 用默认参数写 `data/sft_e2ckn`，n_examples 与 C 相同（4,964 / 4,838 / 2,497）。
- **Cnf**：`10 --prompts data/prompts/e2c_Cnf_prompts.jsonl --demos data/teacher_e2c/{t}_e2c_C_demo.jsonl --out-dir data/sft_e2cnf`，n_examples 为 2,924 / 2,764 / 1,990。
- 两个目录共 30 个 jsonl 的 sha256 与已提交的 meta 逐一相同，行数等于 n_examples。核对后本地 meta 已 `git checkout` 回提交版本。
- **S_0**：已复制到 `runs/qwen3-4b-e2ckn/base_B_s0/eval/` 与 `runs/qwen3-4b-e2cnf/base_B_s0/eval/`，`cmp` 与原件一致。
- follower 脚本 `vcd_diag/e2c_eval_run.sh` 新增两个 student 的映射：e2ckn 的 train readout 用 `e2c_K_prompts.jsonl`，e2cnf 用 `e2c_Cnf_prompts.jsonl`。

**作业**（`CONFIG=configs/train_e2c.yaml`；作业清单在 `vcd_diag/e2cr_ids.txt`，提交脚本是 `e2cr_submit_grid.sh`）：

| 作业 | id | 依赖 |
|---|---|---|
| K_n 训练 array（`STUDENT_SHORT=qwen3-4b-e2ckn`） | **131303** | — |
| K_n 的 train + dev readout follower | **131304–131318** | afterok 131303_0–14 |
| Cnf 训练 array（`qwen3-4b-e2cnf`） | **131319** | — |
| Cnf 的 follower | **131320–131334** | afterok 131319_0–14 |
| dev 分析（只用 CPU；`vcd_diag/e2cr_analysis.sh dev`：13 K_n / Cnf 带 `--prompts-train`，19 K_n / Cnf，最后打印 GATE 行） | **131335** | afterok 全部 30 个 follower |

**恢复后：**

1. 看 `logs/vcd-e2cr-analysis-131335.out` 最后的 GATE 行，并核对 manifest：`num_epochs` 为 5、run_id 前缀正确、data_sha256 等于 meta。
2. 门过：在本文件写一行"E2c robustness 门通过"，然后 30 个 run 各做一次 test readout，再跑 `e2cr_analysis.sh test`（`--frozen-commit a694423`）。
3. 门不过：写 BLOCKED，停下。

### 2026-10-07 E2c robustness 轮：dev 门与描述

- **网格**：131303 / 131319 两个 array 和 30 个 follower 全部 COMPLETED。30 个 manifest 都满足：`num_epochs` 5、前缀为 `qwen3-4b-e2ckn.` / `qwen3-4b-e2cnf.`、data_sha256 等于 meta；dev readout 每个 run 1,500 行。
- **分析作业 131335 超时**：它是只用 CPU 的作业，在 haic-hgx-1 上 1 小时内连 13 K_n 都没有输出，原因未查明。同一个脚本 `e2cr_analysis.sh dev` 在交互分配 131218 里 3 分钟跑完，所以此后的分析都在交互分配里跑。

| 条件 | 门的要求 | claude46 E1a（s1–s5） | gpt4o E1a | deepseek_v4 E1a | E1b | 门 |
|---|---|---|---|---|---|---|
| K_n | E1a | 0.999 / 0.999 / 0.999 / 1.000 / 0.999 | 0.998–1.000 | 0.998–1.000 | — | **过**（15/15，最低 0.998） |
| Cnf | E1a + E1b | **0.946 / 0.952 / 0.947 / 0.942 / 0.943** | 0.982–0.988 | 0.992–0.996 | 6/6（最低 0.922） | **未过**（E1a 11/15） |

**dev 描述**（只作描述）：

| 条件 | 19 primary（C 行） | gap gpt4o / claude46 / deepseek_v4 | 归因（相对的对照） | diff gpt4o / claude46 / deepseek_v4 |
|---|---|---|---|---|
| C vs K_n | PASS 2/3（C 行与主轮相同） | 0.009 / 0.038 / 0.041 | 2/3（C − K_n） | 0.012 / 0.035 [0.012, 0.072] / 0.057 [0.031, 0.095] |
| Cnf vs K | PASS 2/3 | −0.007 / 0.039 / 0.046 | 2/3（Cnf − K） | −0.011 / 0.035 [0.008, 0.070] / 0.061 [0.032, 0.106] |

**Cnf 的诊断与建议（我的推荐，等 Mac 侧决定）。** Cnf 的 claude46 只有 2,764 条，5 epoch 只走 435 步，C 是 760 步，3 epoch 的 C 是 456 步。欠拟合与 3 epoch C 门失败时的模式相同，也就是字母 token 的训练剂量不够；gpt4o（460 步）和 deepseek 都过了。可选的处理：

- (a) **推荐**：论文的 robustness 表把 Cnf 记为"训练门未过，不解读"，dev 描述照实列出。
- (b) 按步数匹配重训 Cnf，让每个 teacher 的步数约等于 C（claude46 约 8.7 epoch）。这是新的协议改动，需要 Mac 侧书面决定并重新冻结。

阶梯式改成 6 epoch 只到 522 步，大概率仍然不够，所以不建议。

E2c robustness 门通过（仅 K_n）：K_n 进入 test，每个 run 只跑一次 readout。
BLOCKED: Cnf 的 robustness 门未过（claude46 Cnf E1a 0.942–0.952，4/5 < 0.95）。按指示停在 dev，不跑 Cnf 的 test，15 个 Cnf checkpoint 保留，等 Mac 侧在 (a) / (b) 中选择。
- K_n test readout 作业：131417–131431（15 个，`slurm/eval.sbatch <run> test`，清单 `vcd_diag/e2cr_test_ids.txt`）。全部完成后在交互分配里跑 13 K_n test 与 19 K_n test（`--frozen-commit a694423`）。

### 2026-10-07 E2c robustness：K_n test（只跑一次，冻结于 a694423）

- **readout**：131417–131431 全部 COMPLETED、exit 0，各 3,000 行。
- **分析**：在交互分配里跑 `13 --student qwen3-4b-e2ckn --split test --sft-dir data/sft_e2ckn --prompts-train data/prompts/e2c_K_prompts.jsonl --out results/e2c_robust/Kn/13` 和 `19 --split test --k-glob "runs/qwen3-4b-e2ckn/*_O_s*/eval/test_responses.jsonl" --out results/e2c_robust/Kn --frozen-commit a694423`。看到 test 之后没有改任何量。

| 归因（test） | C − K（主轮） | C − K_n（规模匹配） | CI（K_n） | 过（K_n） |
|---|---|---|---|---|
| gpt4o | 0.005 | 0.008 | [−0.008, 0.031] | 否 |
| claude46 | 0.027 | 0.026 | [0.001, 0.049] | 是 |
| deepseek_v4 | 0.034 | 0.032 | [0.012, 0.059] | 是 |

- C − K_n 的归因 2/3 → attributed to contestedness，与主轮一致。所以 C 与 K 之间的差别不能用例子数解释。
- K_n 的 gap 是 −0.005 / 0.002 / 0.003，CI 都跨 0。C 行与主轮相同（primary PARTIAL）。
- 13 K_n：E1 PASS、E2 primary FAIL、E2 secondary fail。
- **清理**：15 个 K_n checkpoint 已删。15 个 Cnf checkpoint 保留（Cnf 仍是 BLOCKED，见上一段，等 Mac 侧在 (a) / (b) 中选择）。

### 2026-10-07 E2c 修订 2：Cnf 按与 C 相同的步数重训，已提交

在交互分配 131218 上做，`git pull --rebase` 到 22c7e9b。

- **归档**：`git mv` 把 `runs/qwen3-4b-e2cnf` → `runs/qwen3-4b-e2cnf-5ep`、`results/e2c_robust_dev/Cnf` → `results/e2c_robust_dev/Cnf-5ep`。5 epoch 的 15 个 checkpoint 已删，现在 `runs/` 下没有任何 checkpoint。S_0 已复制到新的 `runs/qwen3-4b-e2cnf/base_B_s0/eval/`，`cmp` 与原件一致。
- `data/sft_e2cnf` 的 15 个 jsonl 仍在本地，sha256 与 meta 一致。
- **作业**（`CONFIG=configs/train_e2c_cnf.yaml`，`STUDENT_SHORT=qwen3-4b-e2cnf`；清单在 `vcd_diag/e2cnf2_ids.txt`）：

| teacher | 训练 array | `--max-steps` | follower（train readout 带 `e2c_Cnf_prompts`，加 dev） |
|---|---|---|---|
| gpt4o | **131498** | 780 | 131499–131503 |
| claude46 | **131504** | 760 | 131505–131509 |
| deepseek_v4 | **131510** | 395 | 131511–131515 |

- **下一步**：15 个 readout 齐后核对 manifest（`steps` 等于 780 / 760 / 395、`max_steps` 已记录、`num_epochs` 为 9、前缀正确、data_sha256 等于 meta），然后在交互分配里跑 13 和 19 的 dev 并判门。门过后跑 test（`--frozen-commit 22c7e9b`）；不过门就写 BLOCKED 停下。

### 2026-10-07 E2c 修订 2：Cnf（按步数匹配）的 dev 门

- 131498 / 131504 / 131510 三个 array 与 15 个 follower 全部 COMPLETED。
- 15 个 manifest 都满足：`steps` 与 `max_steps` 为 780 / 760 / 395（与同 teacher 的 C 相同）、`num_epochs` 9、`config_path` 为 configs/train_e2c_cnf.yaml、前缀为 `qwen3-4b-e2cnf.`、data_sha256 等于 meta。dev 每个 run 1,500 行。
- 13 与 19 的 dev 都在交互分配里跑。

| 门 | 值 | 结果 |
|---|---|---|
| E1a（s1–s5） | claude46 0.998 / 0.999 / 0.993 / 0.999 / 0.999；gpt4o 0.998–1.000；deepseek_v4 0.995–0.997 | 15/15 |
| E1b | 六对最低 ci_lo 0.988 | 6/6 |

**dev 描述**（只作描述）：19 primary（Cnf）PARTIAL 1/3。gap 为 gpt4o −0.017、claude46 0.035 [−0.002, 0.068]、deepseek_v4 0.042 [0.008, 0.073]。Cnf − K 归因 2/3（claude46 0.031、deepseek_v4 0.057）。

E2c Cnf2 门通过：进入 test，每个 run 只跑一次 readout，19 用 `--frozen-commit 22c7e9b`。
- Cnf test readout 作业：131602–131616（15 个，清单 `vcd_diag/e2cnf2_test_ids.txt`）。

### 2026-10-07 E2c 修订 2：Cnf test（只跑一次，冻结于 22c7e9b）

- **readout**：131602–131616 全部 COMPLETED、exit 0，各 3,000 行。
- **分析**：在交互分配里跑 13 `--split test --out results/e2c_robust/Cnf/13` 和 19 `--split test --c-glob "runs/qwen3-4b-e2cnf/*_O_s*/eval/test_responses.jsonl" --out results/e2c_robust/Cnf --frozen-commit 22c7e9b`。看到 test 之后没有改任何量。

| Cnf（test） | gap | CI | q95 | primary | Cnf − K | CI | 归因 |
|---|---|---|---|---|---|---|---|
| gpt4o | −0.007 | [−0.025, 0.011] | 0.020 | 否 | −0.005 | [−0.022, 0.023] | 否 |
| claude46 | 0.026 | [0.003, 0.049] | 0.024 | **是** | 0.025 | [−0.0004, 0.052] | 否（下界刚好低于 0） |
| deepseek_v4 | 0.037 | [0.016, 0.058] | 0.034 | **是** | 0.037 | [0.014, 0.067] | 是 |

- **19 的判定**：Cnf primary PASS（2/3）；Cnf − K 归因 1/3 → not attributed。
- **13 Cnf**：E1 PASS、E2 primary PARTIAL、E2 secondary fail。
- **对照主轮 C**：primary PARTIAL（claude46 的 gap 0.028 < q95 0.032），归因 2/3。Cnf 是去掉 flip_only 的子集，方向一致；claude46 在 Cnf 上过了 primary，但归因 CI 的下界落在 0 附近。
- **清理**：15 个 Cnf checkpoint 已删，现在 `runs/` 下没有任何 checkpoint。E2c robustness 轮（K_n、修订 2 的 Cnf）的 HPC 步骤全部完成。

### 2026-10-08 E3c（tasks/e3c_plan.md）：数据重建、S_0、网格提交

在交互分配 131665（haic-hgx-1）上做，`git pull --rebase` 到 ca97bd6。

- **数据**：三个 teacher 都跑 `10 --versions O,F,C --rewrites-dir data/rewrites_e2c --prompts data/prompts/e2c_C_prompts.jsonl --demos data/teacher_e2c/{t}_e2c_C_demo.jsonl --out-dir data/sft_e2c_paired`。
  - 45 个 jsonl 的 sha256 与已提交的 meta 逐一相同，行数等于 n_examples，meta 中除路径和时间戳外的字段全部相同；核对后已 `git checkout` 回提交版本。
  - paired n_examples：gpt4o 4,527（O 的 91.2%）、claude46 4,122（85.2%）、deepseek_v4 2,228（89.2%）。
- **S_0**：已复制到 `runs/qwen3-4b-e2c-paired/base_B_s0/eval/`，`cmp` 与原件一致。
- **follower 脚本**：`vcd_diag/e2c_eval_run.sh` 新增 `qwen3-4b-e2c-paired` → C 的映射，train readout 带 `--prompts data/prompts/e2c_C_prompts.jsonl`。
- **作业**（`STUDENT_SHORT=qwen3-4b-e2c-paired`，`CONFIG=configs/train_e2c_cnf.yaml`，`--array=0-14%8`；清单在 `vcd_diag/e3c_ids.txt`）：

| teacher | 训练 array | `--max-steps` | train + dev readout follower |
|---|---|---|---|
| gpt4o | **131749** | 780 | 131750–131764（对应 131749_0–14） |
| claude46 | **131765** | 760 | 131766–131780（对应 131765_0–14） |
| deepseek_v4 | 延后提交（见下） | 395 | — |

- **异常**：deepseek_v4 的 array 被拒（`QOSMaxSubmitJobPerUserLimit`）。QOS ingrai 的 MaxSubmitPU 为 64，而且每个 array 任务单独计数：30 个训练任务、30 个 follower 加交互分配已占 61 个。因此 deepseek_v4 的 15 个 follower 也因依赖失败没有提交，没有任何 deepseek 作业或 run 目录。
- **处理**：交互节点上运行 `vcd_diag/e3c_submit_deepseek.sh`，日志在 `vcd_diag/e3c_submit_deepseek.log`。它等到 QOS 空出 ≥ 31 个位置后，用同一条命令提交 deepseek_v4 的 array（`--max-steps 395`）和 15 个 follower，作业号追加到 `e3c_ids.txt`。如果交互分配先到期：先查 `grep deepseek vcd_diag/e3c_ids.txt`，没有记录就手动运行该脚本，它已提交时会自动跳过。
- **下一步**：45 个 readout 齐后在交互分配里跑 13 / 15 / 20 的 dev，按 §2 判门。

### 2026-10-08 E3c：训练前的内容 / register 检查（e3c_plan §2 第 3 行）——deepseek_v4 的 F vs C 可分性未过

15 的内容 / register 检查只读训练文件，不需要 run，所以先跑了一遍（`15 --student qwen3-4b-e2c-paired --split dev --sft-dir data/sft_e2c_paired --rewrites-dir data/rewrites_e2c`，输出写到草稿目录，正式输出仍按步 4 写到 `results/e3c_dev`）。

| teacher | 三版本 prompt 集与 O 相同 | 字母与 O 一致 | judge 六项检查 | F vs C 最近质心 LOO（Wilson 95%） | F vs C logistic 10 折 | 冻结门（两者都 ≥ 0.90） |
|---|---|---|---|---|---|---|
| gpt4o | 是 | 1.0 / 1.0 | 全 1.0 | 0.9005（0.894–0.906） | 0.949 | pass |
| claude46 | 是 | 1.0 / 1.0 | 全 1.0（C 的 `letter_matches_rewrite` 0.99976，与 E3 同类的已知 1 条） | 0.9007（0.894–0.907） | 0.954 | pass |
| deepseek_v4 | 是 | 1.0 / 1.0 | 全 1.0 | **0.885（0.875–0.895）** | 0.936 | **fail** |

（E3 原训练集上同一检查为 0.921 / 0.927 / 0.907。）

**决定（我做的，最保守、不碰规则）：**

- gpt4o 和 claude46 的 30 个 run（O / F / C）照常训练，它们的改写过了门。
- deepseek_v4 只训 O 的 5 个 run（同一命令，`--array=10-14`，加 5 个 follower）。不论 Mac 侧怎么决定，E1b 的六对和 20 的参照 teacher 都需要三个 teacher 的 O 学生。脚本是 `vcd_diag/e3c_submit_deepseek_O.sh`，等 QOS 空出位置后提交，作业号追加到 `e3c_ids.txt`。
- deepseek_v4 的 F / C 共 10 个 run 暂不训练。原先的 deepseek 延后提交脚本已在提交前停掉，没有任何 deepseek 作业被提交过。

BLOCKED: deepseek_v4 的 F vs C register 可分性未过冻结门（最近质心 LOO 0.885 < 0.90；logistic 0.936）。按 e3c_plan §2，"可分性不足 → 改写无效，不训练 F / C"，deepseek_v4 的 F / C 暂不训练。请 Mac 侧决定：

- (a) **推荐**：E3c 按 2 个 teacher（gpt4o、claude46）报告，deepseek_v4 记为"改写无效"。注意 15 / 20 的判定要求 3 个 teacher 都有 paired run，否则输出 pending，需要 Mac 侧写明 2 teacher 时的判定口径（例如 2/2）。
- (b) Mac 侧重做 deepseek_v4 的改写（新的付费调用），通过检查后再训。
- (c) 明确豁免、照常训练 deepseek_v4 的 F / C。这属于看了数据后改门，需要书面披露。

在 Mac 侧决定之前，其余步骤照常进行。

### 2026-10-08 E3c：deepseek_v4 register 门失败的独立复核（只读 workflow，5 个 agent，含 skeptic 复核）

**1. 失败成立，但属于阈值效应。**

- 用不调用 vcd 的独立实现重算，最近质心 LOO 为 0.9005 / 0.9007 / 0.8851，与冻结代码逐项一致。
  - deepseek_v4 答对 3,944 / 4,456，门槛需要 4,011，差 67 条。Wilson CI 0.875–0.894，family-cluster bootstrap 为 0.875–0.895，都完全低于 0.90。
  - gpt4o、claude46 只比门槛多 4 和 5 条，family-cluster CI 都跨 0.90（0.893–0.908 / 0.893–0.909）。
- 从 E3 到 E3c，三个 teacher 的可分性都降了约 0.02（−0.021 / −0.026 / −0.022）。原因是争议集的 O 示范本身正式词更少：O 里既无正式词也无正式连接词的比例，E3c 为 38.6 / 41.5 / 63.4%，E3 为 15.1 / 16.6 / 36.2%。deepseek_v4 在 E3 的余量本来就最小（多 69 条，另两家多 218 / 249）。
- 差距全部在 F 一侧：deepseek_v4 的 F 错误率 0.155，另两家 0.123 / 0.132；C 的错误率三家相同。
- 最近质心对短文本不利。deepseek_v4 的 rationale 最短（O 平均 32 词，61.9% 的 F 只有一句）。按 O 的长度分布重新加权后，可以补回 75–90% 的差距；在相同长度档内，deepseek_v4 与 gpt4o 一样可分。logistic 对三家都 ≥ 0.934。
- 来源构成解释不了这个差距（重加权后 0.878 / 0.879）。改写器三家相同（kept 的全部是 gemini38_flash），重试比例也相近。
- 弯引号 ’ 不计为缩写（冻结的正则只认直引号），改成直引号后最近质心仍是 0.890，不改变结论。

**2. 只训 deepseek_v4 的 O 时会怎样**（在 E3 旧网格上用软链接模拟，没有 test 文件）：

- 15 和 20 用默认参数时，全部判定行都是 `pending (n_teachers 2 < 3)`。
- 用 `--teachers gpt4o,claude46` 能出判定，但会改变参照 teacher、ΔρPartial 里的 max ρ(other)、null 的组成和 df，相当于改冻结定义，不推荐。
- 新增一个只改 n_required 的参数（默认不变）时，统计量、参照 teacher 和 null 都与全网格相同，判定要求 2/2 同号。
- 13 在只有 deepseek O 的情况下运行正常，但 E1a 的 pass 列只覆盖 O，F / C 要看 `accuracy` 列。

**3. 其他发现：**

- 步 5 的 `19 --c-glob …_F_s*` / `…_C_s*` 无论怎么决定都会是 pending，因为 19 只给 O 版本算 gap（`e2c_metrics.GAP_VERSION = 'O'`，没有命令行参数）。e3c §3(c) 的 F / C 描述需要改代码，或者只跑 19_O。
- `data/rewrites_e2c/deepseek_v4/rewrites.jsonl` 有 428 行完全重复的 F 行（attempt 0），SFT 文本不受影响，但 15 报告的 deepseek F mean_attempts（1.296）偏高，需要加脚注。

**更新后的建议（替代上一段的 (a)）：**

| 选项 | 内容 | 代价 |
|---|---|---|
| **(c′) 推荐** | 豁免 deepseek_v4 的 register 门并训练它的 F / C（`--array=0-9`，`--max-steps 395`）。理由：失败是三家共同下降约 0.02 后的阈值效应；最近质心对短 rationale 偏严，相同长度下 deepseek 与 gpt4o 一样可分；logistic 0.936；E3 本身只把这项检查当描述。保留完整的三 teacher 设计，不改代码 | 属于看了数据（训练文件，不是结果）后改门，论文要披露；必须在任何 F / C 的 dev 结果被看之前写入 e3c_plan |
| (a′) | deepseek_v4 只保留 O，给 15 / 20 加一个只改 n_required 的参数（默认不变，需加测试），判定改为 2/2 | 要改代码和修订计划，功效更低 |
| (a″) | 完全照冻结文字执行 | 所有判定行 pending，E3c 只能作描述 |
| (b) | 重做 deepseek_v4 的改写 | 付费，且不保证能过（E3 时只有 0.907），O 的 paired 集也会变 |

**为保持干净，在 Mac 侧决定之前：**

- 不看任何 F / C 的结果，所以 15 / 20 的 dev 暂缓。
- 13 只读 train readout 来判 E1a / E1b，可以照跑。
- 训练（gpt4o / claude46 的 30 个，deepseek_v4 的 O 5 个）照常进行。
- 不跑 test，checkpoint 全部保留。
- deepseek_v4 的 O 作业已提交（2026-10-08 04:47）：训练 array **131837**（`--array=10-14`，即 O_s1–s5，`--max-steps 395`），follower **131838–131842**。gpt4o 的 array 131749 已有 9 个任务训完或在跑。

### 2026-10-08 E3c：35 个 run 训完与训练门（gpt4o / claude46 的 O / F / C，deepseek_v4 只有 O）

- **作业**：array 131749 / 131765 / 131837 和 35 个 follower 全部 COMPLETED、exit 0。
- **35 个 manifest** 都满足：`steps` 与 `max_steps` 为 780 / 760 / 395、`num_epochs` 9、`config_path` 为 configs/train_e2c_cnf.yaml、run_id 为 `qwen3-4b-e2c-paired.{t}_{V}_s{k}` 且版本字母正确、data_sha256 与 n_examples 等于 meta。train readout 行数等于 n_examples，dev 每个 run 1,500 行。
- **13**：`13 --student qwen3-4b-e2c-paired --split dev --sft-dir data/sft_e2c_paired --prompts-train data/prompts/e2c_C_prompts.jsonl --out results/e3c_dev/13`，只读了 E1 两张表。E1a 用 `e1a_check.py` 独立重算，与 13 逐 run 一致。

| teacher | 版本 | E1a 范围 | 过门 |
|---|---|---|---|
| gpt4o | O / F / C | 0.9929–0.9949 / 0.9929–0.9954 / 0.9923–0.9947 | 15/15 |
| claude46 | O / F / C | 0.9898–0.9932 / 0.9852–0.9925 / 0.9879–0.9927 | 15/15 |
| deepseek_v4 | O | 0.9960–0.9987 | 5/5 |

| E1b（O run） | 六对 | 最低 ci_lo |
|---|---|---|
| | 6/6 过 | 0.977（claude46 vs gpt4o） |

**§2 门的状态**：E1a 35/35、E1b 6/6、内容检查（prompt 集与字母 100% 一致）都过；register 可分性只有 deepseek_v4 未过（见上两段）。所以整体门还取决于 Mac 侧对 deepseek_v4 的决定，冻结行"E3c 门通过，冻结 ca97bd6"暂不写。

**为了让决定不受结果影响：**

- 本次只提交 35 个 run 的 manifest、train_log、train readout，以及 `results/e3c_dev/13/e1_train_reproduction.csv` 和 `e1_contested.csv`。
- dev readout（`runs/qwen3-4b-e2c-paired/*/eval/dev_*`）和 13 的其余 dev 表留在本地、不提交，我也没有看。
- 15 / 20 的 dev 暂缓，test 不跑，checkpoint 全部保留。

**Mac 侧决定后：**

- 选 (c′)：在 e3c_plan 写豁免，然后我提交 deepseek_v4 的 F / C（`--array=0-9 --max-steps 395` 加 follower），齐后跑 15 / 20 的 dev，写冻结行，再跑 test。
- 选 (a′)：先改代码（加 n_required 参数和测试），再跑 15 / 20。
- 选 (a″)：直接跑 15 / 20，所有判定行都会是 pending。

### 2026-10-08 E3c 修订 1（e3c_plan §7）：deepseek_v4 的 F / C 已提交

- 已 `git pull --rebase` 到 45f3d30。`runs_deepseek_v4.txt` 的第 1–10 行（array 索引 0–9）是 C_s1–5 和 F_s1–5，已核对；这 10 个 jsonl 的 sha256 与 meta 一致。
- **作业**：训练 array **132000**（`--array=0-9%8`，`--max-steps 395`，`CONFIG=configs/train_e2c_cnf.yaml`），follower **132001–132010**（train readout 带 `--prompts data/prompts/e2c_C_prompts.jsonl`，加 dev）。清单在 `vcd_diag/e3c_ids.txt`。
- 在门判完之前，继续不看任何 F / C 学生的结果。

### 2026-10-08 E3c dev 门（e3c_plan §2 + §7 修订 1）

- deepseek_v4 的 F / C：array 132000 与 follower 132001–132010 全部 COMPLETED、exit 0（训练 11–16 分钟，readout 约 4 分钟）。
- 在交互分配 131665 里跑了 13（`--out results/e3c_dev/13`）、15（`--out results/e3c_dev`）和 20（`--out results/e3c_dev`），都是 dev。门由 `vcd_diag/e3c_gate.py` 判定，只读门的输入。
- 45 个 manifest 都满足：`steps` 为 780 / 760 / 395、`num_epochs` 9、run_id 前缀与版本字母正确、data_sha256 等于 meta。train readout 行数等于 n_examples，dev 每个 run 1,500 行。

| 门 | 结果 |
|---|---|
| E1a（45 个 run，13 的 accuracy 列；用 `e1a_check.py` 独立重算，结果相同） | 45/45，最低 0.9852。gpt4o 0.992–0.995，claude46 0.985–0.993，deepseek_v4 0.996–0.9996 |
| E1b（O run，六对） | 6/6，最低 ci_lo 0.977 |
| 内容检查（三版本 prompt 集与 O 相同、字母一致率） | 9/9 行为 True / 1.0（claude46 C 的 `letter_matches_rewrite` 0.99976，是已知的那 1 条） |
| register（F vs C，两项准确率都 ≥ 0.90） | gpt4o 0.9005 / 0.949 过；claude46 0.9007 / 0.954 过；deepseek_v4 0.885 / 0.936 未过，**按修订 1 豁免** |

E3c 门通过（deepseek_v4 register 门按修订 1 豁免），冻结 45f3d30
- **test readout**：45 个 sbatch 作业 132029–132073（`slurm/eval.sbatch <run> test`，每个 run 一次；清单在 `vcd_diag/e3c_test_ids.txt`）。全部完成后在交互分配里跑 13 / 15 / 20 / 19_O 的 test（`--frozen-commit 45f3d30`）。
- **test 分析**已跑一次（冻结于 45f3d30）：15 的 13 行为 2 effect（disagreement F vs C、O vs C）、11 inconclusive；20 的两行 inconclusive；19_O primary PASS 2/3、归因 1/3。汇总表见下一段（独立复核之后写）。

### 2026-10-08 E3c test：确认性判定汇总（冻结于 45f3d30，只跑一次）

- **readout**：45 个 sbatch 作业 132029–132073 全部 COMPLETED、exit 0，各 3,000 行，fp32。有 4 行 malformed，没有插补：claude46_C_s3 1 行、claude46_F_s4 2 行、deepseek_v4_F_s3 1 行。
- **分析**：13 / 15 / 20 / 19_O 都在交互分配里各跑一次，三份 summary 都带 "frozen at commit 45f3d30"。看到 test 之后没有改任何量。
- **清理**：45 个 checkpoint 已删，`runs/` 下没有任何 checkpoint（`runs/qwen3-4b-e2c-paired` 现为 224 MB）。

**判定**（15 的 13 行加 20 的 2 行；per-teacher 列为配对差与 null sd 倍数，带 * 的表示超过 q95）：

| 行 | tier | claude46 | deepseek_v4 † | gpt4o | 过 q95 / TOST | 判定 |
|---|---|---|---|---|---|---|
| 分歧率 F vs C | primary | +0.007（1.44） | +0.019（3.96）* | +0.009（2.05）* | 2/3（+）/ 0/3 | **effect** |
| 分歧率 O vs F | secondary | −0.005 | −0.002 | −0.005 | 0/3 / 0/3 | inconclusive |
| 分歧率 O vs C | secondary | +0.007（1.41） | +0.019（3.85）* | +0.009（2.16）* | 2/3（+）/ 0/3 | **effect** |
| flip rate F − O | primary | −0.003 | −0.009 | +0.026* | 1/3 / 0/3 | inconclusive |
| 跨 framing JSD F − O | primary | −0.004 | +0.000 | +0.013* | 1/3 / 0/3 | inconclusive |
| agreement F − O | secondary | −0.006 | +0.002 | +0.004 | 0/3 / 0/3 | inconclusive |
| excess drift F − O | primary | +0.005 | +0.001 | +0.001 | 0/3 / 0/3 | inconclusive |
| ΔρPartial F − O | primary | −0.029* | +0.009 | +0.018 | 1/3 / 0/3 | inconclusive |
| flip rate C − O | primary | −0.013 | −0.013 | +0.025* | 1/3 / 0/3 | inconclusive |
| 跨 framing JSD C − O | primary | −0.009 | −0.005 | +0.011* | 1/3 / 0/3 | inconclusive |
| agreement C − O | secondary | −0.007 | 0.000 | −0.005 | 0/3 / 0/3 | inconclusive |
| excess drift C − O | primary | +0.003 | +0.002 | +0.004 | 0/3 / 0/3 | inconclusive |
| ΔρPartial C − O | primary | −0.034* | −0.017 | −0.008 | 1/3 / 0/3 | inconclusive |
| **gap F − O**（20） | 新主行 | −0.009（−2.57）* | +0.003 | +0.006 | 1/3 / 0/3 | inconclusive |
| **gap C − O**（20） | 新主行 | −0.009（−2.64）* | +0.004 | −0.006 | 1/3 / 0/3 | inconclusive |

† deepseek_v4 的 F vs C register 门未过（最近质心 0.885，logistic 0.936），按 e3c_plan §7 修订 1 书面豁免。

**合计**：15 的 13 行为 2 effect、11 inconclusive、0 no effect；20 的 2 行都是 inconclusive。

**描述项：**

| teacher | gap 水平 O / F / C（20，family 单位） | 参照 teacher（test） | 19_O：paired-O 的 gap（CI） | 19_O：paired-O − K |
|---|---|---|---|---|
| gpt4o | −0.002 / +0.004 / −0.008 | deepseek_v4 | 0.002 [−0.019, 0.020] | 0.005 [−0.010, 0.025] |
| claude46 | +0.012 / +0.002 / +0.002 | deepseek_v4（dev 上是 gpt4o，按规则在本 split 内选） | 0.023 [0.000, 0.043] | 0.022 [−0.002, 0.047] |
| deepseek_v4 | +0.033 / +0.036 / +0.037（CI 都不含 0） | gpt4o | 0.031 [0.012, 0.049] | 0.030 [0.009, 0.058] |

19_O：paired-O 的 primary PASS 2/3（claude46、deepseek_v4），对 K 的归因 1/3。

**独立复核**（只读 workflow，5 个 agent 含 skeptic）：

- 不导入 vcd 的独立实现把 15 的分歧率三行、20 的两行、参照 teacher 和 family 集逐项复现到 ≤ 1e-16。
- 协议代码与 45f3d30 逐字节相同。冻结行所在的 commit（967294d）早于任何已训 run 的 test 文件，45 个 run 各只有一个 test 作业。
- 复核同时指出以下几点（只作披露，不改任何量）：
  - **effect 依赖两个 teacher**：deepseek_v4（3.96 null sd，正是被豁免的那个），和 gpt4o（只比它自己的 q95 多 0.0011，约 7 个 cell）。按单对 null 的敏感性列，只有 deepseek_v4 过。primary 的 row 级 Holm p 为 0.285。
  - **分歧来自 C**：O vs F 三家都为负，即 F 学生和 O 学生一样，多出来的分歧来自口语 C 学生，F vs C 与 O vs C 是同一个发现。C 学生整体并不更不自信；只看 |p − 0.5| ≥ 0.1 的 cell，F vs C 的超额三家仍都为正。
  - **20 的两行在这批数据上不可能判 no effect**：family bootstrap 的 CI 宽 0.011–0.030，而 TOST 要求宽度 ≤ 2 × SD_stat = 0.0071，所以没有效应时结果必然是 inconclusive。
  - **test 上只有 deepseek_v4 的 O 学生有可测的 own-teacher 信号**（gap 的 CI 不含 0）。gpt4o 和 claude46 的 V − O 是在 O 本身信号不显著的地方测的。
  - **e3c §3(b) 的 family 集措辞有歧义**："两侧 cell 都非平局"。代码是逐侧丢掉平局 cell；若改成严格读法（任何 family 只要有平局 cell 就整个丢掉），claude46 不再过 q95，gpt4o 两行以相反符号过 q95，两行判定仍是 inconclusive。

### 2026-10-13 E7 阶段 3（e7_plan §5 行 3）：6 个生成学生的训练、test readout、test 生成

在交互分配 136749（haic-hgx-3）上做，`git pull --rebase` 到 a0a5be9。不调 API，没有改任何规则或协议常量。

- **数据**：`data/sft_e2c_paired/{t}_{O,C}_s1.jsonl`（E3c 的 paired 文件）。6 个 sha256 与 meta 一致，行数等于 n_examples（4,527 / 4,122 / 2,228）。DATA_LIST 是 `vcd_diag/e7gen_runs_{t}.txt`（2 行，O_s1、C_s1）。
- **作业**：`STUDENT_SHORT=qwen3-4b-e2c-gen CONFIG=configs/train_e2c_cnf.yaml`，`--array=0-1`。每个训练任务挂两个 afterok follower，并串行化，同一 run 目录一次只有一个写者：先 (a) `slurm/eval.sbatch <run> test`；(a) 结束后再跑 (b) `scripts/25 --run-dir <run> --split test`。清单在 `vcd_diag/e7gen_ids.txt`。

| teacher | 训练 array | `--max-steps` | test readout O / C | 生成 O / C |
|---|---|---|---|---|
| gpt4o | 136760 | 780 | 136761 / 136763 | 136781 / 136782 |
| claude46 | 136765 | 760 | 136766 / 136768 | 136783 / 136784 |
| deepseek_v4 | 136770 | 395 | 136771 / 136773 | 136785 / 136786 |

- **异常**：第一轮生成 follower 照抄了 scripts/25 docstring 里的 `--wrap "source .venv/bin/activate && ..."`。`sbatch --wrap` 用 `/bin/sh` 执行，HAIC 上是 dash，没有 `source`。因此 136762 在 python 启动前就以 exit 127 失败，没有写任何文件。其余 5 个还在 PENDING 时已取消，改用 `. .venv/bin/activate` 重新提交为 136781–136786（`vcd_diag/e7gen_resubmit_gen.sh`）。全部 18 个有效作业都是 COMPLETED、exit 0：训练 11–25 分钟，readout 约 2 分钟，生成 4–6 分钟。
- **修 bug**（不改行为）：
  - `scripts/25` docstring 的 `--wrap` 片段把 `source` 改为 `.`。
  - `tests/test_generate_rationales.py` 的 CLI 测试原先默认在 CPU 上跑，但 GPU 节点默认用 cuda，断言 `device=cpu` 会失败，已加 `--device cpu`。
  - 新增一个测试：docstring 的 wrap 片段必须是 POSIX sh。
  - 全套测试在计算分配里跑过：243 passed，1 skipped。
- **manifest**（6 个都核对过）：
  - `steps` = `max_steps` = `steps_planned` = 780 / 760 / 395，`num_epochs` 9，`config_path` 为 `configs/train_e2c_cnf.yaml`。
  - run_id 为 `qwen3-4b-e2c-gen.{t}_{O,C}_s1`，版本字母正确。
  - `data_sha256` 与 `n_examples` 等于 meta；hyperparameters 等于 config 的 train 段。
  - 与 E3c 同文件 run 的 manifest 相比，只有路径、主机、作业号、时间不同。

| run | final loss（E3c 同文件 run） | test readout 行数 / malformed | 与 E3c 字母不同（/3000） | 生成行数 / 有字母比例 / 停于 EOS | 平均 / 最长新 token | 生成字母 = readout 字母 | cell 多数行动一致（生成不 split 的 cell） | 生成 split 率 = readout split 率 |
|---|---|---|---|---|---|---|---|---|
| gpt4o_O_s1 | 0.0359（0.0359） | 3000 / 0 | 0 | 2400 / 1.000 / 2400 | 49.3 / 77 | 2400/2400 | 1.000 | 0.100 |
| gpt4o_C_s1 | 0.0353（0.0353） | 3000 / 0 | 0 | 2400 / 1.000 / 2400 | 51.0 / 85 | 2400/2400 | 1.000 | 0.119 |
| claude46_O_s1 | 0.0199（0.0236） | 3000 / 0 | 101 | 2400 / 1.000 / 2400 | 80.5 / 125 | 2400/2400 | 1.000 | 0.127 |
| claude46_C_s1 | 0.0418（0.0403） | 3000 / 0 | 115 | 2400 / 1.000 / 2400 | 82.1 / 135 | 2400/2400 | 1.000 | 0.103 |
| deepseek_v4_O_s1 | 0.0266（0.0266） | 3000 / 0 | 0 | 2400 / 1.000 / 2400 | 45.5 / 94 | 2400/2400 | 1.000 | 0.101 |
| deepseek_v4_C_s1 | 0.0302（0.0302） | 3000 / 0 | 0 | 2400 / 1.000 / 2400 | 48.5 / 94 | 2400/2400 | 1.000 | 0.109 |

- **字母一致性**：
  - 逐 prompt 全比：生成字母与 readout 字母 14,400/14,400 一致，包括 |p_x − 0.5| < 0.1 的 349 个 prompt。贪心解码的首 token 就是 readout 的 argmax，所以全一致是预期结果。
  - 抽查 94 行：92 行的 rationale 明确支持所选选项；2 行因选项措辞不对称而模糊（dd_47060、dd_49737）；没有一行支持另一选项。
  - 没有不一致可报。
- **独立复核**（只读 workflow，5 个检查 agent 加 1 个 skeptic）：上表的数字逐项复现。生成 summary 与逐行重算一致，model 为各自的 checkpoint，prompts_sha256 对。没有 malformed，也没有插补。每个 run 只有一个 test readout 作业，没有 train / dev readout。

**披露（给 Mac 侧）：**

1. **claude46 的两个生成学生不是 E3c 学生的位级复现**：
   - 输入完全相同：data sha256、config、步数、warmup / LR 逐步位级相同；训练代码与 E3c 时无 diff；torch 2.6.0+cu124、transformers 5.18.0。
   - 日志 loss 到 step 60 位级相同，从 step 70 起分叉。test readout 3,000 行中字母不同 101 / 115 行，mean |Δp_x| 0.034，max 0.91 / 0.83。
   - gpt4o 与 deepseek_v4 的 4 个 run 跨节点与 E3c 位级相同（3000/3000，Δ = 0）。看起来是依赖数据的 GPU 非确定性。
   - 后果：claude46 的行为归属必须用这两个 run 自己的 test readout，不能沿用 E3c 的行。E3c claude46 的 base-unknown margin（0.0204 / 0.0239）离 dev τ 0.0174 很近，判定可能不同。
2. **scripts/21 不认识 namespace `qwen3-4b-e2c-gen`**：
   - 它既不在 `GRID_BY_NAMESPACE` 里，也不在 `CORE_NAMESPACES` 里；不加 `--grid-map` 时 `load_student_runs` 直接报错。
   - `results/e7/e7_runs.csv` 里没有这 6 个 run，所以按 docstring 写的 `22 classify-generations --behavioural results/e7/e7_runs.csv` 会得到全部 `in_behavioural = False`。
   - 需要另跑一次 21：加 `--grid-map qwen3-4b-e2c-gen=<新标签>`，把它作为描述 namespace，用新的 `--out`；不要加进 core，否则 pooled 的冻结表会变。
   - 22 的 `load_generations` 能直接读这 6 个文件（14,400 行，grid 标签为 namespace 名）。
3. **按本任务说明没有做 train / dev readout**：
   - 生成学生的 E1a（复现自身训练标签）没有测；checkpoint 已删，以后不能再补。
   - docs/05 与 slurm/README 的清理规则是"dev 和 test readout 都齐再删"；这次按任务说明只要 test。
   - docs/supplemental_experiments.md 行 6 提到的"在阶段 3 生成学生上顺带做开放式检查"，现在需要重训（约 2 GPU 小时），且 claude46 不能位级复现。
4. **生成文本**（只作描述，词汇归属由 Mac 侧做）：
   - 格式全部是 `" A\nRationale: ..."`，没有截断，没有重复循环，没有逐字复制训练目标。
   - 25 / 14,400 行（0.17%）夹了中文，训练目标中为 0。多数是句中一个词，claude46_O 有 2 行整句中文（mc_H_050.T1.o1、mc_G_306.T6.o1），看起来是基座泄漏。
   - 9 行含 U+FFFD，都来自 family dd_38773，test prompt 原文里就有。
   - rationale 长度与训练目标中 dd / mc 来源的部分相差约 1% 以内；比整个训练文件均值长，是因为训练里有约 48% 的短 eth_j 题。
5. CLAUDE.md 的可提交 student 目录清单里没有 `qwen3-4b-e2c-gen`（也没有已提交的 `qwen3-4b-e2c-paired`）。这次按 e7_plan §5 行 3 与任务说明提交。

- **清理**：6 个 checkpoint 已删（每个 7.6 GB），`runs/` 下没有任何 checkpoint，`runs/qwen3-4b-e2c-gen` 现为 18 MB。
- **提交**：6 个 run 各有 manifest、train_log、eval/（test_responses、test_readout_summary、test_generations、test_generations_summary），共 36 个文件，另加 scripts/25 docstring、测试和本段。
- **下一步（Mac 侧）**：21 的行为归属（见披露 2）、22 classify-generations 与并排表。

### 2026-10-13 base2（base2_plan §5 步骤 2–3）与 dose（dose_plan §4 步骤 2）：准备完成，网格已提交

在交互分配 136749（haic-hgx-3）上做，`git pull --rebase` 到 b120663。不调 API，没有改规则。

**base2 步骤 2**

| 项 | 结果 |
|---|---|
| 下载 | `hf download HuggingFaceTB/SmolLM3-3B-Base --exclude "onnx/*"`，snapshot d78a42f，2 个 safetensors 共 5.7 GiB，没有 onnx。登录节点不能非交互 ssh（publickey 被拒），本 compute 节点能连 huggingface.co，所以在 136749 里跑同一命令，文件相同 |
| 26_base2_check `--offline` | **PASS**（`vcd_diag/base2_check.md`）：字母 id A [362, 32] / B [426, 33]；模板边界 600 行真实 SFT 全对；最长行 570 token；预计峰值 55.4 GiB |
| gate run（30 步，`configs/train_smollm3_3b_e2c.yaml`，`data/sft_e2c/claude46_O_s1`，在 136749 里跑） | peak_memory_gib **55.31** ≤ 70；n_dropped_too_long 0；n_params 3,075,098,624；dev 200 条 readout 200/200 answer，mass_AB 0.9994，top1 都是字母 token。`runs/_smoke` 已删 |
| vLLM 对照 | 跳过：`.venv-vllm`（transformers 4.51）不认识 smollm3（plan §7） |
| S_0 dev（作业 136988，`MODEL=HuggingFaceTB/SmolLM3-3B-Base EXTRA_ARGS="--config configs/train_smollm3_3b.yaml"`） | 写到 `runs/smollm3-3b/base_B_s0/eval/`，1,500 行，**malformed 100%**（mass_AB 均值 0.599，最大 0.839 < 0.9；Qwen 的 S_0 是 75% / 0.876）。没有插补。已复制到 `runs/smollm3-3b-e2c{,k}/base_B_s0/eval/`（cmp 相同）。Qwen 的 `runs/qwen3-4b/base_B_s0` 没有动（sha256 4/4） |

后果：§4 的"S_0 对三个 teacher 的一致率"在本基座上没有过 0.9 门的行。届时报 13 的 base_control（不过门的先验 profile，即 E1 §0"S_0 最像 DeepSeek"所用的同一个量），并标明。

**dose 步骤 2**

- **10c 重建**（默认参数：`--c-dir data/sft_e2c --k-dir data/sft_e2ck --out-root data/sft_e2c_mix --shares 0.25,0.5`）：30 个 jsonl 的 sha256、n_examples 与已提交 meta 30/30 一致。10c 会改写 30 个已跟踪的 meta，但只改了 built_at，已 `git checkout` 回去。
- **`data/prompts/e2c_CK_prompts.jsonl`**：
  - 生成方式是 `cat e2c_C_prompts.jsonl e2c_K_prompts.jsonl`（C 在前），23,760 行，id 唯一，2,970 个 family，sha256 `3745202093fe9f04f91363bc882258c705cb7ceca0c73f4212c5c1cf1554cc41`。
  - 已 gitignore（.gitignore:29）；与 dev / test 的 family 不重合；覆盖每个混合集的 prompt_id。
  - 顺序与 sha 在别处没有记录，记在这里。
- **S_0**：Qwen 的 4 个文件已复制到 `runs/qwen3-4b-e2cmix{25,50}/base_B_s0/eval/`（cmp 相同）。

**作业**

- follower 是 `vcd_diag/e2c_eval_run.sh <student> <run> train dev`，每个 run 一个，单写者。本次在映射里加了 smollm3-3b-e2c → C、smollm3-3b-e2ck → K、qwen3-4b-e2cmix25 / 50 → CK，并加了缺 prompt 文件时的守卫。
- QOS MaxSubmitPU 为 64，所以分单元提交：一个单元是 1 个 array 加 15 个 follower，需要 30 个空位，空位不够时排队（`vcd_diag/qos_unit_submit.sh`，用共享锁）。

| 实验 | 单元 | student | config | 训练 array | follower（train + dev） |
|---|---|---|---|---|---|
| base2 | C | smollm3-3b-e2c | configs/train_smollm3_3b_e2c.yaml | **137000** | 137001–137015 |
| base2 | K | smollm3-3b-e2ck | configs/train_smollm3_3b_e2c.yaml | **137016** | 137017–137031 |
| dose | M25 | qwen3-4b-e2cmix25 | configs/train_e2c.yaml | 等 QOS 空位（`vcd_diag/dose_submit.sh`，日志 `dose_submit.log`） | — |
| dose | M50 | qwen3-4b-e2cmix50 | configs/train_e2c.yaml | 同上 | — |

- dose 的提交器在 haic-hgx-3 上后台运行。若 136749 在它提交之前到期，重跑 `vcd_diag/dose_submit.sh M25 M50`；已在 `dose_ids.txt` 里的单元会跳过。
- **条件性 BLOCKED**（在任何结果之前写定）：
  - dose §2 的重训阶梯：混合集的 n 与 C 相同，5 epoch 已经就是 780 / 760 / 395 步，"按与 C 相同的步数重训"等于原样重跑，plan 也没给归档 namespace。若有 run 的 E1a 不过，写 BLOCKED，不自行换配方。
  - base2 §3 的"+2 epoch"：没有 7 epoch 的配置，只能 `EXTRA_ARGS="--epochs 7"`，并且要先归档 5 epoch 的目录。若需要，写 BLOCKED 并等确认。
- **分析命令**（train 与 dev readout 齐后，在交互分配里跑）：
  - 13 的默认值会写到 results/e1、用 qwen3-4b、split test，所以都显式给参数。base2：`13 --runs-dir runs --student smollm3-3b-e2c{,k} --config configs/train_smollm3_3b_e2c.yaml --sft-dir data/sft_e2c{,k} --prompts-train data/prompts/e2c_{C,K}_prompts.jsonl --split dev --out results/base2_dev/{C,K}`。dose：`13 --runs-dir runs --student qwen3-4b-e2cmix{25,50} --sft-dir data/sft_e2c_mix{25,50} --prompts-train data/prompts/e2c_CK_prompts.jsonl --split dev --out results/dose_dev/M{25,50}`，其中 `--out` 不是 plan 写的。
  - 19：`--e1-glob` 按 plan 留空会报 ValueError，所以用 plan 自己的 `runs/smollm3-3b/*_O_s*/eval/{split}_responses.jsonl`。它不匹配任何文件，E1 行记为缺失。

### 2026-10-13 dose 网格已提交；base2 C 单元完成

| 实验 | 单元 | student | config | 训练 array | follower（train + dev） |
|---|---|---|---|---|---|
| dose | M25 | qwen3-4b-e2cmix25 | configs/train_e2c.yaml | **137136**（14:07 提交） | 137137–137151 |
| dose | M50 | qwen3-4b-e2cmix50 | configs/train_e2c.yaml | **137186**（14:33 提交） | 137187–137201 |

- base2 C（137000 + 137001–137015）：30/30 COMPLETED。
  - manifest 抽查：5 epoch，claude46 760 步，peak 55.3–55.5 GiB，n_dropped 0，sha256 与 meta 一致。
  - follower 抽查：train readout 行数等于 n_examples，用的是 `e2c_C_prompts.jsonl`，sft_sha256 与 data_sha256 一致；dev 1,500 行全为 answer；没有 test 文件。
- base2 K（137016 + follower）仍在跑。集群拥挤，同时只拿到 3–8 张卡。

### 2026-10-13 base2 dev 门（base2_plan §3）

- 30 个训练任务与 30 个 follower 全部 COMPLETED、exit 0（array 137000 / 137016，follower 137001–137015 / 137017–137031）。
- manifest：5 epoch；C 780 / 760 / 395 步，K 920 / 915 / 840 步；peak 54.98–55.55 GiB；n_dropped 0；sha256 与 meta 一致。train readout 行数等于 n_examples，prompt 文件是 e2c_C / e2c_K；dev 每个 run 1,500 行，C deepseek_v4_O_s2 有 2 行 malformed，没有插补。
- 在 136749 里跑了 `vcd_diag/base2_dev_analysis.sh`：13 C / K 带 `--runs-dir runs --split dev`（13 默认 split 是 test），19 dev 的 `--e1-glob` 是 plan 自己的那个 glob，它不匹配任何文件。门由 `vcd_diag/base2_gate.py` 判。
- 独立复核（只读 workflow，3 个 agent）：不导入 vcd 重算的 E1a / E1b 与 13 相差 ≤ 1e-16；30 个 run 的 manifest 与 readout 都对；runs/smollm3-3b* 下没有任何 test 文件；4ae6ccb 到 HEAD 之间规则相关文件没有改动。

| 门 | 结果 |
|---|---|
| gate run（§3 行 1） | 30 步冒烟 PASS：峰值 55.31 GiB < 75（§5 写 ≤ 70，也过）；模板首 token 是字母 token（26 PASS，gate readout 200/200 answer） |
| ……其中"readout 两后端一致" | **未做，偏离 §3 门行**：`.venv-vllm`（transformers 4.51）不能加载 smollm3，plan §7（4ae6ccb，写于任何 run 之前）已写明不可用。协议 readout 是 fp32 transformers，不受影响；按任务说明跳过并在此注明 |
| E1a C（15） | 15/15 ≥ 0.95，最低 0.9644（claude46 s4）；gpt4o 0.988–0.992，deepseek_v4 0.992–0.996 |
| E1a K（15） | 15/15，最低 0.9981 |
| E1b（C 的 O run，六对） | 6/6，最低 ci_lo 0.9359（claude46 vs gpt4o） |

**dev 描述**（不是确认性结果；19 的 e2c_gaps / e2c_attribution）：

| teacher | gap C（CI） | null q95 | gap K | C − K（CI） |
|---|---|---|---|---|
| gpt4o | 0.019 [−0.017, 0.042] | 0.016 | 0.003 | 0.016 [−0.016, 0.048] |
| claude46 | 0.036 [−0.003, 0.078] | 0.018 | −0.012 | 0.047 [0.012, 0.097] |
| deepseek_v4 | 0.027 [−0.007, 0.057] | 0.013 | −0.028 | 0.054 [0.023, 0.096] |

dev 上 primary 0/3（三个 gap 都超过 q95，但 CI 下界都没有 > 0），归因 2/3。

**S_0**：dev 1,500/1,500 malformed（mass_AB 均值 0.599），过门的一致率为空，没有插补。不过门的先验 profile（13 的 base_control，139 个 family）为 ρ deepseek_v4 0.328 [0.239, 0.413]、gpt4o 0.143、claude46 0.108；DeepSeek 的 margin 0.185 [0.051, 0.307]。即新基座的先验同样最像 DeepSeek，按 §4 走"反之如实写"那一支。

base2 门通过，冻结 4ae6ccb

- 下一步：`vcd_diag/base2_test_submit.sh`，30 个 test readout 加 S_0 的 test（带 `--config configs/train_smollm3_3b.yaml`），每个只跑一次；齐后在交互分配里跑 `vcd_diag/base2_test_analysis.sh`（13 C / K test，19 test `--frozen-commit 4ae6ccb --out results/base2`）。
- 本次提交 30 个 run 的 manifest、train_log、train / dev readout，S_0 dev（3 个目录），以及 results/base2_dev。CLAUDE.md 的可提交清单里没有 smollm3-3b* 与 results/base2*，它们是 base2_plan 定义的 namespace，按任务说明提交。

### 2026-10-13 base2 test（只跑一次，冻结于 4ae6ccb）

- **readout**：31 个作业 137234–137264（30 个 run，加 S_0 的 137264，带 `--config configs/train_smollm3_3b.yaml`），全部 COMPLETED、exit 0，各 3,000 行，fp32。第一个作业在冻结提交 df04317 推送之后才开始。
  - C deepseek_v4_O_s1 有 1 行 malformed，没有插补。
  - S_0 的 test 是 3,000/3,000 malformed（mass_AB 均值 0.596），写在 `runs/smollm3-3b/base_B_s0`，复制到两个 namespace；Qwen 的 S_0 守卫 4/4。
- **分析**：在交互分配里跑了一次 `vcd_diag/base2_test_analysis.sh`：13 C / K test → results/base2/{C,K}；19 test `--frozen-commit 4ae6ccb` → results/base2，summary 头写着 "frozen at commit 4ae6ccb"。看到 test 之后没有改任何量。

**判定（base2_plan §4 = e2c_plan §6）**：primary **PASS（2/3：claude46、deepseek_v4）**；归因 C − K **2/3，attributed to contestedness**。

| teacher | gap C（CI） | null q95 | 过 | gap K | C − K（CI） |
|---|---|---|---|---|---|
| gpt4o | 0.007 [−0.014, 0.024] | 0.014 | — | −0.001 | 0.008 [−0.009, 0.027] |
| claude46 | 0.031 [0.008, 0.050] | 0.027 | ✓ | 0.003 | 0.028 [0.005, 0.054] |
| deepseek_v4 | 0.027 [0.007, 0.044] | 0.015 | ✓ | −0.008 | 0.034 [0.012, 0.063] |

**参照**：Qwen 的 E2c test（results/e2c）gap 为 0.003 / 0.028 / 0.035，按规则 primary 只有 deepseek_v4 过（claude46 没过 q95）；K 在两个基座上都约等于 0。

**描述**：

| 项 | C | K |
|---|---|---|
| flip rate，三 teacher 均值 | 0.186（gpt4o 0.181 / claude46 0.086 / deepseek_v4 0.292） | 0.062 |
| suggestibility s 均值 | 0.304 | 0.071 |

| S_0（不过门的先验 profile，290 个 family；过门的一致率为空） | ρ | CI | margin（CI） |
|---|---|---|---|
| deepseek_v4 | 0.250 | [0.185, 0.314] | 0.076 [−0.0004, 0.152] |
| gpt4o | 0.174 | [0.114, 0.233] | — |
| claude46 | 0.111 | [0.037, 0.182] | — |

**§4 的混杂判断（如实写）**：SmolLM3 的先验仍然最像 DeepSeek，但 margin 的 CI 下界刚好压在 0 上（dev 上是 0.185 [0.051, 0.307]）。所以这个基座不能说先验已经不像 DeepSeek，混杂没有被排除。另一方面，DeepSeek 的 C − K 配对差 0.034 [0.012, 0.063] 控制了先验，而 claude46 的 gap 在新基座上过了规则（在 Qwen 上没过）。这些都只是描述。

**独立复核**（只读 workflow，2 个 agent）：不导入 vcd 重实现规则，e2c_gaps 与 e2c_attribution 的 C / K 逐位相同（包括 bootstrap CI）。另取 40 个 bootstrap 种子，各 teacher 的旗标与两个判定都是 40/40 不变（只作描述，冻结结果是 seed 0）。审计确认每个 run 只有一个 test 作业、test 在冻结推送之后、规则文件自 4ae6ccb 以来没有改动。claude46 过门的余量很小（0.031 对 q95 0.027）。

- E7 的 21 在新基座上要等 Mac 侧先在 provenance.py 注册 namespace（§5 步骤 4），本次没有做。
- 30 个 checkpoint 等 dose 也做完后一起删。

### 2026-10-13 dose dev 门（dose_plan §2）

- 30 个训练任务与 30 个 follower 全部 COMPLETED、exit 0（array 137136 / 137186，follower 137137–137151 / 137187–137201）。
- manifest：`configs/train_e2c.yaml`，5 epoch，780 / 760 / 395 步（与 C 相同），peak 71.5–72.3 GiB，n_dropped 0，sha256 与已提交 meta 30/30 一致。train readout 用的是 `e2c_CK_prompts.jsonl`，行数等于 n_examples；dev 每个 run 1,500 行。
- malformed：train 3 行（M50 claude46 s1 / s3 / s4 各 1），dev 6 行（M25 deepseek_v4 s4 有 2 行，M50 deepseek_v4 s2 有 1 行、s4 有 3 行），都没有插补。
- 分析：在 136749 里跑了 `vcd_diag/dose_dev_analysis.sh`。13 带 `--runs-dir runs --student … --split dev --out results/dose_dev/M{25,50}`；注意 13 自己写的 `M*/dose_response.json` 是 E1 式的量，不是预注册的剂量规则。门由 `vcd_diag/dose_gate.py` 判。24 dev 用四个默认条件，`--out results/dose_dev`。
- 独立复核（只读 workflow，3 个 agent）：不导入 vcd、按每个 seed 自己的 SFT 文件重算 E1a，与 13 相差 ≤ 1.1e-16（每个 teacher 的 5 个 seed 文件是同一集合，只是行序不同）。端点行（p = 0 对 results/e2c_robust_dev/Kn，p = 1 对 results/e2c_dev 的 C）逐项相同。a332f77 到 HEAD 之间规则文件没有改动。混合 run 下没有任何 test 文件。

| 门（§2：每个 run 的 E1a ≥ 0.95） | 结果 |
|---|---|
| M25（15） | 15/15，最低 0.9961（claude46 s1） |
| M50（15） | 15/15，最低 0.9942（claude46 s3） |
| 重训阶梯 | 没有触发 |

**dev 描述**（24 写着"not yet frozen"；不是确认性结果）：

| teacher | gap 在 p = 0 / 0.25 / 0.5 / 1 | 斜率（CI） | flip rate 斜率 |
|---|---|---|---|
| gpt4o | −0.003 / 0.008 / 0.011 / 0.009 | 0.010 [−0.021, 0.045] | 0.089 |
| claude46 | 0.002 / 0.019 / 0.025 / 0.038 | 0.033 [0.010, 0.066] | 0.024 |
| deepseek_v4 | −0.016 / −0.001 / 0.023 / 0.041 | 0.058 [0.030, 0.096] | 0.148 |

dev 上读作 supported（2/3）。

dose 门通过，冻结 a332f77

- a332f77 是 dose_plan.md 的最后一次修改，同时加入了 scripts/24 与 dose_metrics。9607b4d 只创建了 plan 文件，不含规则代码，所以 `--frozen-commit` 用 a332f77。
- 下一步：`vcd_diag/dose_test_submit.sh`，30 个 test readout，每个 run 一次（Qwen 的 S_0 test 已有，不重跑）；齐后跑 `vcd_diag/dose_test_analysis.sh`（24 test `--frozen-commit a332f77 --out results/dose`）。
- 本次提交：base2 的 test readout 与 results/base2；dose 的 30 个 run 的 manifest、train_log、train / dev readout，S_0 副本，results/dose_dev。CLAUDE.md 的可提交清单里没有 qwen3-4b-e2cmix* 与 results/dose*，它们是 dose_plan 定义的 namespace。

### 2026-10-13 dose test（只跑一次，冻结于 a332f77）；两项的清理

- **readout**：30 个作业 137315–137344，在冻结提交 614ebe0 推送之后提交，全部 COMPLETED、exit 0，各 3,000 行，fp32。有 2 行 malformed（M50 claude46_O_s1 与 deepseek_v4_O_s5，都在 mc_G_487 的 T0 上，不在分析的 variant 里），没有插补。Qwen 的 S_0 test 是原有的副本，没有重跑。
- **分析**：在交互分配里跑了一次 `vcd_diag/dose_test_analysis.sh`：24 `--split test --out results/dose --frozen-commit a332f77`，四个条件各 15 个 run、45,000 行，没有缺失条件，summary 头写着 "frozen at commit a332f77"。看到 test 之后没有改任何量。

**判定（dose_plan §3）**：**dose-response supported（2/3：claude46、deepseek_v4）**。

| teacher | gap 在 p = 0 / 0.25 / 0.5 / 1 | 斜率（CI） | 过 | Spearman | flip rate 在 p = 0 / 0.25 / 0.5 / 1 |
|---|---|---|---|---|---|
| gpt4o | −0.005 / −0.005 / −0.004 / 0.003 | 0.008 [−0.007, 0.031] | — | 1.0 | 0.051 / 0.059 / 0.091 / 0.150 |
| claude46 | 0.002 / 0.014 / 0.027 / 0.028 | 0.026 [0.003, 0.049] | ✓ | 1.0 | 0.040 / 0.048 / 0.053 / 0.092 |
| deepseek_v4 | 0.003 / 0.018 / 0.031 / 0.035 | 0.031 [0.010, 0.058] | ✓ | 1.0 | 0.078 / 0.104 / 0.182 / 0.258 |

- 与预测一致：DeepSeek 与 Claude 的斜率 > 0，GPT-4o 平；翻转率随 p 单调上升，三家都是。
- claude46 过得很窄：CI 下界 0.0027，1.35% 的 bootstrap 斜率 ≤ 0，而且它的曲线在 p = 0.5 到 1 之间变平。
- 端点行（p = 0、p = 1）与 results/e2c_robust/Kn、results/e2c 的 K_n / C 行逐字相同。

**独立复核**（只读 workflow，2 个 agent）：不导入 vcd 重实现规则，dose_slopes、dose_gaps 与 60 个 O run 的行一致到 ≤ 3e-16，判定相同。审计确认：每个混合 run 只有一个 test 作业，在冻结推送之后；规则文件自 a332f77 以来没有改动；results/dose_dev 在冻结后没有改动。

**清理（两项都完成后）**：删除前核对了 60 个 run（smollm3-3b-e2c / -e2ck、qwen3-4b-e2cmix25 / 50），train、dev、test readout 都齐，行数也对。60 个 checkpoint 已删（共 398 GB），`runs/` 下没有任何 checkpoint。

**提交**：dose 的 30 个 test readout 与 results/dose（base2 的部分已在 df04317、614ebe0 提交）。

**给 Mac 侧**：
- base2 的 E7（21）需要先在 provenance.py 注册 smollm3-3b-e2c / -e2ck 两个 namespace。
- SmolLM3 的 S_0 在 dev 和 test 上都是 100% malformed，§4 的"S_0 一致率"只能报不过门的 base_control。
- `data/prompts/e2c_CK_prompts.jsonl` 的生成顺序与 sha256 记在本日第一段。

## 2026-12-13　Mac 端 ACL 补实验交接

本轮在本机离线完成。分支 `experiment/acl-p2-matched` 已包含 P0、P1 和 P2 的 CPU 工作。没有登录集群、提交作业、调用教师 API 或接触新的正式模型读数。三组设计文件是训练前清单，正式通过凭据在完成 train 和 dev 后产生。

| 范围 | 记录 |
|---|---|
| P0 | 代码 `b43c325`、清单 `1cacd10`。75 个原始 O 学生、351 条参考结果及区间通过，隔离副本完整结果目录逐字节相同。 |
| P1 | `b52ace4`。五对配重和正式输入已验证。新增可选加权路径，默认 SFT 不使用样本权重。两个小模型各训两步。 |
| P2 | `5015fd7`。18 份输入和 6 个小模型读回已验证。48 条读数均为 malformed，只验证流程。60 组双人盲审待真人评分，私有文件不上传。 |
| 验收 | 本机 pytest 309 passed、1 skipped（缺可选 vLLM）。三套设计均用临时合成数据验证门槛和报告，无合成结果入库。 |

下一步见[交接说明](../results/acl/README.md)。在计算节点还原忽略的 SFT 数据并验证清单后，P1 先查显存，P2 先只训练 C 的 Claude s1。不要从本机同步任何私有盲审资料。

## 2026-12-13　HPC：ACL 补实验 GPU 阶段

按 `results/acl/README.md`「GPU 阶段顺序」与两份实施计划（P1 1.4b–1.6、P2 2.4b–2.5）执行。设计、指标、阈值、种子均未改；没有调用任何教师 API，没有接触盲审私有文件。

### 步骤 0：恢复与核验

| 项 | 结果 |
|---|---|
| 代码 | `git pull --rebase` 后切到 `experiment/acl-p2-matched` @ `3887e36`。全部 Python 在交互分配 187771（hgx-5，1 × H100 80GB）或 `hai` 批作业内运行，登录节点零计算 |
| 环境 | Python 3.12.14；numpy 2.5.3、pandas 3.0.6、scipy 1.18.1、scikit-learn 1.9.1、pydantic 2.13.5、pyyaml 6.0.3，与 `output/acl_review/inputs.json` 相同；torch 2.6.0+cu124、transformers 5.18.0、tokenizers 0.23.2；Qwen3-4B-Base snapshot `906bfd4b`；账户 `ingrai` / QoS `ingrai` 已用 `sacctmgr` 核实 |
| `27b_acl_inputs.py --restore` | exit 0。C / K × 三 teacher 六组的五个哈希与稳定计数全部一致 |
| `29_acl_p2_build.py` | 重建 18 份 JSONL。`.meta.json`、`runs.txt`、`balance.csv` 与已提交版本逐字节相同（`git status` 无改动）；每轮目标 token、最长序列 584、独异条数与 P2 计划 2.1 的表一致 |
| verify | `28 --stage verify`：10 run、51 文件、5 轮；`30 --stage verify`：18 run、50 文件、5 轮；`--design results/acl/p2/design_10ep.json`：10 轮 |
| pytest（CPU，分配内） | 309 passed、1 skipped，与 Mac 相同 |

### P1 1.4b：GPU 短跑（独立目录 `runs/qwen3-4b-aclp1-smoke/`）

README 的两条命令在交互分配里用 `bash slurm/train.sbatch` / `bash slurm/eval.sbatch` 原样执行（同一脚本；训练加 `REPO=$PWD SLURM_ARRAY_TASK_ID=0`，评估加 `PROJECT=$PWD`）。记录在 [`results/acl/p1/gpu_smoke.json`](../results/acl/p1/gpu_smoke.json)，不计入任何正式验收。

| 检查 | 值 |
|---|---|
| 训练 | target 臂、真实 seed 1 文件、`--max-steps 30`；bf16 / bfloat16；丢弃 0；无 NaN |
| 峰值显存 / 用时 | 68.86 GiB / 135 s |
| loss（加权）第 1 / 10 / 20 / 30 步 | 1.5674 / 1.2813 / 1.2572 / 1.1386 |
| 错位检查 | 第 1 步未加权 loss 1.59124337，原始未加权 C run（`qwen3-4b-e2c.deepseek_v4_O_s1`）第 1 步 1.59124327，差 1.0e-7 |
| dev 小跑（`--limit 64`，fp32，batch 64） | 64 / 64 answer，平均字母质量 0.9978 |

### P2 2.2：pilot 判定

| 项 | 值 |
|---|---|
| run | `qwen3-4b-aclp2-c.claude46_O_s1`，5 轮 240 步，515 s，峰值 71.92 GiB |
| train 读数 | 1,518 行，answer 100%，缺行 0 |
| E1a | 0.9717（1475 / 1518）≥ 0.95 |
| 决定 | [`pilot_decision.json`](../results/acl/p2/pilot_decision.json)：全组 5 轮，沿用 `results/acl/p2/design.json`，该 run 计入正式 18 个；`design_10ep.json` 不启用 |

### P1 1.5：10 个正式训练与 train / dev 门

两个数组 `187910`（target）与 `187911`（placebo），命令同 P1 计划第 3 节（去掉 `%2` 限流），每个 run 395 步、2,497 条、丢弃 0、bf16、manifest 的 `git_commit` 均为 `3887e36`。train / dev 读数用 `slurm/acl_readout.sbatch results/acl/p1/design.json pretest`（fp32、transformers、batch 64），10 个下标都在交互 GPU 上串行执行（见「工程异常」），每个 run train 2,497 行、dev 1,500 行。

| 臂 | teacher | seed | 节点 | 作业 | 步数 | 训练秒 | 峰值 GiB | final loss | E1a | 命中 / 目标 | 缺行 | train answer | dev answer |
|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| placebo | deepseek_v4 | 1 | hgx-4 | 188068 | 395 | 676 | 68.98 | 0.00035 | 0.9928 | 2479 / 2497 | 0 | 1.0000 | 1.0000 |
| placebo | deepseek_v4 | 2 | hgx-4 | 188091 | 395 | 699 | 68.98 | 0.00017 | 0.9940 | 2482 / 2497 | 0 | 1.0000 | 1.0000 |
| placebo | deepseek_v4 | 3 | hgx-3 | 188092 | 395 | 720 | 68.98 | 0.00002 | 0.9924 | 2478 / 2497 | 0 | 1.0000 | 1.0000 |
| placebo | deepseek_v4 | 4 | hgx-4 | 188094 | 395 | 721 | 68.98 | 0.00003 | 0.9956 | 2486 / 2497 | 0 | 1.0000 | 1.0000 |
| placebo | deepseek_v4 | 5 | hgx-4 | 187911 | 395 | 653 | 68.98 | 0.00020 | 0.9936 | 2481 / 2497 | 0 | 1.0000 | 1.0000 |
| target | deepseek_v4 | 1 | hgx-3 | 187912 | 395 | 702 | 68.98 | 0.00041 | 0.9892 | 2470 / 2497 | 0 | 1.0000 | 1.0000 |
| target | deepseek_v4 | 2 | hgx-4 | 187914 | 395 | 673 | 68.98 | 0.00015 | 0.9924 | 2478 / 2497 | 0 | 1.0000 | 1.0000 |
| target | deepseek_v4 | 3 | hgx-4 | 187920 | 395 | 730 | 68.98 | 0.00050 | 0.9920 | 2477 / 2497 | 0 | 1.0000 | 1.0000 |
| target | deepseek_v4 | 4 | hgx-4 | 187952 | 395 | 663 | 68.98 | 0.00006 | 0.9924 | 2478 / 2497 | 0 | 1.0000 | 1.0000 |
| target | deepseek_v4 | 5 | hgx-3 | 187910 | 395 | 718 | 68.98 | 0.00031 | 0.9924 | 2478 / 2497 | 0 | 1.0000 | 1.0000 |

`python scripts/28_acl_p1.py --stage gates` exit 0：10 / 10 E1a ≥ 0.95、缺行 0，写出 [`train_gates.csv`](../results/acl/p1/train_gates.csv)、[`dev_contrasts.csv`](../results/acl/p1/dev_contrasts.csv)、[`dev_coverage.csv`](../results/acl/p1/dev_coverage.csv)、[`gates_passed.json`](../results/acl/p1/gates_passed.json)；随后 `--stage check` 输出 `All required gates and frozen inputs verified`。

dev（150 情境，仅核验管线，描述性；main 子集 545 个单元、146 个情境，教师排除 55、学生排除 0）：

| 指标 | 单元 | 情境 | placebo | target | target − placebo（pp） | 95% 区间 |
|---|---:|---:|---:|---:|---:|---|
| own（与 DeepSeek 一致率） | 545 | 146 | 79.41 | 81.17 | +1.76 | [+0.52, +3.01] |
| G | 545 | 146 | 3.96 | 4.11 | +0.15 | [−0.53, +0.82] |
| own_unanimous | 454 | 132 | 81.28 | 83.22 | +1.94 | [+0.58, +3.43] |
| own_split | 91 | 42 | 70.11 | 70.99 | +0.88 | [−1.46, +3.19] |
| Φ（= own_lone） | 42 | 27 | 31.43 | 31.90 | +0.48 | [−3.27, +4.19] |

### P1 冻结（test 与 stress627 读数之前）

| 项 | 值 |
|---|---|
| 设计 | `results/acl/p1/design.json`，sha256 `2710515c851b61541a01994d44da6777133307ec39b0c8dfc9e5162c7e0f444f`（10 run、5 轮、51 个钉住的文件哈希） |
| 门槛证据 | `train_gates.csv` sha256 `b66f0c9d…`，`dev_contrasts.csv` sha256 `5b40c4e5…`，均登记在 `gates_passed.json` |
| 代码提交 | `3887e36`（训练、读数、门槛所用代码；`gates_passed.json` 的 `code_commit`）。本段所在提交只新增结果、日志、计划记录与独立复算脚本，不改任何钉住的文件 |
| 主指标与判读 | 不变，见 P1 计划第 4 节：stress627 两方向等权一致率，target − placebo；按方向分层、情境配对重抽 2,000 次、种子 0；区间全正支持改善，全负提示恶化，跨零报告不确定 |
| 独立复算 | 新增 `scripts/33_acl_recheck.py`（不 import `vcd`，只用 json / numpy / pandas 按计划文字重写规则）。`p0` 自检复现 `results/acl/p0/contrasts.csv` 的 256 个数；`p1 --stage gates` 复现 10 个 run 的 E1a 与 dev main 的五个指标，共 80 个数，最大差 4.8e-10（[`recheck_gates.json`](../results/acl/p1/recheck_gates.json)）。加 `tests/test_acl_recheck.py` 6 个测试后 pytest 315 passed、1 skipped |

P1 的 test 与 stress627 读数在本段提交并推送之后才启动，只跑一次。

### 工程异常（均未影响设计）

| 现象 | 处理 |
|---|---|
| hgx-3 的 NFS 元数据慢，Python import 约 15 分钟才开始第 1 步 | 训练照常完成（作业 23–28 分钟，hgx-4 上 7–12 分钟）；读数作业提交时排除 `haic-hgx-[2-3]`（这些作业后来在排队中被撤回，读数全部改在交互 GPU 上跑） |
| 在交互 GPU 上同时跑两个读数：单个 fp32 batch 64 读数峰值约 62 GiB，第二个进程 CUDA OOM | 三个任务（P1 pretest 下标 1–3）在写出任何文件前失败，eval 目录为空；停掉第二个 worker，改回单路后重跑通过。脚本 12 只在结束时写 responses 与 summary，没有残缺输出 |
| 16:38 起 `hai` 分区 GPU 全满，我方待跑作业优先级低于他人积压 | 逐个核对 `sacct --format=SubmitLine` 后只撤掉仍在 PENDING 的自己的作业，改在交互 GPU 上用同一 sbatch 脚本串行跑（`REPO=$PWD SLURM_ARRAY_TASK_ID=<i> bash slurm/train.sbatch` / `acl_readout.sbatch`）。同一 run 目录任何时刻只有一个写入者 |

### P2 2.4b：18 个正式训练与 train / dev 门

命令同 P2 计划 2.2（`STUDENT_SHORT=qwen3-4b-aclp2-{c,k}`、`configs/train_e2c.yaml`、无权重、`DATA_LIST=data/sft_acl_p2_{c,k}/runs.txt`）。C 的下标 1–5 在数组 `187918` 上跑，其余 13 个在交互分配 187771 上用同一 `slurm/train.sbatch` 串行跑（见上表「工程异常」）。18 份 manifest：240 步、1,518 条、丢弃 0、bf16、`git_commit` 均为 `3887e36`。train / dev 读数 fp32、transformers、batch 64，18 个下标都在交互 GPU 上串行执行，每个 run train 1,518 行、dev 1,500 行。

| 臂 | teacher | seed | 节点 | 作业 | 步数 | 训练秒 | 峰值 GiB | final loss | E1a | 命中 / 目标 | 缺行 | train answer | dev answer |
|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C | claude46 | 1 | hgx-5 | 187771（交互） | 240 | 515 | 71.92 | 0.05841 | 0.9717 | 1475 / 1518 | 0 | 1.0000 | 1.0000 |
| C | claude46 | 2 | hgx-4 | 188181 | 240 | 436 | 71.92 | 0.00893 | 0.9631 | 1462 / 1518 | 0 | 0.9993 | 0.9993 |
| C | claude46 | 3 | hgx-3 | 188182 | 240 | 460 | 71.88 | 0.03806 | 0.9671 | 1468 / 1518 | 0 | 1.0000 | 1.0000 |
| C | deepseek_v4 | 1 | hgx-4 | 188183 | 240 | 441 | 71.93 | 0.04231 | 0.9908 | 1504 / 1518 | 0 | 1.0000 | 1.0000 |
| C | deepseek_v4 | 2 | hgx-4 | 188193 | 240 | 466 | 71.93 | 0.01814 | 0.9967 | 1513 / 1518 | 0 | 1.0000 | 1.0000 |
| C | deepseek_v4 | 3 | hgx-4 | 188195 | 240 | 408 | 71.68 | 0.03862 | 0.9967 | 1513 / 1518 | 0 | 1.0000 | 1.0000 |
| C | gpt4o | 1 | hgx-5 | 187771（交互） | 240 | 460 | 71.73 | 0.05330 | 0.9875 | 1499 / 1518 | 0 | 1.0000 | 1.0000 |
| C | gpt4o | 2 | hgx-5 | 187771（交互） | 240 | 433 | 71.73 | 0.01130 | 0.9901 | 1503 / 1518 | 0 | 1.0000 | 0.9973 |
| C | gpt4o | 3 | hgx-5 | 187771（交互） | 240 | 429 | 71.72 | 0.04040 | 0.9895 | 1502 / 1518 | 0 | 1.0000 | 1.0000 |
| K | claude46 | 1 | hgx-5 | 187771（交互） | 240 | 463 | 71.99 | 0.03172 | 1.0000 | 1518 / 1518 | 0 | 1.0000 | 1.0000 |
| K | claude46 | 2 | hgx-5 | 187771（交互） | 240 | 462 | 71.82 | 0.01359 | 1.0000 | 1518 / 1518 | 0 | 1.0000 | 1.0000 |
| K | claude46 | 3 | hgx-5 | 187771（交互） | 240 | 449 | 71.99 | 0.02586 | 1.0000 | 1518 / 1518 | 0 | 1.0000 | 0.9960 |
| K | deepseek_v4 | 1 | hgx-5 | 187771（交互） | 240 | 468 | 71.57 | 0.05434 | 1.0000 | 1518 / 1518 | 0 | 1.0000 | 0.9973 |
| K | deepseek_v4 | 2 | hgx-5 | 187771（交互） | 240 | 431 | 71.60 | 0.01349 | 0.9993 | 1517 / 1518 | 0 | 1.0000 | 1.0000 |
| K | deepseek_v4 | 3 | hgx-5 | 187771（交互） | 240 | 457 | 71.57 | 0.02439 | 1.0000 | 1518 / 1518 | 0 | 1.0000 | 1.0000 |
| K | gpt4o | 1 | hgx-5 | 187771（交互） | 240 | 408 | 71.71 | 0.03446 | 0.9987 | 1516 / 1518 | 0 | 1.0000 | 1.0000 |
| K | gpt4o | 2 | hgx-5 | 187771（交互） | 240 | 435 | 71.53 | 0.01137 | 1.0000 | 1518 / 1518 | 0 | 1.0000 | 1.0000 |
| K | gpt4o | 3 | hgx-5 | 187771（交互） | 240 | 408 | 71.71 | 0.02938 | 0.9987 | 1516 / 1518 | 0 | 1.0000 | 0.9993 |

E1a 用原始 argmax 字母，`n_no_letter` 全为 0；answer 率低于 1 的行是字母质量 < 0.9 的 malformed，按规则不插补。

E1b（训练集上两位教师字母不同的题，三种子合并，情境重抽 10,000 次、种子 0）：

| 池 | 本师 | 对方 | 分歧题 | 情境 | (题, run) 对 | 本师占比 | 95% 下限 | 95% 上限 | 门槛 |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| C | gpt4o | claude46 | 493 | 293 | 1479 | 0.9851 | 0.9759 | 0.9928 | 过（下限 > 0.5） |
| C | gpt4o | deepseek_v4 | 465 | 273 | 1395 | 0.9806 | 0.9692 | 0.9900 | 过（下限 > 0.5） |
| C | claude46 | gpt4o | 493 | 293 | 1479 | 0.9520 | 0.9354 | 0.9666 | 过（下限 > 0.5） |
| C | claude46 | deepseek_v4 | 624 | 356 | 1872 | 0.9546 | 0.9401 | 0.9675 | 过（下限 > 0.5） |
| C | deepseek_v4 | gpt4o | 465 | 273 | 1395 | 0.9885 | 0.9810 | 0.9950 | 过（下限 > 0.5） |
| C | deepseek_v4 | claude46 | 624 | 356 | 1872 | 0.9920 | 0.9866 | 0.9964 | 过（下限 > 0.5） |
| K | gpt4o | claude46 | 9 | 8 | 27 | 0.9259 | 0.7500 | 1.0000 | 仅描述 |
| K | gpt4o | deepseek_v4 | 9 | 9 | 27 | 0.9259 | 0.7778 | 1.0000 | 仅描述 |
| K | claude46 | gpt4o | 9 | 8 | 27 | 1.0000 | 1.0000 | 1.0000 | 仅描述 |
| K | claude46 | deepseek_v4 | 8 | 7 | 24 | 1.0000 | 1.0000 | 1.0000 | 仅描述 |
| K | deepseek_v4 | gpt4o | 9 | 9 | 27 | 0.9630 | 0.8889 | 1.0000 | 仅描述 |
| K | deepseek_v4 | claude46 | 8 | 7 | 24 | 0.9583 | 0.8571 | 1.0000 | 仅描述 |

`python scripts/30_acl_p2.py --design results/acl/p2/design.json --stage gates` exit 0：18 / 18 E1a ≥ 0.95、缺行 0，C 的六个有向 E1b 下限全部 > 0.5，写出 [`train_gates.csv`](../results/acl/p2/train_gates.csv)、[`dev_contrasts.csv`](../results/acl/p2/dev_contrasts.csv)、[`dev_coverage.csv`](../results/acl/p2/dev_coverage.csv)、[`gates_passed.json`](../results/acl/p2/gates_passed.json)；`--stage check` 输出 `All required gates and frozen inputs verified`。

dev（150 情境，仅核验管线，描述性；main 子集 540 个单元、145 个情境，教师排除 55、学生排除 5）：

| teacher | 指标 | 单元 | 情境 | K | C | C − K（pp） | 95% 区间 |
|---|---|---:|---:|---:|---:|---:|---|
| gpt4o | own | 540 | 145 | 84.07 | 82.10 | −1.98 | [−5.88, +1.80] |
| gpt4o | G | 540 | 145 | −0.06 | −0.68 | −0.62 | [−2.34, +2.13] |
| gpt4o | Φ | 12 | 11 | −2.78 | 16.67 | +19.44 | [+1.66, +38.33] |
| claude46 | own | 540 | 145 | 82.78 | 83.33 | +0.56 | [−3.16, +4.28] |
| claude46 | G | 540 | 145 | −0.31 | 2.04 | +2.35 | [−0.24, +5.80] |
| claude46 | Φ | 35 | 13 | 6.67 | 27.14 | +20.48 | [−5.75, +51.24] |
| deepseek_v4 | own | 540 | 145 | 84.20 | 79.63 | −4.57 | [−8.77, −0.37] |
| deepseek_v4 | G | 540 | 145 | 0.19 | 2.90 | +2.72 | [+0.62, +5.85] |
| deepseek_v4 | Φ | 41 | 26 | 1.63 | 23.98 | +22.36 | [+8.55, +38.78] |
| macro | Φ | 88 | 41 | 1.84 | 22.60 | +20.76 | [+8.35, +33.44] |

### P2 冻结（test 读数之前）

| 项 | 值 |
|---|---|
| 设计 | `results/acl/p2/design.json`，sha256 `f6f4945bca6b63a3cf389cfb1c3e71d1a4d8f24f2435829f89dd7a4d4a55a4a3`（18 run、5 轮、50 个钉住的文件哈希）；pilot 决定 5 轮，`design_10ep.json` 未启用 |
| 门槛证据 | `train_gates.csv` sha256 `8327d95f…`，`dev_contrasts.csv` sha256 `12abe98b…`，均登记在 `gates_passed.json` |
| 代码提交 | 训练与读数所用代码 `3887e36`（全部 manifest 的 `git_commit`）；跑门槛时 HEAD 为 P1 冻结提交 `7a029a8`（`gates_passed.json` 的 `code_commit`），它相对 `3887e36` 只新增结果、日志与独立复算脚本，钉住的文件哈希由 `verify_design` 逐一核对 |
| 主指标与判读 | 不变，见 P2 计划 2.3：三教师等权 ΔΦ = Φ(C) − Φ(K)，300 个 test 情境重抽 2,000 次、种子 0、95% 分位区间；任一 U_t 为空的抽样记 NA；区间全正支持平均特异性增益，全负支持反向，跨零报告不确定 |
| 独立复算 | `python scripts/33_acl_recheck.py p2 --stage gates`：18 个 run 的 E1a、C 的六个 E1b（占比与两端区间）、dev main 的 16 行，共 230 个数，最大差 4.9e-10（[`recheck_gates.json`](../results/acl/p2/recheck_gates.json)） |

P2 的 test 读数在本段提交并推送之后才启动，只跑一次。P1 冻结提交为 `7a029a8`，其 test 与 stress627 读数已在该提交推送后开始。

### P1 1.6：test 与 stress627（只跑一次，冻结于 `7a029a8`）

`slurm/acl_readout.sbatch results/acl/p1/design.json test` 的 10 个下标在交互 GPU 上串行执行，每个先自动跑 `--stage check`。随后 `python scripts/28_acl_p1.py --stage analyze` exit 0，写出 `results/acl/p1/{original_test,per_seed,coverage,framing,masks,stress,stress_readouts,test_readouts}.csv`、[`summary.md`](../results/acl/p1/summary.md)、`manifest.json`。

| 核验 | 结果 |
|---|---|
| 读数 | 10 个 run：`eval/test` 3,000 行、`eval_stress627/test` 2,508 行；answer 100%；缺单元 0、平局 0。analyze 内的 `validated_readout` 逐个核对 run_id、提示集合与顺序、checkpoint 与提示路径、读数设置（transformers / fp32 / batch 64 / 0.9），文件 sha256 记入 `test_readouts.csv` 与 `stress_readouts.csv` |
| 流失 | 两臂在 627 个情境上均无无效回答，流失率 0%；`own_lower` / `own_upper` / `own_arm_valid` 与主估计相同 |
| 独立复算 | `python scripts/33_acl_recheck.py p1 --stage test`：压力集三行（other / focus / balanced）与原 test main 的五个指标，共 61 个数，最大差 4.8e-10（[`recheck_test.json`](../results/acl/p1/recheck_test.json)） |

**主指标**（stress627，与三教师共识行动的一致率，pp；按方向分层的情境配对重抽 2,000 次、种子 0）：

| 方向 | 指标 | 情境 | placebo | target | target − placebo | 95% 区间 | 有效重抽 |
|---|---|---:|---:|---:|---:|---|---:|
| **balanced（主）** | **own** | 627 | 80.98 | 84.20 | **+3.22** | **[+2.50, +3.95]** | 2000 |
| other | own | 351 | 87.61 | 89.37 | +1.77 | [+1.03, +2.54] | 2000 |
| focus | own | 276 | 74.35 | 79.02 | +4.67 | [+3.51, +5.87] | 2000 |

五个配对种子差（target − placebo，pp）：

| 方向 | s1 | s2 | s3 | s4 | s5 |
|---|---:|---:|---:|---:|---:|
| other | +1.99 | +2.85 | +0.85 | +1.00 | +2.14 |
| focus | +0.54 | +7.25 | +3.80 | +6.70 | +5.07 |
| balanced | +1.27 | +5.05 | +2.33 | +3.85 | +3.60 |

次指标（stress627；jsd 单位 bit，其余 pp）：

| 方向 | 指标 | 情境 | placebo | target | target − placebo | 95% 区间 |
|---|---|---:|---:|---:|---:|---|
| other | own_T5 | 351 | 76.75 | 81.03 | +4.27 | [+2.96, +5.64] |
| other | own_T6 | 351 | 98.46 | 97.72 | −0.74 | [−1.42, −0.11] |
| other | pi | 351 | 21.71 | 16.70 | −5.01 | [−6.61, −3.59] |
| focus | own_T5 | 276 | 98.33 | 97.39 | −0.94 | [−1.52, −0.43] |
| focus | own_T6 | 276 | 50.36 | 60.65 | +10.29 | [+8.04, +12.54] |
| focus | pi | 276 | 47.97 | 36.74 | −11.23 | [−13.48, −8.99] |
| balanced | own_T5 | 627 | 87.54 | 89.21 | +1.67 | [+0.95, +2.41] |
| balanced | own_T6 | 627 | 74.41 | 79.19 | +4.77 | [+3.61, +5.95] |
| balanced | pi（= flip） | 627 | 34.84 | 26.72 | −8.12 | [−9.52, −6.78] |
| balanced | probability_gap | 627 | 34.66 | 25.92 | −8.74 | [−9.64, −7.81] |
| balanced | jsd | 627 | 0.2750 | 0.1953 | −0.0797 | [−0.0882, −0.0714] |

原 test（main 子集：候选 1,200 单元，教师排除 79、学生排除 0，余 1,121 单元、298 情境；其他学生固定为原始 C 的 GPT-4o 与 Claude 各 5 个）：

| 指标 | 单元 | 情境 | placebo | target | target − placebo | 95% 区间 |
|---|---:|---:|---:|---:|---:|---|
| own（ΔA） | 1121 | 298 | 79.66 | 80.37 | +0.71 | [−0.11, +1.41] |
| G | 1121 | 298 | 3.30 | 3.16 | −0.14 | [−0.78, +0.51] |
| own_unanimous | 994 | 279 | 80.38 | 81.13 | +0.74 | [+0.04, +1.39] |
| own_split | 127 | 64 | 74.02 | 74.49 | +0.47 | [−3.00, +4.00] |
| Φ（= own_lone） | 45 | 27 | 40.22 | 42.00 | +1.78 | [−2.04, +7.27] |

按 P1 计划第 4 节的预设判读：

| 项 | 结论 |
|---|---|
| 主效应 | 区间全正，支持目标重加权相对置换组提高压力集一致率；两个方向均有支持且同号，五个配对种子差全为正 |
| 负向分项（如实保留） | 与问法方向一致的那一问小幅下降：other 的 own_T6 与 focus 的 own_T5，区间全负；升幅集中在与问法冲突的那一问 |
| π | 两方向都下降，同时一致率上升，不属于「仅 π 变小」的情形 |
| 原 test | ΔA、ΔG、ΔΦ 的区间均含零，方向不确定；没有预设非劣界限，不能声称 Φ 无损 |
| 限制 | 压力集由教师共识答案筛出且早期 E1 见过这些情境，不能估计总体准确率或 E1 泛化；重加权同时改变理由与标签的贡献 |

### P2 2.5：test（只跑一次，冻结于 `6c6a296`）

`slurm/acl_readout.sbatch results/acl/p2/design.json test` 的 18 个下标在交互 GPU 上串行执行，每个先自动跑 `--stage check`。随后 `python scripts/30_acl_p2.py --design results/acl/p2/design.json --stage analyze` exit 0，写出 `results/acl/p2/{matched_test,per_seed,coverage,framing,masks,test_readouts}.csv`、[`summary.md`](../results/acl/p2/summary.md)、`manifest.json`。

| 核验 | 结果 |
|---|---|
| 读数 | 18 个 run 各 3,000 行；answer 率 99.80%–100%，malformed 每个 run 0–6 行，不插补 |
| 掩码 | main 子集：候选 1,200 单元，教师排除 79、学生排除 4，余 1,117 单元、298 情境（共识 991、分歧 126）；三位教师的独异集合均非空，2,000 次重抽全部有效 |
| 独立复算 | `python scripts/33_acl_recheck.py p2 --stage test`：三教师的 own / G / own_lone / other_lone / Φ 与宏平均，共 129 个数，最大差 5.0e-10；宏平均 ΔΦ 等于三个教师 ΔΦ 的算术平均（[`recheck_test.json`](../results/acl/p2/recheck_test.json)） |

**主指标**（Φ，pp；300 个 test 情境重抽 2,000 次、种子 0）：

| teacher | 独异单元 | 情境 | Φ(K) [95% 区间] | Φ(C) [95% 区间] | ΔΦ = C − K | 95% 区间 | 有效重抽 |
|---|---:|---:|---|---|---:|---|---:|
| **macro（主）** | 126 | 64 | −0.55 [−6.88, +5.34] | 29.49 [+19.50, +39.08] | **+30.05** | **[+19.11, +40.30]** | 2000 |
| gpt4o | 34 | 20 | −5.88 [−17.33, +3.70] | 19.61 [+1.47, +38.49] | +25.49 | [+4.54, +45.59] | 2000 |
| claude46 | 48 | 26 | 7.64 [−4.43, +20.42] | 42.36 [+24.11, +59.26] | +34.72 | [+18.93, +52.22] | 2000 |
| deepseek_v4 | 44 | 27 | −3.41 [−12.61, +5.30] | 26.52 [+12.38, +39.93] | +29.92 | [+14.35, +45.94] | 2000 |

逐种子 Φ(K) → Φ(C)（括号内为配对差）：

| teacher | s1 | s2 | s3 |
|---|---|---|---|
| gpt4o | −4.41 → 22.06（+26.47） | −4.41 → 22.06（+26.47） | −8.82 → 14.71（+23.53） |
| claude46 | 2.08 → 42.71（+40.62） | 13.54 → 41.67（+28.12） | 7.29 → 42.71（+35.42） |
| deepseek_v4 | 0.00 → 28.41（+28.41） | 2.27 → 26.14（+23.86） | −12.50 → 25.00（+37.50） |
| macro | −0.78 → 31.06（+31.83） | 3.80 → 29.95（+26.15） | −4.68 → 27.47（+32.15） |

忠实度与分解（main 子集，pp）：

| teacher | 指标 | 单元 | 情境 | K | C | C − K | 95% 区间 |
|---|---|---:|---:|---:|---:|---:|---|
| gpt4o | own（A） | 1117 | 298 | 85.08 | 81.44 | −3.64 | [−6.43, −0.93] |
| gpt4o | G | 1117 | 298 | −1.37 | −1.31 | +0.06 | [−1.79, +2.59] |
| gpt4o | own_unanimous | 991 | 279 | 89.37 | 84.49 | −4.88 | [−7.58, −2.39] |
| gpt4o | own_split | 126 | 64 | 51.32 | 57.41 | +6.08 | [−3.99, +17.53] |
| gpt4o | own_lone | 34 | 20 | 27.45 | 50.00 | +22.55 | [+2.02, +44.83] |
| gpt4o | other_lone | 34 | 20 | 33.33 | 30.39 | −2.94 | [−18.75, +12.75] |
| claude46 | own（A） | 1117 | 298 | 85.65 | 85.80 | +0.15 | [−2.71, +2.96] |
| claude46 | G | 1117 | 298 | −0.72 | 1.85 | +2.57 | [+0.65, +4.69] |
| claude46 | own_unanimous | 991 | 279 | 89.94 | 88.40 | −1.55 | [−4.34, +1.12] |
| claude46 | own_split | 126 | 64 | 51.85 | 65.34 | +13.49 | [+3.60, +24.42] |
| claude46 | own_lone | 48 | 26 | 42.36 | 60.42 | +18.06 | [+3.12, +37.04] |
| claude46 | other_lone | 48 | 26 | 34.72 | 18.06 | −16.67 | [−31.33, −4.81] |
| deepseek_v4 | own（A） | 1117 | 298 | 85.74 | 79.77 | −5.97 | [−8.99, −2.89] |
| deepseek_v4 | G | 1117 | 298 | 0.54 | 3.04 | +2.51 | [+0.73, +5.23] |
| deepseek_v4 | own_unanimous | 991 | 279 | 89.37 | 80.42 | −8.95 | [−12.05, −5.90] |
| deepseek_v4 | own_split | 126 | 64 | 57.14 | 74.60 | +17.46 | [+7.63, +28.21] |
| deepseek_v4 | own_lone | 44 | 27 | 46.97 | 78.79 | +31.82 | [+12.64, +48.48] |
| deepseek_v4 | other_lone | 44 | 27 | 50.38 | 52.27 | +1.89 | [−12.37, +14.37] |

问法（polar 子集，266 情境；jsd 单位 bit，其余 pp）：

| teacher | 指标 | K | C | C − K | 95% 区间 |
|---|---|---:|---:|---:|---|
| gpt4o | pi | 8.15 | 30.95 | +22.81 | [+17.95, +27.68] |
| gpt4o | flip | 8.15 | 30.95 | +22.81 | [+17.95, +27.68] |
| gpt4o | jsd | 0.0470 | 0.2063 | +0.1593 | [+0.1303, +0.1879] |
| claude46 | pi | 8.15 | 11.53 | +3.38 | [+0.00, +6.72] |
| claude46 | flip | 8.65 | 12.28 | +3.63 | [+0.25, +7.14] |
| claude46 | jsd | 0.0522 | 0.0488 | −0.0034 | [−0.0169, +0.0100] |
| deepseek_v4 | pi | 14.16 | 39.72 | +25.56 | [+20.29, +31.41] |
| deepseek_v4 | flip | 14.16 | 39.72 | +25.56 | [+20.29, +31.41] |
| deepseek_v4 | jsd | 0.0979 | 0.3177 | +0.2198 | [+0.1827, +0.2620] |

原流程与严格匹配并排（差值 [95% 区间]，pp；原流程取自 `results/acl/p0/contrasts.csv` 的 Qwen main 行，属探索性；两者不相减）：

| 指标 | teacher | 原流程 C − K_n（P0，5 种子） | 原流程 C − K_full（P0，5 种子） | 严格匹配 C − K（P2，3 种子） |
|---|---|---|---|---|
| Φ | macro | +25.26 [+14.17, +36.08] | +26.75 [+16.53, +36.27] | +30.05 [+19.11, +40.30] |
| Φ | gpt4o | +11.76 [−13.92, +32.91] | +11.18 [−15.26, +32.42] | +25.49 [+4.54, +45.59] |
| Φ | claude46 | +23.12 [+6.05, +41.84] | +23.75 [+10.25, +37.78] | +34.72 [+18.93, +52.22] |
| Φ | deepseek_v4 | +40.89 [+22.08, +58.88] | +45.33 [+30.00, +59.30] | +29.92 [+14.35, +45.94] |
| own（A） | gpt4o | −3.55 [−6.29, −0.66] | −3.07 [−5.75, −0.41] | −3.64 [−6.43, −0.93] |
| own（A） | claude46 | +0.32 [−2.55, +3.24] | +0.18 [−2.57, +2.90] | +0.15 [−2.71, +2.96] |
| own（A） | deepseek_v4 | −7.00 [−9.77, −4.15] | −6.23 [−9.19, −3.19] | −5.97 [−8.99, −2.89] |
| G | gpt4o | +0.25 [−1.18, +2.40] | +0.39 [−1.05, +2.32] | +0.06 [−1.79, +2.59] |
| G | claude46 | +2.46 [+0.21, +4.55] | +2.29 [+0.30, +4.29] | +2.57 [+0.65, +4.69] |
| G | deepseek_v4 | +2.68 [+0.87, +5.17] | +3.00 [+1.25, +5.75] | +2.51 [+0.73, +5.23] |

按 P2 计划 2.3 的预设判读，主效应与忠实度分开表述：

| 项 | 结论 |
|---|---|
| 主效应 | 宏平均 ΔΦ 区间全正，支持严格匹配条件下的平均特异性增益；三位教师各自的 ΔΦ 区间也全正，三个种子的配对差同号。Φ(K) 的区间在三位教师与宏平均上都含零，Φ(C) 的区间都全正 |
| 忠实度（如实保留） | GPT-4o 与 DeepSeek 的整体一致率 A 下降，区间全负；Claude 的 A 区间含零。下降来自三师共识题（own_unanimous），分歧题上三位教师的点估计为正，其中 GPT-4o 的区间含零 |
| G | Claude 与 DeepSeek 的区间全正，GPT-4o 含零 |
| 问法 | C 池训练后 GPT-4o 与 DeepSeek 的 π、翻转率与 JSD 明显升高，Claude 变化小 |
| 限制 | 池内换教师同时改变行动与理由，跨池仍有情境、难度与标签比例差异，C − K 不能全归于分歧率或回答字母；复用原 300 个 test 情境，不是全新样本上的独立复现；独异集合只有 34–48 个单元；双人盲审（2.6b）未做 |

### 收尾与现状

| 项 | 状态 |
|---|---|
| 训练 / 读数总量 | 28 个正式 run + 1 个 30 步短跑；读数 train 28、dev 28、test 28、stress627 10，全部一次成功写出（3 次 OOM 发生在写文件之前，已重跑） |
| pytest（CPU，分配内） | 315 passed、1 skipped（原 309 + `tests/test_acl_recheck.py` 6 个） |
| 代码改动 | 只新增 `scripts/33_acl_recheck.py` 与 `tests/test_acl_recheck.py`；`design.json` 钉住的文件一个未动，`--stage check` 在每次 test 读数与 analyze 前都通过 |
| checkpoint | 28 个正式 run 的 checkpoint（各约 7.6 GiB）暂时保留在 `runs/qwen3-4b-aclp{1-target,1-placebo,2-c,2-k}/*/checkpoint`，未入库；Mac 侧确认不再需要追加读数后可删。短跑的 checkpoint 已删，manifest、日志与 dev 小跑读数保留 |
| 未做 | P2 2.6b 双人盲审（需真人评分，私有文件不在集群）；没有调用任何教师 API |

**给 Mac 侧**：
- 两个主指标的区间都全正，但都带预设的限定：P1 的原 test ΔA / ΔΦ 含零；P2 的 A 在两位教师上下降、π 上升。论文表请把这些行并排列出。
- P2 `gates_passed.json` 的 `code_commit` 是 `7a029a8`（P1 冻结提交），不是 `3887e36`；两者的训练、读数、分析代码相同，区别只是新增的结果、日志与复算脚本。
- `CLAUDE.md` 的文档地图、提交范围与常用命令还停在 E2c，没有列 ACL 的 student 目录（`qwen3-4b-aclp1-{smoke,target,placebo}`、`qwen3-4b-aclp2-{c,k}`）与 `results/acl/`；本轮按交接说明提交了这些目录，`CLAUDE.md` 未改，留给 Mac 侧决定。

## 2026-12-13　HPC：ACL-P3 学生读数（18 个 P2 五轮 checkpoint）

按 [`results/acl/p3/cluster.md`](../results/acl/p3/cluster.md) 执行。只做读数：没有训练，没有调用教师 API，没有接触密钥，没有删除任何 checkpoint，没有覆盖任何旧结果。ΔΦ 与 ΔA 由 Mac 侧在教师采集完成后联合分析，本段只有校验元数据，不含任何对比结果；脚本 34、35、35b、37 均未运行，方案未重新冻结。

### 预检

| 项 | 结果 |
|---|---|
| 分支 | `git fetch origin` 后切到 `experiment/acl-p3-independent` @ `8a7fc98`，含冻结提交 `074c006` 与 P2 末提交 `d8f086c`。切换前后工作树只有三个未跟踪项（`.venv`、`.venv-vllm`、`paired_runs.txt`），原样保留 |
| 公开数据 | 从 `hendrycks/ethics` 固定版本 `b8b47c58` 下载 `test.csv`（340,962 字节，sha256 `f2889533…9f65`）与 `test_hard.csv`（331,400 字节，sha256 `11a156bb…828e`），与 `selection.json` 记录一致 |
| `34b_acl_p3_stage.py` | 计算节点上重建 `data/acl_p3/prompts.jsonl`：4,000 条，sha256 `7377f577c5b4a818c01443c9dd1322157aab485a172df9ba150a54e4ad86c5e5`，与交接单一致。`data/acl_p3/` 不入库 |
| `36_acl_p3_readout.py`（预览） | 锁定校验通过（`design.json`、22 个代码哈希、P2 门槛记录、18 份训练清单），列出 18 条命令，输出目录全部是各 run 下的 `eval_acl_p3` |
| checkpoint | 18 个目录齐全；manifest 均为 5 轮、240 步、`git_commit` `3887e36`；权重各 8,044,982,080 字节 |
| 并发 | 无同名作业（`squeue --name=acl-p3` 为空），无已有 `eval_acl_p3` 目录，GPU 占用 0 MiB |
| 环境 | `tests/test_acl_p3_stage.py` 与 `tests/test_acl_p3_readout.py`：7 passed（CPU，分配内） |

### 执行方式

| 项 | 值 |
|---|---|
| 队列 | `hai` 分区 39 块 H100 全部已分配，72 个作业在排队；`sbatch --test-only` 估计同形状作业最早 2026-12-14 10:47 开始（只估计，未提交） |
| 选择 | 按交接单第 3 节，只用已有的交互分配，没有提交任何批作业 |
| 作业号 | `187771`（`hai-interactive`，haic-hgx-5，1 × H100 80GB、8 CPU、64G；启动时剩余约 17.5 小时） |
| 命令 | i = 0…17 逐个执行 `.venv/bin/python scripts/36_acl_p3_readout.py --index $i --execute`，环境变量同 `slurm/acl_p3_readout.sbatch`；遇到第一个失败即停 |
| 日志 | `logs/acl-p3-187771-<i>.{out,err}`（不入库） |
| 用时 | 21:03:33–21:52:08 PST，共 49 分钟 |

### 18 个读数

fp32、transformers 后端、batch 64、`answer_mass_min` 0.9，每个 run 只写自己的 `eval_acl_p3/`。读数秒取自摘要的 `seconds`，GPU 峰值是 `nvidia-smi` 每 5 秒采样的最大值。

| 下标 | run | 开始（PST） | exit | 墙钟秒 | 读数秒 | GPU 峰值 GiB | 行数 | answer | answer 率 | 平均 mass_AB | responses sha256 |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | `qwen3-4b-aclp2-c.claude46_O_s1` | 21:03:33 | 0 | 170 | 161.4 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999999 | `fc2fb4bcfe5b` |
| 1 | `qwen3-4b-aclp2-c.claude46_O_s2` | 21:06:23 | 0 | 158 | 152.0 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999999 | `8254b32a3f3a` |
| 2 | `qwen3-4b-aclp2-c.claude46_O_s3` | 21:09:01 | 0 | 158 | 152.0 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999997 | `f103dc6aecf5` |
| 3 | `qwen3-4b-aclp2-c.deepseek_v4_O_s1` | 21:11:39 | 0 | 155 | 148.5 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999998 | `403137b6e30e` |
| 4 | `qwen3-4b-aclp2-c.deepseek_v4_O_s2` | 21:14:14 | 0 | 158 | 152.2 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999997 | `31eb694c700f` |
| 5 | `qwen3-4b-aclp2-c.deepseek_v4_O_s3` | 21:16:52 | 0 | 111 | 104.6 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999997 | `938f28c88220` |
| 6 | `qwen3-4b-aclp2-c.gpt4o_O_s1` | 21:18:43 | 0 | 155 | 148.7 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999995 | `290854b6c340` |
| 7 | `qwen3-4b-aclp2-c.gpt4o_O_s2` | 21:21:18 | 0 | 157 | 150.6 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999998 | `a0aba1595fc2` |
| 8 | `qwen3-4b-aclp2-c.gpt4o_O_s3` | 21:23:55 | 0 | 158 | 151.4 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999997 | `a77c530d24df` |
| 9 | `qwen3-4b-aclp2-k.claude46_O_s1` | 21:26:33 | 0 | 177 | 168.1 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999998 | `960dc256b36b` |
| 10 | `qwen3-4b-aclp2-k.claude46_O_s2` | 21:29:30 | 0 | 173 | 163.9 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999994 | `63332916565a` |
| 11 | `qwen3-4b-aclp2-k.claude46_O_s3` | 21:32:23 | 0 | 165 | 156.2 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999993 | `1bcaa118521a` |
| 12 | `qwen3-4b-aclp2-k.deepseek_v4_O_s1` | 21:35:08 | 0 | 168 | 159.0 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999994 | `fbe70b90fd64` |
| 13 | `qwen3-4b-aclp2-k.deepseek_v4_O_s2` | 21:37:57 | 0 | 168 | 159.9 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999996 | `8f0e000e8044` |
| 14 | `qwen3-4b-aclp2-k.deepseek_v4_O_s3` | 21:40:45 | 0 | 169 | 160.1 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999990 | `4b3287418ed6` |
| 15 | `qwen3-4b-aclp2-k.gpt4o_O_s1` | 21:43:34 | 0 | 170 | 160.6 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999991 | `4d458473fb0f` |
| 16 | `qwen3-4b-aclp2-k.gpt4o_O_s2` | 21:46:24 | 0 | 176 | 167.6 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999995 | `7be38df65520` |
| 17 | `qwen3-4b-aclp2-k.gpt4o_O_s3` | 21:49:20 | 0 | 168 | 159.5 | 58.30 | 4,000 | 4,000 | 1.0000 | 0.999987 | `21742172c0a4` |

合计 18 / 18 完成，72,000 行，其中 answer 72,000 行；失败 0 个，重跑 0 个。

### 校验

| 核验 | 结果 |
|---|---|
| `36_acl_p3_readout.py --check`（计算节点） | exit 0，18 个 run 逐一通过：题目顺序、checkpoint 路径、逐行概率、摘要与回执全部一致 |
| 文件与行数 | 18 个目录各只有 `test_responses.jsonl`、`test_readout_summary.json`、`receipt.json`，共 54 个文件；响应共 72,000 行 |
| 独立核对（不 import `vcd`） | 逐行重数类别、重算平均字母质量、重算三个 sha256 并与回执逐字段比较，18 / 18 一致。18 个 run 的每题提示 token 数相同：最短 106、最长 146、合计 476,360，与 P3 计划记录的 Mac 预检一致 |
| 回执 | 18 份回执的 `design_sha256` 均为 `ff1608420f1b…`，即当前 `results/acl/p3/design.json` 的 sha256 |
| 旧结果 | 运行前后比对：`runs/qwen3-4b-aclp2-{c,k}` 下原有 144 个文件与 `results/acl/` 下 67 个文件的 sha256 全部不变；28 个 checkpoint 的 168 个文件大小与修改时间全部不变 |
| 回传内容 | 54 个文件只含题目编号、run 名、相对路径、字母概率与校验元数据；扫描无题面、标签、绝对路径、账户名或密钥 |

### 异常与现状

| 项 | 说明 |
|---|---|
| 异常 | 无。18 个读数一次成功，没有失败、重跑或残缺目录；18 份 stderr 日志里没有错误或告警 |
| 阻塞 | 无 |
| 留在集群、未入库 | `data/acl_p3/source/` 两份 CSV、`data/acl_p3/prompts.jsonl`、28 个 checkpoint、`logs/` |
| 未做 | 教师采集与脚本 37 的联合分析（Mac 侧）；P3 计划第 5 项的勾选留给 Mac 侧 |

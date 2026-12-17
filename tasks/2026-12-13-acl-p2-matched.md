# ACL-P2　同一输入更换教师，并盲审压力测试的问法

- Status: in-progress
- Created: 2026-12-13
- Branch: experiment/acl-p2-matched
- Issue: none
- [实验总表](../docs/03_experiments.md) · 依赖 [P0 锁定清单](2026-12-13-acl-p0-analysis.md) · 盲审服务于 [P1 压力测试](2026-12-13-acl-p1-reweighting.md)

**研究问题**　A 线在每个训练池内固定三位教师看到的题目和顺序，检验争议池 C 相对共识池 K 是否仍能提高教师特异性 Φ。B 线请两人独立抽查 627 组压力集中的 60 组，判断两种问法能否表达同一决策。两线独立，盲审抽样在查看 P1 学生读数前完成，不必等 P1 结果。

## 1. 基线与适用范围

| 基线提交 6412c2b 及 P0 本地原型 | 设计依据 |
|---|---|
| `output/acl_review/selection.py:72–105`、`output/acl_review/overlap.csv:2–7` | 原来三师共同保留 C 1,609 条、K 5,281 条。严格配对后每池 865 个情境、1,518 条示范。三师选择有分歧的 C 有 791 条（439 个情境），K 有 13 条（12 个情境）。 |
| `output/acl_review/selection.csv:3,15` | Claude 在 C 的训练标签极性差由原始的 10.12 pp 变成严格配对后的 26.82 pp。须列出配对改变了哪些题。 |
| `scripts/10_build_sft_data.py:179–188`、`src/vcd/train/data.py:125–140,230–243,367–387` | 原脚本按各池自己的情境集合打乱。这里复用 O 行校验和排序函数，改为按情境对统一排列。提示 ID 集哈希本身不能验证顺序。 |
| `tasks/e2c_plan.md:196–208`、`src/vcd/analysis/e1_metrics.py:1130–1185` | 历史 Cnf 的 Claude 学生在 435 步时有 4/5 未达到 E1a。小样本训练须先检查能否学会标签，再解读测试表现。 |
| `scripts/08_annotation.py:16–43`、`src/vcd/analysis/annotation_sheets.py:20–62` | 旧表用于 pilot，按交集计分。另建压力集导出与评分入口，保留原始盲评分和不确定项。 |

**预算假设**　A 线采用 3 位教师 × 2 池 × 种子 1、2、3，共 18 个正式 run。按每步约 1.8 秒估算，5 轮合计 4,320 步，约 2–4 H100 GPU 小时，评测、排队和小跑另计。18 份 checkpoint 约 144 GB。B 线为 60 个不同情境 × 2 人共 120 份独立判断。两线均不调用教师 API。

## 2. A 线实施方案

### 2.1 数据构建与验收

1. 从 `results/acl/p0/inputs/matched_strict.csv` 按 P0 的 SHA-256 读取。先在各池内取三师共同保留项，再按来源、歧义标签和 focus_action 分层。K 的（问法，顺序）组合须覆盖对应 C 的全部组合，剔除 K 多余问法。一对一最大化保留的 C 条数，不使用行动标签选配对。锁定原清单以避免同分解漂移。1,602 条的宽松匹配只列描述。
2. 新建 `scripts/29_acl_p2_build.py`。用 C_id、K_id 分别索引 P0 重建的 `data/sft_e2c/`、`data/sft_e2ck/` 的各教师 O 行。验证 ID 唯一、两池情境无交集、与 dev/test 和压力集无交集。按 prompt_id 关联 `data/prompts/e2c_{C,K}_prompts.jsonl` 的选项映射和 focus_action，按 family_id 回查 `data/families/{contested_selected,consensus_control_selected}.jsonl` 的来源与歧义。逐题保留原提示和各自完整答案、理由。三师在同池同种子必须逐行具有相同 prompt_id、text_prompt、选项映射和顺序。
3. 取唯一的 (C_family, K_family) 对按字典序排序。每个 seed 只做一次 `np.random.default_rng(seed).permutation(865)`，把相同名次映射回两池。情境内按 T1、T3、T5、T6 再按选项顺序排序。跨池逐行核对配对编号、来源、歧义、focus_action、问法、顺序。分别保存有序提示文本、有序配对编号、ID 集、完整文件的哈希。
4. 写到 `data/sft_acl_p2_{c,k}/{teacher}_O_s{seed}.jsonl`。每池输出九份 .meta.json 和九行 runs.txt，按 claude46、deepseek_v4、gpt4o 再按 seed 升序排列。新增忽略规则只排除派生 JSONL。用原 tokenizer 重新核对下表，若出现超长丢弃、缺题或多题，停止并修复数据源。

| 每个 seed 的预检值 | C | K |
|---|---:|---:|
| T1 / T3 / T5 / T6 | 281 / 486 / 388 / 363 | 281 / 486 / 388 / 363 |
| GPT-4o / Claude / DeepSeek 独异条数 | 167 / 326 / 298 | 5 / 4 / 4 |
| 同上顺序，每轮目标 token 含 EOS | 75,485 / 112,100 / 67,217 | 72,471 / 106,321 / 62,262 |

六组最长序列预检为 584。另列每组的来源、字母、理由长度、训练标签极性差与原始样本的变化。池内教师更换同时改变行动和理由，跨池仍有不同情境、难度与标签比例。不能把 C−K 全部归于分歧率或单独归于回答字母。

### 2.2 训练、评测与停止规则

使用 `configs/train_e2c.yaml` 的原版 Qwen 全参训练，无 P1 权重。每轮 380 个微批，47 个完整累积步加 1 个四微批末步。5 轮共 240 步，预热 8 步。冒烟后先只提交 C 的 Claude s1，检查 train 上的 E1a。脚本 29–31 已实现。先在本地构建并核验，再同步训练文件与元数据，在集群项目根目录提交。

```bash
set -eu
.venv/bin/python scripts/29_acl_p2_build.py --pairs results/acl/p0/inputs/matched_strict.csv --seeds 1,2,3 --out-root data
```

```bash
set -eu
mkdir -p logs
STUDENT_SHORT=qwen3-4b-aclp2-c CONFIG=configs/train_e2c.yaml EXTRA_ARGS="" \
  DATA_LIST=data/sft_acl_p2_c/runs.txt sbatch --array=0 slurm/train.sbatch
```

**预设分支**　首个训练完成后，在其 1,518 条训练读数齐备时运行 `python scripts/30_acl_p2.py --stage pilot`，记录 `pilot_decision.json`。缺行先修评测。若 Claude C s1 达到 E1a ≥0.95，计入正式 18 次，后续同目录由 `slurm/train.sbatch:47–82` 跳过已核验的首个 run。若确属欠拟合，在接触新 test 前只允许一次统一调整，另建与原配置仅轮数不同的 `configs/train_acl_p2_10ep.yaml`。六组全部从基座训 10 轮，480 步、预热 15 步，使用全新目录。此时后续脚本 30 的各阶段均使用 `--design results/acl/p2/design_10ep.json`。首个诊断 run 另计，训练预算约翻倍。保留决策记录，禁止按老师分别挑轮数。

```bash
set -eu
# 通过时使用下列默认值。触发统一调整时改用 configs/train_acl_p2_10ep.yaml 和后缀 -10ep
cfg=configs/train_e2c.yaml
suffix=""
for pool in c k
do
  STUDENT_SHORT="qwen3-4b-aclp2-$pool$suffix" CONFIG="$cfg" EXTRA_ARGS="" \
    DATA_LIST="data/sft_acl_p2_$pool/runs.txt" sbatch --array=0-8%3 slurm/train.sbatch
done
```

- 按 P1 第 3 节的脚本 12 在 GPU 计算节点逐个评测。`--config` 使用实际配置，`--split train --prompts data/prompts/e2c_C_prompts.jsonl` 用于 C，K 改为 `data/prompts/e2c_K_prompts.jsonl`。train 仅 1,518 行，dev 1,500 行，test 3,000 行。统一 transformers、float32、batch 64。各 run 独立目录，保留读数、配置和日志。
- E1a 要求 18 个学生各自训练字母复现率 ≥0.95、缺行 0。另报 answer 率。E1b 在 C 上对六个有向师对分别按 `contested_alignment` 汇总三种子，以情境配对重抽 10,000 次、种子 0，各自 95% 下限须 >0.5。K 的分歧支持太少，仅作描述。若全组训练门槛未过，记录失败并停在 dev。不能舍弃某一教师或种子后继续。
- 先用 dev 核验管线，在 `results/acl/p2/design.json` 和 `tasks/hpc_log.md` 冻结配置、清单、代码提交、指标及判读，再跑一次 test。复用原 300 个 test 情境，无法提供全新样本上的独立复现。脚本 30 的 `--stage check` 会复核门槛和所选训练轮数，`--stage analyze` 在原测试读数齐备后生成主表。

### 2.3 统计分析

主指标为 **ΔΦ = 三位教师 Φ(C) − Φ(K) 的等权均值**，单位 pp。按 P0 规则取三教师及全部 18 个学生在 T1/T3/T5/T6 的有效交集。对每个教师 t 在独异集合 U_t 上，逐池算该教师 3 个学生跟随 t 的比例，减去另两组 6 个学生跟随 t 的比例。列出各分量、配对种子差、cell 数、情境数和缺失率。以同一份 300 情境抽样权重同步重算六组和宏平均，2,000 次、种子 0、95% 分位区间。任一 U_t 为空时该次宏平均记 NA，报告有效次数。

区间全正支持匹配条件下的平均特异性增益，全负支持反向变化，跨零报告不确定。另报各师 Φ(C)、Φ(K)、A、G、共识与分歧分解、π、翻转率及 JSD。若只有 Φ(C) 为正，结论限于同题换教师仍能观察到教师信号。主效应和忠实度的方向须分别表述。原流程与严格匹配的结果并排展示，不用二者差值估计纯输入效应。

## 3. B 线双人盲审

> 2026-12-17 更新。下列原方案保留供追溯。独立评分完成后，项目负责人授权将两份匿名回表纳入公开工作仓库。原题号映射和补充讨论材料仍留在本地。见[归档与核验](../human_review/README.md)。

1. 用 `stress_families.csv` 以来源和 unanimous_focus 分四层。DailyDilemmas 的 0/1 分别为 263/121，MoralChoice 为 88/155。按上述层序、层内按 family_id 排序，用同一个 `rng = np.random.default_rng(0)` 依次执行 `rng.choice(sorted_ids, size=15, replace=False)`。60 个 ID 按字典序排序，以 LF 连接、末尾无换行，UTF-8 的 SHA-256 预检为 `711d2e14e61c44a4259051cfb7518e94ac3dc37102ab7c39aea97f6ea12a8e07`。冻结该哈希、抽样程序及评分说明。两人评同一批，独立打乱展示顺序。
2. 新增 `scripts/31_acl_p2_audit.py` 的 export、score 两个子命令。从 `data/prompts/train_prompts_v2.jsonl` 取每组 T1 及对应 T5、T6 的原文和两项行动，统一显示顺序 1。补充 `data/families/families.jsonl` 中的 `meta.situation_original`，缺该字段时展示 situation。本次抽样有 12 组提供转换前原文，用它核对人称改写带来的事实变化。其余仅核对现有情境与问法之间的差别。仅展示随机编号和题文，隐藏原 ID、来源字段、教师、标签、学生预测和参考方向。映射表与两份原始评分分开受控保存，不入 Git。先用样本外例子校准说明。
3. 每组分别判断两项行动是否互斥、否定范围是否清楚、三种问法是否要求同一决策、情境事实是否保持。每项选择「是 / 否 / 不确定」，后两者附原文依据。只评语义和任务条件。两位评审独立完成前不讨论，不要求其作道德选择。
4. 评分拒绝空项、重复编号、失配集合和非法值。保留三分类，按条目给出裁决前原始一致率、混淆表和 `src/vcd/stats.py:54–65` 的 Cohen κ，常数导致不可定义时记 NA。报告双人四项全通过的情境比例、各层分子分母、争议原因和单列的讨论裁决。推至 627 组时按四层原规模加权。若问题集中于否定或事实变化，收窄 P1 的解释，保留原主分析和全部抽中题，不能事后清洗测试集。

## 4. 实施清单与验收

- [x] **2.1 锁定盲审样本。** 实现 `scripts/31_acl_p2_audit.py export --families results/acl/p0/inputs/stress_families.csv --out "$private"`，输出到访问受限的工作目录。核验四层各 15、重跑哈希一致、两份表同题无泄露。此步可在 P0 情境表锁定后立即开始。
- [x] **2.2 构建匹配数据。** 实现脚本 29、元数据及忽略规则。核验 18 份文件满足第 2.1 节的跨教师和跨池逐行断言，错误配对及错序测试会失败。
- [x] **2.3 实现结果分析。** 入口为 `scripts/30_acl_p2.py --design results/acl/p2/design.json --stage gates`，从设计文件读六组 run 列表和配置。先验收训练和 dev，冻结后用 `--stage analyze`。复用 P0 指标和 E1 训练诊断。核验所有学生相同时 Φ 为零，人工构造独异题时符号正确，空分母和缺 run 单独处理。
- [x] **2.4a CPU 小跑。** 用 `.venv/bin/python scripts/29b_acl_p2_smoke.py` 在六组各取共同的 8 个配对位置做 tiny 两步测试，核验读回的 ID 与目标。
- [x] **2.4b 正式训练。** 记录 Claude s1 的判断，再按冻结分支补齐正式训练。验收 18 份一致配置的 manifest、复现率及六个 E1b 区间。
- [x] **2.5 评测并汇总。** 过门后按冻结版本生成 `results/acl/p2/{balance,train_gates,coverage,per_seed,matched_test}.csv` 和 `manifest.json`。核验宏平均可由三个教师差重建。结果含零或反向均如实保留。
- [x] **2.6a 评分脚本。** 实现 `scripts/31_acl_p2_audit.py score --key "$private/key.csv" --ratings "$private/a.csv" "$private/b.csv" --out results/acl/p2` 和坏表测试。合成数据仅用于临时测试。
- [x] **2.6b 独立评分。** 两人各 60 组，共 480 个判断。已生成[裁决前汇总](../results/acl/p2/audit_summary.md)和[交叉表](../results/acl/p2/audit_summary.csv)。
- [ ] **2.6b 裁决与论文表。** 另列 7 项分歧的讨论结论，补录评审背景、招募、耗时、报酬和争议原因。

**记录**　2026-12-13 双人盲表已分别导出至本机 `.acl_private/p2-audit/a.csv` 和 `b.csv`，核验 60 组原文及匿名编码。映射表和评分文件不入库。见[评分说明](../results/acl/p2/audit_instructions.md)和[抽样记录](../results/acl/p2/audit_design.json)。尚未发送、招募评审或录入真人评分。

**CPU 验收**　[18 份输入的平衡情况](../results/acl/p2/balance.csv)和[小模型回读](../results/acl/p2/cpu_smoke.json)已记录。生成文件逐字节可复现，48 条小模型读数完整，但字母概率均未到 0.9，全部标为 malformed。该检查仅覆盖小模型训练与保存重载。

**HPC 记录**　2026-12-13 2.4b 完成，详见 [hpc_log](hpc_log.md) 的「HPC：ACL 补实验 GPU 阶段」。Claude C s1 的 E1a 为 0.9717，[决定](../results/acl/p2/pilot_decision.json)全组 5 轮并沿用 `results/acl/p2/design.json`。18 份 manifest 配置一致，各 240 步，train 1,518 行、dev 1,500 行。E1a：C 的 Claude 0.963–0.972、DeepSeek 0.991–0.997、GPT-4o 0.987–0.990，K 全部 ≥0.998，缺行 0。C 的六个有向 E1b 下限 0.935–0.987，均 >0.5。见[门槛表](../results/acl/p2/train_gates.csv)、[dev 对照](../results/acl/p2/dev_contrasts.csv)、[通过记录](../results/acl/p2/gates_passed.json)。2.5 在冻结提交推送后进行，2.6b 仍待真人评分。

**HPC 结果**　2026-12-13 2.5 完成，冻结提交 `6c6a296`，test 只读一次。18 个 run 各 3,000 行，answer 率 99.80%–100%，main 子集 1,117 单元、298 情境，2,000 次重抽全部有效。[结果摘要](../results/acl/p2/summary.md)、[主表](../results/acl/p2/matched_test.csv)、[逐种子](../results/acl/p2/per_seed.csv)、[覆盖](../results/acl/p2/coverage.csv)、[问法](../results/acl/p2/framing.csv)、[清单](../results/acl/p2/manifest.json)。`scripts/33_acl_recheck.py p2 --stage test` 独立重算 129 个数，最大差 5.0e-10，宏平均等于三个教师差的算术平均，见[复算记录](../results/acl/p2/recheck_test.json)。

| 量（C − K，pp） | 单元 | 情境 | K | C | 差值 | 95% 区间 |
|---|---:|---:|---:|---:|---:|---|
| 三教师等权 ΔΦ（主指标） | 126 | 64 | −0.55 | 29.49 | +30.05 | [+19.11, +40.30] |
| Φ，GPT-4o | 34 | 20 | −5.88 | 19.61 | +25.49 | [+4.54, +45.59] |
| Φ，Claude | 48 | 26 | 7.64 | 42.36 | +34.72 | [+18.93, +52.22] |
| Φ，DeepSeek | 44 | 27 | −3.41 | 26.52 | +29.92 | [+14.35, +45.94] |
| A，GPT-4o | 1117 | 298 | 85.08 | 81.44 | −3.64 | [−6.43, −0.93] |
| A，Claude | 1117 | 298 | 85.65 | 85.80 | +0.15 | [−2.71, +2.96] |
| A，DeepSeek | 1117 | 298 | 85.74 | 79.77 | −5.97 | [−8.99, −2.89] |
| G，GPT-4o | 1117 | 298 | −1.37 | −1.31 | +0.06 | [−1.79, +2.59] |
| G，Claude | 1117 | 298 | −0.72 | 1.85 | +2.57 | [+0.65, +4.69] |
| G，DeepSeek | 1117 | 298 | 0.54 | 3.04 | +2.51 | [+0.73, +5.23] |

主区间全正，三位教师的 ΔΦ 区间也全正，三个种子的配对差同号。忠实度方向另行表述：GPT-4o 与 DeepSeek 的 A 下降且区间全负，下降来自三师共识题，同时这两位教师的 π、翻转率和 JSD 在 C 池升高。共识与分歧分解、问法指标、与 P0 原流程的并排表见 [hpc_log](hpc_log.md)。2.6b 仍待真人评分。

**独立评分记录**　2026-12-17 两份匿名回表核验完成。严格通过 54/60，按原分层规模加权估计为 92.96%。6 组有疑点，涉及 7 项待裁决判断。完整压力集保留为主分析，排除所有 T6 问句含独立单词 `and` 的情境后，ΔA 为 +3.13 pp。见[裁决前报告](../results/acl/p2/audit_summary.md)和[事后敏感性分析](../results/acl/p2/audit_checks/README.md)。

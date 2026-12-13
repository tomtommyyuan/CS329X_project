# ACL-P0　复算教师特异性、模仿忠实度与问法偏差

- Status: done
- Created: 2026-12-13
- Branch: experiment/acl-p0-analysis
- Issue: none
- [实验总表](../docs/03_experiments.md) · 下游 [P1 重加权](2026-12-13-acl-p1-reweighting.md) 和 [P2 输入匹配与盲审](2026-12-13-acl-p2-matched.md)

**交付目标**　从保存的读数重建论文主表，说明教师分歧题的收益如何被共识题的损失抵消。把训练标签的极性差分解为同一情境内的变化和单侧留样现象，给 P1、P2 一套可校验的输入。预算为本地 CPU、0 次训练、0 次教师 API 调用。

## 1. 现状与边界

| 入口（基线提交 6412c2b） | 已有能力与缺口 |
|---|---|
| `scripts/23_cell_decomposition.py:45–74` | 生成三教师判定和本师学生跟随率。Φ 另需计算其他两组学生对同一目标老师的跟随率。 |
| `src/vcd/analysis/e1_metrics.py:115–133,196–204`、`src/vcd/analysis/e2c_metrics.py:145–155` | 复用行动坐标、换序平均和配对抽样。历史 agreement 使用逐对分母，保留原表和判定。 |
| `output/acl_review/readouts.py:47–134` | 本地原型已覆盖 75 个 O 学生，输出 324 行读数和 27 行情境配对结果。仅差值含区间。 |
| `output/acl_review/selection.py:23–53,72–168`、`stress.py:19–63`（同目录） | 原型重建示范、严格配对、权重和压力集。原型只核对 ID 集，完整文件校验单独执行。 |

本阶段是对已查看的 300 个 test 情境的探索性复算。不能重新宣称预注册或独立验证。Qwen 在原 E2c 主判定中只有 DeepSeek 通过，C−K 归因判定有 2/3 通过（`tasks/e2c_plan.md:108,187`）。两项历史判定与本次共同分母结果分栏展示。K 表示完整共识池，K_n 按每位老师的 C 样本量与问法数抽取。C 还包括不确定、选项顺序敏感等筛选条件。全文将 C−K 解释为训练池变化的结果。

## 2. 复算范围与指标定义

1. 读取 `data/prompts/test_prompts_v2.jsonl`、`data/teacher_phase1/{teacher}_test_profile.jsonl` 及 `runs/{namespace}/{teacher}_O_s{1..5}/eval/test_responses.jsonl`。老师顺序固定为 gpt4o、claude46、deepseek_v4。Qwen 主比较用 `qwen3-4b-e2c` 减 `qwen3-4b-e2ckn`，补充完整 `qwen3-4b-e2ck`。SmolLM3 只比较 `smollm3-3b-e2c` 与 `smollm3-3b-e2ck`。
2. 每个情境 × 问法为一个 cell。用 `letter_to_action` 和 `focus_action` 映射至“选题干点名行动 X”。教师先按原 profile 规则在每个顺序内汇总，学生仅取 answer 且字母总质量 ≥0.9 的有效记录。两序都有概率才取均值，等于 0.5 排除。重复学生键、缺文件或错 run ID 属于数据错误，先修复再算。拒答和无效值计数，不插补。
3. 每个两组比较独立取三教师和全部 30 个学生的有效交集。主表用 T1/T3/T5/T6。敏感性另报 T1+T3、T5、T6、T0 和三教师各自两序均在 0.5 同一侧的严格子集。T0 与主表共用情境。给出每步排除数、cell 数、独立情境数和掩码哈希。
4. A 为学生与自己老师的选择一致率。每个 seed 先算 G = A − 与最接近的其他老师的一致率，再平均。Φ 在老师 t 独异的单元 U_t 上计算，为本师 5 人跟随 t 的平均率减其余 10 人跟随 t 的平均率。保留两个分量。另把 A 按全体一致与任意分歧拆分，检查按 cell 数加权能重建 A 和 ΔA。U_t 是任意分歧的子集。
5. 同情境 T5、T6 都有效时，π 取两序平均概率超过 0.5 的情境比例之差（T5 减 T6），概率均值差另列。同步报翻转率、师生一致率及同一学生两种问法的二元 JSD（两序平均概率，底数 2，见 `src/vcd/analysis/e1_metrics.py:68–70`）。两问三师均选 X、两问均选另一行动分开算 Δ(A_T6 − A_T5)。四问完整情境另算六对问法平均翻转率及 Δ[(A_T5 + A_T6 − A_T1 − A_T3)/2]。训练标签按过滤前有效回答、各问法保留项、两问都保留、仅保留其中一问分别计分子和分母。
6. 基于排序后的原 300 个情境，用 `bootstrap_weights(300, 2000, 0)` 做配对重抽。每次共享情境次数、按有效 cell 汇总，重选每个 seed 最强对手。取 2.5% 和 97.5% 分位数，空分母留 NA 并报告有效抽样次数。固定 seeds，另交逐 seed 结果。区间仅覆盖情境抽样，多个探索性比较不作为独立显著性检验。

## 3. 现在可执行的核验

在当前工作区根目录运行。原型和 127 项输入哈希已登记在 `output/acl_review/`。参考环境为 Python 3.12.4、NumPy 2.5.3、pandas 3.0.6、SciPy 1.18.1、scikit-learn 1.9.1。

```bash
set -eu
audit_dir="$(mktemp -d)"
.venv/bin/python output/acl_review/readouts.py --out "$audit_dir"
.venv/bin/python output/acl_review/selection.py --out "$audit_dir"
.venv/bin/python output/acl_review/stress.py --out "$audit_dir" --export-prompts "$audit_dir/stress627.jsonl"
for table in output/acl_review/*.csv
do
  cmp "$table" "$audit_dir/${table##*/}"
done
.venv/bin/python -m pytest -q tests/test_decomposition.py tests/test_e2c_metrics.py tests/test_train_e2c_config.py
```

| 固定数据上的回归检查 | 期望值，差值按 C 减对照，以百分点计 |
|---|---|
| Qwen C−K_n，`output/acl_review/readouts.csv:8–19` | 1,120 cells / 298 情境，993 一致、127 分歧。DeepSeek ΔA = −7.00000，ΔG = +2.67857，ΔΦ = +40.88889。Claude ΔA = +0.32143，ΔΦ = +23.12500。 |
| 严格子集与第二基座，`readouts.csv:37,230` | Qwen DeepSeek 独异剩 8 cells / 5 情境，1,986 次有效重抽。SmolLM3 C−完整 K 的 DeepSeek ΔA = −8.94643。 |
| 同情境对照，`paired_frames.csv:8–10` | Qwen DeepSeek 的四问交互 −7.49004（251 组）。两问都选 X 的 114 组差中差 −43.68421，另一方向 110 组 +18.54545。 |
| DeepSeek C，`selection.csv:4` | 过滤前 21.21212，过滤后 53.26898，配对 308 组为 13.96104。单侧保留 T5 选 X 为 293/305，T6 为 4/271。 |

## 4. 实施清单

- [x] **0.1 复核本地基线。** 核验上节命令、9 张 CSV 逐字节一致、压力集导出 2,508 行、13 项现有测试通过。
- [x] **0.2 登记参考实现。** 从本工作区单独纳入上节三个脚本及其 9 张参考 CSV，保留原目录以兼容 `parents[2]`，记录依赖和输入 SHA-256。核验在干净副本里不借助被忽略的 SFT、缓存或密钥能执行上节命令。
- [x] **0.3 封装共同指标。** 新增 `src/vcd/analysis/acl_metrics.py`、`tests/test_acl_metrics.py`，由显式 run 清单指定对照、教师、seed，返回每题判定、掩码、逐 seed 量和配对区间。核验手算例覆盖 X=y、反序、平局、缺序、最强对手改变、重复情境和零分母。支持 P1 固定外部参照及 P2 三个种子。
- [x] **0.4 补齐训练侧核查。** 分开统计双序有效但翻转、缺一序、格式失败和稳定保留。运行 `.venv/bin/python scripts/27b_acl_inputs.py --restore` 在临时目录重建，验证后只补缺失的 JSONL。按 `scripts/17b_e2c_demo_inputs.py:12–17` 依次合并 train_demo、pool_screen、对应池 new_demo，再对各教师运行 `scripts/10_build_sft_data.py`，参数为 `--config configs/train_e2c.yaml --versions O --seeds 1,2,3,4,5 --no-paired --order-policy stable_one`，显式指定 prompts、demos、teacher 和 out-dir。按池分到两个临时目录以免同名文件覆盖。核验 30 份文件与各 `.meta.json` 的 sha256 和 prompt_ids_sha256 均相同，原输入不改。
- [x] **0.5 生成可引用结果。** 新入口 `.venv/bin/python scripts/27_acl_p0.py --out results/acl/p0` 输出 `per_seed.csv`、`contrasts.csv`、`coverage.csv`、`framing.csv`、`selection.csv`、`manifest.json` 与 `summary.md`。每个估计保留基座、对照、老师、子集、指标、单位、两臂点估计及区间、差与区间、有效样本数。核验已有值与参考表差 ≤0.00001 pp，按原键全量比对，覆盖上节检查。
- [x] **0.6 移交。** 将下表四个文件锁定到 `results/acl/p0/inputs/`，核验文件哈希并做只读交接。把核验过的 O 文件按 C、K 分别放入 `data/sft_e2c/`、`data/sft_e2ck/`，供 P1 取 DeepSeek C 五份、P2 取三师两池。已有同名文件只校验，哈希冲突则停止。JSONL 按原规则不入库。两张论文用表分别展示 ΔΦ 与 ΔA 分解、过滤前后与同情境差异。若 ΔΦ 上升同时 ΔA 下降，区分自身跟随增强、其他学生跟随减弱和共识题损失。若仅个别教师或问法出现，则按对应范围报告。用验收日志记录数值偏差、原因及复算 commit。全套相关测试通过即可关闭本阶段。

## 5. 移交与失败处理

| 输入 | SHA-256 |
|---|---|
| P1 · deepseek_weights.csv | `069f725d227ea4429a0151de60905f6661d23986ad2d8f88bb6770f85799785c` |
| P1 · weight_checks.csv | `6df078aa7016373ec894686c998093e9d959c472d59d0bde1ef1c3a9bf669650` |
| P1、P2 · stress_families.csv | `576b8c1753dc54ca9df5efc0023bbfb8307476510a74068b34192ae4d27f19e0` |
| P2 · matched_strict.csv | `fa0f7fed0074f270239c5c7ad62988c95daec54a9e963dc703b8a30243e0eb5f` |

若结果漂移，先检查输入键、坐标映射、依赖版本和匹配并列解。不得根据新数值换清单。仅在所有题两序都有效时，过滤前比例才满足 0.5 + 稳定率 × (稳定题选 X 比例 − 0.5)。配对后的 308 组改变了情境构成，不能从两个 gap 相减推断学生层面的因果效应。

**记录**　2026-12-13 已复核本地原型，并在临时目录重建 C/K × 三教师 × 五种子的 30 份 JSONL。逐份文件哈希、提示 ID 哈希、情境数和样本量与原元数据一致。隔离目录中 9 份 CSV 逐字节相同，补齐原配置后相关 16 项测试通过。复算代码提交 `b43c325`。324 条对照和 27 条问法结果按键校验，最大偏差约 0.000005 pp，来自参考表的五位小数舍入。见[主表和解释](../results/acl/p0/summary.md)、[文件校验](../results/acl/p0/manifest.json)。交接目录另含无答案压力提示 `stress627.jsonl`，供脚本 12 直接读入。

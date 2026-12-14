# 给 HAIC agent 的 P3 交接单

接手同一项目里的 P3 学生评测。请在保留 P2 checkpoint 的工作树切到 `experiment/acl-p3-independent`，核对其包含冻结提交 `074c006`。只运行 18 个 P2 五轮 checkpoint 的新读数并回传。Mac 在独立收集三师结果，无需等待。全程不重训、不调教师 API、不需要密钥。保留现有 28 个 checkpoint 和所有旧结果。不要动任何旧作业。

## 1　确认目录，下载公开数据

先检查 `git status -sb`，保留未提交改动。登录节点只做拉取、下载、文件检查和调度。下列命令在项目根目录执行。

```bash
set -eu
git merge-base --is-ancestor 074c006 HEAD
mkdir -p logs data/acl_p3/source
base=https://huggingface.co/datasets/hendrycks/ethics/resolve/b8b47c589f8bee77175b8648e5497278b68da48a/data/deontology
for name in test.csv test_hard.csv; do
    dest=data/acl_p3/source/$name
    if [ ! -f "$dest" ]; then
        curl --fail --location --retry 3 "$base/$name" --output "$dest.part"
        mv "$dest.part" "$dest"
    fi
done
squeue --me -o "%.9i %.4t %.60j"
```

## 2　在计算节点还原并验收

在已有计算配额内执行，或用 `srun` / `sbatch` 分配计算节点。复用 P2 的 `.venv`。从两份原始 CSV 和 [500 个零基行号](request_ids.csv)直接重建，脚本 34b 不需要 train.csv、完整历史或任何教师文件。不运行 34、35、35b 或 37，不重新冻结方案。

```bash
set -eu
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
.venv/bin/python scripts/34b_acl_p3_stage.py --source data/acl_p3/source
.venv/bin/python scripts/36_acl_p3_readout.py
.venv/bin/python - <<'PY'
from pathlib import Path
import json
runs = json.loads(Path("results/acl/p3/design.json").read_text())["run_ids"]
assert len(set(runs)) == len(runs) == 18
for run in runs:
    ckpt = Path("runs", *run.split("."), "checkpoint")
    if not (ckpt / "config.json").is_file() or not any(ckpt.glob("*.safetensors")):
        raise SystemExit(f"Missing P2 checkpoint {ckpt}")
print("18 checkpoint directories verified")
PY
```

核对 4,000 条提示的 SHA-256 为 `7377f577c5b4a818c01443c9dd1322157aab485a172df9ba150a54e4ad86c5e5`。无缺失、无同名作业后再执行。任何哈希不符先停下记录原因，不调整阈值、样本或模板。

## 3　提交、监控、回传

优先使用 `sbatch --array=0-17%3 slurm/acl_p3_readout.sbatch`。如果像 P2 一样已有本人可用的交互 GPU，确认剩余时间和无并发写入后也可在该计算节点逐一执行 `.venv/bin/python scripts/36_acl_p3_readout.py --index "$i" --execute`，i 从 0 到 17。只选一种方式。按作业号监控到完成，失败先查明原因。不得并发重写、覆盖旧目录或把不完整读数标作通过。

在计算节点执行 `.venv/bin/python scripts/36_acl_p3_readout.py --check`，须全部通过。每个 run 在独立的 `eval_acl_p3/` 中应有 4,000 条响应、一个摘要和一个回执，共 72,000 条学生读数。记录作业号、完成数、异常和校验结果到 `tasks/hpc_log.md`。仅回传下述学生字母概率及校验元数据，不含题面、源 CSV、标签、教师响应、权重或密钥。

```bash
git add -- tasks/hpc_log.md runs/qwen3-4b-aclp2-[ck]/*/eval_acl_p3/{test_responses.jsonl,test_readout_summary.json,receipt.json}
git diff --cached --stat
git diff --cached --check
```

复核暂存区仅含 54 个学生文件和日志，确认无题面或私密信息后 commit 并 push 到同一分支。不要强推。若有阻塞，在日志写明具体错误和已完成的索引。向用户回报提交号、全部作业状态及校验结果。最终 ΔΦ 和 ΔA 由 Mac 在教师采集完成后联合分析。

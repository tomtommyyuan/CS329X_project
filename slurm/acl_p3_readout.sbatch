#!/bin/bash
# From the project root, with logs/ present and data/acl_p3/prompts.jsonl staged.
#SBATCH --job-name=acl-p3
#SBATCH --account=ingrai
#SBATCH --partition=hai
#SBATCH --gres=gpu:h100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=01:30:00
#SBATCH --exclude=haic-hgx-2
#SBATCH --output=logs/%x-%A-%a.out
#SBATCH --error=logs/%x-%A-%a.err
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?run from repo root}"
export HF_HOME="${HF_HOME:-/hai/scratch/$USER/hf}"
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
.venv/bin/python scripts/36_acl_p3_readout.py --index "${SLURM_ARRAY_TASK_ID:?use --array}" --execute

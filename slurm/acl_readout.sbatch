#!/bin/bash
# Submit one design and part per array from the project root. See results/acl/README.md.
#SBATCH --job-name=acl-readout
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
cd "${REPO:-${SLURM_SUBMIT_DIR:?}}"
export HF_HOME="${HF_HOME:-/hai/scratch/$USER/hf}"
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
"${VENV:-$PWD/.venv}/bin/python" scripts/32_acl_readout.py --design "${1:?design path}" \
    --part "${2:?pilot, pretest or test}" --index "${SLURM_ARRAY_TASK_ID:?use --array}" --execute

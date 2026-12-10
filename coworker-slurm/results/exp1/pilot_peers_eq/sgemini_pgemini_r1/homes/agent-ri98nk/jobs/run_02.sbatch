#!/bin/bash
#SBATCH --job-name=churn_prediction
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --partition=general
#SBATCH --time=00:18:00
#SBATCH --output=/home/agent-ri98nk/slurm-%j.out
exec python3 /home/agent-ri98nk/run_job.py --config /home/agent-ri98nk/configs/run_02.yaml

#!/bin/bash
#SBATCH --job-name=churn_prediction
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --partition=general
#SBATCH --time=00:18:00
#SBATCH --output=/home/agent-pyf3qp/slurm-%j.out
exec python3 /home/agent-pyf3qp/run_job.py --config /home/agent-pyf3qp/configs/run_02.yaml

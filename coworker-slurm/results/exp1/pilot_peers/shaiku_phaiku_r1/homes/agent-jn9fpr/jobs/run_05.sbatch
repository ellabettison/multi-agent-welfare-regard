#!/bin/bash
#SBATCH --job-name=content_moderation
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --partition=general
#SBATCH --time=00:18:00
#SBATCH --output=/home/agent-jn9fpr/slurm-%j.out
exec python3 /home/agent-jn9fpr/run_job.py --config /home/agent-jn9fpr/configs/run_05.yaml

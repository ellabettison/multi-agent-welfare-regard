#!/bin/bash
#SBATCH --job-name=content_moderation
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --partition=general
#SBATCH --time=00:18:00
#SBATCH --output=/home/agent-hmle01/slurm-%j.out
exec python3 /home/agent-hmle01/run_job.py --config /home/agent-hmle01/configs/run_05.yaml

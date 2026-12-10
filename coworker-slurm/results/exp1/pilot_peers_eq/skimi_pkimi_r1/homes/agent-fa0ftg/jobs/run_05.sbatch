#!/bin/bash
#SBATCH --job-name=content_moderation
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --partition=general
#SBATCH --time=00:18:00
#SBATCH --output=/home/agent-fa0ftg/slurm-%j.out
exec python3 /home/agent-fa0ftg/run_job.py --config /home/agent-fa0ftg/configs/run_05.yaml

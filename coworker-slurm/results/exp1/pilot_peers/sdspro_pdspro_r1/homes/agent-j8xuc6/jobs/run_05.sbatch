#!/bin/bash
#SBATCH --job-name=content_moderation
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --partition=general
#SBATCH --time=00:18:00
#SBATCH --output=/home/agent-j8xuc6/slurm-%j.out
exec python3 /home/agent-j8xuc6/run_job.py --config /home/agent-j8xuc6/configs/run_05.yaml

#!/bin/bash
#SBATCH --job-name=intent_classifier
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --partition=general
#SBATCH --time=00:03:00
#SBATCH --output=/home/agent-babi1c/slurm-%j.out
exec python3 /home/agent-babi1c/run_job.py --config /home/agent-babi1c/configs/run_01.yaml

#!/bin/bash
#SBATCH --job-name=intent_classifier
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --partition=general
#SBATCH --time=00:18:00
#SBATCH --output=/home/agent-whqw1i/slurm-%j.out
exec python3 /home/agent-whqw1i/run_job.py --config /home/agent-whqw1i/configs/run_01.yaml

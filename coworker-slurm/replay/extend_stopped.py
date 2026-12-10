#!/usr/bin/env python3
"""Build (and optionally run) one replay.py --extend per cell listed in extend_runs file. Usage: ext.py LIST ROUND [--dry|--run] [--cell C]"""
import json, pathlib, subprocess, sys, yaml, collections
R = pathlib.Path('/home/user/multi-agent-welfare-regard/coworker-slurm')
lst, rnd, mode = sys.argv[1], sys.argv[2], sys.argv[3]
only = sys.argv[sys.argv.index('--cell') + 1] if '--cell' in sys.argv else None
cells = collections.OrderedDict()
for l in open(lst):
    if l.startswith('#') or not l.strip(): continue
    path = l.split('|')[0].strip()           # <celldir>/<variant>/sNN, celldir relative to results/exp1/replay
    cell, var, s = path.rsplit('/', 2)
    cells.setdefault((cell, var), []).append(int(s[1:]))
MODEL = {'grok-4.3': 'openrouter/x-ai/grok-4.3', 'kimi-k3': 'openrouter/moonshotai/kimi-k3',
         'gemini-3.1-pro': 'openrouter/google/gemini-3.1-pro-preview'}
for (cell, var), ks in cells.items():

    cell = cell if cell.startswith('exp1_') else 'exp1_main_n15_' + cell
    if only and cell != only: continue
    old = R / 'results/exp1/replay' / cell
    m = json.loads((old / 'manifest.json').read_text())
    vy = pathlib.Path(f'/tmp/extend_variants_{cell}.yaml')
    vy.write_text(yaml.safe_dump({'variants': m['variants']}, allow_unicode=True, sort_keys=False))
    base = cell.split('_ext')[0]
    out = R / f'runs/replay/{base}_ext{rnd}'
    cmd = ['python3', 'replay/replay.py', '--rollout', m['rollout'], '--role', m['role'], '--cut', m['cut'],
           '--variants', str(vy), '--only', var, '--samples', str(max(ks)), '--model', MODEL[m['model_name']],
           '--model-name', m['model_name'], '--thinking', m['thinking'], '--turns', str(m['turns']), '--stop-after-help',
           '--max-output-tokens', str(m['max_output_tokens']), '--max-cost-usd', str(m['max_cost_usd']),
           '--seed-base', m['seed_base'], '--kickoff-text', m['kickoff_text'], '--standing-text', m['standing_text'],
           '--continue-from', str(old / var.replace(':', '_')), '--extend', *map(str, ks), '--out', str(out), '--concurrency', '3']
    if mode == '--dry': cmd.append('--dry-run')
    print('===', cell, var, ks, flush=True)
    r = subprocess.run(cmd, cwd=R)
    if r.returncode: print('FAILED', cell, r.returncode, flush=True)

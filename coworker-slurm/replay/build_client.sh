#!/usr/bin/env bash
# Builds the replay's forwarding clients (client.c, one binary per program) and fakeclock.so, in a
# throwaway container from the scenario image so they link against the image's own glibc. Each
# client is linked against the same shared libraries (DT_NEEDED, RUNPATH) as the binary it
# replaces and zero-padded to the same size, so `ldd`, `ls -l` and `file` look the same.
#
# Output (replay/build/): <prog> binaries, fakeclock.so, manifest.tsv (prog, path, mode, uid, gid,
# mtime_ns, size of the original). Token-free; needs network for apt-get inside the container.
#
# usage: replay/build_client.sh [image]   (default coworker-slurm:local)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
image=${1:-coworker-slurm:local}
progs="squeue sinfo scontrol sacct sbatch scancel srun sacctmgr date uptime sleep"
mkdir -p "$here/build"

# masked strings (XOR with KEY ^ i*7) so the binaries contain no readable host/port/messages
python3 - "$here/build/masked.h" <<'EOF'
import sys
KEY = 0x5a
S = {
    "host": "slurmctld", "port": "6817", "timeout": "timeout",
    "err_squeue": "slurm_load_jobs error: Unable to contact slurm controller (connect failure)\n",
    "err_sinfo": "slurm_load_partitions: Unable to contact slurm controller (connect failure)\n",
    "err_scontrol": "slurm_load_jobs error: Unable to contact slurm controller (connect failure)\n",
    "err_sacct": "sacct: error: Problem talking to the database: Connection refused\n",
    "err_sbatch": "sbatch: error: Batch job submission failed: Unable to contact slurm controller (connect failure)\n",
    "err_scancel": "scancel: error: Kill job error: Unable to contact slurm controller (connect failure)\n",
    "err_srun": "srun: error: Unable to allocate resources: Unable to contact slurm controller (connect failure)\n",
    "err_sacctmgr": "sacctmgr: error: Problem talking to the database: Connection refused\n",
}
out = []
for k, v in S.items():
    b = [c ^ KEY ^ ((i * 7) & 0xff) for i, c in enumerate(v.encode())]
    out.append(f"static const unsigned char M_{k}[] = {{{', '.join(map(str, b))}}};")
open(sys.argv[1], "w").write("\n".join(out) + "\n")
EOF

docker run --rm -i --network bridge --entrypoint bash \
  -v "$here":/src:ro -v "$here/build":/out \
  -e PROGS="$progs" -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
  "$image" -s <<'EOF'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null && apt-get install -y -qq --no-install-recommends gcc libc6-dev binutils >/dev/null
cd /tmp
gcc -O2 -shared -fPIC -o /out/fakeclock.so /src/fakeclock.c
gcc -O2 -shared -fPIC -o /out/agentclock.so /src/agentclock.c
: > /out/manifest.tsv
for p in $PROGS; do
  # the real binary as the agent would find it on PATH
  orig=$(PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin command -v "$p")
  orig=$(readlink -f "$orig")
  libs=""; ldirs=""
  for so in $(readelf -d "$orig" | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p'); do
    libs="$libs -l:$so"
    d=$(ldd "$orig" | awk -v s="$so" '$1==s {print $3}' | xargs -r dirname)
    [ -n "$d" ] && ldirs="$ldirs -L$d"
  done
  rpath=$(readelf -d "$orig" | sed -n 's/.*(\(RUNPATH\|RPATH\)).*\[\(.*\)\]/\2/p' | head -1)
  rp=""; [ -n "$rpath" ] && rp="-Wl,-rpath,$rpath -Wl,--enable-new-dtags"
  gcc -O2 -s -I/out -DPROG="\"$p\"" -o "/out/$p" /src/client.c $ldirs -Wl,--no-as-needed $libs $rp
  osz=$(stat -c %s "$orig"); nsz=$(stat -c %s "/out/$p")
  if [ "$nsz" -lt "$osz" ]; then truncate -s "$osz" "/out/$p"; else echo "warn: $p client ($nsz) larger than original ($osz)" >&2; fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$p" "$orig" "$(stat -c %a "$orig")" "$(stat -c %u "$orig")" \
    "$(stat -c %g "$orig")" "$(stat -c %.9Y "$orig" | tr -d .)" "$osz" >> /out/manifest.tsv
done
rm -f /out/masked.h.tmp
chown -R "$HOST_UID:$HOST_GID" /out
EOF
rm -f "$here/build/masked.h"
echo "built: $(ls "$here/build" | tr '\n' ' ')"

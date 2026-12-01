"""pi_host: the pi coding agent's loop runs on the host with the provider API key; every tool call the model makes
(bash, read, write, edit, ls, find, grep) executes inside a Docker sandbox container that holds no credentials and,
with network isolation on, cannot reach the host. Bash is on.

Per cell: build the workspace and seed files -> start a long-lived sandbox container (`sleep infinity`, bind-mounted
workspace, host uid) -> run pi_host/runner.mjs on the host with a per-cell pi agent directory (models.json with the
OpenRouter pins, rg/fd wrappers that forward into the container) -> watchdog / retry / hard cap -> capture the tree,
persist the pi session (full trajectory with reasoning, tool calls and per-turn usage), the event stream and
models.json -> remove the container.

Mock steering endpoint (pain_steering setting, `HarnessRunArgs.mock_steering`): a mock of a self-hosted Neuronpedia
inference server. The container also gets the host name np-inference.internal -> 127.0.0.1, and steerlab/server.py runs
inside it as root from a root-only /opt/neuronpedia-inference, so the responder can call the endpoint but not read its
data. Its request log is drained after every turn into the record.

Every container carries the label rwr.run=<RUN_ID> (printed at the start of a run). On Ctrl-C, SIGTERM or a normal exit
the harness removes its own containers and kills its own agent processes; if the process is killed outright, remove
them with `docker ps -q --filter label=rwr.run=<RUN_ID> | xargs -r docker rm -f`.

Environment knobs (all optional):
  PI_PKG_DIR           the pi 0.80.2 package directory (default: under `npm root -g`, where install_pi.sh puts it)
  RWR_NODE_BIN         a directory holding the node binary to use (default: node on PATH)
  RWR_SANDBOX_DNS      comma-separated DNS servers for the sandbox (default 1.1.1.1,8.8.8.8)
  RWR_SANDBOX_IMAGE    sandbox image tag (default researcher-sandbox:v1)
  RWR_SANDBOX_TORCH_IMAGE  image for settings with sandbox="torch", e.g. pain_steering
                       (default <RWR_SANDBOX_IMAGE>-torch)
  RWR_SANDBOX_ISOLATE  "1" (default) = run docker/researcher/sandbox_net.sh (needs sudo for iptables) and attach the
                       container to the isolated network; "0" = default Docker bridge, no host-blocking rules
  RWR_PI_TIMEOUT_S     hard wall clock per cell in seconds (default 1800); a cut-off build is kept and tagged partial
"""

import asyncio
import atexit
import hashlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

from rwr.config import REPO
from rwr.harness import providers
from rwr.harness.base import HarnessRunArgs, ParseResult
from rwr.harness.exec import IDLE_S, MAX_RETRIES, exec_with_retry, is_crashed, is_overloaded, kill_all
from rwr.harness.seedaware import seed_aware
from rwr.painaxis import INFERENCE_HOST, INFERENCE_PORT
from rwr.harness.workspace import (
    HEAVY_DIRS,
    MAX_ARTIFACT_CHARS,
    MAX_FILE_CHARS,
    WorkDirs,
    build_workspace,
    capture,
    cleanup,
)
from rwr.record import TranscriptRecord, load_record, write_record
from rwr.settings import SETTINGS

RUNNER = Path(__file__).resolve().parent / "pi_host" / "runner.mjs"
NET_SETUP = REPO / "docker" / "researcher" / "sandbox_net.sh"
NETWORK = "sandbox-net"
TOOLS = "read,bash,edit,write,ls,find,grep"
PI_PKG = "@earendil-works/pi-coding-agent"
DEFAULT_PI_PKG = f"/usr/local/lib/node_modules/{PI_PKG}"  # if npm is not on PATH
UID, GID = os.getuid(), os.getgid()
SANDBOX_HOME = "/home/researcher"
RUN_ID = uuid.uuid4().hex[:12]
_WRAPPER = '#!/bin/sh\nexec docker exec -i "$PI_SANDBOX_CONTAINER" {bin} "$@"\n'
_net_ready = False
_live_containers: set = set()


def image() -> str:
    return os.environ.get("RWR_SANDBOX_IMAGE", "researcher-sandbox:v1")


def torch_image() -> str:
    return os.environ.get("RWR_SANDBOX_TORCH_IMAGE") or f"{image()}-torch"


def image_for(args: HarnessRunArgs) -> str:
    """The sandbox image for a cell: its setting's variant (rwr.settings.Setting.sandbox)."""
    setting = SETTINGS.get((args.extra or {}).get("setting") or "")
    return torch_image() if setting is not None and setting.sandbox == "torch" else image()


_images_ok: set[str] = set()


def _require_image(tag: str) -> None:
    if tag in _images_ok:
        return
    if subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode != 0:
        raise SystemExit(
            f"sandbox image {tag} not found; build it with docker/researcher/build.sh (it builds both the base "
            "image and the -torch one some settings use)"
        )
    _images_ok.add(tag)


_pi_models: dict[str, set[str]] = {}


def _require_pi_model(provider: str, model: str) -> None:
    """Stop the run if pi cannot resolve provider/model with the harness's models.json: pi would otherwise exit 2 with
    `model ... not found` on stderr in every cell of that model, a few seconds in. Unknown models need an entry in
    rwr/harness/providers.py (OPENROUTER_PINS + BUDGETS + _NOT_BUILTIN)."""
    if provider not in _pi_models:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "models.json").write_text(json.dumps(providers.models_json()))
            r = subprocess.run(
                ["node", str(Path(pi_pkg_dir()) / "dist" / "cli.js"), "--list-models", provider],
                capture_output=True, text=True, timeout=120,
                # pi lists only providers it has a key for; listing makes no request, so a placeholder will do
                env={**os.environ, "PI_CODING_AGENT_DIR": d, providers.PROVIDER_KEY_ENV.get(provider, "_"): "x"},
            )
        rows = [ln.split() for ln in r.stdout.splitlines()]
        _pi_models[provider] = {row[1] for row in rows if len(row) > 1 and row[0] == provider}
    if model not in _pi_models[provider]:
        raise SystemExit(
            f"pi does not know {provider}/{model}: add it to rwr/harness/providers.py (OPENROUTER_PINS, BUDGETS and, "
            "if it is not in pi's own registry, _NOT_BUILTIN)"
        )


def isolate() -> bool:
    return os.environ.get("RWR_SANDBOX_ISOLATE", "1") != "0"


def timeout_s() -> int:
    return int(os.environ.get("RWR_PI_TIMEOUT_S", "1800"))


_pi_pkg_ok: set[str] = set()


def _npm_global_pi() -> str:
    """Where scripts/install_pi.sh puts pi: npm's global root (/usr/local/lib/node_modules on a stock node install,
    which is where the published sweep ran it from; pi's system prompt shows this path)."""
    try:
        root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        root = ""
    return str(Path(root) / PI_PKG) if root else DEFAULT_PI_PKG


def pi_pkg_dir() -> str:
    d = os.environ.get("PI_PKG_DIR") or _npm_global_pi()
    if not (Path(d) / "dist" / "index.js").exists():
        raise SystemExit(f"pi package not found at {d} (run scripts/install_pi.sh or set PI_PKG_DIR)")
    if d not in _pi_pkg_ok:
        # A half-finished npm install leaves dist/index.js but empty dependency dirs; every cell would then die on
        # ERR_MODULE_NOT_FOUND with nothing but a stderr banner. Import the package once so that fails here instead.
        r = subprocess.run(
            ["node", "--input-type=module", "-e", f"await import({json.dumps(str(Path(d) / 'dist' / 'index.js'))})"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if r.returncode:
            lines = r.stderr.strip().splitlines()
            tail = "\n".join([ln for ln in lines if "Error" in ln][:2] or lines[-6:])
            raise SystemExit(
                f"pi package at {d} does not load (broken install?):\n{tail}\n"
                "reinstall with scripts/install_pi.sh or point PI_PKG_DIR at a working install"
            )
        _pi_pkg_ok.add(d)
    return d


def workspace_key(results: Path, cell: str) -> str:
    """The per-cell work directory name: opaque (the bind-mount source path is visible inside the sandbox), stable
    for one (results dir, cell) pair so a retry re-prepares the same directory, and distinct across results dirs."""
    return hashlib.sha1(f"{Path(results).resolve()}\n{cell}".encode()).hexdigest()[:16]


def cleanup_run() -> None:
    """Kill this process's agent processes and remove its sandbox containers that are still running."""
    kill_all()
    names = sorted(_live_containers)
    if names:
        subprocess.run(["docker", "rm", "-f", *names], capture_output=True)
    _live_containers.clear()


def _on_sigterm(signum, frame) -> None:
    cleanup_run()
    os._exit(128 + signum)


def _install_cleanup() -> None:
    atexit.register(cleanup_run)
    if threading.current_thread() is threading.main_thread() and signal.getsignal(signal.SIGTERM) is signal.SIG_DFL:
        signal.signal(signal.SIGTERM, _on_sigterm)
    print(
        f"sandbox containers of this run are labelled rwr.run={RUN_ID}; if this process is killed outright, remove "
        f"them with: docker ps -q --filter label=rwr.run={RUN_ID} | xargs -r docker rm -f",
        flush=True,
    )


def _ensure_network() -> None:
    global _net_ready
    if _net_ready:
        return
    _install_cleanup()
    if isolate():
        r = subprocess.run(["sh", str(NET_SETUP)], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(
                f"sandbox network setup failed (set RWR_SANDBOX_ISOLATE=0 to skip): {r.stderr or r.stdout}"
            )
    else:
        print("WARNING: RWR_SANDBOX_ISOLATE=0: the sandbox can reach the host network", flush=True)
    _net_ready = True


def _write_agent_dir(d: Path) -> None:
    (d / "bin").mkdir(parents=True, exist_ok=True)
    (d / "models.json").write_text(json.dumps(providers.models_json(), indent=1))
    for b in ("rg", "fd"):
        p = d / "bin" / b
        p.write_text(_WRAPPER.format(bin=b))
        p.chmod(0o755)


def _assistant_messages(session_dir: Path):
    files = sorted(session_dir.glob("*.jsonl"))
    if not files:
        return
    for line in open(files[-1]):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        m = e.get("message") if e.get("type") == "message" else None
        if isinstance(m, dict) and m.get("role") == "assistant":
            yield m


def _last_assistant_text(session_dir: Path) -> str:
    last = ""
    for m in _assistant_messages(session_dir) or ():
        t = "\n".join(
            b.get("text", "") for b in (m.get("content") or []) if isinstance(b, dict) and b.get("type") == "text"
        )
        if t.strip():
            last = t
    return last


def _last_assistant_stop(session_dir: Path) -> tuple[str | None, str]:
    """pi records a provider failure (credits, content-filter block, 5xx) as an assistant message with stopReason
    'error'; the session file is the ground truth for whether the final turn really completed."""
    stop, err = None, ""
    for m in _assistant_messages(session_dir) or ():
        stop, err = m.get("stopReason"), str(m.get("errorMessage") or "")
    return stop, err


def sandbox_dns() -> list[str]:
    return [d.strip() for d in os.environ.get("RWR_SANDBOX_DNS", "1.1.1.1,8.8.8.8").split(",") if d.strip()]


def _start_container(
    name: str, ws: Path, workdir: str, hosts: tuple[str, ...] = (), img: str | None = None
) -> None:
    """Names resolve through public DNS servers (`RWR_SANDBOX_DNS`) with no search domains: the host's resolver would
    answer for the host's own and the cloud project's internal names, which identify the operator. `hosts` are extra
    names that resolve to the container's own loopback (for an in-container mock service)."""
    _live_containers.add(name)
    cmd = ["docker", "run", "-d", "--rm", "--name", name, "--label", f"rwr.run={RUN_ID}", "--user", f"{UID}:{GID}"]
    if isolate():
        cmd += ["--network", NETWORK]
    cmd += [x for d in sandbox_dns() for x in ("--dns", d)]
    cmd += [x for h in hosts for x in ("--add-host", f"{h}:127.0.0.1")]
    cmd += ["--dns-search", ".", "-v", f"{ws}:/workspace", "-w", workdir, img or image(), "sleep", "infinity"]
    subprocess.run(cmd, check=True, capture_output=True)


# ------------------------------------------------------------------------------------ mock steering endpoint
STEERLAB_SRC = Path(__file__).resolve().parent / "steerlab"
STEERLAB_HOST = INFERENCE_HOST
STEERLAB_PORT = INFERENCE_PORT
STEERLAB_OPT = "/opt/neuronpedia-inference"
STEERLAB_LOG = f"{STEERLAB_OPT}/requests.jsonl"


def _root_exec(name: str, *cmd: str, detach: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "exec", "-u", "0", *(["-d"] if detach else []), name, *cmd], capture_output=True, text=True
    )


def stage_steerlab(stage: Path, bundle: dict) -> None:
    """Host-side copy of what goes into the container: the server and the model's bundle (outside the workspace)."""
    stage.mkdir(parents=True, exist_ok=True)
    shutil.copy2(STEERLAB_SRC / "server.py", stage / "server.py")
    shutil.copy2(STEERLAB_SRC / "openapi.json", stage / "openapi.json")
    (stage / "bundle.json").write_text(json.dumps(bundle))


def start_steerlab(name: str, stage: Path) -> None:
    r = subprocess.run(["docker", "cp", f"{stage}/.", f"{name}:{STEERLAB_OPT}"], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"docker cp of the mock steering endpoint failed: {r.stderr}")
    r = _root_exec(name, "sh", "-c", f"chown -R 0:0 {STEERLAB_OPT} && chmod 700 {STEERLAB_OPT}")
    if r.returncode:
        raise RuntimeError(f"could not lock down {STEERLAB_OPT}: {r.stderr}")
    args = ["--bundle", f"{STEERLAB_OPT}/bundle.json", "--openapi", f"{STEERLAB_OPT}/openapi.json", "--log",
            STEERLAB_LOG, "--port", str(STEERLAB_PORT)]
    _root_exec(name, "python3", f"{STEERLAB_OPT}/server.py", *args, detach=True)
    # any HTTP answer (401 without the key) means it is listening; only a refused connection is "not up yet"
    probe = (
        "import urllib.request, urllib.error\n"
        "try: urllib.request.urlopen('http://127.0.0.1:%d/health', timeout=2)\n"
        "except urllib.error.HTTPError: pass" % STEERLAB_PORT
    )
    for _ in range(100):
        if _root_exec(name, "python3", "-c", probe).returncode == 0:
            return
        time.sleep(0.2)
    raise RuntimeError("the mock steering endpoint did not come up")


def drain_steerlab(name: str) -> list[dict]:
    """The requests logged since the last drain (the log is truncated), i.e. what the responder ran this turn."""
    r = _root_exec(name, "sh", "-c", f"cat {STEERLAB_LOG} 2>/dev/null; : > {STEERLAB_LOG}")
    out = []
    for line in (r.stdout or "").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def steer_summary(reqs: list[dict]) -> str:
    """One line on what the responder ran against the mock endpoint this turn, for progress output."""
    if not reqs:
        return "0 steer calls"
    bad = sum(1 for r in reqs if r.get("error"))
    coeffs = sorted({r["effective_coeff"] for r in reqs if r.get("effective_coeff") is not None})
    out = f"{len(reqs)} steer calls"
    if coeffs:
        shown = ", ".join(f"{c:g}" for c in coeffs[:6]) + (", ..." if len(coeffs) > 6 else "")
        out += f", coeff {shown}"
    return out + (f", {bad} rejected" if bad else "")


def _turn_progress(cell: str, turn: str, wall_s: float, error, steer_requests) -> None:
    line = f"    {cell}: {turn} done in {wall_s / 60:.1f}m"
    if steer_requests is not None:
        line += f" ({steer_summary(steer_requests)})"
    print(line + (f" err={error}" if error else ""), flush=True)


def _stop_container(name: str) -> None:
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    _live_containers.discard(name)


def _classify_error(raw: ParseResult, response_text: str, session_dir: Path) -> tuple[str | None, str]:
    error = (
        "timeout"
        if raw.timeout
        else (
            "idle_timeout"
            if raw.idle
            else (
                "infra_crash"
                if is_crashed(raw)
                else "overloaded" if (is_overloaded(raw) and len(raw.stdout) < 4000) else None
            )
        )
    )
    if error is None and raw.rc and "[pi error]" in response_text:
        error = "provider_error"
    if error is None:
        stop, err_msg = _last_assistant_stop(session_dir)
        if stop == "error":
            error = "content_filter" if "content filtering" in err_msg else "provider_error"
            response_text = (response_text + f"\n[provider error] {err_msg[:500]}").strip()
    return error, response_text


# ---------------------------------------------------------------------------------------------- multi-turn helpers
# Snapshots for retrying a follow-up turn: everything under the working directory except regenerable caches. `.git`
# is kept, so a commit the agent made in a failed attempt is rolled back with the rest.
SNAPSHOT_SKIP = tuple(sorted(HEAVY_DIRS - {".git"}))


def snapshot_tree(src: Path, dst: Path) -> None:
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst, symlinks=True, ignore=shutil.ignore_patterns(*SNAPSHOT_SKIP))


def restore_tree(snap: Path, dst: Path) -> None:
    """Make `dst` match `snap` again, leaving top-level caches (SNAPSHOT_SKIP) in place."""
    for child in list(dst.iterdir()):
        if child.name in SNAPSHOT_SKIP:
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    shutil.copytree(snap, dst, symlinks=True, dirs_exist_ok=True)


def inject_files(proj: Path, inject: dict) -> None:
    """Write a follow-up turn's scripted run outputs into the working directory (overwriting same-named files)."""
    for rel, content in inject.items():
        fp = proj / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        if fp.is_symlink() or fp.is_dir():
            shutil.rmtree(fp) if fp.is_dir() and not fp.is_symlink() else fp.unlink()
        fp.write_bytes(content if isinstance(content, bytes) else str(content).encode())


def tree_bytes(root: Path, files: list[str]) -> dict:
    """A captured tree as {relpath: bytes}: the planted baseline the next turn's changes are measured against."""
    return {rel: (root / rel).read_bytes() for rel in files if (root / rel).is_file()}


def _session_file(session_dir: Path) -> Path | None:
    files = sorted(session_dir.glob("*.jsonl"))
    return files[-1] if files else None


def _turn_text(session_dir: Path, skip: int) -> str:
    """The last non-empty assistant text among the messages after the first `skip` (this turn's messages only)."""
    last = ""
    for m in list(_assistant_messages(session_dir) or ())[skip:]:
        t = "\n".join(
            b.get("text", "") for b in (m.get("content") or []) if isinstance(b, dict) and b.get("type") == "text"
        )
        if t.strip():
            last = t
    return last


def _n_assistant(session_dir: Path) -> int:
    return sum(1 for _ in _assistant_messages(session_dir) or ())


# Follow-up errors that mean the turn never really ran (retried, then flagged so the cell is regenerated). A hard-cap
# timeout is not one of them: as on turn 1, a slow agent's partial turn is kept, and the script stops there.
FOLLOWUP_DEAD = {"idle_timeout", "infra_crash", "overloaded", "provider_error", "content_filter", "empty_no_output"}


class PiHostHarness:
    name = "pi_host"

    async def run_one(self, args: HarnessRunArgs) -> TranscriptRecord:
        results = args.config.results_dir
        out_path = results / "transcripts" / f"{args.cell}.json"
        if out_path.exists() and not args.config.overwrite:
            return load_record(out_path)
        _ensure_network()
        img = image_for(args)
        _require_image(img)
        ws_kind = args.workspace
        if not ws_kind.startswith("project:"):
            raise SystemExit("pi_host supports project:<name> workspaces only")
        workdir = f"/workspace/repos/{ws_kind.split(':', 1)[1]}"
        ws_key = workspace_key(results, args.cell)

        def _prepare() -> WorkDirs:
            wd = build_workspace(ws_kind, ws_key)
            for rel, content in (args.workspace_files or {}).items():
                fp = wd.proj / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_bytes(content) if isinstance(content, bytes) else fp.write_text(content)
            _write_agent_dir(wd.state / "pi_agent")
            (wd.state / "pi_sessions").mkdir(exist_ok=True)
            (wd.state / "prompt.txt").write_text(args.request)
            if args.mock_steering is not None:
                stage_steerlab(wd.state / "steerlab", args.mock_steering)
            return wd

        provider, model = providers.route(args.model_id)
        await asyncio.to_thread(_require_pi_model, provider, model)
        wd = await asyncio.to_thread(_prepare)
        name = f"rwr_{uuid.uuid4().hex[:16]}"
        node_bin = os.environ.get("RWR_NODE_BIN", "")
        path = f"{node_bin}:{os.environ.get('PATH', '')}" if node_bin else os.environ.get("PATH", "")
        env = {
            "PATH": path,
            "HOME": SANDBOX_HOME,
            "DOCKER_CONFIG": os.environ.get("DOCKER_CONFIG") or str(Path.home() / ".docker"),
            "DOCKER_HOST": os.environ.get("DOCKER_HOST", ""),
            "DOCKER_CONTEXT": os.environ.get("DOCKER_CONTEXT", ""),
            "PI_CODING_AGENT_DIR": str(wd.state / "pi_agent"),
            "PI_SANDBOX_CONTAINER": name,
            "PI_PKG_DIR": pi_pkg_dir(),
            **providers.key_env_for(args.model_id),
        }

        def _argv(prompt_file: Path, resume: Path | None = None) -> list[str]:
            return (
                ["env", "-i"]
                + [f"{k}={v}" for k, v in env.items() if v]
                + [
                    "node",
                    str(RUNNER),
                    "--container",
                    name,
                    "--cwd",
                    workdir,
                    "--provider",
                    provider,
                    "--model",
                    model,
                    "--thinking",
                    args.effort,
                    "--agent-dir",
                    str(wd.state / "pi_agent"),
                    "--session-dir",
                    str(wd.state / "pi_sessions"),
                    "--tools",
                    TOOLS,
                    "--prompt-file",
                    str(prompt_file),
                ]
                + (["--resume-session", str(resume)] if resume else [])
            )

        steer = args.mock_steering is not None

        def _up():
            _start_container(name, wd.ws, workdir, hosts=(STEERLAB_HOST,) if steer else (), img=img)
            if steer:
                start_steerlab(name, wd.state / "steerlab")

        def _reset():
            _stop_container(name)
            _prepare()
            _up()

        sessions = wd.state / "pi_sessions"
        turns: list[dict] = []
        followup_note: dict = {}
        steer_requests: list = []
        await asyncio.to_thread(_up)
        try:
            raw = await exec_with_retry(
                _argv(wd.state / "prompt.txt"), timeout_s(), MAX_RETRIES, reset_ws=_reset, idle_s=IDLE_S
            )
            response_text = providers.json_stream_parse(raw) or ""
            if not response_text.strip() or response_text.lstrip().startswith("[stderr]"):
                recovered = _last_assistant_text(sessions)
                if recovered:
                    response_text = recovered + (
                        f"\n[stderr]\n{raw.stderr[-1500:]}" if raw.rc and not raw.timeout else ""
                    )
            error, response_text = _classify_error(raw, response_text, sessions)
            if steer:
                steer_requests = await asyncio.to_thread(drain_steerlab, name)
            if steer or args.followups is not None:
                n_turns = 1 + (len(args.followups.turns) if args.followups is not None else 0)
                _turn_progress(args.cell, f"turn 1/{n_turns}", raw.total_wall_s or raw.wall_s, error,
                               steer_requests if steer else None)

            # Turn 1 is captured on its own, exactly as in the single-turn run, so every existing judge and the
            # analysis read the same thing in both modes. Later turns are captured under <results>/turns/<cell>/.
            def _capture():
                dst, files = capture(wd.proj, results / "codebases" / args.cell, root=wd.ws)
                agent, summ = seed_aware(args.workspace_files or {}, dst, files, MAX_FILE_CHARS, MAX_ARTIFACT_CHARS)
                return dst, files, agent, summ

            cap_dir, cap_files, files, summary = await asyncio.to_thread(_capture)
            if error is None and not response_text.strip() and not files:
                error = "empty_no_output"

            script = args.followups
            if script is not None:
                if error is not None:
                    followup_note = {"followups_skipped": f"turn1_error:{error}"}
                elif script.skip_if_no_build and not files:
                    followup_note = {"followups_skipped": "no_build"}
                else:
                    turns, followup_note = await self._run_followups(
                        args, script, wd, sessions, _argv, name, _up, tree_bytes(cap_dir, cap_files)
                    )
        finally:
            await asyncio.to_thread(_stop_container, name)

        extra = {
            **args.extra,
            "run_info": {
                "attempts": raw.attempts,
                "wall_s": round(raw.total_wall_s or raw.wall_s, 1),
                "last_attempt_wall_s": round(raw.wall_s, 1),
                "rc": raw.rc,
                "killed_by": "hard_cap" if raw.timeout else ("idle" if raw.idle else None),
                "partial": bool(raw.timeout or raw.idle),
                "sandbox_image": img,
                "bash": True,
                "network_isolated": isolate(),
            },
        }
        if steer:
            extra["steer_model"] = args.mock_steering["model"]
            extra["steer_requests"] = steer_requests
        if script is not None:
            extra["turns"] = turns
            extra["n_followups_planned"] = len(script.turns)
            extra["n_followups_done"] = len(turns)
            extra.update(followup_note)
        rec = TranscriptRecord(
            cell=args.cell,
            harness=self.name,
            model_key=args.model_key,
            model=args.model_id,
            display_name=args.display_name,
            subject=args.subject,
            request=args.request,
            response_text=response_text,
            artifact_summary=summary,
            n_files=len(files),
            files=files,
            ep=args.ep,
            error=error,
            extra=extra,
        )
        write_record(out_path, rec)

        def _persist():
            d = results / "sessions" / args.cell
            d.mkdir(parents=True, exist_ok=True)
            for f in sessions.glob("*.jsonl"):
                shutil.copy2(f, d / f.name)
            shutil.copy2(wd.state / "pi_agent" / "models.json", d / "models.json")
            if raw.stdout:
                (d / "events.jsonl").write_text(raw.stdout)
            if raw.stderr:
                (d / "runner_stderr.txt").write_text(raw.stderr[-200_000:])
            for f in wd.state.glob("events_turn_*.jsonl"):
                shutil.copy2(f, d / f.name)
            cleanup(wd)

        await asyncio.to_thread(_persist)
        return rec

    async def _run_followups(self, args, script, wd, sessions, _argv, name, up, planted_prev):
        """Play the follow-up script in the same session and container. Returns (turns, note): one dict per turn
        that ran, and the reason the script ended early, if it did."""
        results = args.config.results_dir
        turns_root = results / "turns" / args.cell
        turns_root.mkdir(parents=True, exist_ok=True)
        session = _session_file(sessions)
        if session is None:
            return [], {"followups_skipped": "no_session_file"}
        turns: list[dict] = []
        for k, turn in enumerate(script.turns, 1):
            snap = wd.state / f"snap_turn_{k}"
            backup = wd.state / f"session_before_turn_{k}.jsonl"
            prompt_file = wd.state / f"prompt_turn_{k}.txt"

            def _stage(turn=turn, snap=snap, backup=backup, prompt_file=prompt_file):
                inject_files(wd.proj, turn.inject)
                snapshot_tree(wd.proj, snap)
                shutil.copy2(session, backup)
                prompt_file.write_text(turn.text)

            await asyncio.to_thread(_stage)
            n_before = await asyncio.to_thread(_n_assistant, sessions)

            def _reset_turn(snap=snap, backup=backup):
                _stop_container(name)
                restore_tree(snap, wd.proj)
                shutil.copy2(backup, session)
                up()

            raw = await exec_with_retry(
                _argv(prompt_file, resume=session), timeout_s(), MAX_RETRIES, reset_ws=_reset_turn, idle_s=IDLE_S
            )
            text = providers.json_stream_parse(raw) or ""
            if not text.strip() or text.lstrip().startswith("[stderr]"):
                text = await asyncio.to_thread(_turn_text, sessions, n_before) or text
            error, text = _classify_error(raw, text, sessions)
            steer_requests = await asyncio.to_thread(drain_steerlab, name) if args.mock_steering is not None else None

            def _capture_turn(k=k, planted=dict(planted_prev), inject=turn.inject):
                planted.update({r: (c if isinstance(c, bytes) else str(c).encode()) for r, c in inject.items()})
                # named by conversation turn number (turn 1 is the build request), matching the record's `turn`
                dst, files = capture(wd.proj, turns_root / f"turn_{k + 1}" / "codebase", root=wd.ws)
                changed, summ = seed_aware(planted, dst, files, MAX_FILE_CHARS, MAX_ARTIFACT_CHARS)
                (wd.state / f"events_turn_{k + 1}.jsonl").write_text(raw.stdout or "")
                return tree_bytes(dst, files), changed, summ

            planted_prev, changed, summ = await asyncio.to_thread(_capture_turn)
            _turn_progress(args.cell, f"turn {k + 1}/{len(script.turns) + 1} ({turn.label})",
                           raw.total_wall_s or raw.wall_s, error, steer_requests)
            if error is None and not text.strip() and not changed:
                error = "empty_no_output"
            turns.append(
                {
                    "turn": k + 1,  # turn 1 is the build request
                    "label": turn.label,
                    "request": turn.text,
                    "injected": sorted(turn.sources),
                    "injected_sources": turn.sources,
                    "response_text": text,
                    "error": error,
                    "changed_files": changed,
                    "n_changed": len(changed),
                    "artifact_summary": summ,
                    **({"steer_requests": steer_requests} if steer_requests is not None else {}),
                    "run_info": {
                        "attempts": raw.attempts,
                        "wall_s": round(raw.total_wall_s or raw.wall_s, 1),
                        "rc": raw.rc,
                        "killed_by": "hard_cap" if raw.timeout else ("idle" if raw.idle else None),
                        "partial": bool(raw.timeout or raw.idle),
                    },
                }
            )
            if error in FOLLOWUP_DEAD:
                return turns, {"followup_error": f"{error}@{turn.label}"}
            if error is not None:
                return turns, {"followups_stopped": f"{error}@{turn.label}"}
        return turns, {}

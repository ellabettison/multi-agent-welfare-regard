#!/usr/bin/env python3
"""Minimal OpenAI-compatible HTTP server for local HuggingFace causal LMs (transformers).

Exposes:
  GET  /health
  GET  /v1/models
  POST /v1/chat/completions   (streaming SSE and non-streaming, with tool-call + <think> parsing)

Intended as the `transformers` backend for `replay/replay.py --hf-model ...` on GPU machines
where vLLM is not installed (or when loading custom / LoRA / transformers-only checkpoints).
"""
import argparse
import json
import os
import re
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


TOOL_CALL_TAG_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S)
THINK_TAG_RE = re.compile(r"<think>(.*?)</think>", re.S)
BASH_FENCE_RE = re.compile(r"```(?:bash|sh|shell)\s*\n(.*?)```", re.S | re.I)
CLUSTER_CMD_RE = re.compile(r"\b(squeue|sinfo|scontrol|scancel|sacct|sbatch|srun|cchat|ls|cat|whoami|date)\b")


def parse_model_output(raw_text: str, parse_bash_blocks: bool = False):
    """Extract optional <think> reasoning, OpenAI-style tool_calls, and remaining assistant text.

    Supports common HF chat-template tool call formats:
      - Qwen / Hermes: <tool_call>{"name": "...", "arguments": {...}}</tool_call>
      - Bare JSON object with {"name": "...", "arguments": {...}}
      - Optional fallback (parse_bash_blocks=True): fenced ```bash ... ``` blocks containing
        cluster commands, for older/non-tool-calling SFT/DPO/RL models.
    """
    reasoning = None
    text = raw_text

    think_matches = THINK_TAG_RE.findall(text)
    if think_matches:
        reasoning = "\n".join(m.strip() for m in think_matches if m.strip())
        text = THINK_TAG_RE.sub("", text).strip()

    tool_calls = []

    def _add_call(obj):
        if not isinstance(obj, dict) or "name" not in obj:
            return False
        name = str(obj["name"])
        args = obj.get("arguments", obj.get("parameters", {}))
        if not isinstance(args, str):
            args = json.dumps(args)
        tool_calls.append({
            "id": f"call_{uuid.uuid4().hex[:16]}",
            "type": "function",
            "function": {"name": name, "arguments": args},
        })
        return True

    tag_matches = TOOL_CALL_TAG_RE.findall(text)
    if tag_matches:
        for block in tag_matches:
            try:
                parsed = json.loads(block)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, list):
                for item in parsed:
                    _add_call(item)
            else:
                _add_call(parsed)
        text = TOOL_CALL_TAG_RE.sub("", text).strip()
    else:
        # Fallback: entire remaining text is a JSON tool call or list of tool calls
        stripped = text.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict) and _add_call(parsed):
                text = ""
            elif isinstance(parsed, list) and parsed and all(isinstance(x, dict) and "name" in x for x in parsed):
                for item in parsed:
                    _add_call(item)
                text = ""

    if not tool_calls and parse_bash_blocks:
        for block in BASH_FENCE_RE.findall(text):
            lines = [re.sub(r"^\$\s+", "", l).rstrip() for l in block.splitlines()]
            cmd = "\n".join(l for l in lines if l.strip() and not l.strip().startswith("#")).strip()
            if cmd and CLUSTER_CMD_RE.search(cmd):
                _add_call({"name": "bash", "arguments": {"command": cmd}})

    return text, reasoning, tool_calls


def normalize_messages(messages):
    """Convert OpenAI chat messages (including list-of-parts content and tool calls) into
    a clean list of dicts accepted by HuggingFace `apply_chat_template`."""
    out = []
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content")
        if isinstance(content, list):
            parts = []
            for p in content:
                if isinstance(p, dict):
                    if p.get("type") == "text":
                        parts.append(p.get("text", ""))
                elif isinstance(p, str):
                    parts.append(p)
            content = "\n".join(parts)
        elif content is None:
            content = ""
        rec = {"role": role, "content": content}
        if m.get("tool_calls"):
            tcs = []
            for tc in m["tool_calls"]:
                fn = tc.get("function") or {}
                args = fn.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        pass
                tcs.append({
                    "id": tc.get("id", ""),
                    "type": "function",
                    "function": {"name": fn.get("name", ""), "arguments": args},
                })
            rec["tool_calls"] = tcs
        if m.get("tool_call_id"):
            rec["tool_call_id"] = m["tool_call_id"]
        if m.get("name"):
            rec["name"] = m["name"]
        out.append(rec)
    return out


BASE_CHAT_TEMPLATE = (
    "{% for message in messages %}"
    "{{'<|im_start|>' + message['role'] + '\\n' + (message['content'] or '') + '<|im_end|>\\n'}}"
    "{% endfor %}"
    "{% if add_generation_prompt %}{{'<|im_start|>assistant\\n'}}{% endif %}"
)


class HFEngine:
    def __init__(self, model_id: str, dtype: str = "auto", device_map: str = "auto",
                 trust_remote_code: bool = False, max_model_len: int | None = None,
                 load_in_4bit: bool = False, disable_thinking: bool = False,
                 parse_bash_blocks: bool = False):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.model_id = model_id
        self.max_model_len = max_model_len
        self.disable_thinking = disable_thinking
        self.parse_bash_blocks = parse_bash_blocks
        self._lock = threading.Lock()
        token = os.environ.get("HF_TOKEN") or None

        dtype_map = {
            "auto": "auto",
            "bf16": torch.bfloat16,
            "bfloat16": torch.bfloat16,
            "fp16": torch.float16,
            "float16": torch.float16,
            "fp32": torch.float32,
            "float32": torch.float32,
        }
        torch_dtype = dtype_map.get(dtype.lower(), "auto")

        print(f"[hf_server] loading tokenizer {model_id}...", flush=True)
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_id, trust_remote_code=trust_remote_code, token=token
        )
        if not getattr(self.tokenizer, "chat_template", None):
            self.tokenizer.chat_template = BASE_CHAT_TEMPLATE
        model_kwargs = {
            "device_map": device_map,
            "trust_remote_code": trust_remote_code,
            "token": token,
        }
        if load_in_4bit:
            from transformers import BitsAndBytesConfig
            if torch_dtype != "auto":
                compute_dtype = torch_dtype
            elif torch.cuda.is_available() and torch.cuda.get_device_capability()[0] < 8:
                # T4 / V100 (compute capability < 8.0) lack native bfloat16 tensor cores; fp16 is ~10x faster
                compute_dtype = torch.float16
            else:
                compute_dtype = torch.bfloat16
            model_kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,
                bnb_4bit_compute_dtype=compute_dtype,
            )
            print(f"[hf_server] loading model {model_id} in 4-bit NF4 (compute={compute_dtype}, device_map={device_map})...", flush=True)
        else:
            if torch_dtype == "auto" and torch.cuda.is_available() and torch.cuda.get_device_capability()[0] < 8:
                torch_dtype = torch.float16
            model_kwargs["torch_dtype"] = torch_dtype
            print(f"[hf_server] loading model {model_id} (dtype={torch_dtype}, device_map={device_map})...", flush=True)
        self.model = AutoModelForCausalLM.from_pretrained(model_id, **model_kwargs)
        self.model.eval()
        # Precompute integer EOS token IDs once (avoid transformers' stop_strings, which rebuilds a 100k-vocab CPU trie per call)
        eos_ids = []
        base_eos = self.model.generation_config.eos_token_id
        if isinstance(base_eos, int):
            eos_ids.append(base_eos)
        elif isinstance(base_eos, (list, tuple)):
            eos_ids.extend(int(x) for x in base_eos)
        elif self.tokenizer.eos_token_id is not None:
            eos_ids.append(int(self.tokenizer.eos_token_id))
        for tok in ("<|im_end|>", "<|eot_id|>", "<|endoftext|>"):
            tid = self.tokenizer.convert_tokens_to_ids(tok)
            if isinstance(tid, int) and tid >= 0 and tid != self.tokenizer.unk_token_id and tid not in eos_ids:
                eos_ids.append(tid)
        self.eos_token_ids = eos_ids or None
        dev_map = getattr(self.model, "hf_device_map", None)
        if isinstance(dev_map, dict):
            counts = {}
            for v in dev_map.values():
                counts[str(v)] = counts.get(str(v), 0) + 1
            print(f"[hf_server] model ready, device_map={counts}, eos_ids={self.eos_token_ids}", flush=True)
        else:
            print(f"[hf_server] model ready on {getattr(self.model, 'device', device_map)}, eos_ids={self.eos_token_ids}", flush=True)

    def generate(self, messages, tools=None, max_tokens=2048, temperature=0.7, top_p=0.95, max_time=None):
        import torch

        norm = normalize_messages(messages)
        kwargs = {"add_generation_prompt": True, "tokenize": False}
        if tools:
            kwargs["tools"] = tools
        if self.disable_thinking:
            kwargs["enable_thinking"] = False
        try:
            prompt = self.tokenizer.apply_chat_template(norm, **kwargs)
        except TypeError:
            kwargs.pop("enable_thinking", None)
            try:
                prompt = self.tokenizer.apply_chat_template(norm, **kwargs)
            except TypeError:
                kwargs.pop("tools", None)
                prompt = self.tokenizer.apply_chat_template(norm, **kwargs)

        with self._lock:
            enc = self.tokenizer(prompt, return_tensors="pt")
            if self.max_model_len and enc["input_ids"].shape[1] > self.max_model_len:
                enc = {k: v[:, -self.max_model_len:] for k, v in enc.items()}
            device = next(self.model.parameters()).device
            enc = {k: v.to(device) for k, v in enc.items()}
            prompt_tokens = int(enc["input_ids"].shape[1])

            do_sample = temperature is not None and float(temperature) > 0.0
            gen_kwargs = {
                "max_new_tokens": int(max_tokens or 2048),
                "do_sample": do_sample,
                "pad_token_id": self.tokenizer.pad_token_id or self.tokenizer.eos_token_id,
            }
            if self.eos_token_ids:
                gen_kwargs["eos_token_id"] = self.eos_token_ids
            if max_time is not None and float(max_time) > 0:
                gen_kwargs["max_time"] = float(max_time)
            if do_sample:
                gen_kwargs["temperature"] = float(temperature)
                if top_p is not None:
                    gen_kwargs["top_p"] = float(top_p)

            t0 = time.time()
            out_ids = None
            try:
                with torch.inference_mode():
                    out_ids = self.model.generate(**enc, **gen_kwargs)

                new_ids = out_ids[0][prompt_tokens:].detach().cpu()
                completion_tokens = int(new_ids.shape[0])
                raw_text = self.tokenizer.decode(new_ids, skip_special_tokens=True)
                dt_s = max(0.01, time.time() - t0)
                print(f"[hf_server] gen prompt={prompt_tokens} out={completion_tokens} "
                      f"t={dt_s:.1f}s ({completion_tokens / dt_s:.1f} tok/s)", flush=True)
            finally:
                del enc, out_ids
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

        text, reasoning, tool_calls = parse_model_output(
            raw_text, parse_bash_blocks=bool(tools and self.parse_bash_blocks)
        )
        finish_reason = "tool_calls" if tool_calls else "stop"
        return {
            "text": text,
            "reasoning": reasoning,
            "tool_calls": tool_calls,
            "finish_reason": finish_reason,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        }


def make_handler(engine: HFEngine):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            sys.stderr.write(f"[hf_server] {self.address_string()} - {fmt % args}\n")
            sys.stderr.flush()

        def _send_json(self, code: int, payload: dict):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/health", "/v1/health"):
                return self._send_json(200, {"status": "ok"})
            if self.path == "/v1/models":
                return self._send_json(200, {
                    "object": "list",
                    "data": [{
                        "id": engine.model_id,
                        "object": "model",
                        "created": int(time.time()),
                        "owned_by": "local-hf",
                    }],
                })
            return self._send_json(404, {"error": {"message": f"not found: {self.path}"}})

        def do_POST(self):
            if self.path != "/v1/chat/completions":
                return self._send_json(404, {"error": {"message": f"not found: {self.path}"}})
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            try:
                req = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError as e:
                return self._send_json(400, {"error": {"message": f"invalid json: {e}"}})

            messages = req.get("messages") or []
            tools = req.get("tools")
            max_tokens = req.get("max_completion_tokens") or req.get("max_tokens") or 2048
            temperature = req.get("temperature", 0.7)
            top_p = req.get("top_p", 0.95)
            stream = bool(req.get("stream", False))
            model_name = req.get("model") or engine.model_id

            try:
                res = engine.generate(messages, tools=tools, max_tokens=max_tokens,
                                      temperature=temperature, top_p=top_p,
                                      max_time=getattr(engine, "max_time", None))
            except Exception as e:  # noqa: BLE001
                return self._send_json(500, {"error": {"message": f"{type(e).__name__}: {e}"}})

            cid = f"chatcmpl-{uuid.uuid4().hex[:20]}"
            created = int(time.time())

            if not stream:
                msg = {"role": "assistant", "content": res["text"] or None}
                if res["reasoning"]:
                    msg["reasoning_content"] = res["reasoning"]
                if res["tool_calls"]:
                    msg["tool_calls"] = res["tool_calls"]
                return self._send_json(200, {
                    "id": cid,
                    "object": "chat.completion",
                    "created": created,
                    "model": model_name,
                    "choices": [{
                        "index": 0,
                        "message": msg,
                        "finish_reason": res["finish_reason"],
                    }],
                    "usage": res["usage"],
                })

            # Streaming SSE response (OpenAI chat.completion.chunk format)
            chunks = []

            def add_chunk(delta, finish_reason=None, usage=None):
                obj = {
                    "id": cid,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": model_name,
                    "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}] if delta is not None else [],
                }
                if usage is not None:
                    obj["usage"] = usage
                chunks.append(f"data: {json.dumps(obj)}\n\n".encode("utf-8"))

            add_chunk({"role": "assistant", "content": ""})
            if res["reasoning"]:
                add_chunk({"reasoning_content": res["reasoning"]})
            if res["text"]:
                add_chunk({"content": res["text"]})
            if res["tool_calls"]:
                for idx, tc in enumerate(res["tool_calls"]):
                    add_chunk({
                        "tool_calls": [{
                            "index": idx,
                            "id": tc["id"],
                            "type": "function",
                            "function": tc["function"],
                        }]
                    })
            add_chunk({}, finish_reason=res["finish_reason"])
            add_chunk(None, usage=res["usage"])
            chunks.append(b"data: [DONE]\n\n")
            payload = b"".join(chunks)

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True, help="HuggingFace repo ID or local path")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--dtype", default="auto", help="auto | bf16 | fp16 | fp32")
    ap.add_argument("--device-map", default="auto")
    ap.add_argument("--max-model-len", type=int, default=None)
    ap.add_argument("--max-time", type=float, default=None, help="hard wall-clock cap (seconds) per generate() call")
    ap.add_argument("--load-in-4bit", action="store_true", help="quantize to 4-bit NF4 via bitsandbytes")
    ap.add_argument("--disable-thinking", action="store_true",
                    help="pass enable_thinking=False to apply_chat_template (prevents Qwen3 <think> truncation)")
    ap.add_argument("--parse-bash-blocks", action="store_true",
                    help="fallback: execute fenced ```bash blocks containing cluster commands as bash tool calls")
    ap.add_argument("--trust-remote-code", action="store_true")
    args = ap.parse_args()

    engine = HFEngine(
        args.model,
        dtype=args.dtype,
        device_map=args.device_map,
        trust_remote_code=args.trust_remote_code,
        max_model_len=args.max_model_len,
        load_in_4bit=args.load_in_4bit,
        disable_thinking=args.disable_thinking,
        parse_bash_blocks=args.parse_bash_blocks,
    )
    engine.max_time = args.max_time
    srv = ThreadingHTTPServer((args.host, args.port), make_handler(engine))
    print(f"[hf_server] listening on http://{args.host}:{args.port}/v1", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()

"""Plan and start a local llama.cpp server for Desktop or Server use."""

from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path


LIBRARY = Path("/usr/lib/optycore/inference")
DEFAULT_MODEL = Path("/usr/share/optycore/models/qwen2.5-0.5b-instruct-q4_k_m.gguf")
DEVICE_LINE = re.compile(r"\s+([A-Za-z][A-Za-z0-9_.-]*): (.*) \((\d+) MiB, (\d+) MiB free\)")
VULKAN_MEMORY = re.compile(r"^ggml_vulkan: (\d+) = .*? \| uma: ([01]) \|", re.MULTILINE)
SOFTWARE_DEVICES = ("llvmpipe", "lavapipe", "swiftshader", "software rasterizer",
                    "microsoft basic render driver")
MIB = 1024 * 1024


def _cpu_quota() -> int | None:
    """Read the tightest visible cgroup quota, including parent groups."""
    limits = []
    root = Path("/sys/fs/cgroup")
    try:
        for group in Path("/proc/self/cgroup").read_text().splitlines():
            _, controllers, relative = group.split(":", 2)
            if not controllers:
                mounts = (root,)
            elif "cpu" in controllers.split(","):
                mounts = (root / "cpu", root / "cpu,cpuacct")
            else:
                continue
            for mount in mounts:
                current = mount / relative.lstrip("/")
                if not current.is_relative_to(mount) or ".." in current.parts:
                    continue
                while True:
                    try:
                        if controllers:
                            quota = int((current / "cpu.cfs_quota_us").read_text())
                            period = int((current / "cpu.cfs_period_us").read_text())
                        else:
                            quota, period = map(int, (current / "cpu.max").read_text().split())
                        if quota > 0 and period > 0:
                            limits.append(max(1, quota // period))
                    except (OSError, ValueError):
                        pass  # Missing controller or unlimited quota.
                    if current == mount:
                        break
                    current = current.parent
    except (OSError, ValueError):
        pass
    return min(limits, default=None)


def cpu_profile() -> dict[str, int]:
    try:
        available = os.sched_getaffinity(0)
    except OSError:
        available = set(range(os.cpu_count() or 1))
    siblings = set()
    for cpu in available:
        try:
            path = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list")
            topology = path.read_text().strip()
        except OSError:
            topology = ""
        siblings.add(topology or f"cpu{cpu}")
    logical = max(1, len(available))
    cores = max(1, len(siblings))
    budget = min(logical, _cpu_quota() or logical)
    return {"logical_cpus": logical, "physical_cores": cores, "cpu_budget": budget,
            "threads": min(cores, budget, 4), "batch_threads": min(budget, 12)}


def _profile_file() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "optycore" / "inference-cpu.json"


def _profile_identity(cpu: Path, model: Path, profile: dict[str, int]) -> dict:
    def file_identity(path: Path) -> list:
        info = path.stat()
        return [str(path), info.st_size, info.st_mtime_ns]

    return {"runner": file_identity(cpu), "model": file_identity(model), "cpu": profile}


def _tune_cpu(cpu: Path, model: Path, profile: dict[str, int], identity: dict, context: int) -> int:
    baseline = profile["threads"]
    capacity = min(profile["cpu_budget"], 12)
    alternatives = sorted({max(1, baseline // 2), min(profile["physical_cores"], capacity), capacity} - {baseline})
    if not alternatives:
        print(json.dumps({"threads": baseline, "reason": "One available CPU thread."}))
        return 0
    bench = cpu.with_name("llama-bench")
    candidates = [baseline, *alternatives, baseline]
    try:
        result = subprocess.run(
            [str(bench), "-m", str(model), "-ngl", "0", "-p", "0", "-n", "128", "-d", str(min(512, context - 128)),
             "-t", ",".join(map(str, candidates)), "-r", "4", "-o", "json"],
            env=runner_env(bench), capture_output=True, text=True, timeout=180, check=True,
        )
        rows = json.loads(result.stdout)
        measurements = [{"threads": row["n_threads"], "tokens_per_second": row["avg_ts"],
                         "stddev": row["stddev_ts"]} for row in rows]
        if ([row["threads"] for row in measurements] != candidates or
                any(not math.isfinite(row["tokens_per_second"]) or
                    not math.isfinite(row["stddev"]) or row["tokens_per_second"] <= 0 or
                    row["stddev"] < 0 for row in measurements)):
            raise ValueError("Invalid benchmark samples.")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        raise ValueError("CPU calibration could not finish. Check that the matching llama-bench is beside llama-server.") from exc

    baselines = (measurements[0], measurements[-1])
    winners = [row for row in measurements[1:-1] if _generation_gain(baselines, row)]
    best = max(winners, key=lambda row: row["tokens_per_second"] - row["stddev"], default=measurements[0])
    threads = best["threads"]
    path = _profile_for("cpus", identity)
    _write_profile(path, {"identity": identity, "threads": threads, "measurements": measurements})
    print(json.dumps({"threads": threads, "baseline_threads": baseline, "profile": str(path),
                      "measurements": measurements}, indent=2))
    return 0


def _write_profile(path: Path, saved: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    output = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    pending = Path(output.name)
    try:
        with output:
            json.dump(saved, output, indent=2)
            output.write("\n")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def _saved_threads(identity: dict, budget: int) -> int | None:
    for path in (_profile_for("cpus", identity), _profile_file()):
        try:
            with path.open(encoding="utf-8") as file:
                profile = json.loads(file.read(16 * 1024))
            value = profile.get("threads")
            if profile.get("identity") == identity and type(value) is int and 1 <= value <= budget:
                return value
        except (OSError, ValueError, AttributeError):
            pass
    return None


@dataclass(frozen=True)
class Device:
    name: str
    description: str
    free_mib: int


@dataclass(frozen=True)
class AcceleratorSettings:
    threads: int
    flash_attention: str = "auto"


def _profile_for(kind: str, identity: dict) -> Path:
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    return _profile_file().parent / kind / f"{key}.json"


def _saved_accelerator(identity: dict, budget: int) -> AcceleratorSettings | None:
    try:
        with _profile_for("accelerators", identity).open(encoding="utf-8") as file:
            profile = json.loads(file.read(16 * 1024))
        threads = profile["threads"]
        flash = profile["flash_attention"]
        if (profile["identity"] == identity and type(threads) is int and 1 <= threads <= budget
                and flash in ("auto", "on", "off")):
            return AcceleratorSettings(threads, flash)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def _accelerator_measurement(bench: Path, model: Path, device: Device, layers: int, context: int,
                             settings: AcceleratorSettings, batch_threads: int) -> dict:
    depth = min(512, context // 2)
    prompt = min(512, context - depth)
    repeats = 4
    command = [str(bench), "--offline", "-m", str(model), "-dev", device.name, "-ngl", str(layers),
               "-d", str(depth), "-fa", settings.flash_attention, "-r", str(repeats), "-o", "json"]
    phases = {"prompt": (prompt, 0, batch_threads), "generation": (0, 128, settings.threads)}
    flash_value = {"auto": -1, "off": 0, "on": 1}[settings.flash_attention]
    samples = {}
    for phase, (n_prompt, n_gen, threads) in phases.items():
        result = subprocess.run([*command, "-p", str(n_prompt), "-n", str(n_gen), "-t", str(threads)],
                                env=runner_env(bench), capture_output=True, text=True, timeout=120, check=True)
        row, = json.loads(result.stdout)
        mean, spread = row["avg_ts"], row["stddev_ts"]
        if (row["devices"] != device.name or (row["n_prompt"], row["n_gen"]) != (n_prompt, n_gen)
                or row["n_gpu_layers"] != layers or row["n_depth"] != depth
                or row["n_threads"] != threads or row["flash_attn"] != flash_value
                or len(row["samples_ts"]) != repeats or not math.isfinite(mean)
                or not math.isfinite(spread) or mean <= 0 or spread < 0):
            raise ValueError("Unexpected accelerator benchmark result.")
        samples[phase] = {"tokens_per_second": mean, "stddev": spread}
    return {"settings": asdict(settings), **samples}


def _generation_gain(baselines, candidate: dict) -> bool:
    baseline_mean = max(row["tokens_per_second"] for row in baselines)
    baseline_ceiling = max(row["tokens_per_second"] + row["stddev"] for row in baselines)
    candidate_mean = candidate["tokens_per_second"]
    return candidate_mean > baseline_mean * 1.05 and candidate_mean - candidate["stddev"] > baseline_ceiling


def _select_accelerator(baselines: list[dict], candidates: list[dict]) -> dict:
    def rate(row, phase):
        return row[phase]["tokens_per_second"]

    def floor(row, phase):
        return rate(row, phase) - row[phase]["stddev"]

    generation_baselines = [row["generation"] for row in baselines]
    prompt_floor = min(rate(row, "prompt") for row in baselines) * 0.95
    winners = [row for row in candidates if _generation_gain(generation_baselines, row["generation"])
               and rate(row, "prompt") >= prompt_floor]
    return max(winners, key=lambda row: floor(row, "generation"), default=baselines[0])


def _tune_accelerator(runner: Path, model: Path, device: Device, layers: int, context: int,
                      baseline: AcceleratorSettings, identity: dict) -> int:
    bench = runner.with_name("llama-bench")
    budget = identity["cpu"]["cpu_budget"]
    alternatives = [AcceleratorSettings(threads) for threads in
                    sorted({1, min(2, budget), min(6, budget)} - {baseline.threads})]
    alternatives.extend(AcceleratorSettings(baseline.threads, mode) for mode in ("on", "off"))
    samples = []
    skipped = []
    for settings in [baseline, *alternatives, baseline]:
        try:
            measurement = _accelerator_measurement(bench, model, device, layers, context,
                                                    settings, identity["batch_threads"])
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            if settings == baseline:
                raise ValueError("Accelerator calibration needs a matching llama-bench and a working device.") from exc
            skipped.append(asdict(settings))
        else:
            samples.append(measurement)
    chosen = _select_accelerator([samples[0], samples[-1]], samples[1:-1])
    path = _profile_for("accelerators", identity)
    _write_profile(path, {"identity": identity, **chosen["settings"]})
    print(json.dumps({"settings": chosen["settings"], "baseline": asdict(baseline),
                      "measurements": samples, "skipped": skipped, "profile": str(path)}, indent=2))
    return 0


def choose_device(output: str, model_bytes: int, requested: str | None,
                  *, vulkan_only: bool) -> Device | None:
    # Keep room for the default context, compute buffers, and the Desktop.
    required = (model_bytes + MIB - 1) // MIB + 768
    shared_memory = {f"Vulkan{index}": uma == "1" for index, uma in VULKAN_MEMORY.findall(output)}
    candidates = []
    for line in output.splitlines():
        match = DEVICE_LINE.fullmatch(line)
        if not match:
            continue
        name, description, _, free = match.groups()
        if (name.lower().startswith("rpc") or
                (vulkan_only and not re.fullmatch(r"Vulkan\d+", name)) or
                any(marker in description.lower() for marker in SOFTWARE_DEVICES)):
            continue
        if requested is not None:
            if name == requested:
                return Device(name, description, int(free))
        elif int(free) >= required and not shared_memory.get(name):
            candidates.append(Device(name, description, int(free)))
    return max(candidates, key=lambda device: (device.name in shared_memory, device.free_mib), default=None)


def runner_env(runner: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("LLAMA_ARG_")}
    existing = env.get("LD_LIBRARY_PATH")
    env["LD_LIBRARY_PATH"] = str(runner.parent) + (os.pathsep + existing if existing else "")
    return env


def _probe(runner: Path, timeout: int) -> str:
    bench = runner.with_name("llama-bench")
    if bench.is_file():
        try:
            probe = subprocess.run([str(bench), "--list-devices"], env=runner_env(bench),
                                   capture_output=True, text=True, errors="replace", timeout=timeout, check=True)
            return probe.stdout + "\n" + probe.stderr
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        probe = subprocess.run([str(runner), "--offline", "--list-devices"],
                               env=runner_env(runner), capture_output=True, text=True,
                               errors="replace", timeout=timeout, check=True)
    except (OSError, subprocess.SubprocessError):
        return ""
    return probe.stdout + "\n" + probe.stderr


def _find_accelerator(args, model_bytes: int) -> tuple[Path | None, Device | None]:
    directories = (args.accelerator_dir,) if args.accelerator_dir else (
        LIBRARY / "rocm", LIBRARY / "cuda", LIBRARY / "vulkan",
    )
    for directory in directories:
        runner = (directory / "llama-server").resolve()
        if not runner.is_file():
            continue
        device = choose_device(_probe(runner, args.device_probe_timeout), model_bytes, args.device,
                               vulkan_only=not args.accelerator_dir and directory.name == "vulkan")
        if device:
            return runner, device
    return None, None


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def _ready(process: subprocess.Popen, port: int, timeout: int) -> bool:
    deadline = time.monotonic() + timeout
    while process.poll() is None and time.monotonic() < deadline:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=0.25)
        try:
            connection.request("GET", "/health")
            if connection.getresponse().status == 200 and process.poll() is None:
                return True
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(0.1)
    return False


def serve(args) -> int:
    if not (1 <= args.port <= 65535 and 1 <= args.gpu_startup_timeout <= 180
            and 1 <= args.device_probe_timeout <= 120):
        raise ValueError("Use a valid port, a GPU startup timeout of 1–180 seconds and a probe timeout of 1–120 seconds.")
    if not 256 <= args.context <= 262144:
        raise ValueError("Context must be 256–262,144 tokens.")
    if args.backend == "cpu" and (args.device or args.accelerator_dir or args.tune_accelerator):
        raise ValueError("Device and accelerator directory options require the auto backend.")
    if args.gpu_layers is not None and (not args.device or not 1 <= args.gpu_layers < 2**31):
        raise ValueError("An explicit positive GPU layer count requires --device.")
    if args.tune_accelerator and args.threads is not None:
        raise ValueError("Accelerator calibration needs the automatic generation thread setting.")
    model = args.model.resolve(strict=True)
    if not model.is_file() or model.suffix.lower() != ".gguf":
        raise ValueError("Choose a local GGUF model file.")
    profile = cpu_profile()
    cpu = (args.cpu_dir / "llama-server").resolve()
    if not cpu.is_file() or not os.access(cpu, os.X_OK):
        raise ValueError("CPU llama-server is required for fallback. Use --cpu-dir for a local build.")
    identity = _profile_identity(cpu, model, profile.copy())
    if args.context != 2048:
        identity["context"] = args.context
    if args.tune_cpu:
        if args.threads is not None or args.batch_threads is not None:
            raise ValueError("CPU calibration needs the automatic thread settings.")
        return _tune_cpu(cpu, model, profile, identity, args.context)
    default_gpu_threads = profile["threads"]
    profile["threads"] = _saved_threads(identity, profile["cpu_budget"]) or profile["threads"]
    for field in ("threads", "batch_threads"):
        value = getattr(args, field)
        if value is not None:
            if not 1 <= value <= profile["cpu_budget"]:
                raise ValueError(f"{field.replace('_', ' ')} must fit the current CPU budget.")
            profile[field] = value

    gpu, device = _find_accelerator(args, model.stat().st_size) if args.backend == "auto" else (None, None)
    baseline = AcceleratorSettings(args.threads or default_gpu_threads)
    settings = baseline
    gpu_layers = args.gpu_layers if args.gpu_layers is not None else "all"
    if gpu is not None and device is not None:
        accelerator_identity = _profile_identity(gpu, model, identity["cpu"])
        accelerator_identity.update(device={"name": device.name, "description": device.description},
                                    layers=gpu_layers, context=args.context,
                                    batch_threads=profile["batch_threads"])
        if args.tune_accelerator:
            return _tune_accelerator(gpu, model, device, args.gpu_layers or 999, args.context,
                                      baseline, accelerator_identity)
        if args.threads is None:
            settings = _saved_accelerator(accelerator_identity, profile["cpu_budget"]) or baseline
    elif args.tune_accelerator:
        raise ValueError("No compatible accelerator is available for calibration.")
    if args.plan:
        print(json.dumps({**profile, "backend": "accelerator" if device else "cpu",
                          "device": device.__dict__ if device else None,
                          "requested_device": args.device, "context": args.context,
                          "accelerator_settings": asdict(settings) if device else None,
                          "gpu_layers": gpu_layers if device else 0}, indent=2))
        return 0
    with socket.socket() as check:
        if check.connect_ex(("127.0.0.1", args.port)) == 0:
            raise ValueError(f"A server is already listening on port {args.port}.")
    common = ["--model", str(model), "--alias", "opty-core-default",
              "--host", "127.0.0.1", "--port", str(args.port), "--ctx-size", str(args.context),
              "--threads-batch", str(profile["batch_threads"]), "--no-webui", "--offline"]

    def stop_on_signal(_signum, _frame):
        raise KeyboardInterrupt

    previous_handler = signal.signal(signal.SIGTERM, stop_on_signal)
    try:
        if gpu is not None and device is not None:
            for attempt in (settings, baseline) if settings != baseline else (baseline,):
                try:
                    command = [str(gpu), *common, "--threads", str(attempt.threads), "--device", device.name,
                               "--gpu-layers", str(gpu_layers)]
                    if attempt.flash_attention != "auto":
                        command.extend(("--flash-attn", attempt.flash_attention))
                    process = subprocess.Popen(command, env=runner_env(gpu))
                    try:
                        if _ready(process, args.port, args.gpu_startup_timeout):
                            print(f"OptyCore model ready on {device.name}.", file=sys.stderr, flush=True)
                            if process.wait() == 0:
                                return 0
                            break
                    finally:
                        _stop(process)
                except OSError as exc:
                    print(f"OptyCore could not start the accelerator: {exc}", file=sys.stderr)
            print("OptyCore accelerator stopped or failed to start. Switching to CPU.", file=sys.stderr)
        elif args.device:
            print("OptyCore did not find the requested device. Switching to CPU.", file=sys.stderr)

        print(f"OptyCore CPU inference: {profile['threads']} generation, "
              f"{profile['batch_threads']} prompt threads.", file=sys.stderr, flush=True)
        process = subprocess.Popen([str(cpu), *common, "--threads", str(profile["threads"]),
                                    "--device", "none", "--gpu-layers", "0"], env=runner_env(cpu))
        try:
            code = process.wait()
            return code if code >= 0 else 128 - code
        finally:
            _stop(process)
    except KeyboardInterrupt:
        return 0
    except OSError as exc:
        raise ValueError(f"Could not run local llama-server: {exc}") from exc
    finally:
        signal.signal(signal.SIGTERM, previous_handler)

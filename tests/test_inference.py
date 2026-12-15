"""Regression checks for inference device selection and calibration."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from optycore import inference
from optycore.cli import build_parser
from optycore.inference import MIB, AcceleratorSettings, choose_device


class InferenceTests(unittest.TestCase):
    def test_auto_ignores_software_vulkan_and_checks_device_memory(self):
        output = """Available devices:
  Vulkan0: llvmpipe (LLVM) (16000 MiB, 16000 MiB free)
  Vulkan1: Integrated GPU (8000 MiB, 700 MiB free)
  Vulkan2: Discrete GPU (16000 MiB, 9000 MiB free)
  CUDA0: Other GPU (24000 MiB, 23000 MiB free)
"""
        choice = choose_device(output, 400 * MIB, None, vulkan_only=True)
        self.assertEqual(choice.name, "Vulkan2")
        self.assertIsNone(choose_device(output, 10000 * MIB, None, vulkan_only=True))
        self.assertEqual(choose_device(output, 400 * MIB, "CUDA0", vulkan_only=False).name, "CUDA0")
        self.assertIsNone(choose_device(output, 400 * MIB, "Vulkan0", vulkan_only=False))

    def test_auto_prefers_dedicated_memory_when_both_vulkan_devices_fit(self):
        output = """Available devices:
  Vulkan0: Integrated GPU (16000 MiB, 14000 MiB free)
  Vulkan1: Discrete GPU (8000 MiB, 7000 MiB free)
ggml_vulkan: 0 = Integrated GPU | uma: 1 | rebar: 1
ggml_vulkan: 1 = Discrete GPU | uma: 0 | rebar: 1
"""
        self.assertEqual(choose_device(output, 400 * MIB, None, vulkan_only=True).name, "Vulkan1")
        # Higher free shared memory cannot displace CPU when the discrete card is too small.
        self.assertIsNone(choose_device(output, 8000 * MIB, None, vulkan_only=True))
        self.assertEqual(choose_device(output, 400 * MIB, "Vulkan0", vulkan_only=True).name, "Vulkan0")

    def test_accelerator_requires_a_measured_generation_gain_and_retains_prompt_speed(self):
        def result(threads, gen, spread, prompt):
            return {"settings": {"threads": threads, "flash_attention": "auto"},
                    "generation": {"tokens_per_second": gen, "stddev": spread},
                    "prompt": {"tokens_per_second": prompt, "stddev": 2}}

        baseline = result(4, 100, 2, 500)
        hotter_baseline = result(4, 103, 2, 510)
        noisy = result(1, 120, 16, 500)
        slow_prompt = result(2, 125, 3, 440)
        faster = result(6, 118, 3, 490)
        baselines = [baseline, hotter_baseline]
        self.assertIs(inference._select_accelerator(baselines, [noisy, slow_prompt]), baseline)
        self.assertIs(inference._select_accelerator(baselines, [noisy, slow_prompt, faster]), faster)

    def test_accelerator_profiles_are_scoped_and_thread_overrides_win(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("cpu", "rocm"):
                runner = root / name / "llama-server"
                runner.parent.mkdir()
                runner.touch()
                runner.chmod(0o755)
            model = root / "model.gguf"
            model.write_bytes(b"GGUF")
            output = "  ROCm0: AMD Radeon RX 9060 XT (16000 MiB, 10000 MiB free)"
            cpu = {"logical_cpus": 8, "physical_cores": 4, "cpu_budget": 8, "threads": 4, "batch_threads": 8}
            profile = root / "config/inference-cpu.json"
            with patch.object(inference, "LIBRARY", root), patch.object(inference, "_probe", return_value=output), \
                    patch.object(inference, "_profile_file", return_value=profile), \
                    patch.object(inference, "cpu_profile", side_effect=lambda: cpu.copy()):
                identity = inference._profile_identity(root / "rocm/llama-server", model, cpu)
                identity.update(device={"name": "ROCm0", "description": "AMD Radeon RX 9060 XT"},
                                layers="all", context=2048, batch_threads=8)
                inference._write_profile(inference._profile_for("accelerators", identity),
                                         {"identity": identity, "threads": 2, "flash_attention": "off"})
                self.assertEqual(inference._saved_accelerator(identity, 8), AcceleratorSettings(2, "off"))
                self.assertIsNone(inference._saved_accelerator({**identity, "context": 4096}, 8))
                parser = build_parser()
                cmd = ["inference-serve", "--plan", "--cpu-dir", str(root / "cpu"), "--model", str(model)]
                with contextlib.redirect_stdout(io.StringIO()) as stream:
                    inference.serve(parser.parse_args(cmd))
                self.assertEqual(json.loads(stream.getvalue())["accelerator_settings"],
                                 {"threads": 2, "flash_attention": "off"})
                with contextlib.redirect_stdout(io.StringIO()) as stream:
                    inference.serve(parser.parse_args([*cmd, "--threads", "6"]))
                self.assertEqual(json.loads(stream.getvalue())["accelerator_settings"],
                                 {"threads": 6, "flash_attention": "auto"})
                with patch("optycore.inference.socket.socket.connect_ex", return_value=111), \
                        patch.object(inference, "_ready", side_effect=[False, True]), \
                        patch("optycore.inference.subprocess.Popen") as popen, \
                        contextlib.redirect_stderr(io.StringIO()):
                    popen.return_value.poll.return_value = 0
                    popen.return_value.wait.return_value = 0
                    self.assertEqual(inference.serve(parser.parse_args(cmd[:1] + cmd[2:])), 0)
                    tuned, default = [call.args[0] for call in popen.call_args_list]
                    self.assertEqual(tuned[:1], default[:1])
                    self.assertEqual(tuned[-2:], ["--flash-attn", "off"])
                    self.assertNotIn("--flash-attn", default)

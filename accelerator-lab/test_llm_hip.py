import unittest
import sys
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
from optycore.llm_hip import plan,devices,verify_offload

def model(size=8*1024**3):
    return {"architecture":"llama","file_bytes":size,"metadata":{
        "llama.block_count":40,"llama.attention.head_count":32,
        "llama.attention.head_count_kv":8,"llama.embedding_length":4096,
        "llama.context_length":32768}}

class HIPLLMTests(unittest.TestCase):
    def test_full_and_hybrid(self):
        full=plan(model(),16000,4096)
        self.assertEqual(full["gpu_layers"],41)
        self.assertFalse(full["hybrid"])
        large=model(20*1024**3)
        with self.assertRaises(ValueError): plan(large,16000,4096)
        hybrid=plan(large,16000,4096,allow_hybrid=True)
        self.assertTrue(hybrid["hybrid"])
        self.assertGreater(hybrid["gpu_layers"],0)
        self.assertLess(hybrid["gpu_layers"],41)
    def test_context_and_cache(self):
        self.assertLess(plan(model(),16000,4096,cache="q8_0")["estimated_kv_mib"],
                        plan(model(),16000,4096)["estimated_kv_mib"])
        for c in (0,65536):
            with self.assertRaises(ValueError): plan(model(),16000,c)
    def test_offload(self):
        self.assertTrue(verify_offload("load_tensors: offloaded 41/41 layers to GPU",41)["all_layers"])
        for log in ("no GPU", "offloaded 0/41 layers to GPU","offloaded 10/41 layers to GPU"):
            with self.assertRaises(RuntimeError): verify_offload(log,20)
    @patch("optycore.llm_hip.subprocess.run")
    def test_device_discovery_excludes_other_backends(self,run):
        run.return_value=SimpleNamespace(returncode=0,stderr="",stdout="Available devices:\n ROCm0: AMD Radeon RX 9060 XT (16304 MiB, 16158 MiB free)\n Vulkan0: AMD (123 MiB, 1 MiB free)")
        self.assertEqual(devices(Path(sys.executable),{})[0]["free_mib"],16158)
        self.assertEqual(len(devices(Path(sys.executable),{})),1)


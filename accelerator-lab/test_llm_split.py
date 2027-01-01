import struct
import tempfile
import unittest
from pathlib import Path
from optycore.llm_hip import read_model
from optycore.llm_benchmark import suite

def shard(path,index,count=2,total=5,tensors=2,arch=True):
    entries={"split.no":(4,index),"split.count":(4,count),"split.tensors.count":(4,total)}
    if arch: entries["general.architecture"]=(8,"llama")
    def string(v):
        b=v.encode();return struct.pack("<Q",len(b))+b
    data=b"GGUF"+struct.pack("<IQQ",3,tensors,len(entries))
    for k,(kind,value) in entries.items():
        data+=string(k)+struct.pack("<I",kind)+(string(value) if kind==8 else struct.pack("<I",value))
    path.write_bytes(data)

class SplitTests(unittest.TestCase):
    def test_complete_set(self):
        with tempfile.TemporaryDirectory() as d:
            first=Path(d)/"q-00001-of-00002.gguf"
            second=Path(d)/"q-00002-of-00002.gguf"
            shard(first,0)
            shard(second,1,tensors=3,arch=False)
            m=read_model(first)
            self.assertEqual(m["shard_count"],2)
            self.assertEqual(m["tensor_count"],5)
            self.assertEqual(m["file_bytes"],first.stat().st_size+second.stat().st_size)
            shard(second,0,tensors=3,arch=False)
            with self.assertRaises(ValueError):read_model(first)
            second.unlink()
            with self.assertRaises(ValueError):read_model(first)
    def test_missing_benchmark(self):
        r=suite(Path("not-used"),{},"ROCm0",{})
        self.assertFalse(r["all_passed"])
        self.assertEqual([x["status"] for x in r["results"]],["missing_weights"]*3)

class AdaptiveTests(unittest.TestCase):
    def test_only_allocation_retry(self):
        from unittest.mock import patch
        from optycore.llm_hip import complete_adaptive
        placement={"gpu_layers":25,"model_layers":24}
        with patch("optycore.llm_hip.complete",side_effect=[RuntimeError("allocating buffer: out of memory"),{"runtime_verified":True}]) as fn:
            result=complete_adaptive(None,None,"ROCm0",placement,{},"prompt",allow_hybrid=True)
            self.assertEqual([x["requested_gpu_layers"] for x in result["attempts"]],[25,12])
            self.assertEqual(fn.call_count,2)
        with patch("optycore.llm_hip.complete",side_effect=RuntimeError("allocating buffer: out of memory")) as fn:
            with self.assertRaises(RuntimeError):complete_adaptive(None,None,"ROCm0",placement,{},"prompt")
            self.assertEqual(fn.call_count,1)
        with patch("optycore.llm_hip.complete",side_effect=RuntimeError("invalid model")) as fn:
            with self.assertRaises(RuntimeError):complete_adaptive(None,None,"ROCm0",placement,{},"prompt",allow_hybrid=True)
            self.assertEqual(fn.call_count,1)

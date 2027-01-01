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

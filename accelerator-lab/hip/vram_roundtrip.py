import argparse,ctypes as C,hashlib,json,os
from pathlib import Path
from optycore.accelerator_hip import HIP

def run(index,mib):
    if not 1<=mib<=128:raise ValueError("use 1-128 MiB")
    hip=HIP()
    name=hip.device(index)
    hip.check(hip.select(index))
    get=hip.lib.hipMemGetInfo
    get.argtypes=[C.POINTER(C.c_size_t),C.POINTER(C.c_size_t)]
    get.restype=C.c_int
    def info():
        free,total=C.c_size_t(),C.c_size_t()
        hip.check(get(C.byref(free),C.byref(total)))
        return {"free_bytes":free.value,"total_bytes":total.value}
    before=info()
    size=mib*1024*1024
    if before["free_bytes"]<size+256*1024*1024:raise RuntimeError("insufficient free VRAM")
    # Deterministic nonzero bytes, entire allocation exercised.
    data=bytes(range(256))*(size//256)
    src=C.create_string_buffer(data,size)
    dst=C.create_string_buffer(size)
    device=hip.buffer(size)
    try:
        allocated=info()
        hip.check(hip.copy(device,src,size,1))
        hip.check(hip.sync())
        hip.check(hip.copy(dst,device,size,2))
        hip.check(hip.sync())
        digest=hashlib.sha256(data).hexdigest()
        assert hashlib.sha256(dst.raw).hexdigest()==digest
    finally:
        hip.check(hip.free(device))
    return {"device":name,"backend":"HIP Windows host driver","allocation_bytes":size,"before":before,
            "allocated":allocated,"after_release":info(),"sha256":digest,"full_roundtrip":"passed"}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--device",type=int,default=0)
    p.add_argument("--mib",type=int,default=64)
    p.add_argument("--dll-dir",type=Path)
    a=p.parse_args()
    dll=os.add_dll_directory(str(a.dll_dir.resolve())) if a.dll_dir and os.name=="nt" else None
    try:print(json.dumps(run(a.device,a.mib),indent=2))
    finally:
        if dll:dll.close()

"""AMD HIP module backend; requires a trusted device-specific compiled code object."""
import ctypes as C
import os
from pathlib import Path
from .accelerator import validate, _integer


class HIP:
    def __init__(self):
        names = ("amdhip64_7.dll", "amdhip64_6.dll") if os.name == "nt" else ("libamdhip64.so.7", "libamdhip64.so.6", "libamdhip64.so")
        for name in names:
            try:
                self.lib = C.CDLL(name)
                break
            except OSError:
                continue
        else:
            raise ValueError("AMD HIP runtime not found")
        P,I,U,S = C.c_void_p,C.c_int,C.c_uint,C.c_size_t
        def bind(name, *args):
            f=getattr(self.lib,name); f.argtypes=list(args); f.restype=I
            return f
        self.count=bind("hipGetDeviceCount",C.POINTER(I))
        self.name=bind("hipDeviceGetName",P,I,I)
        self.select=bind("hipSetDevice",I)
        self.malloc=bind("hipMalloc",C.POINTER(P),S)
        self.free=bind("hipFree",P)
        self.copy=bind("hipMemcpy",P,P,S,I)
        self.sync=bind("hipDeviceSynchronize")
        self.load=bind("hipModuleLoad",C.POINTER(P),C.c_char_p)
        self.function=bind("hipModuleGetFunction",C.POINTER(P),P,C.c_char_p)
        self.unload=bind("hipModuleUnload",P)
        self.launch=bind("hipModuleLaunchKernel",P,U,U,U,U,U,U,U,P,P,P)

    @staticmethod
    def check(code):
        if code:
            raise ValueError(f"HIP operation failed with status {code}")

    def device(self,index):
        n=C.c_int(); self.check(self.count(C.byref(n)))
        if type(index) is not int or not 0<=index<n.value:
            raise ValueError("HIP GPU index unavailable; no implicit fallback")
        self.check(self.select(index))
        name=C.create_string_buffer(256)
        self.check(self.name(name,len(name),index))
        return name.value.decode(errors="replace")

    def buffer(self,size):
        p=C.c_void_p(); self.check(self.malloc(C.byref(p),size)); return p


def memory_probe(index=0):
    """Run an actual host/device round trip; this is not inference."""
    hip=HIP(); name=hip.device(index)
    src=(C.c_int32*4)(-128,0,127,1234567); dest=(C.c_int32*4)()
    p=hip.buffer(C.sizeof(src))
    try:
        hip.check(hip.copy(p,src,C.sizeof(src),1))
        hip.check(hip.copy(dest,p,C.sizeof(dest),2))
        if list(src)!=list(dest): raise ValueError("HIP memory round trip mismatch")
        return {"device":name,"memory_roundtrip":"passed","inference_tested":False}
    finally:
        hip.free(p)


def run_hip(plan, inputs, code_object, index=0):
    validate(plan)
    if not isinstance(inputs,(list,tuple)) or len(inputs)!=plan["inputs"] or not all(_integer(v,-128,127) for v in inputs):
        raise ValueError("expected signed int8 input vector")
    path=Path(code_object)
    if not path.is_file() or path.suffix.lower() not in (".hsaco",".co"):
        raise ValueError("pass a trusted locally built HIP code object (.hsaco or .co)")
    hip=HIP(); name=hip.device(index)
    P,I=C.c_void_p,C.c_int32
    module=P(); kernel=P()
    hip.check(hip.load(C.byref(module),os.fsencode(path.resolve())))
    mem=[]
    def alloc(size):
        p=hip.buffer(size); mem.append(p); return p
    def upload(values,ctype):
        arr=(ctype*len(values))(*values); p=alloc(C.sizeof(arr))
        hip.check(hip.copy(p,arr,C.sizeof(arr),1)); return p
    try:
        hip.check(hip.function(C.byref(kernel),module,b"optycore_dense"))
        x=upload(inputs,I)
        for layer in plan["layers"]:
            m=layer["outputs"]
            w=upload([v for row in layer["weights"] for v in row],C.c_int8)
            b=upload(layer["bias"],I); y=alloc(m*4)
            args=[P(x.value),P(w.value),P(b.value),P(y.value),I(layer["inputs"]),I(m),
                  I(layer["multiplier"] or 0),I(int(layer["activation"]=="relu"))]
            params=(P*len(args))(*(C.cast(C.byref(v),P) for v in args))
            hip.check(hip.launch(kernel,(m+63)//64,1,1,64,1,1,0,None,params,None))
            hip.check(hip.sync()); x=y
        result=(I*plan["outputs"])()
        hip.check(hip.copy(result,x,C.sizeof(result),2))
        return {"backend":"amd-hip","hardware_accelerated":True,"device":name,
                "accumulators":list(result),"output_scale":plan["layers"][-1]["output_scale"]}
    finally:
        hip.sync()
        for p in reversed(mem): hip.free(p)
        hip.unload(module)

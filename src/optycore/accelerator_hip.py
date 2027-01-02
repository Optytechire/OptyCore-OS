"""AMD HIP module backend; requires a trusted device-specific compiled code object."""
import ctypes as C
import copy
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


class HIPNetwork:
    """Single-caller context with resident immutable weights and reusable device buffers."""
    def __init__(self,plan,code_object,index=0):
        self.plan=validate(copy.deepcopy(plan))
        path=Path(code_object)
        if not path.is_file() or path.suffix.lower() not in (".hsaco",".co"):
            raise ValueError("pass a trusted locally built HIP code object (.hsaco or .co)")
        self.hip=HIP(); self.index=index; self.name=self.hip.device(index)
        self.module=C.c_void_p(); self.kernel=C.c_void_p()
        self.mem=[]; self.layers=[]; self.closed=False
        try:
            self.hip.check(self.hip.load(C.byref(self.module),os.fsencode(path.resolve())))
            self.hip.check(self.hip.function(C.byref(self.kernel),self.module,b"optycore_dense"))
            self.input=self.alloc(self.plan["inputs"]*4)
            for layer in self.plan["layers"]:
                m=layer["outputs"]
                w=self.upload([v for row in layer["weights"] for v in row],C.c_int8)
                b=self.upload(layer["bias"],C.c_int32); y=self.alloc(m*4)
                self.layers.append((w,b,y,layer))
        except Exception:
            self.close()
            raise

    def alloc(self,size):
        p=self.hip.buffer(size); self.mem.append(p); return p

    def upload(self,values,ctype):
        arr=(ctype*len(values))(*values); p=self.alloc(C.sizeof(arr))
        self.hip.check(self.hip.copy(p,arr,C.sizeof(arr),1)); return p

    def infer(self,inputs):
        if self.closed: raise ValueError("HIP network is closed")
        if not isinstance(inputs,(list,tuple)) or len(inputs)!=self.plan["inputs"] or not all(_integer(v,-128,127) for v in inputs):
            raise ValueError("expected signed int8 input vector")
        hip=self.hip; hip.check(hip.select(self.index))
        P,I=C.c_void_p,C.c_int32
        arr=(I*len(inputs))(*inputs)
        hip.check(hip.copy(self.input,arr,C.sizeof(arr),1))
        x=self.input
        for w,b,y,layer in self.layers:
            m=layer["outputs"]
            args=[P(x.value),P(w.value),P(b.value),P(y.value),I(layer["inputs"]),I(m),
                  I(layer["multiplier"] or 0),I(int(layer["activation"]=="relu"))]
            params=(P*len(args))(*(C.cast(C.byref(v),P) for v in args))
            hip.check(hip.launch(self.kernel,(m+63)//64,1,1,64,1,1,0,None,params,None))
            x=y
        hip.check(hip.sync())
        result=(I*self.plan["outputs"])()
        hip.check(hip.copy(result,x,C.sizeof(result),2))
        return {"backend":"amd-hip","hardware_accelerated":True,"device":self.name,
                "accumulators":list(result),"output_scale":self.plan["layers"][-1]["output_scale"]}

    def close(self):
        if self.closed: return
        self.closed=True
        self.hip.select(self.index)
        self.hip.sync()
        for p in reversed(self.mem): self.hip.free(p)
        self.mem.clear()
        if self.module.value: self.hip.unload(self.module)

    def __enter__(self): return self
    def __exit__(self,*args): self.close()


def run_hip(plan,inputs,code_object,index=0):
    with HIPNetwork(plan,code_object,index) as session:
        return session.infer(inputs)

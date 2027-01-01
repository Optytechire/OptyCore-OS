"""Windows diagnostic: execute the shipped OpenCL kernel using the installed ICD.

Does not install packages or drivers. Tests kernel parity, not PyOpenCL bindings.
"""
import ctypes as C
import json
import random
from pathlib import Path
from network import compile_network
from optycore.accelerator import run
from optycore.accelerator_opencl import KERNEL


def main():
    cl = C.WinDLL("OpenCL.dll")
    P, I, U, S, L = C.c_void_p, C.c_int, C.c_uint, C.c_size_t, C.c_ulonglong
    def api(name, result, *args):
        f = getattr(cl, name)
        f.restype, f.argtypes = result, list(args)
        return f
    def check(code):
        if code != 0:
            raise RuntimeError(f"OpenCL error {code}")
    platforms = api("clGetPlatformIDs", I, U, P, P)
    devices = api("clGetDeviceIDs", I, P, L, U, P, P)
    info = api("clGetDeviceInfo", I, P, U, S, P, P)
    create_context = api("clCreateContext", P, P, U, P, P, P, P)
    create_queue = api("clCreateCommandQueue", P, P, P, L, P)
    create_program = api("clCreateProgramWithSource", P, P, U, P, P, P)
    build = api("clBuildProgram", I, P, U, P, C.c_char_p, P, P)
    buildinfo = api("clGetProgramBuildInfo", I, P, P, U, S, P, P)
    create_kernel = api("clCreateKernel", P, P, C.c_char_p, P)
    create_buffer = api("clCreateBuffer", P, P, L, S, P, P)
    setarg = api("clSetKernelArg", I, P, U, S, P)
    enqueue = api("clEnqueueNDRangeKernel", I, P, P, U, P, P, P, U, P, P)
    read = api("clEnqueueReadBuffer", I, P, P, U, S, S, P, U, P, P)
    finish = api("clFinish", I, P)
    releases = {k:api("clRelease"+k,I,P) for k in ("MemObject","Kernel","Program","CommandQueue","Context")}
    count=U(); check(platforms(0,None,C.byref(count)))
    ps=(P*count.value)(); check(platforms(count,ps,None))
    candidates=[]
    for platform in ps:
        n=U()
        if devices(platform,4,0,None,C.byref(n)) != 0: continue
        ds=(P*n.value)(); check(devices(platform,4,n,ds,None))
        for dev in ds:
            vendor=U(); check(info(dev,0x1001,C.sizeof(vendor),C.byref(vendor),None))
            if vendor.value != 0x1002: continue
            sz=S(); check(info(dev,0x102b,0,None,C.byref(sz)))
            name=C.create_string_buffer(sz.value); check(info(dev,0x102b,sz,name,None))
            candidates.append((dev,name.value.decode(errors="replace")))
    if not candidates: raise RuntimeError("No AMD GPU found")
    dev,name=candidates[0]; dev_arr=(P*1)(dev); err=I()
    resources=[]
    def own(kind, handle):
        check(err.value)
        if not handle: raise RuntimeError("OpenCL returned null handle")
        resources.append((kind,handle)); return handle
    try:
        ctx=own("Context",create_context(None,1,dev_arr,None,None,C.byref(err)))
        queue=own("CommandQueue",create_queue(ctx,dev,0,C.byref(err)))
        src=(C.c_char_p*1)(KERNEL.encode())
        prog=own("Program",create_program(ctx,1,src,None,C.byref(err)))
        rc=build(prog,1,dev_arr,b"-cl-std=CL1.2",None,None)
        if rc:
            size=S(); check(buildinfo(prog,dev,0x1183,0,None,C.byref(size)))
            buf=C.create_string_buffer(size.value); check(buildinfo(prog,dev,0x1183,size,buf,None))
            raise RuntimeError(buf.value.decode(errors="replace"))
        kernel=own("Kernel",create_kernel(prog,b"dense",C.byref(err)))
        plan=compile_network(json.loads((Path(__file__).parent/"examples/network.json").read_text()))
        rng=random.Random(42)
        vectors=[[4,-4],[-128,127],[127,-128],[0,0]]+[[rng.randint(-128,127),rng.randint(-128,127)] for _ in range(128)]
        for vec in vectors:
            memory=[]
            def buffer(values, ctype, flags):
                arr=(ctype*len(values))(*values)
                h=create_buffer(ctx,flags|32,C.sizeof(arr),arr,C.byref(err))
                check(err.value); memory.append(h); return h
            try:
                x=buffer(vec,I,4)
                for layer in plan["layers"]:
                    m=layer["outputs"]
                    w=buffer([v for row in layer["weights"] for v in row],C.c_int8,4)
                    b=buffer(layer["bias"],I,4)
                    y=create_buffer(ctx,1,4*m,None,C.byref(err)); check(err.value); memory.append(y)
                    args=[P(x),P(w),P(b),P(y),I(layer["inputs"]),I(layer["multiplier"] or 0),I(int(layer["activation"]=="relu"))]
                    for j,arg in enumerate(args): check(setarg(kernel,j,C.sizeof(arg),C.byref(arg)))
                    size=S(m); check(enqueue(queue,kernel,1,None,C.byref(size),None,0,None,None)); x=y
                result=(I*plan["outputs"])()
                check(read(queue,x,1,0,C.sizeof(result),result,0,None,None))
                if list(result)!=run(plan,vec)["accumulators"]:
                    raise RuntimeError(f"Mismatch for {vec}: {list(result)}")
            finally:
                finish(queue)
                for h in reversed(memory): releases["MemObject"](h)
        print(f"PASS: {len(vectors)} vectors on {name}; native OpenCL kernel parity")
    finally:
        for kind,h in reversed(resources): releases[kind](h)


if __name__=="__main__":
    main()


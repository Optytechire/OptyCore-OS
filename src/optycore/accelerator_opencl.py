"""Optional AMD GPU OpenCL backend for validated OptyCore INT8 networks."""
from .accelerator import validate, _integer

KERNEL = r"""
__kernel void dense(__global const int *x,
                    __global const char *weights,
                    __global const int *bias,
                    __global int *y,
                    int n, int multiplier, int relu) {
    size_t i = get_global_id(0);
    int acc = bias[i];
    for (int j = 0; j < n; ++j)
        acc += x[j] * (int)weights[i*n+j];
    if (multiplier != 0) {
        long product = (long)acc * (long)multiplier;
        long magnitude = ((product < 0 ? -product : product) + 8388608L) >> 24;
        long q = product < 0 ? -magnitude : magnitude;
        acc = (int)clamp(q, relu ? 0L : -128L, 127L);
    }
    y[i] = acc;
}
"""


def _dependencies():
    try:
        import numpy as np
        import pyopencl as cl
    except ImportError as exc:
        raise ValueError("OpenCL backend requires optional numpy and pyopencl packages") from exc
    return np, cl


def _select(cl, backend, index):
    if backend not in ("amd-opencl", "opencl-reference") or type(index) is not int or index < 0:
        raise ValueError("invalid OpenCL backend or device index")
    candidates = []
    for platform in cl.get_platforms():
        for dev in platform.get_devices():
            if backend == "amd-opencl":
                match = dev.vendor_id == 0x1002 and bool(dev.type & cl.device_type.GPU)
            else:
                match = bool(dev.type & cl.device_type.CPU)
            if match and dev.available and dev.compiler_available:
                candidates.append(dev)
    if index >= len(candidates):
        raise ValueError(f"No matching {backend} device at index {index}; no implicit fallback")
    return candidates[index]


class OpenCLNetwork:
    """Keep immutable model weights on a selected device for repeated inference."""
    def __init__(self, plan, backend="amd-opencl", index=0):
        validate(plan)
        self.plan = plan
        np, cl = _dependencies()
        self.np, self.cl = np, cl
        self.backend = backend
        try:
            self.device = _select(cl, backend, index)
            self.context = cl.Context([self.device])
            self.queue = cl.CommandQueue(self.context)
            self.program = cl.Program(self.context, KERNEL).build(options=["-cl-std=CL1.2"])
            self.kernel = cl.Kernel(self.program, "dense")
            mf = cl.mem_flags
            self.layers = []
            for layer in plan["layers"]:
                w = np.asarray(layer["weights"], dtype=np.int8).reshape(-1)
                b = np.asarray(layer["bias"], dtype=np.int32)
                self.layers.append((
                    cl.Buffer(self.context, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=w),
                    cl.Buffer(self.context, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=b),
                    layer["inputs"], layer["outputs"], layer["multiplier"] or 0,
                    int(layer["activation"] == "relu")))
        except cl.Error as exc:
            raise ValueError(f"OpenCL initialization failed: {exc}") from exc

    def infer(self, inputs):
        if not isinstance(inputs, (list, tuple)) or len(inputs) != self.plan["inputs"] or not all(_integer(x,-128,127) for x in inputs):
            raise ValueError("expected signed int8 input vector")
        cl, np = self.cl, self.np
        mf = cl.mem_flags
        try:
            current = cl.Buffer(self.context, mf.READ_ONLY|mf.COPY_HOST_PTR,
                                hostbuf=np.asarray(inputs, dtype=np.int32))
            for w,b,n,m,mul,relu in self.layers:
                out = cl.Buffer(self.context, mf.READ_WRITE, m*4)
                self.kernel(self.queue, (m,), None, current,w,b,out,
                            np.int32(n),np.int32(mul),np.int32(relu))
                current = out
            result = np.empty(self.plan["outputs"], dtype=np.int32)
            cl.enqueue_copy(self.queue,result,current).wait()
        except cl.Error as exc:
            raise ValueError(f"OpenCL inference failed: {exc}") from exc
        return {"backend": self.backend, "hardware_accelerated": self.backend == "amd-opencl",
                "device": self.device.name.strip(), "vendor": self.device.vendor.strip(),
                "accumulators": result.tolist(),
                "output_scale": self.plan["layers"][-1]["output_scale"]}

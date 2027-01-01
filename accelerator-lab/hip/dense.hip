#include <hip/hip_runtime.h>
#include <stdint.h>

extern "C" __global__ void optycore_dense(const int32_t *x,
          const int8_t *weights, const int32_t *bias, int32_t *y,
          int32_t n, int32_t m, int32_t multiplier, int32_t relu) {
    unsigned i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= (unsigned)m) return;
    int32_t acc = bias[i];
    for (int j = 0; j < n; ++j) acc += x[j] * (int32_t)weights[i*n+j];
    if (multiplier) {
        int64_t p = (int64_t)acc * multiplier;
        int64_t q = ((p < 0 ? -p : p) + (1LL<<23)) >> 24;
        if (p < 0) q = -q;
        if (q > 127) q = 127;
        if (q < (relu ? 0 : -128)) q = relu ? 0 : -128;
        acc = (int32_t)q;
    }
    y[i] = acc;
}

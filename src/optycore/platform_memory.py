"""Reference platform profiles for OptyCore capacity planning; not device detection."""
from .unified_memory import GIB, allocate_pool

PROFILES={
    "versal-2ve3858":{"vendor":"AMD","reference":"VEK385","nominal_gib":20,"gpu_limit_gib":None,
        "backend":"versal-aie-future","bandwidth_gbs":170.66,"layout":"bare_soc_review",
        "source":"https://docs.amd.com/r/en-US/ug1712-vek385-eval-bd/LPDDR5X-Component-Memory"},
    "ryzen-ai-max-pro-495":{"vendor":"AMD","reference":"Ryzen AI Halo","nominal_gib":192,"gpu_limit_gib":160,
        "backend":"rocm","architecture":"gfx1151","bandwidth_gbs":273,"layout":"oem_board_documents_required",
        "source":"https://www.amd.com/en/products/processors/desktops/ryzen/ryzen-ai-halo/ryzen-ai-max-plus-pro-495.html",
        "gpu_limit_source":"https://www.amd.com/en/blogs/2026/amd-powers-next-generation-agent-computers-with-new-ryzen-ai-hal.html"},
    "nvidia-gb10":{"vendor":"NVIDIA","reference":"DGX Spark","nominal_gib":128,"gpu_limit_gib":None,
        "backend":"cuda","bandwidth_gbs":273,"layout":"oem_board_documents_required",
        "source":"https://docs.nvidia.com/dgx/dgx-spark/hardware.html"},
    "nvidia-thor-t5000":{"vendor":"NVIDIA","reference":"Jetson T5000 P3834","nominal_gib":128,"gpu_limit_gib":None,
        "backend":"cuda","bandwidth_gbs":273,"layout":"system_on_module_custom_carrier",
        "source":"https://www.nvidia.com/en-gb/autonomous-machines/embedded-systems/jetson-thor/"}
}

def plan_profile(profile_id,*,system_reserved_bytes,weight_bytes,kv_bytes,workspace_bytes,
                 observed_capacity_bytes=None,observed_gpu_available_bytes=None):
    """Estimate separate physical and GPU-accessible budgets without double counting.
    
    Nominal marketed GB used as a planning GiB scenario only. OS/driver
    measurements must replace nominal data for a real deployment.
    """
    if profile_id not in PROFILES:raise ValueError("Unknown reference platform.")
    p=PROFILES[profile_id]
    for v in (observed_capacity_bytes,observed_gpu_available_bytes):
        if v is not None and (type(v) is not int or v<=0):
            raise ValueError("Observed memory sizes must be positive integer bytes.")
    capacity=p["nominal_gib"]*GIB if observed_capacity_bytes is None else observed_capacity_bytes
    if capacity>p["nominal_gib"]*GIB:
        raise ValueError("Observed capacity exceeds selected reference configuration.")
    pool=allocate_pool(capacity_bytes=capacity,system_reserved_bytes=system_reserved_bytes,
                    weight_bytes=weight_bytes,kv_bytes=kv_bytes,workspace_bytes=workspace_bytes)
    working_set=weight_bytes+kv_bytes+workspace_bytes
    vendor_limit=p["gpu_limit_gib"]
    limits=[capacity-system_reserved_bytes]
    if vendor_limit is not None:limits.append(vendor_limit*GIB)
    if observed_gpu_available_bytes is not None:limits.append(observed_gpu_available_bytes)
    bound=min(limits)
    if working_set>bound:
        raise ValueError("Full accelerator working set exceeds accessible memory budget.")
    return dict(pool,profile=profile_id,backend=p["backend"],full_working_set_bytes=working_set,
                accelerator_budget_upper_bound_bytes=bound,
                observed_capacity=observed_capacity_bytes is not None,
                observed_accelerator_budget=observed_gpu_available_bytes is not None,
                runtime_verified=False)

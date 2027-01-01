"""Memory allocation accounting for a shared physical SoC pool (not a driver)."""
GIB=1024**3

def allocate_pool(*,capacity_bytes,system_reserved_bytes,weight_bytes,kv_bytes,workspace_bytes):
    values=(capacity_bytes,system_reserved_bytes,weight_bytes,kv_bytes,workspace_bytes)
    if any(type(x) is not int or x<0 for x in values) or capacity_bytes==0:
        raise ValueError("All sizes must be nonnegative integer bytes and capacity must be positive.")
    used=sum(values[1:])
    if used>capacity_bytes:
        raise ValueError("Shared pool cannot fit requested allocation without paging or reducing model/context.")
    return {"capacity_bytes":capacity_bytes,"used_bytes":used,"remaining_bytes":capacity_bytes-used,
            "weight_bytes":weight_bytes,"kv_bytes":kv_bytes,"workspace_bytes":workspace_bytes,
            "system_reserved_bytes":system_reserved_bytes,"planned_weight_allocations":1,
            "estimate_only":True,"hardware_verified":False}


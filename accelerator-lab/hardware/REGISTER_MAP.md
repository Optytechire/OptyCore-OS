# Fixed-model fixture register contract (v1 draft)

The logical interface is implemented by `rtl/fixture_mmio.sv`. It is not a
PCIe endpoint, AXI-Lite implementation, driver or physical register mapping.
A future bridge must translate host requests, enforce access width/alignment,
and implement reset and clock-domain crossing as appropriate.

Single clock; one outstanding 32-bit request/response. A request transfers on
`req_valid && req_ready`, a response on `rsp_valid && rsp_ready`, on a rising
edge with reset low. Held responses are stable under backpressure. Accesses
to undefined addresses, invalid commands or read-only registers return
`rsp_error=1`; no side effect occurs.

| Byte offset | Name | Access | Definition |
|---|---|---|---|
| 0x00 | ID | RO | 0x4F505459 (OPTY) |
| 0x04 | VERSION | RO | 1 |
| 0x08 | STATUS | RO | bit 0: result valid; upper bits zero |
| 0x0C | INPUT | RW | x0 bits 7:0, x1 bits 15:8; upper bits must be zero |
| 0x10 | COMMAND | WO | 1 = start if no pending result; 2 = acknowledge valid result |
| 0x14 | OUTPUT0 | RO | signed int32, valid only while STATUS bit 0 is set |
| 0x18 | OUTPUT1 | RO | signed int32, valid only while STATUS bit 0 is set |

Example: write INPUT 0xFC04, write COMMAND 1, read STATUS, read both output
words (1355 and -1019 for the current network fixture), then write COMMAND 2.
Input may be staged during an outstanding result; it cannot change the
stored result. Start is rejected until the old result is acknowledged.
Reset discards any pending result and clears the staged input.

This tiny reference uses the combinational fixed network; start latches
results on the accepting edge. Larger or pipelined implementations will
need explicit busy/error state and a revised interface version. Do not
program physical PCIe BARs using this document: no real board exists yet.

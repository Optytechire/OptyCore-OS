// AXI4-Lite slave for the logical fixture register aperture.
// Single clock; one outstanding transaction; AW and W can arrive independently.
module axi_lite_bridge (
  input wire clk, rst,
  input wire [31:0] s_awaddr, s_wdata, s_araddr,
  input wire [3:0] s_wstrb,
  input wire s_awvalid, s_wvalid, s_arvalid, s_bready, s_rready,
  output wire s_awready, s_wready, s_arready,
  output reg s_bvalid, s_rvalid,
  output reg [1:0] s_bresp, s_rresp,
  output reg [31:0] s_rdata
);
  localparam IDLE=0, ISSUE=1, WAIT_RSP=2, RETURN_RSP=3;
  reg [1:0] state;
  reg have_aw, have_w, write_txn;
  reg [31:0] addr, data;
  reg [3:0] strb;
  wire req_ready, rsp_valid, rsp_error;
  wire [31:0] rsp_data;
  assign s_awready = !rst && state==IDLE && !have_aw;
  assign s_wready = !rst && state==IDLE && !have_w;
  assign s_arready = !rst && state==IDLE && !have_aw && !have_w && !s_awvalid && !s_wvalid;
  wire address_ok = addr[31:8]==0 && addr[1:0]==0;
  fixture_mmio regs(.clk(clk), .rst(rst),
    .req_valid(state==ISSUE && address_ok && (!write_txn || strb==4'hf)),
    .req_write(write_txn), .req_ready(req_ready), .req_addr(addr[7:0]), .req_data(data),
    .rsp_valid(rsp_valid), .rsp_error(rsp_error), .rsp_data(rsp_data),
    .rsp_ready(state==WAIT_RSP));
  always @(posedge clk) begin
    if (rst) begin
      state<=IDLE; have_aw<=0; have_w<=0; write_txn<=0;
      addr<=0; data<=0; strb<=0;
      s_bvalid<=0; s_rvalid<=0; s_bresp<=0; s_rresp<=0; s_rdata<=0;
    end else case (state)
      IDLE: begin
        if (s_awvalid && s_awready) begin addr<=s_awaddr; have_aw<=1; end
        if (s_wvalid && s_wready) begin data<=s_wdata; strb<=s_wstrb; have_w<=1; end
        if ((have_aw || (s_awvalid && s_awready)) &&
            (have_w || (s_wvalid && s_wready))) begin
          write_txn<=1; have_aw<=0; have_w<=0; state<=ISSUE;
        end else if (s_arvalid && s_arready) begin
          addr<=s_araddr; write_txn<=0; state<=ISSUE;
        end
      end
      ISSUE: begin
        if (!address_ok || (write_txn && strb!=4'hf)) begin
          if (write_txn) begin
            s_bresp<=!address_ok ? 2'b11 : 2'b10; s_bvalid<=1;
          end else begin s_rresp<=2'b11; s_rdata<=0; s_rvalid<=1; end
          state<=RETURN_RSP;
        end else if (req_ready) state<=WAIT_RSP;
      end
      WAIT_RSP: if (rsp_valid) begin
        if (write_txn) begin s_bresp<=rsp_error ? 2'b10 : 2'b00; s_bvalid<=1; end
        else begin s_rresp<=rsp_error ? 2'b10 : 2'b00; s_rdata<=rsp_data; s_rvalid<=1; end
        state<=RETURN_RSP;
      end
      RETURN_RSP: begin
        if (s_bvalid && s_bready) begin s_bvalid<=0; state<=IDLE; end
        if (s_rvalid && s_rready) begin s_rvalid<=0; state<=IDLE; end
      end
    endcase
  end
endmodule

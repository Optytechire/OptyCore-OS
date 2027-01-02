// Trusted static per-agent context configuration. The request interface
// has no way to modify policy. 32-bit read-shaped payloads only.
module isolated_fabric(
  input wire clk,rst,
  input wire[3:0] cfg_enable,input wire[127:0] cfg_base,cfg_limit,input wire[31:0] cfg_model,
  input wire[3:0] req_valid,output wire[3:0] req_ready,
  input wire[127:0] req_addr,input wire[31:0] req_model,input wire[63:0] req_tag,
  output wire[3:0] rsp_valid,output wire[3:0] rsp_error,input wire[3:0] rsp_ready,
  output wire[127:0] rsp_data,output wire[31:0] rsp_model,output wire[63:0] rsp_tag,
  output wire[1:0] bank_valid,input wire[1:0] bank_ready,
  output wire[63:0] bank_addr,output wire[15:0] bank_model,output wire[31:0] bank_tag,
  input wire[1:0] bank_rsp_valid,output wire[1:0] bank_rsp_ready,input wire[63:0] bank_rsp_data
);
  reg[3:0] pending,denied;
  reg[31:0] denied_model;
  reg[63:0] denied_tag;
  wire[3:0] allowed,forward_valid,forward_ready,forward_rsp_valid,forward_rsp_ready;
  wire[127:0] forward_data;wire[31:0] forward_model;wire[63:0] forward_tag;
  genvar i;
  generate for(i=0;i<4;i=i+1)begin:port
    wire[31:0] a=req_addr[i*32+:32];
    wire[32:0] ending={1'b0,a}+33'd4;
    assign allowed[i]=cfg_enable[i]&&a[1:0]==0&&a>=cfg_base[i*32+:32]&&
      ending<={1'b0,cfg_limit[i*32+:32]}&&req_model[i*8+:8]==cfg_model[i*8+:8];
    assign forward_valid[i]=req_valid[i]&&!pending[i]&&allowed[i]&&!rst;
    assign req_ready[i]=!rst&&!pending[i]&&(allowed[i]?forward_ready[i]:1'b1);
    assign rsp_valid[i]=!rst&&(denied[i]||forward_rsp_valid[i]);
    assign rsp_error[i]=denied[i]&&!rst;
    assign rsp_data[i*32+:32]=denied[i]?32'b0:forward_data[i*32+:32];
    assign rsp_model[i*8+:8]=denied[i]?denied_model[i*8+:8]:forward_model[i*8+:8];
    assign rsp_tag[i*16+:16]=denied[i]?denied_tag[i*16+:16]:forward_tag[i*16+:16];
    assign forward_rsp_ready[i]=rsp_ready[i]&&!denied[i]&&!rst;
    always @(posedge clk)begin
      if(rst)begin pending[i]<=0;denied[i]<=0;denied_model[i*8+:8]<=0;denied_tag[i*16+:16]<=0;end
      else begin
        if(req_valid[i]&&req_ready[i])begin
          pending[i]<=1;
          if(!allowed[i])begin denied[i]<=1;denied_model[i*8+:8]<=req_model[i*8+:8];denied_tag[i*16+:16]<=req_tag[i*16+:16];end
        end
        if(rsp_valid[i]&&rsp_ready[i])begin pending[i]<=0;denied[i]<=0;end
      end
    end
  end endgenerate
  token_fabric fabric(clk,rst,forward_valid,forward_ready,req_addr,req_model,req_tag,
    forward_rsp_valid,forward_rsp_ready,forward_data,forward_model,forward_tag,
    bank_valid,bank_ready,bank_addr,bank_model,bank_tag,bank_rsp_valid,bank_rsp_ready,bank_rsp_data);
endmodule

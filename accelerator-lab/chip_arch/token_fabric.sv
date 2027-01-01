// OptyCore Token Fabric v0.1. Four independent agent ingress ports,
// two bank-facing memory queues, one transaction per agent and bank.
// Model/tag are carried unchanged. No CPU/GPU-specific ISA.
module token_fabric(
  input wire clk,rst,
  input wire [3:0] req_valid, output reg [3:0] req_ready,
  input wire [127:0] req_addr, input wire [31:0] req_model,input wire [63:0] req_tag,
  output reg [3:0] rsp_valid, input wire [3:0] rsp_ready,
  output reg [127:0] rsp_data, output reg [31:0] rsp_model,output reg [63:0] rsp_tag,
  output reg [1:0] bank_valid,input wire [1:0] bank_ready,
  output reg [63:0] bank_addr,output reg [15:0] bank_model,output reg [31:0] bank_tag,
  input wire [1:0] bank_rsp_valid, output reg [1:0] bank_rsp_ready,
  input wire [63:0] bank_rsp_data
);
  localparam EMPTY=0,ISSUE=1,WAIT_RSP=2;
  reg [1:0] phase[0:1],rr[0:1],owner[0:1];
  reg [31:0] addr[0:1];
  reg [7:0] model[0:1];
  reg [15:0] tag[0:1];
  reg [3:0] busy;
  reg [1:0] select_agent[0:1];
  reg [1:0] selected;
  integer b,k,a;
  always @* begin
    req_ready=0;rsp_valid=0;rsp_data=0;rsp_model=0;rsp_tag=0;
    bank_valid=0;bank_addr=0;bank_model=0;bank_tag=0;bank_rsp_ready=0;
    selected=0;select_agent[0]=0;select_agent[1]=0;
    a=0;
    for(b=0;b<2;b=b+1)begin
      if(phase[b]==EMPTY)begin
        // line-interleaved banks: 64-byte address bit 6
        for(k=0;k<4;k=k+1)begin
          a=(rr[b]+k)&3;
          if(!selected[b]&&req_valid[a]&&!busy[a]&&req_addr[a*32+6]==b[0])begin
            selected[b]=1;select_agent[b]=a[1:0];req_ready[a]=!rst;
          end
        end
      end
      if(phase[b]==ISSUE)begin
        bank_valid[b]=!rst;bank_addr[b*32+:32]=addr[b];
        bank_model[b*8+:8]=model[b];bank_tag[b*16+:16]=tag[b];
      end
      if(phase[b]==WAIT_RSP)begin
        rsp_valid[owner[b]]=bank_rsp_valid[b]&&!rst;
        rsp_data[owner[b]*32+:32]=bank_rsp_data[b*32+:32];
        rsp_model[owner[b]*8+:8]=model[b];rsp_tag[owner[b]*16+:16]=tag[b];
        bank_rsp_ready[b]=rsp_ready[owner[b]]&&!rst;
      end
    end
  end
  integer n;
  always @(posedge clk)begin
    if(rst)begin
      busy<=0;
      for(n=0;n<2;n=n+1)begin phase[n]<=EMPTY;rr[n]<=0;owner[n]<=0;addr[n]<=0;model[n]<=0;tag[n]<=0;end
    end else begin
      for(n=0;n<2;n=n+1)begin
        case(phase[n])
          EMPTY:if(selected[n])begin
            owner[n]<=select_agent[n];busy[select_agent[n]]<=1;
            addr[n]<=req_addr[select_agent[n]*32+:32];
            model[n]<=req_model[select_agent[n]*8+:8];tag[n]<=req_tag[select_agent[n]*16+:16];
            rr[n]<=select_agent[n]+1'b1;phase[n]<=ISSUE;
          end
          ISSUE:if(bank_ready[n])phase[n]<=WAIT_RSP;
          WAIT_RSP:if(bank_rsp_valid[n]&&bank_rsp_ready[n])begin busy[owner[n]]<=0;phase[n]<=EMPTY;end
          default:phase[n]<=EMPTY;
        endcase
      end
    end
  end
endmodule

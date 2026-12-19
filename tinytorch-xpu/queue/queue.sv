module queue_device(input wire clk,rst,input wire [31:0] addr,wd,input wire wr,rd,
 output logic rv,output wire [31:0] data);
 localparam IDLE=0,DECODE=1,START=2,WAIT_CORE=3,READ_DMA=4,WRITE_DMA=5,FINISH=6;
 logic [2:0] state;
 logic [4:0] tail,head,ack;
 logic [31:0] sq[0:63],cq[0:63];
 logic [31:0] op,left,base,count,total,ticks,fault;
 wire [15:0] stage_q;
 logic [12:0] idx;
 wire busy=state!=IDLE || head!=tail;
 wire stage_sel=addr[31:14]==2;
 wire local_io=addr[31:12]==2 || stage_sel;
 wire running,unused;
 wire [7:0] err;
 wire [31:0] cycles,q;
 wire dma=state==READ_DMA || state==WRITE_DMA;
 wire [31:0] ca=dma?32'h40000+((base+idx)<<2):state==START?0:addr;
 wire cw=state==START || (state==WRITE_DMA && op==1) || (!busy && !local_io && wr);
 wire [31:0] cd=state==START?1:dma?{16'b0,stage_q}:wd;
 xpu core(clk,rst,ca,cd,cw,rd,unused,q,op[15:8],running,err,cycles);
 logic [31:0] reg_q;
 logic local_q,stage_rd;
 assign data=stage_rd?{16'd0,stage_q}:local_q?reg_q:q;
 wire [5:0] slot={head[3:0],2'b00};
 wire [11:0] stage_addr=dma?idx[11:0]:addr[13:2];
 wire stage_we=(state==WRITE_DMA && op==2) || (!busy && wr && stage_sel);
 local_sram #(.AW(12)) staging(clk,stage_addr,stage_addr,stage_we,
                              dma?q[15:0]:wd[15:0],stage_q);
 always_ff @(posedge clk)begin
  rv<=rd;local_q<=local_io || busy;stage_rd<=stage_sel && !busy;
  case(addr)
   'h2000:reg_q<=32'h58505533;
   'h2004:reg_q<=tail;
   'h2008:reg_q<=head;
   'h200c:reg_q<=ack;
   'h2010:reg_q<=fault;
   default:reg_q<=addr[31:8]=='h22 ? cq[addr[7:2]]:0;
  endcase
  if(rst)begin
   head<=0;tail<=0;ack<=0;state<=IDLE;fault<=0;idx<=0;
  end else begin
   if(wr && addr[31:8]=='h21)sq[addr[7:2]]<=wd;
   if(wr && addr=='h2004)begin
    if((wd[4:0]-tail)<=5'd16-(tail-ack))tail<=wd[4:0];
    else fault<=1;
   end
   if(wr && addr=='h200c)begin
    if((wd[4:0]-ack)<=(head-ack))ack<=wd[4:0];
    else fault<=2;
   end
   ticks<=ticks+1'b1;
   case(state)
    IDLE:if(head!=tail)begin
     op<=sq[slot];left<=sq[slot+1];base<=sq[slot+2];count<=sq[slot+3];
     ticks<=0;total<=0;idx<=0;state<=DECODE;
    end
    DECODE:begin
     if(op[7:0]==0 && left!=0 && op[31:16]==0)state<=START;
     else if((op==1 || op==2) && count>0 && count<=4096 &&
              base<65536 && base+count<=65536)state<=READ_DMA;
     else begin left<=256;state<=FINISH;end
    end
    START:state<=WAIT_CORE;
    WAIT_CORE:if(!running)begin
     total<=total+cycles;
     if(err!=0 || left==1)begin left<=err;state<=FINISH;end
     else begin left<=left-1'b1;state<=START;end
    end
    READ_DMA:state<=WRITE_DMA;
    WRITE_DMA:begin
     idx<=idx+1'b1;
     if(idx+1'b1==count)begin left<=0;total<=count;state<=FINISH;end
     else state<=READ_DMA;
    end
    FINISH:begin
     cq[slot]<=head;cq[slot+1]<=left;cq[slot+2]<=ticks;cq[slot+3]<=total;
     head<=head+1'b1;state<=IDLE;
    end
    default:state<=IDLE;
   endcase
  end
 end
endmodule

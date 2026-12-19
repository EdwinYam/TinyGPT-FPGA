// Row-major paired-stride walker. Each issued address takes one SRAM cycle.
// The pipeline can accept the next output before the previous store.
module engine #(parameter MATRIX=0)(
 input wire clk,rst,start,input wire [127:0] cmd,input wire [7:0] claim,
 input wire [127:0] ports,
 output logic busy,output logic [7:0] owned,
 output logic [15:0] ax,bx,dx,output logic [15:0] result,
 output logic store,output wire done,output logic [7:0] signal,
 output wire issuing);
 logic [7:0] op,m,n,k,i,j,t;
 logic ta,tb,walk;
 logic [15:0] arow,bcol,abase,bbase;
 logic rdv,rfirst,rlast,rend,pv,pfirst,plast,pend,final_store;
 logic signed [47:0] acc,term;
 wire signed [15:0] x=ports[16*ax[15:13]+:16];
 wire signed [15:0] y=ports[16*bx[15:13]+:16];
 wire signed [15:0] factor=(op==9)?bbase:y;
 wire signed [31:0] product=x*factor;
 wire signed [47:0] sx={{32{x[15]}},x}, sy={{32{y[15]}},y};
 wire signed [47:0] total=pfirst?term:acc+term;
 wire signed [47:0] quant=MATRIX?(total>>>8):total;
 wire lastk=(t==k-1'b1),lastj=(j==n-1'b1),lasti=(i==m-1'b1);
 wire reduce_all=!MATRIX && op==7;
 assign issuing=walk;
 assign done=store && final_store;
 function automatic [15:0] sat(input signed [47:0] v);
  sat=v>32767?16'h7fff:v< -32768?16'h8000:v[15:0];
 endfunction
 always_ff @(posedge clk) begin
  if(rst)begin
   walk<=0;busy<=0;store<=0;rdv<=0;pv<=0;owned<=0;signal<=0;
   ax<=0;bx<=0;dx<=0;final_store<=0;
  end else if(start)begin
   busy<=1;owned<=claim;signal<=cmd[31:24];op<=cmd[7:0];
   ta<=cmd[8];tb<=cmd[9];m<=cmd[87:80];n<=cmd[119:112];k<=cmd[103:96];
   ax<=cmd[47:32];arow<=cmd[47:32];abase<=cmd[47:32];
   bx<=cmd[63:48];bcol<=cmd[63:48];bbase<=cmd[63:48];dx<=cmd[79:64];
   i<=0;j<=0;t<=0;walk<=1;rdv<=0;pv<=0;store<=0;
  end else begin
   rdv<=walk;pv<=rdv;
   rfirst<=reduce_all?(i==0 && j==0):t==0;
   rlast<=reduce_all?(lasti && lastj):lastk;
   rend<=lasti && lastj && lastk;
   pfirst<=rfirst;plast<=rlast;pend<=rend;
   if(walk)begin
    if(!lastk)begin
     t<=t+1'b1;
     ax<=ax+(ta?m:8'd1);bx<=bx+(tb?8'd1:n);
    end else begin
     t<=0;
     if(lastj)begin
      j<=0;i<=i+1'b1;
      if(lasti)walk<=0;
      else if(MATRIX)begin
       arow<=arow+(ta?8'd1:k);ax<=arow+(ta?8'd1:k);
       bcol<=bbase;bx<=bbase;
      end
     end else begin
      j<=j+1'b1;
      if(MATRIX)begin
       ax<=arow;bx<=bcol+(tb?k:8'd1);bcol<=bcol+(tb?k:8'd1);
      end
     end
     if(!MATRIX && !(lasti && lastj))begin ax<=ax+1'b1;bx<=bx+1'b1;end
    end
   end
   // Bank selection remains stable for the final SRAM response.
   if(MATRIX)term<={{16{product[31]}},product};
   else case(op)
    2:term<=sx+sy;
    3:term<=sx-sy;
    4,9:term<=$signed(product)>>>8;
    5:term<=x[15]?48'sd0:sx;
    8:term<=$signed(x)>0?sy:48'sd0;
    default:term<=sx;
   endcase
   store<=pv && plast;final_store<=pend;
   if(pv)begin acc<=total;result<=sat(quant);end
   if(store)dx<=dx+1'b1;
   if(done)begin busy<=0;owned<=0;end
  end
 end
endmodule

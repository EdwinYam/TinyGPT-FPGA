module xpu(input wire clk,rst,input wire [31:0] addr,wd,input wire wr,rd,
 output logic rv,output wire [31:0] data);
 localparam IDLE=0,FETCH=1,ISSUE=2,DRAIN=3;
 logic [1:0] state;
 logic [7:0] pc,err,events,allocated;
 logic [31:0] cycles,overlap,stalls,issued,macs,elems,simultaneous;
 wire run=state!=IDLE;
 wire host_mem=addr[31:18]==1;
 wire code_wr=addr[31:12]==1;
 wire launch=wr && addr==0 && wd==1 && !run;
 wire [127:0] ins;
 genvar g;
 generate for(g=0;g<4;g=g+1)begin:program_bank
  logic [31:0] mem[0:255],q;
  always_ff @(posedge clk)begin
   if(!run && wr && code_wr && addr[3:2]==g)mem[addr[11:4]]<=wd;
   q<=mem[pc];
  end
  assign ins[32*g+:32]=q;
 end endgenerate
 wire [7:0] op=ins[7:0],deps=ins[23:16],publish=ins[31:24];
 wire [15:0] a=ins[47:32],b=ins[63:48],d=ins[79:64];
 wire [15:0] m=ins[95:80],k=ins[111:96],n=ins[127:112];
 wire matrix=op==1;
 wire binary_op=matrix||op==2||op==3||op==4||op==8;
 wire [7:0] ma=8'b1<<a[15:13],mb=binary_op?(8'b1<<b[15:13]):0,md=8'b1<<d[15:13];
 wire [7:0] claim=ma|mb|md;
 wire [15:0] mn=m[7:0]*n[7:0],mk=m[7:0]*k[7:0],kn=k[7:0]*n[7:0];
 function automatic overflow(input [12:0] base,input [15:0] size);
  overflow=({4'd0,base}+{1'b0,size})>17'd8192;
 endfunction
 wire bad_shape=m==0||m>255||n==0||n>255||k==0||k>255||
      (!matrix && (k!=1 || ins[9:8]!=0))||(|ins[15:10]);
 wire bad_span=overflow(a[12:0],matrix?mk:mn)||
      (binary_op && overflow(b[12:0],matrix?kn:mn))||overflow(d[12:0],op==7?16'd1:mn);
 wire bad_alias=|(ma&mb) || |((ma|mb)&md);
 wire [7:0] failure=(op<1 || op>9)?1:bad_shape?2:bad_span?3:bad_alias?4:
                   ((|(deps&~allocated)) || (|(publish&allocated)))?5:0;
 wire mt,vt,mdone,vdone,mstore,vstore,mi,vi;
 wire [7:0] mo,vo,ms,vs;
 wire [15:0] ax,bx,dx,ay,by,dy,mres,vres;
 wire [127:0] ports;
 wire blocked=(matrix?mt:vt)|| (|(claim&(mo|vo))) || (|(deps&~events));
 wire dispatch=state==ISSUE && !blocked && failure==0;
 engine #(.MATRIX(1)) tensor(clk,rst,dispatch&&matrix,ins,claim,ports,
   mt,mo,ax,bx,dx,mres,mstore,mdone,ms,mi);
 engine vector_unit(clk,rst,dispatch&&!matrix,ins,claim,ports,
   vt,vo,ay,by,dy,vres,vstore,vdone,vs,vi);
 // Exclusive bank leases avoid RAW, WAW and WAR across the two engines.
 generate for(g=0;g<8;g=g+1)begin:bank
  (* ramstyle="M10K" *) logic [15:0] ram[0:8191];
  logic [15:0] q;
  wire [12:0] ra=!run?addr[14:2]:mo[g]?
      (ax[15:13]==g?ax[12:0]:bx[12:0]):(ay[15:13]==g?ay[12:0]:by[12:0]);
  wire host_we=!run && wr && host_mem && addr[17:15]==g;
  wire we=host_we || (mstore && dx[15:13]==g) || (vstore && dy[15:13]==g);
  wire [12:0] wa=!run?addr[14:2]:mo[g]?dx[12:0]:dy[12:0];
  always_ff @(posedge clk)begin
   q<=ram[ra];
   if(we)ram[wa]<=!run?wd[15:0]:mo[g]?mres:vres;
  end
  assign ports[16*g+:16]=q;
 end endgenerate
 always_ff @(posedge clk)begin
  if(rst || launch)begin
   state<=rst?IDLE:FETCH;pc<=0;err<=0;events<=0;allocated<=0;
   issued<=0;cycles<=0;overlap<=0;stalls<=0;macs<=0;elems<=0;simultaneous<=0;
  end else if(run)begin
   cycles<=cycles+1'b1;
   if(mt&&vt)overlap<=overlap+1'b1;
   if(mi&&vi)simultaneous<=simultaneous+1'b1;
   if(mi)macs<=macs+1'b1;
   if(vi)elems<=elems+1'b1;
   events<=events|(mdone?ms:8'd0)|(vdone?vs:8'd0);
   case(state)
    FETCH:state<=ISSUE;
    ISSUE:begin
     if(op==255)state<=DRAIN;
     else if(failure!=0)begin err<=failure;state<=DRAIN;end
     else if(blocked)stalls<=stalls+1'b1;
     else begin
      allocated<=allocated|publish;issued<=issued+1'b1;
      if(pc==255)begin state<=DRAIN;err<=6;end
      else begin pc<=pc+1'b1;state<=FETCH;end
     end
    end
    DRAIN:if(!mt&&!vt)state<=IDLE;
    default:state<=IDLE;
   endcase
  end
 end
 logic [31:0] stat;
 logic [2:0] host_bank;
 logic select_ram;
 always_ff @(posedge clk)begin
  rv<=rd;host_bank<=addr[17:15];select_ram<=host_mem && !run;
  case(addr[7:2])
   0:stat<=32'h58505530;
   1:stat<={8'd0,pc,err,7'd0,run};
   2:stat<=cycles;
   3:stat<=issued;
   4:stat<=macs;
   5:stat<=elems;
   6:stat<=overlap;
   7:stat<=stalls;
   8:stat<=events;
   9:stat<=simultaneous;
   default:stat<=0;
  endcase
 end
 assign data=select_ram?{16'd0,ports[16*host_bank+:16]}:stat;
endmodule

.ram_address({2'b00,wordaddr[24:4],4'b0}),.ram_burstcount(8'd16),
.ram_read(reading),.ram_write(writing),.ram_writedata(payload),
.ram_byteenable(32'hffffffff),.ram_readdata(data),
.ram_readdatavalid(dv),.ram_waitrequest(stall));
endmodule


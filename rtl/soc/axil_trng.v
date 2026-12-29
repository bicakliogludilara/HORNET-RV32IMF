// True random number generator: ring-oscillator entropy source, online health
// tests and a 32-bit output register on AXI4-Lite.
//
//   0x00 DATA    R   32 raw random bits; reading takes the word (STATUS.VALID goes to 0)
//   0x04 STATUS  R   0: VALID, a new word is in DATA
//                    1: RCT_FAIL, repetition count test failed (sticky)
//                    2: APT_FAIL, adaptive proportion test failed (sticky)
//                W   writing 1 to bit 1 or 2 clears it
//   0x08 CTRL    RW  0: EN, run the oscillators and collect bits (reset 0)
//
// Entropy source: N_RO free-running ring oscillators of RO_LEN inverters each.
// Their phase jitter (thermal noise) is the entropy. The XOR of all
// oscillators is synchronised into the clock domain and sampled every
// SAMPLE_DIV cycles, so that jitter accumulates between samples.
//
// On the FPGA the inverters are LUT1 primitives with DONT_TOUCH, so the
// synthesis tool keeps the loops. Verilator cannot simulate combinational
// loops: under `VERILATOR the source is a behavioural model ($urandom) that
// exercises the logic but has no physical entropy.
//
// Health tests (simplified from NIST SP 800-90B, section 4.4), on every sampled bit:
//   repetition count test: RCT_CUTOFF identical bits in a row -> RCT_FAIL
//   adaptive proportion test: in a window of APT_WINDOW bits, the first bit of
//   the window occurs APT_CUTOFF times or more -> APT_FAIL
// The cutoffs below are for an assumed min-entropy of 0.5 bit per sample; they
// should be recomputed from the entropy measured on the board.
module axil_trng #(
                   /* verilator lint_off UNUSEDPARAM */   // used only by the FPGA source
                   parameter N_RO       = 8,
                   parameter RO_LEN     = 5,      // odd
                   /* verilator lint_on UNUSEDPARAM */
                   parameter SAMPLE_DIV = 64,
                   parameter RCT_CUTOFF = 41,     // 1 + ceil(20 / 0.5)
                   parameter APT_WINDOW = 1024,
                   parameter APT_CUTOFF = 710)
(input             clk_i,
 input             rst_ni,

 input      [31:0] s_awaddr,
 input             s_awvalid,
 output            s_awready,
 input      [31:0] s_wdata,
 input      [3:0]  s_wstrb,
 input             s_wvalid,
 output            s_wready,
 output reg [1:0]  s_bresp,
 output reg        s_bvalid,
 input             s_bready,
 input      [31:0] s_araddr,
 input             s_arvalid,
 output            s_arready,
 output reg [31:0] s_rdata,
 output reg [1:0]  s_rresp,
 output reg        s_rvalid,
 input             s_rready);

reg en;

// ---------------------------------------------------------------- entropy source
wire raw_async;

`ifdef VERILATOR
/* verilator lint_off BLKSEQ */
// behavioural model: one new pseudo-random bit per clock while enabled;
// +trng_stuck makes it a stuck-at-1 source, to check the health tests
reg        model_bit;
reg        model_stuck;
reg [31:0] model_rand;
initial model_stuck = $test$plusargs("trng_stuck");
always @(posedge clk_i)
begin
    model_rand = $urandom;
    model_bit <= en ? (model_stuck | model_rand[0]) : 1'b0;
end
assign raw_async = model_bit;
/* verilator lint_on BLKSEQ */
`else
wire [N_RO-1:0] ro_out;
genvar r, i;
generate
    for(r = 0; r < N_RO; r = r + 1)
    begin : g_ro
        (* DONT_TOUCH = "TRUE", ALLOW_COMBINATORIAL_LOOPS = "TRUE" *) wire [RO_LEN-1:0] chain;
        // stage 0 is a NAND with the enable, so the loop only runs while EN = 1
        (* DONT_TOUCH = "TRUE" *) LUT2 #(.INIT(4'b0111)) u_nand
            (.O(chain[0]), .I0(chain[RO_LEN-1]), .I1(en));
        for(i = 1; i < RO_LEN; i = i + 1)
        begin : g_inv
            (* DONT_TOUCH = "TRUE" *) LUT1 #(.INIT(2'b01)) u_inv
                (.O(chain[i]), .I0(chain[i-1]));
        end
        assign ro_out[r] = chain[RO_LEN-1];
    end
endgenerate
assign raw_async = ^ro_out;
`endif

// two-flop synchroniser into the clock domain
(* ASYNC_REG = "TRUE" *) reg [1:0] sync;
always @(posedge clk_i or negedge rst_ni)
    if(!rst_ni)
        sync <= 2'b00;
    else
        sync <= {sync[0], raw_async};

// ---------------------------------------------------------------- sampling
localparam DIV_W = $clog2(SAMPLE_DIV);
localparam [31:0] DIV_LAST_32 = SAMPLE_DIV - 1;
localparam [DIV_W-1:0] DIV_LAST = DIV_LAST_32[DIV_W-1:0];
reg [DIV_W-1:0] div_cnt;
wire sample = en && (div_cnt == DIV_LAST);
wire bit_in = sync[1];

always @(posedge clk_i or negedge rst_ni)
    if(!rst_ni)
        div_cnt <= 0;
    else if(!en || sample)
        div_cnt <= 0;
    else
        div_cnt <= div_cnt + 1'b1;

// ---------------------------------------------------------------- health tests
reg       last_bit;
reg [6:0] rct_cnt;
reg       rct_fail;

localparam APT_W = $clog2(APT_WINDOW + 1);
reg [APT_W-1:0] apt_pos, apt_cnt;
reg             apt_ref;
reg             apt_fail;

reg clr_rct, clr_apt;

always @(posedge clk_i or negedge rst_ni)
begin
    if(!rst_ni)
    begin
        last_bit <= 1'b0;
        rct_cnt <= 7'd0;
        rct_fail <= 1'b0;
        apt_pos <= 0;
        apt_cnt <= 0;
        apt_ref <= 1'b0;
        apt_fail <= 1'b0;
    end
    else
    begin
        if(clr_rct)
            rct_fail <= 1'b0;
        if(clr_apt)
            apt_fail <= 1'b0;
        if(sample)
        begin
            // repetition count test
            if(rct_cnt != 0 && bit_in == last_bit)
            begin
                if(rct_cnt < RCT_CUTOFF)
                    rct_cnt <= rct_cnt + 1'b1;
                if(rct_cnt + 1 >= RCT_CUTOFF)
                    rct_fail <= 1'b1;
            end
            else
                rct_cnt <= 7'd1;
            last_bit <= bit_in;

            // adaptive proportion test
            if(apt_pos == 0)
            begin
                apt_ref <= bit_in;
                apt_cnt <= 1;
                apt_pos <= 1;
            end
            else
            begin
                if(bit_in == apt_ref)
                begin
                    apt_cnt <= apt_cnt + 1'b1;
                    if(apt_cnt + 1 >= APT_CUTOFF)
                        apt_fail <= 1'b1;
                end
                apt_pos <= (apt_pos == APT_WINDOW - 1) ? 0 : apt_pos + 1'b1;
            end
        end
    end
end

// ---------------------------------------------------------------- word assembly
reg [31:0] shift;
reg [4:0]  nbits;
reg [31:0] data;
reg        valid;
wire       take;            // DATA read

always @(posedge clk_i or negedge rst_ni)
begin
    if(!rst_ni)
    begin
        shift <= 32'b0;
        nbits <= 5'd0;
        data <= 32'b0;
        valid <= 1'b0;
    end
    else
    begin
        if(take)
            valid <= 1'b0;
        if(sample)
        begin
            shift <= {shift[30:0], bit_in};
            nbits <= nbits + 1'b1;
            // a full word goes to DATA if DATA is free; otherwise it is dropped
            if(nbits == 5'd31 && (!valid || take))
            begin
                data <= {shift[30:0], bit_in};
                valid <= 1'b1;
            end
        end
    end
end

// ---------------------------------------------------------------- AXI4-Lite
wire wr = s_awvalid && s_wvalid && !s_bvalid;
assign s_awready = wr;
assign s_wready  = wr;
assign s_arready = !s_rvalid;
wire rd = s_arvalid && !s_rvalid;
assign take = rd && s_araddr[3:0] == 4'h0;

always @(posedge clk_i or negedge rst_ni)
begin
    if(!rst_ni)
    begin
        en <= 1'b0;
        clr_rct <= 1'b0;
        clr_apt <= 1'b0;
        s_bvalid <= 1'b0;
        s_bresp <= 2'b00;
        s_rvalid <= 1'b0;
        s_rresp <= 2'b00;
        s_rdata <= 32'b0;
    end
    else
    begin
        clr_rct <= 1'b0;
        clr_apt <= 1'b0;
        if(s_bvalid && s_bready)
            s_bvalid <= 1'b0;
        if(wr)
        begin
            s_bvalid <= 1'b1;
            s_bresp <= 2'b00;
            case(s_awaddr[3:0])
                4'h4:
                begin
                    clr_rct <= s_wdata[1];
                    clr_apt <= s_wdata[2];
                end
                4'h8: en <= s_wdata[0];
                default: s_bresp <= 2'b10;
            endcase
        end

        if(s_rvalid && s_rready)
            s_rvalid <= 1'b0;
        if(rd)
        begin
            s_rvalid <= 1'b1;
            s_rresp <= 2'b00;
            case(s_araddr[3:0])
                4'h0: s_rdata <= valid ? data : 32'b0;
                4'h4: s_rdata <= {29'b0, apt_fail, rct_fail, valid};
                4'h8: s_rdata <= {31'b0, en};
                default:
                begin
                    s_rdata <= 32'b0;
                    s_rresp <= 2'b10;
                end
            endcase
        end
    end
end

endmodule

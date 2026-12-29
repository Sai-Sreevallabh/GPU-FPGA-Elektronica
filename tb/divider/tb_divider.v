// Plain-Verilog testbench for rtl/divider (no Python or cocotb needed).
// Runs with Icarus Verilog only:
//   iverilog -g2005 -o sim.vvp tb_divider.v ../../rtl/divider/divider.v
//   vvp sim.vvp
// Options (add to the iverilog line):
//   -DDUMP                              write divider.vcd for GTKWave
//   -P tb_divider.SEED=7                different random seed
//   -P tb_divider.NUM_RANDOM=2000       more random divisions per mode
//   -P tb_divider.D_W=4 -P tb_divider.d_W=3 -P tb_divider.Q_W=4 -P tb_divider.CNT_W=3
//                                       small widths: also tries every possible input
//
// Every group of tests runs twice: "ideal" (no stalls) and "stalled" (random
// gaps before in_valid, random drops of out_ready, junk on the bus while
// in_valid is low). Answers are checked with q*divisor <= dividend < (q+1)*divisor,
// which needs only a multiply, not Verilog's "/".
// It also checks the handshake: quotient must not change while out_valid=1
// and out_ready=0, and in_ready must stay low until the answer is taken.

`timescale 1ns/1ps

module tb_divider;

    parameter D_W        = 76;
    parameter d_W        = 45;
    parameter Q_W        = 37;
    parameter CNT_W      = 7;
    parameter SEED       = 1;
    parameter NUM_RANDOM = 500;

    reg              clk = 0;
    reg              rst = 1;
    reg              in_valid = 0;
    reg  [D_W-1:0]   dividend = 0;
    reg  [d_W-1:0]   divisor = 0;
    reg              out_ready = 0;
    wire             in_ready;
    wire [Q_W-1:0]   quotient;
    wire             out_valid;

    divider #(
        .D_W(D_W), .d_W(d_W), .Q_W(Q_W), .CNT_W(CNT_W)
    ) dut (
        .clk(clk), .rst(rst),
        .in_valid(in_valid), .dividend(dividend), .divisor(divisor),
        .out_ready(out_ready),
        .in_ready(in_ready), .quotient(quotient), .out_valid(out_valid)
    );

    always #5 clk = ~clk;

    integer seed;
    integer stalled;       // 0 = ideal mode, 1 = stalled mode
    integer tests;
    integer skipped;
    integer errors;
    integer i, j;

    reg [D_W-1:0]     a;
    reg [d_W-1:0]     b;
    reg [D_W+Q_W:0]   wide;
    reg [D_W+Q_W:0]   limit;

    // one random bit with probability num/den
    function chance(input integer num, input integer den);
        begin
            chance = ({$random(seed)} % den) < num;
        end
    endfunction

    task report_error(input [D_W-1:0] x, input [d_W-1:0] y,
                      input [Q_W-1:0] got, input [Q_W-1:0] prev, input integer kind);
        begin
            errors = errors + 1;
            if (errors <= 5) begin
                $write("MISMATCH (%0s mode) ", stalled ? "stalled" : "ideal");
                case (kind)
                    0: $display("%0d / %0d : got %0d, but got*divisor + remainder can't equal the dividend", x, y, got);
                    1: $display("%0d / %0d : quotient changed while waiting (%0d -> %0d)", x, y, prev, got);
                    2: $display("%0d / %0d : in_ready high while an answer is waiting", x, y);
                    3: $display("%0d / %0d : timeout, no answer came out", x, y);
                endcase
            end
        end
    endtask

    // q is the right answer to x / y exactly when  q*y <= x  and  x - q*y < y.
    // Checked with a multiply instead of Verilog's "/", because some Icarus
    // builds get "/" wrong on very wide numbers.
    function correct(input [D_W-1:0] x, input [d_W-1:0] y, input [Q_W-1:0] q);
        reg [D_W+d_W+Q_W:0] xw, yw, prod;
        begin
            xw = x;
            yw = y;
            prod = q;
            prod = prod * yw;
            correct = (prod <= xw) && ((xw - prod) < yw);
        end
    endfunction

    // valid input: divisor not zero and the answer fits in Q_W bits (x < y * 2^Q_W)
    function in_range(input [D_W-1:0] x, input [d_W-1:0] y);
        reg [D_W+d_W+Q_W:0] xw, yw;
        begin
            xw = x;
            yw = y;
            in_range = (y != 0) && (xw < (yw << Q_W));
        end
    endfunction

    // Send one division, wait for the answer, check it.
    // Everything is driven and sampled on the falling edge, so values are stable.
    task divide(input [D_W-1:0] x, input [d_W-1:0] y);
        reg   [Q_W-1:0] held;
        integer         gap, waited;
        reg             take, done;
        begin
            // skip inputs the divider is not meant to handle
            if (!in_range(x, y)) begin
                skipped = skipped + 1;
            end else begin
                tests    = tests + 1;

                @(negedge clk);

                // stalled mode: idle a few cycles first, with junk on the bus
                if (stalled) begin
                    gap = {$random(seed)} % 4;
                    while (gap > 0) begin
                        in_valid = 0;
                        dividend = {$random(seed), $random(seed), $random(seed)};
                        divisor  = {$random(seed), $random(seed)};
                        out_ready = chance(1, 2);
                        @(negedge clk);
                        gap = gap - 1;
                    end
                end

                // offer the input and hold it until accepted
                in_valid = 1;
                dividend = x;
                divisor  = y;
                while (!in_ready) @(negedge clk);
                @(negedge clk);               // handshake happened on the rising edge
                in_valid = 0;
                if (stalled) begin
                    dividend = {$random(seed), $random(seed), $random(seed)};
                    divisor  = {$random(seed), $random(seed)};
                end

                // wait for the answer
                waited = 0;
                while (!out_valid && waited < D_W + 20) begin
                    out_ready = stalled ? chance(1, 2) : 1;
                    @(negedge clk);
                    waited = waited + 1;
                end

                if (!out_valid) begin
                    report_error(x, y, 0, 0, 3);
                end else begin
                    held = quotient;
                    done = 0;
                    while (!done) begin
                        if (in_ready) report_error(x, y, 0, 0, 2);
                        if (quotient !== held) report_error(x, y, quotient, held, 1);
                        take = stalled ? chance(2, 3) : 1;
                        out_ready = take;
                        if (take) begin
                            if (!correct(x, y, quotient))
                                report_error(x, y, quotient, 0, 0);
                            done = 1;
                        end
                        @(negedge clk);
                    end
                    out_ready = 0;
                end
            end
        end
    endtask

    task run_group_summary(input integer before_tests, input integer before_errors,
                           input [8*24:1] name);
        begin
            $display("  %0s %0s: %0d divisions, %0d mismatches",
                     name, stalled ? "[stalled]" : "[ideal]  ",
                     tests - before_tests, errors - before_errors);
        end
    endtask

    integer t0, e0;

    initial begin
`ifdef DUMP
        $dumpfile("divider.vcd");
        $dumpvars(0, tb_divider);
`endif
        seed    = SEED;
        tests   = 0;
        skipped = 0;
        errors  = 0;

        repeat (3) @(posedge clk);
        rst = 0;

        $display("divider test: D_W=%0d d_W=%0d Q_W=%0d seed=%0d", D_W, d_W, Q_W, SEED);

        for (stalled = 0; stalled < 2; stalled = stalled + 1) begin

            // ---- values from the doc ----
            t0 = tests; e0 = errors;
            divide(76'd1 << 48, 45'd65536);           // W = 1.0      -> 2^32
            divide(76'd1 << 48, 45'd4096);            // smallest W   -> 2^36
            divide(76'd1 << 48, 45'h7FFFFFFF);        // biggest W
            divide(76'd1 << 40, 45'd1000);            // area 1000    -> 1099511627
            divide(13, 3);                            // 4
            run_group_summary(t0, e0, "known values");

            // ---- edge cases ----
            t0 = tests; e0 = errors;
            b = {d_W{1'b1}};                          // biggest divisor
            divide(0, 1);
            divide(0, b);
            divide(1, 1);
            divide(5, 7);                             // dividend < divisor
            divide(7, 7);                             // equal
            divide(b, b);
            divide({Q_W{1'b1}}, 1);                   // divisor 1, biggest answer
            wide = b * {Q_W{1'b1}};
            divide(wide[D_W-1:0], b);                 // biggest divisor, biggest answer
            wide = wide + b - 1;
            divide(wide[D_W-1:0], b);                 // ... plus biggest remainder
            for (i = 0; i < 50; i = i + 1) begin      // exact multiples and one below
                b = {$random(seed), $random(seed)};
                b = b >> ({$random(seed)} % d_W);
                if (b == 0) b = 1;
                wide = {$random(seed), $random(seed)};
                wide = wide & {Q_W{1'b1}};
                wide = wide * b;
                divide(wide[D_W-1:0], b);
                if (wide != 0) divide(wide[D_W-1:0] - 1, b);
            end
            run_group_summary(t0, e0, "edge cases  ");

            // ---- random ----
            t0 = tests; e0 = errors;
            for (i = 0; i < NUM_RANDOM; i = i + 1) begin
                b = {$random(seed), $random(seed)};
                b = b >> ({$random(seed)} % d_W);      // random size divisor
                if (b == 0) b = 1;
                limit = b;
                limit = limit << Q_W;                  // keep the answer in Q_W bits
                if (limit > ({{(Q_W+1){1'b0}}, {D_W{1'b1}}} + 1))
                    limit = {{(Q_W+1){1'b0}}, {D_W{1'b1}}} + 1;
                wide = {$random(seed), $random(seed), $random(seed), $random(seed)};
                wide = wide % limit;
                divide(wide[D_W-1:0], b);
            end
            run_group_summary(t0, e0, "random      ");

            // ---- every input, only for small widths ----
            if (D_W <= 8 && d_W <= 8) begin
                t0 = tests; e0 = errors;
                for (i = 0; i < (1 << D_W); i = i + 1)
                    for (j = 1; j < (1 << d_W); j = j + 1)
                        divide(i, j);
                run_group_summary(t0, e0, "every input ");
            end
        end

        $display("--------------------------------------------------");
        if (errors == 0)
            $display("PASS: %0d divisions, 0 mismatches (%0d skipped as out of range)",
                     tests, skipped);
        else
            $display("FAIL: %0d mismatches in %0d divisions (first ones printed above)",
                     errors, tests);
        $finish;
    end

endmodule

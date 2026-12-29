// Code your design here
module divider #(
  	parameter D_W = 76,
    parameter d_W  = 45,
    parameter Q_W = 37,
  	parameter CNT_W = 7
)(
  input clk,
  input rst,
  input in_valid,
  input [D_W-1:0] dividend,
  input [d_W-1:0] divisor,
  input out_ready,
  output in_ready,
  output [Q_W-1 : 0] quotient,
  output out_valid
);

  localparam IDLE = 2'b00, BUSY = 2'b01, DONE = 2'b11;

  reg [1:0] state;
  reg [1:0] next_state;

  reg [d_W-1:0] R;
  reg [D_W-1:0] A;
  reg [d_W-1:0] D;
  reg [Q_W-1:0] Q;
  reg [CNT_W-1:0] count;

  wire last_step = (count == D_W - 1);

  wire in_fire = in_ready && in_valid;
  wire out_fire = out_ready && out_valid;

  // ------- FSM --------

  // combinational part of the FSM, where next state is assigned
  always @(*) begin

    case (state)

      IDLE : next_state = (in_fire) ? BUSY : IDLE;
      BUSY : next_state = (last_step) ? DONE : BUSY;
      DONE : next_state = (out_fire) ? IDLE : DONE;
      default: next_state = IDLE; // why not state??

    endcase

  end

  // sequential part of FSM, actually changing the state to next state

  always @(posedge clk) begin

    if(rst)
      state <= IDLE;

    else
      state <= next_state;

  end

  // ------ END OF FSM --------

  // initialising some variables used in the divider block

  wire [d_W:0] shifted = {R, A[D_W-1]}; // new dividend after one step of division
  wire [d_W:0] diff = shifted - {1'b0, D}; // difference between the new dividend's selected no.s and the divisor
  wire qbit = ~diff[d_W]; // it is the conjugate of the MSB of diff, BUT WHY do we need it?
  wire [d_W-1:0] new_R = qbit ? diff[d_W-1:0] : shifted[d_W-1:0]; //what is this supposed to mean?


  // writing the actual divider block
  // the changes from one state to another is separately taken care of by the fsm.
  // the variables are reviewed each clock cycle and the state is updated, later the corresponsding process takes place as listed below.

  always @(posedge clk) begin

    case (state)

        IDLE : begin  // just initialising
            if(in_fire) begin
                A <= dividend;
                D <= divisor;
                R <= {d_W{1'b0}};
                Q <= {Q_W{1'b0}};
                count <= {CNT_W{1'b0}};
            end
        end

        BUSY : begin
            R <= new_R;
            A <= A<<1;
            Q <= {Q[Q_W-2:0], qbit};
            count <= count + 1'b1;
        end

        default : ;


    endcase

  end

  assign in_ready = (state == IDLE);
  assign out_valid = (state == DONE);
  assign quotient = Q;


endmodule

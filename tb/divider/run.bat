@echo off
rem Runs the divider testbench with Icarus Verilog on Windows.
rem   run.bat          full widths (76/45/37)
rem   run.bat small    small widths (4/3/4), also tries every possible input
rem Add -DDUMP to the iverilog line to get divider.vcd for GTKWave.
cd /d "%~dp0"
if /i "%1"=="small" (
    iverilog -g2005 -P tb_divider.D_W=4 -P tb_divider.d_W=3 -P tb_divider.Q_W=4 -P tb_divider.CNT_W=3 -o sim.vvp tb_divider.v ..\..\rtl\divider\divider.v
) else (
    iverilog -g2005 -o sim.vvp tb_divider.v ..\..\rtl\divider\divider.v
)
if errorlevel 1 exit /b 1
vvp sim.vvp

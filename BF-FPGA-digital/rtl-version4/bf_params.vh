// ASCII only (Vivado 2018.3). rtl-version4 = IMP Top-8/M=3 scheduler.
// S1/S3 datapath copied from version3 (8-bit x 4-bit MAC). S2 is new: no divider.
// Do not include this tree from tcl/rtl_ver.tcl until v4 OOC is a real fit.
`ifndef BF_PARAMS_VH
`define BF_PARAMS_VH
`define BF_B      16
`define BF_NT     128
`define BF_NC     128
`define BF_K      8
`define BF_NB_H   8
`define BF_NB_W   4
`define BF_P      8
`define BF_CPAR   8
`define BF_ACCW   32
`define BF_PW     48
`define BF_MW     24
`define BF_Q      16
`define BF_NDIV   32
`define BF_SWAP_PASS 1
`define BF_S6_NCOL 8
`define BF_NTRIAL 1
`define BF_P16_SHIFT 16
`endif

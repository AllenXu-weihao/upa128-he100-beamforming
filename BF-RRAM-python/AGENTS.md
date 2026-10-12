# Shared workspace (Cursor + Codex)

- Work in `BF-RRAM-python` for HE-100 beamforming board logs and Python.
- Do not edit `BF-FPGA-digital/rtl-version1` (frozen). RTL changes go in `rtl-version2`.
- Do not retune `gold` `.m`/`.py` to match analog MVM or FPGA GAP.
- Board: default second RRAM `chip_id=1`. Record write vs `--no-program`, `it_time`, `expand_mode` in `experiments/`.
- One hardware knob per run.

# DDR128 setup

Use PowerShell 7 from d3. The archived check only needs Python. The original lab scripts target Windows, Intel Quartus Lite 20.1, ModelSim and Python with NumPy. Some scripts assume a local Python runtime and D:/Qwen535/mlp. Adjust those paths before use.

## Quartus inputs

Regenerate Intel IP with the matching toolchain. Keep the fabric.qip selection in ramip/synthesis. It selects only the FPGA interface and timing constraints. Run these commands on a fresh checkout with the Intel tools on PATH.

```powershell
qsys-generate ../qwen_fpga/bridge.qsys --synthesis=VERILOG --output-directory=bridge
qsys-generate ../qwen_fpga/ddr_probe/memsys.qsys --synthesis=VERILOG --output-directory=ramip
quartus_sh --flow compile ddr128 *> ddr128.log
```

Verify bridge/synthesis/bridge.qip and ramip/synthesis/submodules/memsys_ARM_A9_HPS_fpga_interfaces.sv plus its .sdc exist. The committed RTL and instruction ROMs are already generated. Running gen128.py rewrites them. Clean IP regeneration and fitting have not been retested in this packaged tree.

## Model and board

Obtain [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) separately. Place model.safetensors in ../qwen_fpga and tokenizer.json in self16. Keep the original model terms with those files. The deployment workflow also requires the local fast8.bin base, extra.bin embedding, calibration intermediates and outgptq.bin. These large assets are excluded. See [calibration](RESCUE.md) and [selected SHA-256](rescue/winner.txt). This source snapshot does not provide a one-command model rebuild.

Read [DDR setup](../qwen_fpga/ddr_probe/README.md) and [the board protocol](DDR128.md) first. Use a dedicated board with HPS stopped. Loading weights overwrites DDR contents. The DDR benchmark also overwrites model memory. Run verification only after restoring weights and embedding. Keep a separate checkout for live captures as the scripts overwrite archived results.

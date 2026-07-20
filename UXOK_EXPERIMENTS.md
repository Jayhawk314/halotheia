# uxok experiment boundary

`uxok` is the preferred optional host, not a dependency of Halotheia's
reasoning contracts.

The hot-reloadable unit is
`halotheia/uxok_wiring_plugin.py`. It deliberately contains exactly one uxok
`Plugin` subclass and has a no-argument construction path, matching uxok's
source loader contract. On reload, `get_state`/`restore_state` carries the live
`WiringLab`, engine adapters, and current wiring policy across the swap.

This first boundary hot-swaps **orchestration code** while preserving engine
state. That is safer than hot-swapping mathematical engines immediately:
engine replacement will be added only after equivalent receipts can be checked
on a shared held-out scenario suite.

The smoke test in `examples/uxok_hot_reload_smoke.py` registers a configured
plugin, loads the plugin's own source through uxok, and then resolves and calls
the swapped capability.

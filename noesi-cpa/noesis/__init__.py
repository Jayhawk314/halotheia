# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""noesis — a living cognition loop hosted on the uxok microkernel.

Observe -> propose -> judge -> remember, continuously, on the kernel's tick
clock. Every kept edge carries a receipt; every proposer is scored by how often
its proposals survive judgment. The whole pipeline is hot-reloadable while
running.
"""

__version__ = "0.1.0"

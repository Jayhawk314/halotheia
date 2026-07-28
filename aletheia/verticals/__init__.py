# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Domain verticals built ON the aletheia core, never IN it (HANDOFF anti-bloat).

Each vertical supplies a domain vocabulary (extraction patterns, retrieval sources,
report formats) and may carry its own optional dependencies. The core stays stdlib-only;
verdicts still come only from aletheia.judge.
"""

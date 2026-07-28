# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Small source target for the native KOMPOSOS-SEC AST scanner."""


def helper() -> str:
    return "ok"


def kernel_copy_twice() -> tuple[str, str]:
    """A ring-0-named path with two parallel calls for Gray enumeration."""
    first = helper()
    second = helper()
    return first, second


def ordinary_path() -> str:
    return helper()

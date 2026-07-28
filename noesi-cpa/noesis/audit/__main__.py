# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Single entry point: ``python -m noesis.audit`` runs the whole-company audit."""

from noesis.audit.run import main

raise SystemExit(main())

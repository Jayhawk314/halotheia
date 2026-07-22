"""Single entry point: ``python -m noesis.audit`` runs the whole-company audit."""

from noesis.audit.run import main

raise SystemExit(main())

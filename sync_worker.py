"""Standalone sync entry point (for cron / Render Cron Job). --once syncs all due sources."""
import sys, app
if "--once" in sys.argv:
    results = app.sync_due_sources()
    for sid, res in results:
        print(sid, res)

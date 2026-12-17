"""Serve the engineering harness over the PLE WebSocket protocol."""

import harness
import taskbridge

if __name__ == "__main__":
    taskbridge.run(harness.solve)

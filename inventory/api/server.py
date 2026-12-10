"""uvicorn's server, but a stop signal first ends the live-update streams.

They never finish by themselves, so without this, shutdown would wait for them until
uvicorn's graceful-shutdown timeout ran out and then log a traceback.
"""

from __future__ import annotations

from collections.abc import Callable
from types import FrameType

import uvicorn


class Server(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, on_exit: Callable[[], None]) -> None:
        super().__init__(config)
        self.on_exit = on_exit

    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        self.on_exit()
        super().handle_exit(sig, frame)

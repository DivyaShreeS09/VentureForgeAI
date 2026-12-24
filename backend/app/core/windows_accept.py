"""Keep the server listening when a client disconnects while it is being accepted.

On Windows, asyncio closes the listening socket for good if one accept fails, so a single
dropped browser connection leaves the process running but unreachable. Accepting again is
the right answer to those errors, because they concern the client and not the listener."""

import asyncio
import sys

# ERROR_NETNAME_DELETED, ERROR_CONNECTION_ABORTED, WSAECONNABORTED, WSAECONNRESET
_CLIENT_GONE = {64, 1236, 10053, 10054}


def keep_listening() -> None:
    """Make asyncio on Windows accept again after a client-side failure."""
    if sys.platform != "win32" or hasattr(asyncio.IocpProactor.accept, "retries"):
        return
    accept_once = asyncio.IocpProactor.accept

    async def accept_until_connected(proactor, listener):
        while True:
            try:
                return await accept_once(proactor, listener)
            except OSError as exc:
                if exc.winerror not in _CLIENT_GONE or listener.fileno() == -1:
                    raise

    def accept(self, listener):
        return asyncio.ensure_future(
            accept_until_connected(self, listener), loop=self._loop
        )

    accept.retries = True
    asyncio.IocpProactor.accept = accept

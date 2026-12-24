import asyncio
import socket
import struct
import sys
import threading
import time

import app.main  # noqa: F401  (installs the fix, as the real server does)
import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="the fault is in Windows asyncio")
def test_server_keeps_listening_when_clients_drop_their_connections():
    async def echo(reader, writer):
        writer.write(await reader.read(2))
        writer.close()

    def drop_connections(port, stop):
        while not stop.is_set():
            client = socket.socket()
            # Closing with a zero linger sends a reset, like a browser that gives up.
            client.setsockopt(
                socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0)
            )
            try:
                client.connect(("127.0.0.1", port))
            except OSError:
                pass
            client.close()

    async def scenario():
        server = await asyncio.start_server(echo, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        stop = threading.Event()
        threads = [
            threading.Thread(target=drop_connections, args=(port, stop))
            for _ in range(4)
        ]
        for thread in threads:
            thread.start()
        try:
            for _ in range(50):
                time.sleep(0.02)  # a busy server is when the reset lands mid-accept
                await asyncio.sleep(0.01)
        finally:
            stop.set()
            for thread in threads:
                thread.join()
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection("127.0.0.1", port), 5
        )
        writer.write(b"ok")
        assert await asyncio.wait_for(reader.read(2), 5) == b"ok"
        writer.close()
        server.close()
        await asyncio.wait_for(server.wait_closed(), 5)

    loop = asyncio.ProactorEventLoop()
    try:
        loop.run_until_complete(scenario())
    finally:
        loop.close()

import asyncio
import os

from .protocol import create_message, read_message, DEFAULT_PORT, CHUNK_SIZE


class FileTransferClient:
    def __init__(self, host, port=DEFAULT_PORT):
        self.host = host
        self.port = port

    async def ping(self):
        try:
            reader, writer = await asyncio.open_connection(self.host, self.port)
            writer.write(create_message({"type": "ping"}))
            await writer.drain()
            resp = await read_message(reader)
            writer.close()
            await writer.wait_closed()
            return resp.get("type") == "pong"
        except Exception:
            return False

    async def send_files(self, paths, progress_callback=None):
        """Отправляет список файлов в одном TCP-соединении."""
        if not paths:
            return

        total_size = sum(os.path.getsize(p) for p in paths)
        sent_total = 0

        reader, writer = await asyncio.open_connection(self.host, self.port)
        try:
            for path in paths:
                file_name = os.path.basename(path)
                file_size = os.path.getsize(path)

                writer.write(create_message({
                    "type": "file_transfer_request",
                    "file_name": file_name,
                    "file_size": file_size,
                }))
                await writer.drain()

                response = await read_message(reader)
                if not response.get("accepted"):
                    raise Exception(response.get("message", "Rejected by server"))

                with open(path, "rb") as f:
                    while True:
                        chunk = f.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        writer.write(chunk)
                        await writer.drain()
                        sent_total += len(chunk)
                        if progress_callback:
                            progress_callback(sent_total, total_size)

                complete = await read_message(reader)
                if complete.get("status") != "ok":
                    raise Exception("Transfer failed")

        finally:
            writer.close()
            await writer.wait_closed()

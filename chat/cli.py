"""Async REPL connecting to WebSocket for CLI chat."""

import asyncio
import json
import sys

import websockets


async def cli_main(host: str = "localhost", port: int = 7777):
    """Connect to Karim's WebSocket and provide a REPL."""
    uri = f"ws://{host}:{port}/ws/chat"
    print(f"Connecting to {uri}...")

    try:
        async with websockets.connect(uri) as ws:
            print("Connected to Karim. Type /help for commands. Type 'quit' to exit.\n")

            async def reader():
                async for message in ws:
                    data = json.loads(message)
                    if data.get("type") == "response":
                        print(f"\n[Karim] {data['content']}\n")
                        print("Karim CLI > ", end="", flush=True)

            reader_task = asyncio.create_task(reader())

            while True:
                print("Karim CLI > ", end="", flush=True)
                line = await asyncio.get_event_loop().run_in_executor(None, sys.stdin.readline)
                line = line.strip()

                if line.lower() in ("quit", "exit"):
                    print("Goodbye.")
                    break

                if line:
                    await ws.send(json.dumps({"type": "message", "content": line}))

            reader_task.cancel()

    except ConnectionRefusedError:
        print(f"Cannot connect to {uri}. Is Karim running?")
    except KeyboardInterrupt:
        print("\nGoodbye.")


if __name__ == "__main__":
    asyncio.run(cli_main())

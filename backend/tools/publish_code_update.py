#!/usr/bin/env python3
import asyncio
import json
import os
import sys
import datetime
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv(), override=True)

from livekit.api import LiveKitAPI
from livekit.protocol.room import SendDataRequest, CreateRoomRequest
from livekit.protocol import models


async def main():
    if len(sys.argv) < 2:
        print("Usage: publish_code_update.py <room_name> [code_text]")
        sys.exit(1)

    room_name = sys.argv[1]
    code_text = sys.argv[2] if len(sys.argv) >= 3 else "// test code update from publisher"

    payload = {
        "type": "code_update",
        "code": code_text,
        "file": "shared_workspace.ts",
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "sender": "tool-publisher",
        "kind": "code",
    }

    data_bytes = json.dumps(payload).encode("utf-8")

    lkapi = LiveKitAPI(os.getenv("LIVEKIT_URL"), os.getenv("LIVEKIT_API_KEY"), os.getenv("LIVEKIT_API_SECRET"))

    req = SendDataRequest(
        room=room_name,
        data=data_bytes,
        kind=models.DataPacket.Kind.RELIABLE,
        topic="code_update",
    )

    try:
        # Ensure room exists (create if missing)
        try:
            await lkapi.room.create_room(CreateRoomRequest(name=room_name))
            print(f"[publisher] Created room {room_name}")
        except Exception as e:
            # If room already exists or creation fails, continue to send data
            print(f"[publisher] Room creation note: {e}")

        print(f"[publisher] Sending code_update to room {room_name}...")
        resp = await lkapi.room.send_data(req)
        print("[publisher] SendData response:", resp)
    except Exception as e:
        print("[publisher] Error sending data:", e)
    finally:
        await lkapi.aclose()


if __name__ == "__main__":
    asyncio.run(main())

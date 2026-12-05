from fastapi import FastAPI,WebSocket,WebSocketDisconnect
from typing import List






app = FastAPI()


@app.get("/")
def root():
    return {"message": "РАБотает"}
@app.get("/items/{item_id}")
def read_item(item_id: int, q: str = None):
    return {"item_id": item_id, "query": q}


class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def send_user(self,client_id:int, message: str):
        await self.active_connections[client_id - 1].send_text(message)

manager = ConnectionManager()


async def send_typing(self, client_id_id:int, to_id: int):
     """Отправить статус печатания"""
     if to_id in self.active_connections:
        await self.active_connections[to_id].send_text(
            f"TYPING: {client_id} печатает ... "
        )



async def stop_typing(self, to_id: int):
    """Убрать статус печатания"""
    if to_id in self.active_connections:
        await self.active_connections[to_id].send_text("TYPING_STOP")


async def send_edit(self, to_id: int, message_id: int, client_id: int, new_text: str):
        if to_id in self.active_connections:
                    await self.active_connections[to_id].send_text(
            f"EDIT:{message_id}:{client_id}:{new_text}"
        )



async def send_delete(self, to_id: int, message_id: int, client_id: int):
        if to_id in self.active_connections:
                    await self.active_connections[to_id].send_text(
            f"DELETE:{message_id}:{client_id}"
        )


async def send_file_info(self, to_id: int, from_id: int, file_url: str, file_name: str, is_image: bool):
    if to_id in self.active_connections:
        message = f"FILE:{from_id}:{file_url}:{file_name}:{is_image}"
        await self.active_connections[to_id].send_text(message)











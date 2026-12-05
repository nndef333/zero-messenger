from typing import Dict
from fastapi import WebSocket
import json

class ConnectionManager:
    def __init__(self):
       
        self.active_connections: Dict[str, WebSocket] = {}

    async def connect(self, client_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[str(client_id)] = websocket
        print(f"✅ Подключен пользователь: {client_id}. Всего онлайн: {len(self.active_connections)}")

    def disconnect(self, client_id: str):
        user_id = str(client_id)
        if user_id in self.active_connections:
            del self.active_connections[user_id]
            print(f"❌ Отключен пользователь: {client_id}. Всего онлайн: {len(self.active_connections)}")

    async def send_user(self, client_id: str, message: str):
        """Отправить сообщение конкретному пользователю"""
        user_id = str(client_id)
        if user_id in self.active_connections:
            try:
                await self.active_connections[user_id].send_text(message)
            except Exception as e:
                print(f"Ошибка отправки {user_id}: {e}")
                # Если соединение битое - удаляем его
                self.disconnect(user_id)

    async def send_edit(self, to_id: str, message_id: int, from_id: str, new_text: str):
        """Уведомить получателя об редактировании сообщения"""
        await self.send_user(to_id, f"EDIT:{message_id}:{new_text}:{from_id}")

    async def send_delete(self, to_id: str, message_id: int, from_id: str):
        """Уведомить получателя об удалении сообщения"""
        await self.send_user(to_id, f"DELETE:{message_id}:{from_id}")

    async def send_file_info(self, to_id: str, from_id: str, file_url: str, file_name: str, is_image: bool):
        """Отправить информацию о файле"""
        is_image_str = "true" if is_image else "false"
        # Используем специальный разделитель |, чтобы двоеточия в имени файла не ломали парсинг
        message = f"FILE|{from_id}|{file_url}|{file_name}|{is_image_str}"
        await self.send_user(to_id, message)

    async def send_voice(self, to_id: str, from_id: str, file_path: str, duration: int):
        """Отправить голосовое сообщение"""
        message = f"VOICE|{from_id}|{file_path}|{duration}"
        await self.send_user(to_id, message)

    async def send_typing(self, from_id: str, to_id: str):
        """Статус 'печатает...'"""
        await self.send_user(to_id, f"TYPING:{from_id}")

    async def stop_typing(self, from_id: str, to_id: str):
        """Остановить статус 'печатает...'"""
        await self.send_user(to_id, "TYPING_STOP")
        
    async def send_call(self, to_id: str, from_id: str, call_id: str):
        """Уведомление о входящем видеозвонке"""
        await self.send_user(to_id, f"CALL|{from_id}|{call_id}")
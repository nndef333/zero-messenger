from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
from typing import Optional
import json
import csv
import shutil
import os
import time
import asyncio
from io import StringIO
from datetime import datetime


from database import create_tables, AsyncSessionLocal
from sql import (
    save_message, get_messages, get_message, clear_private_history,
    add_reaction, remove_reaction, block_user, unblock_user, is_blocked,
    get_blocked_users, get_public_key, register_anonymous, edit_message,
    delete_message, get_all_messages, set_chat_settings, get_chat_settings,
    search_messages, update_profile, get_profile, delete_old_messages,
    get_user_groups, get_group_messages, save_voice_message, clear_group_history,
    create_group, add_member_to_group, remove_member_from_group, get_group_members,
    add_group_reaction, remove_group_reaction, use_invite_code, update_group_profile,
    get_group_profile, kick_member
)

from websocket_manager import ConnectionManager
from auth import create_anonymous_user, login_user, verify_token



async def auto_delete_scheduler():
    """Запускает очистку старых сообщений каждые 5 минут"""
    while True:
        try:
            await asyncio.sleep(300)  # 5 минут
            deleted = await delete_old_messages()
            if deleted > 0:
                print(f"🗑️ Автоудаление: удалено {deleted} сообщений")
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"❌ Ошибка в автоудалении: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # === STARTUP ===
    print("🚀 Инициализация базы данных...")
    await create_tables()
    print("✅ Таблицы PostgreSQL готовы")
    
    cleanup_task = asyncio.create_task(auto_delete_scheduler())
    print("⏰ Планировщик автоудаления запущен")
    
    yield  # <-- Приложение работает здесь
    
    # === SHUTDOWN ===
    print("🛑 Остановка сервера...")
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass
    print("👋 Сервер остановлен корректно")




app = FastAPI(lifespan=lifespan)
manager = ConnectionManager()

@app.get("/connection.js")
async def conn_js():
    return FileResponse("connection.js")


# ===== ПАПКИ =====
os.makedirs("uploads", exist_ok=True)
os.makedirs("chat_uploads", exist_ok=True)
os.makedirs("voice_uploads", exist_ok=True)
os.makedirs("exports", exist_ok=True)

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
app.mount("/chat_uploads", StaticFiles(directory="chat_uploads"), name="chat_uploads")
app.mount("/voice_uploads", StaticFiles(directory="voice_uploads"), name="voice_uploads")

# ===== МОДЕЛИ =====
class RegisterRequest(BaseModel):
    user_id: str
    public_key: str

class ProfileUpdate(BaseModel):
    avatar: Optional[str] = None
    banner: Optional[str] = None
    bio: Optional[str] = None

class SearchRequest(BaseModel):
    word: str
    limit: int = 50

class CreateGroupRequest(BaseModel):
    username: str
    name: str
    group_type: str = 'group'
    is_private: bool = False

class UpdateGroupBioRequest(BaseModel):
    bio: str

class RegisterSecureRequest(BaseModel):
    username: str
    password: str

class LoginRequest(BaseModel):
    username: str
    password: str

class ChatSettingTimeRequest(BaseModel):
    user_id: str
    delete_time_messages: float

# ===== ОСНОВНЫЕ МАРШРУТЫ =====
@app.get("/")
async def get():
    if os.path.exists("client.html"):
        with open("client.html", "r", encoding="utf-8") as f:
            return HTMLResponse(f.read())
    return HTMLResponse("<h1>client.html не найден</h1>")

@app.get("/history/{client_id}")
async def get_chat_history(client_id: str):
    messages = await get_messages(client_id)
    return {"client_id": client_id, "messages": messages}

@app.get("/message/{message_id}")
async def get_message_api(message_id: int):
    result = await get_message(message_id)
    if result:
        return result
    return {"error": "Not found"}

# ===== РЕГИСТРАЦИЯ =====
@app.post("/register")
async def register(data: RegisterRequest):
    success = await register_anonymous(data.user_id, data.public_key)
    return {"ok": success}

@app.get("/public_key/{user_id}")
async def get_key(user_id: str):
    key = await get_public_key(user_id)
    if key:
        return {"user_id": user_id, "public_key": key}
    return {"error": "User not found"}

# ===== ПРОФИЛЬ =====
@app.get("/profile/{user_id}")
async def get_profile_api(user_id: str):
    profile = await get_profile(user_id)
    if profile:
        return profile
    return {"user_id": user_id, "avatar": None, "banner": None, "bio": None}

@app.post("/profile/{user_id}")
async def update_profile_api(user_id: str, data: ProfileUpdate):
    await update_profile(user_id, data.avatar, data.banner, data.bio)
    return {"ok": True}

@app.post("/upload_avatar/{user_id}")
async def upload_avatar(user_id: str, file: UploadFile = File(...)):
    ext = file.filename.split('.')[-1] if '.' in file.filename else 'jpg'
    path = f"uploads/{user_id}_avatar.{ext}"
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    url = f"/{path}"
    await update_profile(user_id, avatar=url)
    return {"url": url}

@app.post("/upload_banner/{user_id}")
async def upload_banner(user_id: str, file: UploadFile = File(...)):
    ext = file.filename.split('.')[-1] if '.' in file.filename else 'jpg'
    path = f"uploads/{user_id}_banner.{ext}"
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    url = f"/{path}"
    await update_profile(user_id, banner=url)
    return {"url": url}

@app.delete("/delete_avatar/{user_id}")
async def delete_avatar(user_id: str):
    await update_profile(user_id, avatar=None)
    return {"ok": True}

@app.delete("/delete_banner/{user_id}")
async def delete_banner(user_id: str):
    await update_profile(user_id, banner=None)
    return {"ok": True}

# ===== ФАЙЛЫ В ЧАТЕ =====
@app.post("/upload_chat_file/{user_id}")
async def upload_chat_file(user_id: str, file: UploadFile = File(...)):
    original_name = file.filename or "file"
    file_extension = original_name.split(".")[-1] if "." in original_name else ""
    unique_name = f"{user_id}_{int(time.time())}.{file_extension}"
    file_path = f"chat_uploads/{unique_name}"
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    is_image = file_extension.lower() in ["jpg", "jpeg", "png", "gif", "webp"]
    file_url = f"/chat_uploads/{unique_name}"
    return {"url": file_url, "name": original_name, "is_image": is_image}

# ===== ГОЛОСОВЫЕ СООБЩЕНИЯ =====
@app.post("/upload_voice/{user_id}")
async def upload_voice(user_id: str, file: UploadFile = File(...), duration: int = 0):
    unique_name = f"{user_id}_{int(time.time())}.ogg"
    file_path = f"voice_uploads/{unique_name}"
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    voice_url = f"/voice_uploads/{unique_name}"
    message_id = await save_voice_message(from_id=user_id, file_path=voice_url, duration=duration)
    
    return {"file_path": voice_url, "duration": duration, "message_id": message_id}

# ===== ПОИСК =====
@app.post("/search/{user_id}")
async def search_messages_api(user_id: str, request: SearchRequest):
    results = await search_messages(user_id, request.word, request.limit)
    return {"user_id": user_id, "word": request.word, "count": len(results), "results": results}

# ===== РЕАКЦИИ =====
@app.post("/reaction/{message_id}/{user_id}")
async def add_reaction_api(message_id: int, user_id: str, reaction: str):
    await add_reaction(message_id, user_id, reaction)
    return {"ok": True}

@app.delete("/reaction/{message_id}/{user_id}")
async def remove_reaction_api(message_id: int, user_id: str):
    await remove_reaction(message_id, user_id)
    return {"ok": True}

# ===== ГРУППЫ =====
@app.post("/group/create/{user_id}")
async def create_group_api(user_id: str, data: CreateGroupRequest):
    result = await create_group(data.username, data.name, user_id, data.group_type, data.is_private)
    if "error" in result:
        return result
    return {"group_id": result["group_id"], "invite_link": f"/join/{result['invite_code']}" if result.get('invite_code') else None}

@app.post("/join/{invite_code}")
async def join_by_invite(invite_code: str, user_id: str):
    return await use_invite_code(invite_code, user_id)

@app.post("/group/{group_id}/add/{user_id}")
async def add_member_api(group_id: int, user_id: str):
    success = await add_member_to_group(group_id, user_id)
    return {"ok": success}

@app.delete("/group/{group_id}/remove/{user_id}")
async def remove_member_api(group_id: int, user_id: str):
    await remove_member_from_group(group_id, user_id)
    return {"ok": True}

@app.get("/groups/{user_id}")
async def get_groups_api(user_id: str):
    return {"groups": await get_user_groups(user_id)}

@app.get("/group/{group_id}/members")
async def get_members_api(group_id: int):
    return {"members": await get_group_members(group_id)}

@app.get("/group/{group_id}/messages")
async def get_group_messages_api(group_id: int, limit: int = 50):
    return {"messages": await get_group_messages(group_id, limit)}

# ===== ГРУППЫ — РЕАКЦИИ =====
@app.post("/group/reaction/{message_id}/{user_id}")
async def add_group_reaction_api(message_id: int, user_id: str, reaction: str):
    await add_group_reaction(message_id, user_id, reaction)
    return {"ok": True}

@app.delete("/group/reaction/{message_id}/{user_id}")
async def remove_group_reaction_api(message_id: int, user_id: str):
    await remove_group_reaction(message_id, user_id)
    return {"ok": True}

# ===== ГРУППЫ — КАСТОМИЗАЦИЯ =====
@app.post("/group/{group_id}/upload_avatar/{user_id}")
async def upload_group_avatar(group_id: int, user_id: str, file: UploadFile = File(...)):
    profile = await get_group_profile(group_id)
    if not profile or profile["owner_id"] != user_id:
        return {"error": "Только владелец может менять аватарку"}
    ext = file.filename.split(".")[-1] if "." in file.filename else "jpg"
    name = f"group_{group_id}_avatar.{ext}"
    path = f"uploads/{name}"
    with open(path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    url = f"/uploads/{name}"
    await update_group_profile(group_id, avatar=url)
    return {"avatar_url": url}

@app.post("/group/{group_id}/upload_banner/{user_id}")
async def upload_group_banner(group_id: int, user_id: str, file: UploadFile = File(...)):
    profile = await get_group_profile(group_id)
    if not profile or profile["owner_id"] != user_id:
        return {"error": "Только владелец может менять баннер"}
    ext = file.filename.split(".")[-1] if "." in file.filename else "jpg"
    name = f"group_{group_id}_banner.{ext}"
    path = f"uploads/{name}"
    with open(path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    url = f"/uploads/{name}"
    await update_group_profile(group_id, banner=url)
    return {"banner_url": url}

@app.post("/group/{group_id}/bio/{user_id}")
async def update_group_bio(group_id: int, user_id: str, data: UpdateGroupBioRequest):
    profile = await get_group_profile(group_id)
    if not profile or profile["owner_id"] != user_id:
        return {"error": "Только владелец может менять описание"}
    await update_group_profile(group_id, bio=data.bio)
    return {"ok": True}

@app.get("/group/{group_id}/profile")
async def get_group_profile_api(group_id: int):
    profile = await get_group_profile(group_id)
    if profile:
        return profile
    return {"error": "Группа не найдена"}

@app.delete("/group/{group_id}/avatar/{user_id}")
async def delete_group_avatar(group_id: int, user_id: str):
    profile = await get_group_profile(group_id)
    if not profile or profile["owner_id"] != user_id:
        return {"error": "Только владелец может удалить аватарку"}
    await update_group_profile(group_id, avatar=None)
    return {"ok": True}

@app.delete("/group/{group_id}/banner/{user_id}")
async def delete_group_banner(group_id: int, user_id: str):
    profile = await get_group_profile(group_id)
    if not profile or profile["owner_id"] != user_id:
        return {"error": "Только владелец может удалить баннер"}
    await update_group_profile(group_id, banner=None)
    return {"ok": True}

# ===== АДМИНИСТРИРОВАНИЕ =====
@app.delete("/group/{group_id}/kick/{admin_id}/{user_id}")
async def kick_member_api(group_id: int, admin_id: str, user_id: str):
    return await kick_member(group_id, admin_id, user_id)

# ===== ОЧИСТКА ИСТОРИИ =====
@app.delete("/history/private/{user_id}/{other_user_id}")
async def clear_private_history_api(user_id: str, other_user_id: str):
    deleted = await clear_private_history(user_id, other_user_id)
    return {"deleted": deleted, "message": f"Удалено {deleted} сообщений"}

@app.delete("/history/group/{group_id}/{user_id}")
async def clear_group_history_api(group_id: int, user_id: str):
    return await clear_group_history(group_id, user_id)

# ===== ЧЁРНЫЙ СПИСОК =====
@app.post("/block/{blocker_id}/{blocked_id}")
async def block_user_api(blocker_id: str, blocked_id: str):
    success = await block_user(blocker_id, blocked_id)
    if success:
        return {"ok": True, "message": "Пользователь заблокирован"}
    return {"ok": False, "message": "Уже в черном списке"}

@app.delete("/block/{blocker_id}/{blocked_id}")
async def unblock_user_api(blocker_id: str, blocked_id: str):
    await unblock_user(blocker_id, blocked_id)
    return {"ok": True, "message": "Пользователь разблокирован"}

@app.get("/blocked/{user_id}")
async def get_blocked_api(user_id: str):
    return {"blocked": await get_blocked_users(user_id)}

@app.get("/is_blocked/{blocker_id}/{blocked_id}")
async def check_blocked_api(blocker_id: str, blocked_id: str):
    return {"blocked": await is_blocked(blocker_id, blocked_id)}

# ===== НАСТРОЙКИ ЧАТА (автоудаление) =====
@app.post("/chat/settings/{my_id}")
async def set_chat_settings_api(my_id: str, data: ChatSettingTimeRequest):
    await set_chat_settings(my_id, data.user_id, data.delete_time_messages)
    return {"ok": True, "delete_time_messages": data.delete_time_messages}

@app.get("/chat/settings/{my_id}/{other_id}")
async def get_chat_settings_api(my_id: str, other_id: str):
    settings = await get_chat_settings(my_id, other_id)
    return {"delete_time_messages": settings}

# ===== БЕЗОПАСНАЯ РЕГИСТРАЦИЯ =====
@app.post("/register_secure")
async def register_secure(data: RegisterSecureRequest):
    return await create_anonymous_user(data.username, data.password)

@app.post("/login_secure")
async def login_secure(data: LoginRequest):
    return await login_user(data.username, data.password)

# ===== ЭКСПОРТ =====
@app.get("/export/{user_id}/{format}")
async def export_history(user_id: str, format: str):
    messages = await get_all_messages(user_id)
    groups = await get_user_groups(user_id)
    group_messages = []
    for group in groups:
        msgs = await get_group_messages(group["id"], limit=1000000)
        for msg in msgs:
            msg["group_name"] = group["name"]
            group_messages.append(msg)

    if format == "json":
        data = {"user_id": user_id, "export_date": str(datetime.now()), "private_messages": messages, "group_messages": group_messages}
        file_path = f"exports/user_{user_id}_history.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)
        return FileResponse(file_path, filename=f"history_{user_id}.json")

    elif format == "txt":
        file_path = f"exports/user_{user_id}_history.txt"
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(f"Экспорт истории пользователя {user_id}\n")
            f.write(f"Дата экспорта: {datetime.now()}\n")
            f.write("=" * 50 + "\n\nЛИЧНЫЕ СООБЩЕНИЯ:\n")
            for msg in messages:
                f.write(f"[{msg['time']}] От {msg['from']} → {msg['to']}: {msg['text']}\n")
            f.write("\nСООБЩЕНИЯ В ГРУППАХ:\n")
            for msg in group_messages:
                f.write(f"[{msg['time']}] Группа {msg['group_name']} От {msg['from_id']}: {msg['message']}\n")
        return FileResponse(file_path, filename=f"history_{user_id}.txt")

    elif format == "csv":
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(["Тип", "Дата", "От", "Кому", "Текст", "Группа"])
        for msg in messages:
            writer.writerow(["Личное", msg['time'], msg['from'], msg['to'], msg['text'], ""])
        for msg in group_messages:
            writer.writerow(["Группа", msg['time'], msg['from_id'], "", msg['message'], msg['group_name']])
        file_path = f"exports/user_{user_id}_history.csv"
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(output.getvalue())
        return FileResponse(file_path, filename=f"history_{user_id}.csv")

    return {"error": "Неверный формат. Используйте json, txt или csv"}

# ===== ОДИН ГЛАВНЫЙ WEB SOCKET =====
@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    await manager.connect(client_id, websocket)

    history = await get_messages(client_id)
    await websocket.send_text(f"HISTORY:{json.dumps(history, ensure_ascii=False)}")

    try:
        while True:
            data = await websocket.receive_text()

            if data.startswith("EDIT:"):
                parts = data.split(":", 2)
                if len(parts) < 3:
                    continue
                message_id = int(parts[1])
                new_text = parts[2]
                if await edit_message(message_id, client_id, new_text):
                    msg = await get_message(message_id)
                    if msg:
                        await manager.send_edit(msg["to_id"], message_id, client_id, new_text)
                    await manager.send_user(client_id, f"EDITED:{message_id}:{new_text}")
                continue

            if data.startswith("DELETE:"):
                parts = data.split(":", 1)
                if len(parts) < 2:
                    continue
                message_id = int(parts[1])
                msg_before = await get_message(message_id)
                if await delete_message(message_id, client_id):
                    if msg_before:
                        await manager.send_delete(msg_before["to_id"], message_id, client_id)
                    await manager.send_user(client_id, f"DELETED:{message_id}")
                continue

            if data.startswith("TYPING:"):
                parts = data.split(":", 1)
                if len(parts) > 1:
                    await manager.send_typing(client_id, parts[1])
                continue

            if "|" in data:
                parts = data.split("|")
                cmd = parts[0]

                if cmd == "FILE" and len(parts) >= 5:
                    to_id = parts[1]
                    file_url = parts[2]
                    file_name = parts[3]
                    is_image = parts[4] == "true"

                    if await is_blocked(to_id, client_id):
                        await manager.send_user(client_id, "ERROR:Вы заблокированы")
                        continue

                    msg_id = await save_message(client_id, to_id, f"[ФАЙЛ] {file_name}")
                    await manager.send_file_info(to_id, client_id, file_url, file_name, is_image)
                    await manager.send_user(client_id, f"FILE_SENT|{msg_id}|{file_url}|{file_name}|{is_image}")
                    continue

                if cmd == "VOICE" and len(parts) >= 4:
                    to_id = parts[1]
                    file_path = parts[2]
                    duration = int(parts[3])

                    if await is_blocked(to_id, client_id):
                        await manager.send_user(client_id, "ERROR:Вы заблокированы")
                        continue

                    msg_id = await save_message(client_id, to_id, f"[ГОЛОСОВОЕ] {duration}сек")
                    await manager.send_voice(to_id, client_id, file_path, duration)
                    await manager.send_user(client_id, f"VOICE_SENT|{msg_id}|{file_path}|{duration}")
                    continue

                if cmd == "CALL" and len(parts) >= 3:
                    to_id = parts[1]
                    call_id = parts[2]
                    await manager.send_call(to_id, client_id, call_id)
                    continue

                if cmd == "CALL_REJECT" and len(parts) >= 2:
                    to_id = parts[1]
                    await manager.send_user(to_id, "CALL_REJECTED")
                    continue

            if ": " in data:
                to_id_str, text = data.split(": ", 1)
                to_id = to_id_str.strip()
                if not to_id:
                    continue

                if await is_blocked(to_id, client_id):
                    await manager.send_user(client_id, "ERROR:Вы заблокированы этим пользователем")
                    continue
                if await is_blocked(client_id, to_id):
                    await manager.send_user(client_id, "ERROR:Вы заблокировали этого пользователя")
                    continue

                reply_to = None
                if text.startswith("REPLY:"):
                    reply_parts = text.split(":", 2)
                    if len(reply_parts) >= 3:
                        reply_to = int(reply_parts[1])
                        text = reply_parts[2]

                delete_time = await get_chat_settings(client_id, to_id)
                msg_id = await save_message(client_id, to_id, text, reply_to, delete_time)

                if reply_to:
                    await manager.send_user(to_id, f"REPLY_MSG:{client_id}:{reply_to}:{text}")
                else:
                    await manager.send_user(to_id, f"MSG:{client_id}:{msg_id}:{text}")
                continue

    except WebSocketDisconnect:
        manager.disconnect(client_id)
    except Exception as e:
        print(f"❌ Ошибка в WebSocket {client_id}: {e}")
        manager.disconnect(client_id)

# ===== ВИДЕОЗВОНКИ (WebSocket) =====
class CallManager:
    def __init__(self):
        self.connections = {}

call_manager = CallManager()

@app.websocket("/ws/call/{call_id}/{user_id}")
async def call_websocket(websocket: WebSocket, call_id: str, user_id: str):
    await websocket.accept()
    if call_id not in call_manager.connections:
        call_manager.connections[call_id] = {}
    call_manager.connections[call_id][user_id] = websocket

    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            for uid, conn in call_manager.connections.get(call_id, {}).items():
                if uid != user_id:
                    await conn.send_text(json.dumps(message))
    except WebSocketDisconnect:
        if call_id in call_manager.connections:
            if user_id in call_manager.connections[call_id]:
                del call_manager.connections[call_id][user_id]
            if not call_manager.connections[call_id]:
                del call_manager.connections[call_id]

# ===== ЗАПУСК =====
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

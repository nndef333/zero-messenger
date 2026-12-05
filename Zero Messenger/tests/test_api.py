import pytest
from unittest.mock import AsyncMock, patch
from fastapi import WebSocketDisconnect
from httpx import AsyncClient, ASGITransport
from main import app, websocket_endpoint

@pytest.mark.asyncio
async def test_register_and_profile_endpoints():
    with patch("main.register_anonymous", new_callable=AsyncMock, return_value=True), \
         patch("main.get_profile", new_callable=AsyncMock, return_value={"user_id": "u1", "avatar": None, "banner": None, "bio": "Тест"}):
        
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            res_reg = await ac.post("/register", json={"user_id": "u1", "public_key": "pub_key_123"})
            assert res_reg.status_code == 200
            assert res_reg.json() == {"ok": True}
            
            res_prof = await ac.get("/profile/u1")
            assert res_prof.status_code == 200
            assert res_prof.json()["bio"] == "Тест"

@pytest.mark.asyncio
async def test_blacklist_endpoints():
    with patch("main.block_user", new_callable=AsyncMock, return_value=True), \
         patch("main.is_blocked", new_callable=AsyncMock, return_value=True):
        
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            res_block = await ac.post("/block/100/200")
            assert res_block.json()["ok"] is True
            
            res_check = await ac.get("/is_blocked/100/200")
            assert res_check.json() == {"blocked": True}

@pytest.mark.asyncio
async def test_websocket_chat_and_calls_flow():
    mock_ws = AsyncMock()
    # Имитируем 2 сообщения от клиента, затем отключение
    mock_ws.receive_text.side_effect = [
        "x9y8z7w6: Привет, тест!",
        "CALL|x9y8z7w6|call_12345",
        WebSocketDisconnect()
    ]

    with patch("main.get_messages", new_callable=AsyncMock, return_value=[]), \
         patch("main.is_blocked", new_callable=AsyncMock, return_value=False), \
         patch("main.get_chat_settings", new_callable=AsyncMock, return_value=0.0), \
         patch("main.save_message", new_callable=AsyncMock, return_value=555), \
         patch("main.manager.send_user", new_callable=AsyncMock) as mock_send:
        
        await websocket_endpoint(mock_ws, "a1b2c3d4")
        
        # Проверяем, что оба сообщения ушли получателю в нужном формате
        mock_send.assert_any_await("x9y8z7w6", "MSG:a1b2c3d4:555:Привет, тест!")
        mock_send.assert_any_await("x9y8z7w6", "CALL|a1b2c3d4|call_12345")

@pytest.mark.asyncio
async def test_websocket_blocked_user_cannot_send():
    mock_ws = AsyncMock()
    mock_ws.receive_text.side_effect = [
        "102: Пробую написать в ЧС",
        WebSocketDisconnect()
    ]

    with patch("main.get_messages", new_callable=AsyncMock, return_value=[]), \
         patch("main.is_blocked", new_callable=AsyncMock, return_value=True), \
         patch("main.manager.send_user", new_callable=AsyncMock) as mock_send:
        
        await websocket_endpoint(mock_ws, "101")
        mock_send.assert_any_await("101", "ERROR:Вы заблокированы этим пользователем")

@pytest.mark.asyncio
async def test_websocket_edit_and_delete_flow():
    fake_msg = {"id": 777, "from_id": "101", "to_id": "102", "message": "Старый текст"}
    mock_ws = AsyncMock()
    mock_ws.receive_text.side_effect = [
        "EDIT:777:Исправленный текст",
        "DELETE:777",
        WebSocketDisconnect()
    ]

    with patch("main.get_messages", new_callable=AsyncMock, return_value=[]), \
         patch("main.edit_message", new_callable=AsyncMock, return_value=True), \
         patch("main.delete_message", new_callable=AsyncMock, return_value=True), \
         patch("main.get_message", new_callable=AsyncMock, return_value=fake_msg), \
         patch("main.manager.send_user", new_callable=AsyncMock) as mock_send:
        
        await websocket_endpoint(mock_ws, "101")
        mock_send.assert_any_await("102", "EDIT:777:Исправленный текст:101")
        mock_send.assert_any_await("102", "DELETE:777:101")

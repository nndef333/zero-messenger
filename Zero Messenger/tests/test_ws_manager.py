import pytest
from unittest.mock import AsyncMock
from websocket_manager import ConnectionManager

@pytest.mark.asyncio
async def test_connect_and_disconnect():
    manager = ConnectionManager()
    mock_ws = AsyncMock()
    
    await manager.connect("user_1", mock_ws)
    mock_ws.accept.assert_awaited_once()
    assert "user_1" in manager.active_connections
    
    manager.disconnect("user_1")
    assert "user_1" not in manager.active_connections

@pytest.mark.asyncio
async def test_send_messages_formatting():
    manager = ConnectionManager()
    mock_ws = AsyncMock()
    await manager.connect("user_2", mock_ws)
    
    # Проверка обычного сообщения
    await manager.send_user("user_2", "Привет")
    mock_ws.send_text.assert_awaited_with("Привет")
    
    # Проверка файла (разделитель | как ждет фронтенд)
    await manager.send_file_info("user_2", "user_1", "/chat_uploads/doc.pdf", "doc.pdf", False)
    mock_ws.send_text.assert_awaited_with("FILE|user_1|/chat_uploads/doc.pdf|doc.pdf|false")
    
    # Проверка редактирования
    await manager.send_edit("user_2", 10, "user_1", "Новый текст")
    mock_ws.send_text.assert_awaited_with("EDIT:10:Новый текст:user_1")

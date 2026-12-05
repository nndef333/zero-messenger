import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from database import Base
import sql
import auth

@pytest_asyncio.fixture
async def test_db(monkeypatch):
    # Создаем чистую БД в памяти для каждого теста
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    TestSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    # Подменяем фабрику сессий в модулях sql и auth
    monkeypatch.setattr(sql, "AsyncSessionLocal", TestSessionLocal)
    monkeypatch.setattr(auth, "AsyncSessionLocal", TestSessionLocal)

    yield
    await engine.dispose()

@pytest.mark.asyncio
async def test_messages_crud_and_search(test_db):
    # Сохранение и получение
    msg_id = await sql.save_message("10", "20", "Привет, это тестовое сообщение")
    assert msg_id is not None

    msg = await sql.get_message(msg_id)
    assert msg["message"] == "Привет, это тестовое сообщение"

    # Поиск по слову
    found = await sql.search_messages("10", "тестовое")
    assert len(found) == 1
    assert found[0]["id"] == msg_id

    # Редактирование (чужой пользователь не может редактировать)
    assert await sql.edit_message(msg_id, "999", "Взлом") is False
    assert await sql.edit_message(msg_id, "10", "Измененный текст") is True
    assert (await sql.get_message(msg_id))["message"] == "Измененный текст"

    # Удаление
    assert await sql.delete_message(msg_id, "10") is True
    assert await sql.get_message(msg_id) is None

@pytest.mark.asyncio
async def test_reactions_and_blacklist(test_db):
    msg_id = await sql.save_message("10", "20", "Оцени это")
    
    # Добавление и смена реакции
    await sql.add_reaction(msg_id, "20", "👍")
    await sql.add_reaction(msg_id, "20", "🔥")
    reactions = await sql.get_reactions(msg_id)
    assert len(reactions) == 1
    assert reactions[0]["reaction"] == "🔥"
    assert reactions[0]["users"] == ["20"]

    # Черный список
    assert await sql.block_user("20", "10") is True
    assert await sql.block_user("20", "10") is False  # повторная блокировка не проходит
    assert await sql.is_blocked("20", "10") is True
    
    await sql.unblock_user("20", "10")
    assert await sql.is_blocked("20", "10") is False

@pytest.mark.asyncio
async def test_secure_registration_and_login(test_db):
    reg = await auth.create_anonymous_user("gleb_dev", "StrongPass123")
    assert "token" in reg
    assert reg["username"] == "gleb_dev"

    # Дубликат имени запрещен
    dup = await auth.create_anonymous_user("gleb_dev", "AnotherPass")
    assert dup == {"error": "Username already exists"}

    # Успешный вход и неверный пароль
    ok_login = await auth.login_user("gleb_dev", "StrongPass123")
    assert "token" in ok_login

    bad_login = await auth.login_user("gleb_dev", "WrongPass")
    assert bad_login == {"error": "Invalid password"}

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, Float, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False)


AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


# МОДЕЛИ БАЗЫ ДАННЫХ


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(50), unique=True, nullable=False, index=True)  # String ID для совместимости
    public_key = Column(Text)
    avatar = Column(Text)
    banner = Column(Text)
    bio = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class UserSecure(Base):
    __tablename__ = "users_secure"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    anonymous_id = Column(String(50), unique=True, nullable=False)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(Text, nullable=False)
    public_key = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Message(Base):
    __tablename__ = "messages"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    from_id = Column(String(50), nullable=False, index=True)
    to_id = Column(String(50), nullable=False, index=True)
    message = Column(Text, nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    is_read = Column(Boolean, default=False)
    reply_to = Column(Integer, ForeignKey("messages.id"), nullable=True)
    auto_delete = Column(Float, default=0)

class Group(Base):
    __tablename__ = "groups"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String(100), nullable=False)
    type = Column(String(20), default="group")
    is_private = Column(Boolean, default=False)
    owner_id = Column(String(50), nullable=False)
    invite_code = Column(String(50), unique=True, nullable=True)
    avatar = Column(Text)
    banner = Column(Text)
    bio = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class GroupMember(Base):
    __tablename__ = "group_members"
    
    group_id = Column(Integer, ForeignKey("groups.id"), primary_key=True)
    user_id = Column(String(50), primary_key=True)
    role = Column(String(20), default="member")
    joined_at = Column(DateTime(timezone=True), server_default=func.now())

class GroupMessage(Base):
    __tablename__ = "group_messages"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    from_id = Column(String(50), nullable=False)
    message = Column(Text, nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), index=True)

class MessageReaction(Base):
    __tablename__ = "message_reactions"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    message_id = Column(Integer, ForeignKey("messages.id"), nullable=False, index=True)
    user_id = Column(String(50), nullable=False)
    reaction = Column(String(10), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (UniqueConstraint('message_id', 'user_id', name='uq_message_user_reaction'),)

class GroupReaction(Base):
    __tablename__ = "group_reactions"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    message_id = Column(Integer, ForeignKey("group_messages.id"), nullable=False, index=True)
    user_id = Column(String(50), nullable=False)
    reaction = Column(String(10), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (UniqueConstraint('message_id', 'user_id', name='uq_group_message_user_reaction'),)

class GroupInvite(Base):
    __tablename__ = "group_invites"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False)
    invite_code = Column(String(50), unique=True, nullable=False, index=True)
    created_by = Column(String(50), nullable=False)
    max_uses = Column(Integer, default=1)
    uses = Column(Integer, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Blacklist(Base):
    __tablename__ = "blacklist"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    blocker_id = Column(String(50), nullable=False, index=True)
    blocked_id = Column(String(50), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (UniqueConstraint('blocker_id', 'blocked_id', name='uq_blacklist'),)

class ChatSettings(Base):
    __tablename__ = "chat_settings"
    
    user1_id = Column(String(50), primary_key=True)
    user2_id = Column(String(50), primary_key=True)
    delete_time_messages = Column(Float, default=0)


# ФУНКЦИЯ СОЗДАНИЯ ТАБЛИЦ


async def create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("✅ Таблицы PostgreSQL созданы")

# Функция для получения сессии (используется в зависимостях FastAPI)
async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
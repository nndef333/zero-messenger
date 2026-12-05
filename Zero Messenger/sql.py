from sqlalchemy import select, delete, update, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from database import AsyncSessionLocal, Message, User, Group, GroupMember, GroupMessage, MessageReaction, GroupReaction, Blacklist, ChatSettings, UserSecure, GroupInvite
import secrets
import string
from datetime import datetime, timedelta
import asyncio

# ============================================
# HELPER: получение сессии для синхронного кода
# ============================================

def get_session():
    return AsyncSessionLocal()

# ============================================
# 4. СООБЩЕНИЯ
# ============================================

async def save_message(from_id, to_id, message, reply_to=None, delete_time=0):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            msg = Message(
                from_id=str(from_id),
                to_id=str(to_id),
                message=message,
                reply_to=reply_to,
                auto_delete=delete_time
            )
            session.add(msg)
        await session.commit()
        return msg.id

async def get_messages(user_id, limit=50):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Message)
            .where(or_(Message.from_id == str(user_id), Message.to_id == str(user_id)))
            .order_by(Message.timestamp.desc())
            .limit(limit)
        )
        messages = result.scalars().all()
        return [{"id": m.id, "from": m.from_id, "to": m.to_id, "text": m.message, "time": m.timestamp.isoformat()} for m in messages]

async def get_message(message_id):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Message).where(Message.id == message_id)
        )
        msg = result.scalar_one_or_none()
        if msg:
            return {"id": msg.id, "from_id": msg.from_id, "to_id": msg.to_id, "message": msg.message}
        return None

async def edit_message(message_id, user_id, new_text):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            result = await session.execute(
                update(Message)
                .where(and_(Message.id == message_id, Message.from_id == str(user_id)))
                .values(message=new_text)
            )
            return result.rowcount > 0

async def delete_message(message_id, user_id):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            result = await session.execute(
                delete(Message)
                .where(and_(Message.id == message_id, Message.from_id == str(user_id)))
            )
            return result.rowcount > 0

async def search_messages(user_id, word, limit=50):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Message)
            .where(
                and_(
                    or_(Message.from_id == str(user_id), Message.to_id == str(user_id)),
                    Message.message.ilike(f"%{word}%")
                )
            )
            .order_by(Message.timestamp.desc())
            .limit(limit)
        )
        messages = result.scalars().all()
        return [{"id": m.id, "from": m.from_id, "to": m.to_id, "text": m.message, "time": m.timestamp.isoformat()} for m in messages]

async def get_all_messages(user_id):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Message)
            .where(or_(Message.from_id == str(user_id), Message.to_id == str(user_id)))
            .order_by(Message.timestamp.asc())
        )
        messages = result.scalars().all()
        return [{"id": m.id, "from": m.from_id, "to": m.to_id, "text": m.message, "time": m.timestamp.isoformat()} for m in messages]

async def clear_private_history(user_id, other_user_id):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            result = await session.execute(
                delete(Message).where(
                    or_(
                        and_(Message.from_id == str(user_id), Message.to_id == str(other_user_id)),
                        and_(Message.from_id == str(other_user_id), Message.to_id == str(user_id))
                    )
                )
            )
            return result.rowcount

# ============================================
# 5. АНОНИМНЫЕ ПОЛЬЗОВАТЕЛИ
# ============================================

async def register_anonymous(user_id, public_key):
    async with AsyncSessionLocal() as session:
        try:
            async with session.begin():
                user = User(user_id=str(user_id), public_key=public_key)
                session.add(user)
            return True
        except Exception:
            return False

async def get_public_key(user_id):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(User.public_key).where(User.user_id == str(user_id))
        )
        row = result.scalar_one_or_none()
        return row

async def update_profile(user_id, avatar=None, banner=None, bio=None):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            updates = {}
            if avatar is not None:
                updates["avatar"] = avatar
            if banner is not None:
                updates["banner"] = banner
            if bio is not None:
                updates["bio"] = bio
            
            if updates:
                await session.execute(
                    update(User)
                    .where(User.user_id == str(user_id))
                    .values(**updates)
                )

async def get_profile(user_id):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(User).where(User.user_id == str(user_id))
        )
        user = result.scalar_one_or_none()
        if user:
            return {
                "user_id": user.user_id,
                "avatar": user.avatar,
                "banner": user.banner,
                "bio": user.bio
            }
        return None

# ============================================
# 6. РЕАКЦИИ
# ============================================

async def add_reaction(message_id, user_id, reaction):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            # Проверяем, существует ли реакция
            result = await session.execute(
                select(MessageReaction).where(
                    and_(MessageReaction.message_id == message_id, MessageReaction.user_id == str(user_id))
                )
            )
            existing = result.scalar_one_or_none()
            
            if existing:
                existing.reaction = reaction
            else:
                new_reaction = MessageReaction(
                    message_id=message_id,
                    user_id=str(user_id),
                    reaction=reaction
                )
                session.add(new_reaction)

async def remove_reaction(message_id, user_id):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await session.execute(
                delete(MessageReaction).where(
                    and_(MessageReaction.message_id == message_id, MessageReaction.user_id == str(user_id))
                )
            )

async def get_reactions(message_id):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(
                MessageReaction.reaction,
                func.count(MessageReaction.id).label("count"),
                func.group_concat(MessageReaction.user_id).label("users")
            )
            .where(MessageReaction.message_id == message_id)
            .group_by(MessageReaction.reaction)
        )
        rows = result.all()
        return [
            {
                "reaction": row.reaction,
                "count": row.count,
                "users": row.users.split(",") if row.users else []
            }
            for row in rows
        ]

# ============================================
# 12. ЧЁРНЫЙ СПИСОК
# ============================================

async def block_user(blocker_id, blocked_id):
    async with AsyncSessionLocal() as session:
        try:
            async with session.begin():
                entry = Blacklist(blocker_id=str(blocker_id), blocked_id=str(blocked_id))
                session.add(entry)
            return True
        except Exception:
            return False

async def unblock_user(blocker_id, blocked_id):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await session.execute(
                delete(Blacklist).where(
                    and_(Blacklist.blocker_id == str(blocker_id), Blacklist.blocked_id == str(blocked_id))
                )
            )

async def is_blocked(blocker_id, blocked_id):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Blacklist).where(
                and_(Blacklist.blocker_id == str(blocker_id), Blacklist.blocked_id == str(blocked_id))
            )
        )
        return result.scalar_one_or_none() is not None

async def get_blocked_users(user_id):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Blacklist.blocked_id).where(Blacklist.blocker_id == str(user_id))
        )
        return [row[0] for row in result.all()]

# ============================================
# 13. НАСТРОЙКИ ЧАТА
# ============================================

async def set_chat_settings(user1_id, user2_id, delete_time):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            id1, id2 = sorted([str(user1_id), str(user2_id)])
            
            result = await session.execute(
                select(ChatSettings).where(
                    and_(ChatSettings.user1_id == id1, ChatSettings.user2_id == id2)
                )
            )
            existing = result.scalar_one_or_none()
            
            if existing:
                existing.delete_time_messages = delete_time
            else:
                settings = ChatSettings(user1_id=id1, user2_id=id2, delete_time_messages=delete_time)
                session.add(settings)

async def get_chat_settings(user1_id, user2_id):
    async with AsyncSessionLocal() as session:
        id1, id2 = sorted([str(user1_id), str(user2_id)])
        result = await session.execute(
            select(ChatSettings.delete_time_messages).where(
                and_(ChatSettings.user1_id == id1, ChatSettings.user2_id == id2)
            )
        )
        row = result.scalar_one_or_none()
        return row if row else 0.0

# ============================================
# 14. АВТОУДАЛЕНИЕ
# ============================================

async def delete_old_messages():
    async with AsyncSessionLocal() as session:
        async with session.begin():
            # Удаляем сообщения, у которых auto_delete > 0 и прошло больше времени
            cutoff_time = datetime.now() - timedelta(hours=1)  # Примерная логика
            result = await session.execute(
                delete(Message).where(
                    and_(
                        Message.auto_delete > 0,
                        Message.timestamp < cutoff_time
                    )
                )
            )
            deleted = result.rowcount
            print(f"🗑️ Удалено {deleted} сообщений с автоудалением")
            return deleted
    
async def save_voice_message(**k): return None
async def clear_group_history(*a): return {"deleted": 0}
async def create_group(*a, **k): return {"error": "в разработке"}
async def add_member_to_group(*a): return False
async def remove_member_from_group(*a): pass
async def delete_group(*a): pass
async def get_user_groups(*a): return []
async def get_group_members(*a): return []
async def get_group_messages(*a, **k): return []
async def save_group_message(*a): return None
async def add_group_reaction(*a): pass
async def remove_group_reaction(*a): pass
async def get_group_reactions(*a): return []
async def use_invite_code(*a): return {"error": "в разработке"}
async def update_group_profile(*a, **k): pass
async def get_group_profile(*a): return None
async def can_send_message_in_group(*a): return False
async def kick_member(*a): return {"error": "в разработке"}
get_db = get_session
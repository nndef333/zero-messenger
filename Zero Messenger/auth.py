import hashlib
import secrets
import string
from datetime import datetime, timedelta
import jwt
import os
from sqlalchemy import select
from database import AsyncSessionLocal, UserSecure


#ХЕШИРОВАНИЕ


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    hashed = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}:{hashed}"

def verify_password(password: str, stored_hash: str) -> bool:
    if ":" not in stored_hash:
        return False
    salt, hashed = stored_hash.split(":", 1)
    return hashlib.sha256((salt + password).encode()).hexdigest() == hashed

# ГЕНЕРАТОРЫ


def generate_anonymous_id() -> str:
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(16))


#JWT


SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-this-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7

def create_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(token: str):
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None


#РЕГИСТРАЦИЯ,ВХОД 

async def create_anonymous_user(username: str, password: str):
    async with AsyncSessionLocal() as session:
        try:
            async with session.begin():
                res = await session.execute(select(UserSecure).where(UserSecure.username == username))
                if res.scalar_one_or_none():
                    return {"error": "Username already exists"}

                password_hash = hash_password(password)
                anonymous_id = generate_anonymous_id()

                new_user = UserSecure(
                    anonymous_id=anonymous_id,
                    username=username,
                    password_hash=password_hash
                )
                session.add(new_user)
            await session.refresh(new_user)

            token = create_token({"user_id": new_user.id, "username": username})
            return {
                "user_id": new_user.id,
                "anonymous_id": anonymous_id,
                "username": username,
                "token": token
            }
        except Exception as e:
            return {"error": str(e)}

async def login_user(username: str, password: str):
    async with AsyncSessionLocal() as session:
        try:
            res = await session.execute(select(UserSecure).where(UserSecure.username == username))
            user = res.scalar_one_or_none()
            if not user:
                return {"error": "User not found"}

            if not verify_password(password, user.password_hash):
                return {"error": "Invalid password"}

            token = create_token({"user_id": user.id, "username": user.username})
            return {
                "user_id": user.id,
                "username": user.username,
                "token": token
            }
        except Exception as e:
            return {"error": str(e)}

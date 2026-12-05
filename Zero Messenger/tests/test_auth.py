from auth import hash_password, verify_password, generate_anonymous_id, create_token, verify_token

def test_password_hashing():
    password = "my_secret_password"
    hashed = hash_password(password)
    
    assert ":" in hashed
    assert hashed != password
    assert verify_password(password, hashed) is True
    assert verify_password("wrong_password", hashed) is False
    assert verify_password(password, "invalid_hash_format") is False

def test_generate_anonymous_id():
    id1 = generate_anonymous_id()
    id2 = generate_anonymous_id()
    
    assert len(id1) == 16
    assert id1.isalnum()
    assert id1 != id2

def test_jwt_token_lifecycle():
    payload = {"user_id": 42, "username": "gleb"}
    token = create_token(payload)
    
    decoded = verify_token(token)
    assert decoded is not None
    assert decoded["user_id"] == 42
    assert decoded["username"] == "gleb"
    
    # Проверка поддельного токена
    assert verify_token(token + "fake") is None


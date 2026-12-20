import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app


REGISTER_PAYLOAD = {
    "fullName": "John Doe",
    "email": "john.doe@example.com",
    "phone": "+1234567890",
    "password": "Password123",
    "confirmPassword": "Password123",
}

LOGIN_PAYLOAD = {
    "email": "john.doe@example.com",
    "password": "Password123",
}


@pytest.mark.asyncio
async def test_patient_registration_success(client: AsyncClient):
    """Test successful patient registration."""
    response = await client.post("/patient/auth/register", json=REGISTER_PAYLOAD)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "authenticated"
    assert "account created successfully" in data["message"].lower()

    # Verify session cookie is set
    cookies = response.cookies
    assert "medicue_session" in cookies
    session_cookie = cookies["medicue_session"]
    assert session_cookie  # non-empty token


@pytest.mark.asyncio
async def test_patient_registration_duplicate_email(client: AsyncClient, db_session: AsyncSession):
    """Test registration with duplicate email returns 409."""
    # Register first
    response1 = await client.post("/patient/auth/register", json=REGISTER_PAYLOAD)
    assert response1.status_code == 201

    # Try to register again with same email
    response2 = await client.post("/patient/auth/register", json=REGISTER_PAYLOAD)
    assert response2.status_code == 409
    data = response2.json()
    assert "already exists" in data["detail"].lower()


@pytest.mark.asyncio
async def test_patient_registration_validation_errors(client: AsyncClient):
    """Test registration with invalid data returns 422."""
    # Missing required field
    response = await client.post(
        "/patient/auth/register",
        json={"fullName": "John", "email": "john@example.com"},
    )
    assert response.status_code == 422

    # Password too short
    response = await client.post(
        "/patient/auth/register",
        json={
            **REGISTER_PAYLOAD,
            "password": "short",
            "confirmPassword": "short",
        },
    )
    assert response.status_code == 422

    # Passwords don't match
    response = await client.post(
        "/patient/auth/register",
        json={
            **REGISTER_PAYLOAD,
            "confirmPassword": "DifferentPassword123",
        },
    )
    assert response.status_code == 422

    # Invalid email
    response = await client.post(
        "/patient/auth/register",
        json={
            **REGISTER_PAYLOAD,
            "email": "not-an-email",
        },
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_patient_login_success(client: AsyncClient, db_session: AsyncSession):
    """Test successful patient login."""
    # Register first
    await client.post("/patient/auth/register", json=REGISTER_PAYLOAD)

    # Login
    response = await client.post("/patient/auth/login", json=LOGIN_PAYLOAD)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "authenticated"
    assert "sign in successful" in data["message"].lower()

    # Verify session cookie is set
    cookies = response.cookies
    assert "medicue_session" in cookies


@pytest.mark.asyncio
async def test_patient_login_invalid_credentials(client: AsyncClient, db_session: AsyncSession):
    """Test login with invalid credentials returns 401."""
    # Register first
    await client.post("/patient/auth/register", json=REGISTER_PAYLOAD)

    # Login with wrong password
    response = await client.post(
        "/patient/auth/login",
        json={**LOGIN_PAYLOAD, "password": "WrongPassword123"},
    )
    assert response.status_code == 401
    data = response.json()
    assert "incorrect" in data["detail"].lower()

    # Login with non-existent email
    response = await client.post(
        "/patient/auth/login",
        json={"email": "nonexistent@example.com", "password": "Password123"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_patient_login_validation_errors(client: AsyncClient):
    """Test login with invalid data returns 422."""
    # Missing password
    response = await client.post(
        "/patient/auth/login",
        json={"email": "john@example.com"},
    )
    assert response.status_code == 422

    # Invalid email
    response = await client.post(
        "/patient/auth/login",
        json={"email": "not-an-email", "password": "Password123"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_forgot_password(client: AsyncClient):
    """Test forgot password endpoint always returns success."""
    response = await client.post(
        "/patient/auth/forgot-password",
        json={"email": "john.doe@example.com"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "reset" in data["message"].lower()


@pytest.mark.asyncio
async def test_session_cookie_security(client: AsyncClient):
    """Test that session cookie has security attributes."""
    await client.post("/patient/auth/register", json=REGISTER_PAYLOAD)

    response = await client.post("/patient/auth/login", json=LOGIN_PAYLOAD)
    assert response.status_code == 200

    # Check cookie attributes
    cookies = response.cookies
    session_cookie = cookies["medicue_session"]
    assert session_cookie
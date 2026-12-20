import pytest
from httpx import AsyncClient

from app.main import app


DOCTOR_REGISTER_PAYLOAD = {
    "fullName": "Dr. Jane Smith",
    "email": "jane.smith@example.com",
    "specialty": "Cardiology",
    "registrationNumber": "REG123456",
    "password": "SecurePass123",
}

DOCTOR_LOGIN_PAYLOAD = {
    "email": "jane.smith@example.com",
    "password": "SecurePass123",
}


@pytest.mark.asyncio
async def test_doctor_registration_success(client: AsyncClient):
    """Test successful doctor registration."""
    response = await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "authenticated"
    assert "doctor account created successfully" in data["message"].lower()

    # Verify session cookie is set
    cookies = response.cookies
    assert "medicue_session" in cookies
    session_cookie = cookies["medicue_session"]
    assert session_cookie


@pytest.mark.asyncio
async def test_doctor_registration_duplicate_email(client: AsyncClient):
    """Test doctor registration with duplicate email returns 409."""
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    response = await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)
    assert response.status_code == 409
    data = response.json()
    assert "already exists" in data["detail"].lower()


@pytest.mark.asyncio
async def test_doctor_registration_duplicate_registration_number(client: AsyncClient):
    """Test doctor registration with duplicate registration number returns 409."""
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    duplicate_payload = {
        **DOCTOR_REGISTER_PAYLOAD,
        "email": "different.email@example.com",
    }
    response = await client.post("/doctor/auth/register", json=duplicate_payload)
    assert response.status_code == 409
    data = response.json()
    assert "registration number" in data["detail"].lower()


@pytest.mark.asyncio
async def test_doctor_registration_validation_errors(client: AsyncClient):
    """Test doctor registration with invalid data returns 422."""
    # Missing required field
    response = await client.post(
        "/doctor/auth/register",
        json={"fullName": "Dr. Jane", "email": "jane@example.com"},
    )
    assert response.status_code == 422

    # Password too short
    response = await client.post(
        "/doctor/auth/register",
        json={**DOCTOR_REGISTER_PAYLOAD, "password": "short"},
    )
    assert response.status_code == 422

    # Invalid email
    response = await client.post(
        "/doctor/auth/register",
        json={**DOCTOR_REGISTER_PAYLOAD, "email": "not-an-email"},
    )
    assert response.status_code == 422

    # Missing specialty
    response = await client.post(
        "/doctor/auth/register",
        json={**DOCTOR_REGISTER_PAYLOAD, "specialty": ""},
    )
    assert response.status_code == 422

    # Missing registration number
    response = await client.post(
        "/doctor/auth/register",
        json={**DOCTOR_REGISTER_PAYLOAD, "registrationNumber": ""},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_doctor_login_success(client: AsyncClient):
    """Test successful doctor login."""
    # Register first
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    # Login
    response = await client.post("/doctor/auth/login", json=DOCTOR_LOGIN_PAYLOAD)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "authenticated"
    assert "sign in successful" in data["message"].lower()

    # Verify session cookie is set
    cookies = response.cookies
    assert "medicue_session" in cookies


@pytest.mark.asyncio
async def test_doctor_login_invalid_credentials(client: AsyncClient):
    """Test doctor login with invalid credentials returns 401."""
    # Register first
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    # Login with wrong password
    response = await client.post(
        "/doctor/auth/login",
        json={**DOCTOR_LOGIN_PAYLOAD, "password": "WrongPassword123"},
    )
    assert response.status_code == 401
    data = response.json()
    assert "incorrect" in data["detail"].lower()

    # Login with non-existent email
    response = await client.post(
        "/doctor/auth/login",
        json={"email": "nonexistent@example.com", "password": "Password123"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_doctor_login_validation_errors(client: AsyncClient):
    """Test doctor login with invalid data returns 422."""
    # Missing password
    response = await client.post(
        "/doctor/auth/login",
        json={"email": "jane@example.com"},
    )
    assert response.status_code == 422

    # Invalid email
    response = await client.post(
        "/doctor/auth/login",
        json={"email": "not-an-email", "password": "Password123"},
    )
    assert response.status_code == 422

    # Password too short
    response = await client.post(
        "/doctor/auth/login",
        json={"email": "jane@example.com", "password": "short"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_doctor_forgot_password(client: AsyncClient):
    """Test doctor forgot password always returns success."""
    response = await client.post(
        "/doctor/auth/forgot-password",
        json={"email": "jane.smith@example.com"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "reset" in data["message"].lower()


@pytest.mark.asyncio
async def test_doctor_logout(client: AsyncClient):
    """Test doctor logout clears the session cookie."""
    # Register first (which auto-logs in)
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    # Logout
    response = await client.post("/doctor/auth/logout")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_doctor_session_auth_me(client: AsyncClient):
    """Test that a logged-in doctor can access the /me endpoint."""
    # Register first (auto-logs in and sets cookie)
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    # Access protected /me endpoint with the session cookie
    response = await client.get("/doctor/auth/me")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "authenticated"


@pytest.mark.asyncio
async def test_doctor_session_auth_me_without_cookie(client: AsyncClient):
    """Test that accessing /me without a session cookie returns 401."""
    response = await client.get("/doctor/auth/me")
    assert response.status_code == 401
    data = response.json()
    assert "not authenticated" in data["detail"].lower() or "session" in data["detail"].lower()


@pytest.mark.asyncio
async def test_doctor_role_enforcement(client: AsyncClient):
    """Test that a patient cannot access doctor-only endpoints."""
    # Register a patient
    patient_payload = {
        "fullName": "John Doe",
        "email": "john.doe@example.com",
        "phone": "+1234567890",
        "password": "Password123",
        "confirmPassword": "Password123",
    }
    await client.post("/patient/auth/register", json=patient_payload)

    # Try to access doctor /me endpoint with patient session
    response = await client.get("/doctor/auth/me")
    assert response.status_code == 403

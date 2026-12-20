import pytest
from httpx import AsyncClient

from app.main import app


PATIENT_REGISTER_PAYLOAD = {
    "fullName": "John Doe",
    "email": "john.doe@example.com",
    "phone": "+1234567890",
    "password": "Password123",
    "confirmPassword": "Password123",
}

DOCTOR_REGISTER_PAYLOAD = {
    "fullName": "Dr. Jane Smith",
    "email": "jane.smith@example.com",
    "specialty": "Cardiology",
    "registrationNumber": "REG123456",
    "password": "SecurePass123",
}


@pytest.mark.asyncio
async def test_patient_profile_retrieval(client: AsyncClient):
    """Test authenticated patient can retrieve their profile."""
    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    response = await client.get("/patient/profile")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] is not None
    assert data["fullName"] == "John Doe"
    assert data["email"] == "john.doe@example.com"
    assert data["phone"] == "+1234567890"
    assert data["role"] == "patient"


@pytest.mark.asyncio
async def test_patient_profile_update(client: AsyncClient):
    """Test authenticated patient can update their profile."""
    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    update_payload = {
        "fullName": "John Updated",
        "email": "john.updated@example.com",
        "phone": "+0987654321",
    }
    response = await client.put("/patient/profile", json=update_payload)
    assert response.status_code == 200
    data = response.json()
    assert "updated successfully" in data["message"].lower()

    # Verify the update persisted
    response = await client.get("/patient/profile")
    assert response.status_code == 200
    data = response.json()
    assert data["fullName"] == "John Updated"
    assert data["email"] == "john.updated@example.com"
    assert data["phone"] == "+0987654321"


@pytest.mark.asyncio
async def test_patient_profile_without_auth(client: AsyncClient):
    """Test patient profile endpoint returns 401 without session cookie."""
    response = await client.get("/patient/profile")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_patient_profile_as_doctor(client: AsyncClient):
    """Test doctor cannot access patient profile endpoint (403)."""
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    response = await client.get("/patient/profile")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_patient_dashboard(client: AsyncClient):
    """Test patient dashboard returns profile and empty arrays."""
    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    response = await client.get("/patient/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert data["profile"]["fullName"] == "John Doe"
    assert data["profile"]["role"] == "patient"
    assert data["scans"] == []
    assert data["reports"] == []
    assert data["appointments"] == []


@pytest.mark.asyncio
async def test_patient_scans_empty(client: AsyncClient):
    """Test patient scans returns empty array (no X-ray feature yet)."""
    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    response = await client.get("/patient/scans")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_patient_reports_empty(client: AsyncClient):
    """Test patient reports returns empty array (no medical records feature yet)."""
    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    response = await client.get("/patient/reports")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_patient_appointments_empty(client: AsyncClient):
    """Test patient appointments returns empty array (no appointment feature yet)."""
    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    response = await client.get("/patient/appointments")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_doctor_profile_retrieval(client: AsyncClient):
    """Test authenticated doctor can retrieve their profile."""
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    response = await client.get("/doctor/profile")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] is not None
    assert data["fullName"] == "Dr. Jane Smith"
    assert data["email"] == "jane.smith@example.com"
    assert data["specialty"] == "Cardiology"
    assert data["registrationNumber"] == "REG123456"


@pytest.mark.asyncio
async def test_doctor_profile_update(client: AsyncClient):
    """Test authenticated doctor can update their profile."""
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    update_payload = {
        "fullName": "Dr. Jane Updated",
        "specialty": "Neurology",
        "qualifications": "MD, PhD",
        "experienceYears": 10,
        "clinicOrHospital": "City Hospital",
        "location": "New York",
        "phone": "+0987654321",
        "bio": "Experienced neurologist.",
    }
    response = await client.put("/doctor/profile", json=update_payload)
    assert response.status_code == 200
    data = response.json()
    assert "updated successfully" in data["message"].lower()

    # Verify the update persisted
    response = await client.get("/doctor/profile")
    assert response.status_code == 200
    data = response.json()
    assert data["fullName"] == "Dr. Jane Updated"
    assert data["specialty"] == "Neurology"
    assert data["qualifications"] == "MD, PhD"
    assert data["experienceYears"] == 10
    assert data["clinicOrHospital"] == "City Hospital"
    assert data["location"] == "New York"
    assert data["phone"] == "+0987654321"
    assert data["bio"] == "Experienced neurologist."
    # Registration number should be preserved
    assert data["registrationNumber"] == "REG123456"


@pytest.mark.asyncio
async def test_doctor_profile_without_auth(client: AsyncClient):
    """Test doctor profile endpoint returns 401 without session cookie."""
    response = await client.get("/doctor/profile")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_doctor_profile_as_patient(client: AsyncClient):
    """Test patient cannot access doctor profile endpoint (403)."""
    await client.post("/patient/auth/register", json=PATIENT_REGISTER_PAYLOAD)

    response = await client.get("/doctor/profile")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_doctor_dashboard(client: AsyncClient):
    """Test doctor dashboard returns profile and empty arrays."""
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    response = await client.get("/doctor/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert data["profile"]["fullName"] == "Dr. Jane Smith"
    assert data["profile"]["specialty"] == "Cardiology"
    assert data["cases"] == []
    assert data["appointments"] == []


@pytest.mark.asyncio
async def test_doctor_cases_empty(client: AsyncClient):
    """Test doctor cases returns empty array (no case management feature yet)."""
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    response = await client.get("/doctor/cases")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_doctor_appointments_empty(client: AsyncClient):
    """Test doctor appointments returns empty array (no appointment feature yet)."""
    await client.post("/doctor/auth/register", json=DOCTOR_REGISTER_PAYLOAD)

    response = await client.get("/doctor/appointments")
    assert response.status_code == 200
    assert response.json() == []

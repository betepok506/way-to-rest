# RFC-003: OpenAPI должен объявлять способы аутентификации для Swagger UI.

from httpx import AsyncClient


async def test_openapi_declares_bearer_and_token_auth(client: AsyncClient) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200, response.text
    schema = response.json()

    schemes = schema["components"]["securitySchemes"]
    assert schemes["BearerAuth"]["type"] == "http"
    assert schemes["BearerAuth"]["scheme"] == "bearer"
    assert schemes["BearerAuth"]["bearerFormat"] == "JWT"
    assert schemes["TokenAuth"]["type"] == "apiKey"
    assert schemes["TokenAuth"]["in"] == "header"
    assert schemes["TokenAuth"]["name"] == "Authorization"

    protected = schema["paths"]["/api/v2/user/me"]["get"]["security"]
    assert protected == [{"BearerAuth": []}, {"TokenAuth": []}]
    assert "security" not in schema["paths"]["/api/v2/events"]["get"]
    assert schema["paths"]["/api/v2/events"]["post"]["security"] == protected
    assert "security" not in schema["paths"]["/api/v2/sport-types"]["get"]
    assert "security" not in schema["paths"]["/api/v2/users/{username}"]["get"]
    assert schema["paths"]["/api/v2/events/{event_id}/participants"]["get"]["security"] == protected
    assert schema["paths"]["/api/v2/notifications"]["get"]["security"] == protected
    assert schema["paths"]["/api/v2/communities"]["post"]["security"] == protected
    assert "security" not in schema["paths"]["/api/v2/communities"]["get"]
    assert schema["paths"]["/api/v2/workouts"]["post"]["security"] == protected
    assert schema["paths"]["/api/v2/workouts/import"]["post"]["security"] == protected
    assert schema["paths"]["/api/v2/workouts/{workout_id}"]["get"]["security"] == protected
    assert schema["paths"]["/api/v2/ratings/me"]["get"]["security"] == protected
    assert "security" not in schema["paths"]["/api/v2/ratings/leaderboard"]["get"]
    assert "security" not in schema["paths"]["/api/v2/rankings/leaderboard"]["get"]
    assert "security" not in schema["paths"]["/api/v2/rankings/meta"]["get"]
    assert "security" not in schema["paths"]["/api/v2/rankings/users/{username}"]["get"]
    assert schema["paths"]["/api/v2/admin/overview"]["get"]["security"] == protected
    assert schema["paths"]["/api/v2/admin/sport-fields"]["post"]["security"] == protected
    assert schema["paths"]["/api/v2/admin/categories"]["post"]["security"] == protected
    assert schema["paths"]["/api/v2/admin/rating-titles"]["post"]["security"] == protected
    assert schema["paths"]["/api/v2/geocoding/reverse"]["get"]["security"] == protected


async def test_openapi_event_participant_status_matches_contract(
    client: AsyncClient,
) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200, response.text
    schemas = response.json()["components"]["schemas"]

    participant_status = schemas["EventParticipantResponse"]["properties"]["status"]
    assert participant_status.get("enum") in (None, ["GOING"])
    assert participant_status.get("const") == "GOING"
    assert "CANCELLED" not in str(participant_status)

    participation_status = schemas["ParticipationResponse"]["properties"]["status"]
    if "$ref" in participation_status:
        ref_name = str(participation_status["$ref"]).rsplit("/", 1)[-1]
        participation_status = schemas[ref_name]
    assert participation_status.get("enum") == ["GOING", "CANCELLED"]

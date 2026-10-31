from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def test_compose_defines_a_private_stdio_mcp_runtime() -> None:
    compose = (REPOSITORY_ROOT / "compose.yaml").read_text()

    assert "\n  mcp:\n" in compose
    mcp_service = compose.split("\n  mcp:\n", maxsplit=1)[1].split("\n  web:\n", maxsplit=1)[0]
    assert "image: personal-assistant-design-python:latest" in mcp_service  # built by api
    assert "personal_assistant_api.mcp_server" in mcp_service
    assert "HERMES_MCP_ACTOR_ID" in mcp_service
    assert "networks: [internal]" in mcp_service
    assert "ports:" not in mcp_service
    assert "volumes:" not in mcp_service


def test_hermes_connection_instructions_use_compose_run_without_secrets() -> None:
    instructions = (REPOSITORY_ROOT / "services/mcp/README.md").read_text()

    assert "hermes mcp add personal-assistant" in instructions
    assert "docker compose --profile mcp run --rm -T mcp" in instructions
    assert "HERMES_MCP_ACTOR_ID" in instructions
    assert "POSTGRES_PASSWORD=" not in instructions
    assert "DATABASE_URL=" not in instructions

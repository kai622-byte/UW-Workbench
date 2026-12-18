"""One external Azure OpenAI deployment. No platform tools or hosted sessions."""

from app import llm
from app.agent import foundry
from app.databricks.config import Approval
from app.databricks.workspace import Workspace


def verify(ws: Workspace, a: Approval) -> None:
    try:
        endpoint = (
            ws.request("GET", "/api/2.0/serving-endpoints/" + a.name).raise_for_status().json()
        )
        config = endpoint["config"]
        state = endpoint["state"]
        (entity,) = config["served_entities"]
        external = entity["external_model"]
        azure = external["openai_config"]
        gateway = endpoint.get("ai_gateway") or {}
        routes = (config.get("traffic_config") or {}).get("routes", [])
        if (
            endpoint["id"] == a.endpoint_id
            and endpoint["name"] == a.name
            and config["config_version"] == a.config_version
            and not endpoint.get("pending_config")
            and state["ready"] == "READY"
            and state["config_update"] == "NOT_UPDATING"
            and not endpoint.get("route_optimized")
            and not config.get("served_models")
            and not (config.get("auto_capture_config") or {}).get("enabled")
            and not (gateway.get("inference_table_config") or {}).get("enabled")
            and not gateway.get("fallback_config")
            and not gateway.get("guardrails")
            and (
                not routes
                or (
                    len(routes) == 1
                    and routes[0]["traffic_percentage"] == 100
                    and routes[0]["served_entity_name"] == entity["name"]
                )
            )
            and external["provider"] == "openai"
            and external["task"] == "llm/v1/chat"
            and external["name"] == a.model
            and azure["openai_api_type"] in ("azure", "azuread")
            and azure["openai_api_base"].rstrip("/") == "https://" + a.azure_host
            and azure["openai_deployment_name"] == a.deployment
        ):
            return
    except Exception:
        raise llm.ModelUnavailable("Cannot verify the approved endpoint") from None
    raise llm.ModelUnavailable("The endpoint no longer matches its approval")


def runner(ws: Workspace) -> foundry.FoundryRunner:
    a = ws.target.ai
    if a is None or ws.principal != ws.target.runtime:
        raise llm.ModelUnavailable("Agent reviews are disabled for this installation")
    return foundry.FoundryRunner(
        llm.DatabricksResponses(ws, a),
        f"{ws.target.workspace}/{a.endpoint_id}/{a.config_version}",
        a.effort,
        foundry.rate(a.input_rate, "input_rate"),
        foundry.rate(a.output_rate, "output_rate"),
    )

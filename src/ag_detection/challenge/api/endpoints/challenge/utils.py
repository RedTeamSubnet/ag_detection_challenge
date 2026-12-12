# -*- coding: utf-8 -*-

import random
import uuid
from typing import Any, Dict, List

import requests

from api.config import config
from api.logger import logger


def build_agent_orders() -> List[Dict[str, Any]]:
    """Return the agents in a shuffled run order, one entry per agent.

    Each entry: order_number, session_id, agent_name, agent_url, run_id, status.
    """
    agents = list(config.challenge.agents)
    # SystemRandom draws from OS entropy, so the order is not predictable.
    random.SystemRandom().shuffle(agents)
    base_url = str(config.challenge.agent_base).rstrip("/")

    return [
        {
            "order_number": index,
            "session_id": uuid.uuid4().hex,
            "agent_name": agent.name,
            "agent_url": f"{base_url}{agent.path}",
            "run_id": uuid.uuid4().hex,
            "status": "pending",
        }
        for index, agent in enumerate(agents, start=1)
    ]


def _render_body(value: Any, startup_url: str) -> Any:
    if isinstance(value, str):
        return value.replace("{startup_url}", startup_url)
    if isinstance(value, dict):
        return {k: _render_body(v, startup_url) for k, v in value.items()}
    if isinstance(value, list):
        return [_render_body(v, startup_url) for v in value]
    return value


def send_agent_request(order: Dict[str, Any]) -> None:
    """POST to the agent with session_id and run_id as query params.

    Response is ignored; the agent reports back via /_web.
    """
    agent = next(a for a in config.challenge.agents if a.name == order["agent_name"])
    web_base = str(config.challenge.web_base).rstrip("/")
    startup_url = f"{web_base}/_web?session_id={order['session_id']}&run_id={order['run_id']}"
    body = _render_body(agent.body, startup_url)
    try:
        response = requests.post(
            order["agent_url"],
            params={"session_id": order["session_id"], "run_id": order["run_id"]},
            json=body or None,
            headers={"X-API-Key": config.challenge.agent_key.get_secret_value()},
            timeout=config.challenge.request_sec,
        )
        logger.info(
            f"Agent {order['agent_name']} responded with status {response.status_code}"
        )
    except requests.RequestException as err:
        logger.error(f"Agent {order['agent_name']} request failed: {err}")


__all__ = ["build_agent_orders", "send_agent_request"]

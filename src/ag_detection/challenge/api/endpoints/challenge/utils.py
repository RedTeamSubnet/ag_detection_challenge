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
    base_url = str(config.challenge.agent_service_endpoint).rstrip("/")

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


def send_agent_request(order: Dict[str, Any]) -> None:
    """POST to the agent with session_id and run_id as query params.

    Response is ignored: the agent reports back by calling /_web.
    Errors are logged, not raised, so the sequential loop continues.
    """
    try:
        response = requests.post(
            order["agent_url"],
            params={"session_id": order["session_id"], "run_id": order["run_id"]},
            timeout=config.challenge.agent_request_timeout,
        )
        logger.info(
            f"Agent {order['agent_name']} responded with status {response.status_code}"
        )
    except requests.RequestException as err:
        logger.error(f"Agent {order['agent_name']} request failed: {err}")


__all__ = ["build_agent_orders", "send_agent_request"]

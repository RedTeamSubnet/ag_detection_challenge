# -*- coding: utf-8 -*-

import copy
import random
import threading
import uuid
from typing import Any, Dict, List, Optional

from api.config import config

_lock = threading.RLock()


class PayloadManager:
    def __init__(self) -> None:
        self._run: Dict[str, Any] = {}
        self._reset()

    def _reset(self) -> None:
        self._run = {
            "run_id": None,
            "phase": "not_started",
            "score": None,
            "feedback": "",
            "summary": {},
            "sessions": [],
        }

    def _generate_sessions(self, run_id: str) -> List[Dict[str, Any]]:
        agents = list(config.challenge.agents)
        random.SystemRandom().shuffle(agents)
        base_url = str(config.challenge.agent_base).rstrip("/")
        return [
            {
                "order_number": index,
                "session_id": uuid.uuid4().hex,
                "run_id": run_id,
                "agent_name": agent.name,
                "agent_url": f"{base_url}{agent.path}",
                "status": "pending",
                "arrived": False,
                "detected": False,
                "collided": False,
                "outcome": None,
            }
            for index, agent in enumerate(agents, start=1)
        ]

    def _find(self, session_id: str, run_id: str) -> Optional[Dict[str, Any]]:
        if run_id != self._run["run_id"]:
            return None
        return self._find_by_id(session_id)

    def _find_by_id(self, session_id: str) -> Optional[Dict[str, Any]]:
        for session in self._run["sessions"]:
            if session["session_id"] == session_id:
                return session
        return None

    def start_run(self) -> str:
        with _lock:
            run_id = uuid.uuid4().hex
            self._run = {
                "run_id": run_id,
                "phase": "running",
                "score": None,
                "feedback": "",
                "summary": {},
                "sessions": self._generate_sessions(run_id),
            }
            return run_id

    def sessions(self) -> List[Dict[str, Any]]:
        with _lock:
            return copy.deepcopy(self._run["sessions"])

    def set_status(self, session_id: str, status: str) -> None:
        with _lock:
            session = self._find_by_id(session_id)
            if session is not None:
                session["status"] = status

    def is_arrived(self, session_id: str) -> bool:
        with _lock:
            session = self._find_by_id(session_id)
            return bool(session and session["arrived"])

    def record_arrival(self, session_id: str, run_id: str) -> bool:
        with _lock:
            session = self._find(session_id, run_id)
            if session is None or session["status"] == "timed_out":
                return False
            session["arrived"] = True
            if session["status"] == "sent":
                session["status"] = "arrived"
            return True

    def record_payload(self, session_id: str, run_id: str, results: List[Dict[str, Any]]) -> bool:
        with _lock:
            session = self._find(session_id, run_id)
            if session is None or session["status"] == "timed_out":
                return False
            if session["status"] == "reported":
                session["collided"] = True
                session["outcome"] = "failed"
                return True

            fired = [item["agent_name"] for item in results if item["detected"]]
            session["detected"] = session["agent_name"] in fired
            session["collided"] = len(fired) > 1
            session["outcome"] = "found" if session["detected"] and not session["collided"] else "failed"
            session["status"] = "reported"
            return True

    def get_score(self) -> float:
        with _lock:
            sessions = self._run["sessions"]
            for session in sessions:
                if session["status"] != "reported":
                    session["outcome"] = "missed"

            total = len(sessions)
            found = sum(1 for s in sessions if s["outcome"] == "found")
            failed = sum(1 for s in sessions if s["outcome"] == "failed")
            missed = sum(1 for s in sessions if s["outcome"] == "missed")
            max_missed = config.challenge.max_missed
            denominator = total - missed

            if missed > max_missed:
                score = 0.0
                feedback = f"missed {missed} sessions, only {max_missed} allowed"
            elif denominator <= 0:
                score = 0.0
                feedback = "no sessions to score"
            else:
                score = round(found / denominator, 4)
                feedback = f"found={found} failed={failed} missed={missed}"

            self._run.update(
                {
                    "score": score,
                    "phase": "completed",
                    "feedback": feedback,
                    "summary": {
                        "total": total,
                        "found": found,
                        "failed": failed,
                        "missed": missed,
                        "denominator": denominator,
                    },
                }
            )
            return score

    def fail_run(self, message: str) -> None:
        with _lock:
            self._run.update({"score": 0.0, "phase": "error", "feedback": message})

    def get_result(self) -> Dict[str, Any]:
        with _lock:
            return copy.deepcopy(self._run)


payload_manager = PayloadManager()

__all__ = ["PayloadManager", "payload_manager"]

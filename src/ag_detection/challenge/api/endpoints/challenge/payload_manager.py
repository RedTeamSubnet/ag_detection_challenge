# -*- coding: utf-8 -*-

import copy
import hashlib
import hmac
import random
import secrets
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from api.config import config
from api.logger import logger

_lock = threading.RLock()
HUMAN_SESSION_COUNT = 2
# A report token is valid for this long after arrival, and only once.
REPORT_TOKEN_TTL_SEC = 120


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class PayloadManager:
    def __init__(self) -> None:
        self._run: Dict[str, Any] = {}
        self._reset()

    def _reset(self) -> None:
        self._run = {
            "run_id": None,
            "phase": "not_started",
            "score": None,
            "summary": {},
            "sessions": [],
        }

    def _generate_sessions(self, run_id: str) -> List[Dict[str, Any]]:
        cfg = config.challenge
        entries = [{"kind": "agent", "name": agent.name, "path": agent.path} for agent in cfg.agents]
        entries += [
            {"kind": "human", "name": cfg.human.name, "path": cfg.human.path}
            for _ in range(HUMAN_SESSION_COUNT)
        ]
        random.SystemRandom().shuffle(entries)
        base_url = str(cfg.agent_base).rstrip("/")
        return [
            {
                "order_number": index,
                "session_id": uuid.uuid4().hex,
                "run_id": run_id,
                "kind": entry["kind"],
                "agent_name": entry["name"],
                "agent_url": f"{base_url}{entry['path']}",
                "status": "pending",
                "arrived": False,
                "detected": False,
                "detected_agents": [],
                "collided": False,
                "outcome": None,
                "visits": 0,
                "token_pending": False,
                "report_token_hash": None,
                "report_token_expires_at": 0.0,
            }
            for index, entry in enumerate(entries, start=1)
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

    def is_reported(self, session_id: str) -> bool:
        with _lock:
            session = self._find_by_id(session_id)
            return bool(session and session["status"] == "reported")

    def expire_unreported(self, session_id: str) -> None:
        """Arrived but no payload within the window: close it and revoke its token."""
        with _lock:
            session = self._find_by_id(session_id)
            if session is not None and session["status"] not in ("reported", "timed_out"):
                session["status"] = "timed_out"
                session["report_token_hash"] = None

    def record_arrival(self, session_id: str, run_id: str) -> bool:
        """Count a visit to /_web. Up to challenge.max_visits visits per session; closed once reported or timed out."""
        with _lock:
            session = self._find(session_id, run_id)
            if (
                session is None
                or session["status"] in ("timed_out", "reported")
                or session["visits"] >= config.challenge.max_visits
            ):
                return False
            session["visits"] += 1
            session["token_pending"] = True
            session["arrived"] = True
            if session["status"] in ("pending", "sent"):
                session["status"] = "arrived"
            return True

    def issue_report_token(self, session_id: str, run_id: str) -> Optional[str]:
        """Issue a one-time report token: one per visit. Latest visit's token replaces earlier ones."""
        with _lock:
            session = self._find(session_id, run_id)
            if (
                session is None
                or not session["arrived"]
                or not session["token_pending"]
                or session["status"] != "arrived"
            ):
                return None
            token = secrets.token_urlsafe(32)
            session["token_pending"] = False
            session["report_token_hash"] = _hash_token(token)
            session["report_token_expires_at"] = time.monotonic() + REPORT_TOKEN_TTL_SEC
            return token

    def record_payload(
        self, session_id: str, run_id: str, token: Optional[str], results: List[Dict[str, Any]]
    ) -> bool:
        """Accept one payload per session, only with the matching unexpired token. Token is then spent."""
        with _lock:
            session = self._find(session_id, run_id)
            if session is None or not token or not session["report_token_hash"]:
                return False
            if time.monotonic() > session["report_token_expires_at"]:
                return False
            if not hmac.compare_digest(session["report_token_hash"], _hash_token(token)):
                return False
            if session["status"] != "arrived":
                return False

            session["report_token_hash"] = None  # single use
            fired = [item["agent_name"] for item in results if item["detected"]]
            session["detected_agents"] = list(fired)
            if session["kind"] == "human":
                # Human passes only when no detector fired.
                session["detected"] = not fired
                session["collided"] = False
            else:
                session["detected"] = session["agent_name"] in fired
                session["collided"] = len(fired) > 1
            session["outcome"] = "found" if session["detected"] and not session["collided"] else "failed"
            session["status"] = "reported"
            logger.success(f"[{run_id}] {session['agent_name']} ({session['kind']}) sent payload successfully")
            return True

    def clear_tokens(self) -> None:
        """Revoke every outstanding report token (end of run)."""
        with _lock:
            for session in self._run["sessions"]:
                session["report_token_hash"] = None

    def human_failed(self) -> bool:
        with _lock:
            return any(
                s["kind"] == "human" and s["outcome"] == "failed" for s in self._run["sessions"]
            )

    def get_score(self) -> float:
        with _lock:
            sessions = self._run["sessions"]
            for session in sessions:
                # Anything not reported (timed out, never visited, or silenced) counts as failed.
                if session["status"] != "reported":
                    session["outcome"] = "failed"

            agent_sessions = [s for s in sessions if s["kind"] == "agent"]
            human_sessions = [s for s in sessions if s["kind"] == "human"]
            humans_passed = all(s["outcome"] == "found" for s in human_sessions)

            total = len(agent_sessions)
            found = sum(1 for s in agent_sessions if s["outcome"] == "found")
            failed = total - found

            if not humans_passed or total == 0:
                score = 0.0
            else:
                score = round(found / total, 4)

            self._run.update(
                {
                    "score": score,
                    "phase": "completed",
                    "summary": {
                        "total": total,
                        "found": found,
                        "failed": failed,
                        "humans_passed": humans_passed,
                    },
                }
            )
            return score

    def fail_run(self) -> None:
        with _lock:
            self._run.update({"score": 0.0, "phase": "error"})

    def get_result(self) -> Dict[str, Any]:
        with _lock:
            result = copy.deepcopy(self._run)
            for session in result["sessions"]:
                session.pop("report_token_hash", None)
                session.pop("token_pending", None)
                session.pop("report_token_expires_at", None)
            result["reported_agent_names"] = [
                session["agent_name"]
                for session in self._run["sessions"]
                if session["status"] == "reported"
            ]
            return result


payload_manager = PayloadManager()

__all__ = ["PayloadManager", "payload_manager"]

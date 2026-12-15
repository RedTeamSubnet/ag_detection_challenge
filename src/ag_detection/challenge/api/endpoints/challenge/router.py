# -*- coding: utf-8 -*-

from typing import Optional

from fastapi import APIRouter, Request, HTTPException, Depends, Header, Query
from fastapi.responses import HTMLResponse, JSONResponse

from api.core.dependencies.auth import auth_api_key
from api.core.responses import BaseResponse
from api.endpoints.challenge import service
from api.endpoints.challenge.schemas import (
    MinerOutput,
    PayloadRequest
)
from api.logger import logger

router = APIRouter(tags=["Challenge"])


@router.post(
    "/score",
    summary="Score",
    description="Run one scoring session for the miner output (detector files) and return the final score.",
    response_class=JSONResponse,
    responses={400: {}, 422: {}},
    dependencies=[Depends(auth_api_key)],
)
def post_score(request: Request, miner_output: MinerOutput) -> float:
    _request_id = request.state.request_id
    logger.info(f"[{_request_id}] - Evaluating the miner output...")
    try:
        score = service.score(miner_output=miner_output)
    except HTTPException:
        logger.error(f"[{_request_id}] - Failed to evaluate the miner output!")
        raise
    except Exception as err:
        logger.error(
            f"[{_request_id}] - Unexpected error evaluating the miner output: {err}"
        )
        raise HTTPException(
            status_code=500, detail="Failed to evaluate the miner output."
        )

    logger.success(f"[{_request_id}] - Score: {score}")
    return score


@router.get(
    "/result",
    summary="Latest scoring result",
    description="Returns the latest global scoring result.",
    response_class=JSONResponse,
)
def get_result(request: Request):
    _request_id = request.state.request_id
    logger.info(f"[{_request_id}] - Getting latest scoring result...")
    return service.get_result()


@router.get(
    "/_web",
    summary="Detections page",
    description="Renders the detections page. With session_id and run_id, records the agent arrival.",
    response_class=HTMLResponse,
    responses={404: {}},
)
def get_web(
    request: Request,
    session_id: Optional[str] = Query(None, min_length=1, max_length=64),
    run_id: Optional[str] = Query(None, min_length=1, max_length=64),
):
    return service.render_web_page(request=request, session_id=session_id, run_id=run_id)


@router.get(
    "/_web/token",
    summary="Report token",
    description="Returns the one-time report token for an arrived session. Works once per session.",
    response_class=JSONResponse,
    responses={404: {}},
)
def get_web_token(
    session_id: Optional[str] = Query(None, min_length=1, max_length=64),
    run_id: Optional[str] = Query(None, min_length=1, max_length=64),
):
    return JSONResponse(service.issue_report_token(session_id=session_id, run_id=run_id), headers={"Cache-Control": "no-store"})


@router.post(
    "/_payload",
    summary="Detection results",
    description="The detections page posts per-agent results. Requires the one-time X-Report-Token from /_web.",
    response_class=JSONResponse,
    responses={401: {}, 422: {}},
)
def post_payload(
    request: Request,
    payload: PayloadRequest,
    x_report_token: Optional[str] = Header(None, alias="X-Report-Token", max_length=128),
):
    _request_id = request.state.request_id
    logger.info(f"[{_request_id}] - Recording payload for session {payload.session_id}...")
    service.record_payload(payload=payload, token=x_report_token)
    return BaseResponse(request=request, message="Payload recorded.")


__all__ = ["router"]

from sqlalchemy.orm import Session, aliased
from database import SessionLocal
from sqlalchemy import and_, or_
from typing import *
from loguru import logger
from fastapi import Request, UploadFile, HTTPException, status
from fastapi.responses import RedirectResponse, StreamingResponse
import models, schemas
import boto3
import jwt
from datetime import datetime, timezone, date, time
import requests
import math
import os
import json
import random
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from agents import (
    Agent,
    Runner,
    RunConfig,
    ModelSettings,
    InputGuardrail,
    OutputGuardrail,
)
import agent_session_store as store


load_dotenv()


def convert_to_datetime(date_string):
    if date_string is None:
        return datetime.now()
    if not date_string.strip():
        return datetime.now()
    if "T" in date_string:
        try:
            return datetime.fromisoformat(date_string.replace("Z", "+00:00"))
        except ValueError:
            date_part = date_string.split("T")[0]
            try:
                return datetime.strptime(date_part, "%Y-%m-%d")
            except ValueError:
                return datetime.now()
    else:
        # Try to determine format based on first segment
        parts = date_string.split("-")
        if len(parts[0]) == 4:
            # Likely YYYY-MM-DD format
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        # Try DD-MM-YYYY format
        try:
            return datetime.strptime(date_string, "%d-%m-%Y")
        except ValueError:
            return datetime.now()

        # Fallback: try YYYY-MM-DD if not already tried
        if len(parts[0]) != 4:
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        return datetime.now()


class SessionStoreAdapter:

    def load_session(self, session_id: str) -> dict:
        return store.load_session_memory(session_id)

    def save_session(self, session_id: str, data: dict) -> None:
        store.save_session_memory(session_id, data)


_memory_adapter = SessionStoreAdapter()


async def agent_create_session(body: str):
    """Start a new chat session."""
    meta = store.create_session(title=body, session_id=body)
    return meta


async def agent_get_history(session_id: str):
    """Return the human-readable message history for a session."""
    if not store.get_session(session_id):
        raise HTTPException(404, "Session not found")
    messages = store.get_chat_history(session_id)
    return {"session_id": session_id, "messages": messages}


async def _agent_generate_title(
    first_message: str, run_config: RunConfig, agent: Agent
) -> str:
    """Ask the LLM for a short 4-word session title from the first user message."""
    try:
        result = await asyncio.wait_for(
            Runner.run(
                agent,
                f"Give a 4-word title (no quotes, no punctuation) that summarises this message: {first_message[:300]}",
                run_config=run_config,
            ),
            timeout=15,
        )
        title = str(result.final_output).strip()[:60]
        return title if title else first_message[:40]
    except Exception:
        return first_message[:40]


async def get_platform_auth_package_mayson_sso_auth_me(
    request: Request,
    db: Session,
):

    # get auth header

    try:
        auth_header = request.headers.get("authorization").replace("Bearer ", "")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    import jwt

    try:
        user_profile = jwt.decode(
            auth_header,
            """ImnvwQobCAjVr2xhbJkCrjmK3loj5j4dmZ1NXRN3JoI=""",
            algorithms=["HS256"],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token.")

    # profile_data = user_profile["data"]

    try:
        profile_data = user_profile["data"]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"user_profile": profile_data},
    }
    return res


async def get_users(
    request: Request,
    db: Session,
):

    query = db.query(models.Users)

    users_all = query.all()
    users_all = (
        [new_data.to_dict() for new_data in users_all] if users_all else users_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_all": users_all},
    }
    return res


async def get_users_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    users_one = query.first()

    users_one = (
        (users_one.to_dict() if hasattr(users_one, "to_dict") else vars(users_one))
        if users_one
        else users_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_one": users_one},
    }
    return res


async def post_users(
    request: Request,
    db: Session,
    raw_data: schemas.PostUsers,
):
    email: str = raw_data.email
    password: str = raw_data.password
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "email": email,
        "password": password,
        "created_at_dt": created_at_dt,
    }
    new_users = models.Users(**record_to_be_added)
    db.add(new_users)
    db.commit()
    db.refresh(new_users)
    users_inserted_record = new_users.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_inserted_record": users_inserted_record},
    }
    return res


async def put_users_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutUsersId,
):
    id: str = raw_data.id
    email: str = raw_data.email
    password: str = raw_data.password
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))
    users_edited_record = query.first()

    if users_edited_record:
        for key, value in {
            "id": id,
            "email": email,
            "password": password,
            "created_at_dt": created_at_dt,
        }.items():
            setattr(users_edited_record, key, value)

        db.commit()

        db.refresh(users_edited_record)

        users_edited_record = (
            users_edited_record.to_dict()
            if hasattr(users_edited_record, "to_dict")
            else vars(users_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_edited_record": users_edited_record},
    }
    return res


async def get_sessions(
    request: Request,
    db: Session,
):

    query = db.query(models.Sessions)

    sessions_all = query.all()
    sessions_all = (
        [new_data.to_dict() for new_data in sessions_all]
        if sessions_all
        else sessions_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"sessions_all": sessions_all},
    }
    return res


async def get_sessions_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Sessions)
    query = query.filter(and_(models.Sessions.id == id))

    sessions_one = query.first()

    sessions_one = (
        (
            sessions_one.to_dict()
            if hasattr(sessions_one, "to_dict")
            else vars(sessions_one)
        )
        if sessions_one
        else sessions_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"sessions_one": sessions_one},
    }
    return res


async def get_password_reset_tokens(
    request: Request,
    db: Session,
):

    query = db.query(models.PasswordResetTokens)

    password_reset_tokens_all = query.all()
    password_reset_tokens_all = (
        [new_data.to_dict() for new_data in password_reset_tokens_all]
        if password_reset_tokens_all
        else password_reset_tokens_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"password_reset_tokens_all": password_reset_tokens_all},
    }
    return res


async def get_password_reset_tokens_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.PasswordResetTokens)
    query = query.filter(and_(models.PasswordResetTokens.id == id))

    password_reset_tokens_one = query.first()

    password_reset_tokens_one = (
        (
            password_reset_tokens_one.to_dict()
            if hasattr(password_reset_tokens_one, "to_dict")
            else vars(password_reset_tokens_one)
        )
        if password_reset_tokens_one
        else password_reset_tokens_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"password_reset_tokens_one": password_reset_tokens_one},
    }
    return res


async def post_password_reset_tokens(
    request: Request,
    db: Session,
    raw_data: schemas.PostPasswordResetTokens,
):
    user_id: Union[int, float] = raw_data.user_id
    token: str = raw_data.token
    expires_at_dt: str = convert_to_datetime(raw_data.expires_at_dt)
    used: Union[int, float] = raw_data.used

    record_to_be_added = {
        "used": used,
        "token": token,
        "user_id": user_id,
        "expires_at_dt": expires_at_dt,
    }
    new_password_reset_tokens = models.PasswordResetTokens(**record_to_be_added)
    db.add(new_password_reset_tokens)
    db.commit()
    db.refresh(new_password_reset_tokens)
    password_reset_tokens_inserted_record = new_password_reset_tokens.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {
            "password_reset_tokens_inserted_record": password_reset_tokens_inserted_record
        },
    }
    return res


async def put_password_reset_tokens_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutPasswordResetTokensId,
):
    id: str = raw_data.id
    user_id: Union[int, float] = raw_data.user_id
    token: str = raw_data.token
    expires_at_dt: str = convert_to_datetime(raw_data.expires_at_dt)
    used: Union[int, float] = raw_data.used

    query = db.query(models.PasswordResetTokens)
    query = query.filter(and_(models.PasswordResetTokens.id == id))
    password_reset_tokens_edited_record = query.first()

    if password_reset_tokens_edited_record:
        for key, value in {
            "id": id,
            "used": used,
            "token": token,
            "user_id": user_id,
            "expires_at_dt": expires_at_dt,
        }.items():
            setattr(password_reset_tokens_edited_record, key, value)

        db.commit()

        db.refresh(password_reset_tokens_edited_record)

        password_reset_tokens_edited_record = (
            password_reset_tokens_edited_record.to_dict()
            if hasattr(password_reset_tokens_edited_record, "to_dict")
            else vars(password_reset_tokens_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {
            "password_reset_tokens_edited_record": password_reset_tokens_edited_record
        },
    }
    return res


async def post_platform_auth_package_mayson_auth_user_login(
    request: Request,
    db: Session,
    raw_data: schemas.PostPlatformAuthPackageMaysonAuthUserLogin,
):
    email: str = raw_data.email
    password: str = raw_data.password

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == email))

    oneRecord = query.first()

    oneRecord = (
        (oneRecord.to_dict() if hasattr(oneRecord, "to_dict") else vars(oneRecord))
        if oneRecord
        else oneRecord
    )

    if oneRecord:
        from passlib.hash import md5_crypt

        password_hash_mayson = oneRecord["password"]
        password_valid = md5_crypt.verify(password, password_hash_mayson)
        if password_valid:
            validated_password = True
        else:
            validated_password = False
    else:
        validated_password = False

    login_status: str = "Login initiated"

    if validated_password:

        login_status = "Login success"

    else:

        raise HTTPException(status_code=401, detail="Bad credentials.")

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == email))

    user_record = query.first()

    user_record = (
        (
            user_record.to_dict()
            if hasattr(user_record, "to_dict")
            else vars(user_record)
        )
        if user_record
        else user_record
    )

    import jwt
    from datetime import timezone

    secret_key = """ImnvwQobCAjVr2xhbJkCrjmK3loj5j4dmZ1NXRN3JoI="""
    bs_jwt_payload = {
        "exp": int(datetime.now(timezone.utc).timestamp() + 86400),
        "data": user_record,
    }

    generated_jwt = jwt.encode(bs_jwt_payload, secret_key, algorithm="HS256")

    login_status = "Login successful"

    res = {
        "status": 200,
        "message": "Login successful",
        "data": {"jwt": generated_jwt, "login_status": login_status},
    }
    return res


async def delete_users_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        users_deleted = record_to_delete.to_dict()
    else:
        users_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_deleted": users_deleted},
    }
    return res


async def post_sessions(
    request: Request,
    db: Session,
    raw_data: schemas.PostSessions,
):
    user_id: Union[int, float] = raw_data.user_id
    token: str = raw_data.token
    expires_at_dt: str = convert_to_datetime(raw_data.expires_at_dt)
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "token": token,
        "user_id": user_id,
        "created_at_dt": created_at_dt,
        "expires_at_dt": expires_at_dt,
    }
    new_sessions = models.Sessions(**record_to_be_added)
    db.add(new_sessions)
    db.commit()
    db.refresh(new_sessions)
    sessions_inserted_record = new_sessions.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"sessions_inserted_record": sessions_inserted_record},
    }
    return res


async def put_sessions_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutSessionsId,
):
    id: str = raw_data.id
    user_id: Union[int, float] = raw_data.user_id
    token: str = raw_data.token
    expires_at_dt: str = convert_to_datetime(raw_data.expires_at_dt)
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Sessions)
    query = query.filter(and_(models.Sessions.id == id))
    sessions_edited_record = query.first()

    if sessions_edited_record:
        for key, value in {
            "id": id,
            "token": token,
            "user_id": user_id,
            "created_at_dt": created_at_dt,
            "expires_at_dt": expires_at_dt,
        }.items():
            setattr(sessions_edited_record, key, value)

        db.commit()

        db.refresh(sessions_edited_record)

        sessions_edited_record = (
            sessions_edited_record.to_dict()
            if hasattr(sessions_edited_record, "to_dict")
            else vars(sessions_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"sessions_edited_record": sessions_edited_record},
    }
    return res


async def delete_sessions_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Sessions)
    query = query.filter(and_(models.Sessions.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        sessions_deleted = record_to_delete.to_dict()
    else:
        sessions_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"sessions_deleted": sessions_deleted},
    }
    return res


async def delete_password_reset_tokens_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.PasswordResetTokens)
    query = query.filter(and_(models.PasswordResetTokens.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        password_reset_tokens_deleted = record_to_delete.to_dict()
    else:
        password_reset_tokens_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"password_reset_tokens_deleted": password_reset_tokens_deleted},
    }
    return res


async def get_platform_auth_package_mayson_sso_auth_callback(
    request: Request,
    db: Session,
):

    user_identity: str = "i"

    user_password: str = "top_secret_area_51"

    from passlib.hash import md5_crypt

    encrypt_pass = md5_crypt.hash(user_password)

    # get user email from request

    try:
        param_obj = dict(request.query_params)

        not_found_page = "https://mayson.dev/not-found"
        user_identity = param_obj.get(
            "user_email", "no-user-identity-received-from-backend"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == user_identity))
    has_a_record = query.count() > 0

    if has_a_record:
        pass

    else:

        record_to_be_added = {"email": user_identity, "password": encrypt_pass}
        new_users = models.Users(**record_to_be_added)
        db.add(new_users)
        db.commit()
        db.refresh(new_users)
        post_user_record = new_users.to_dict()

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == user_identity))

    user_record = query.first()

    user_record = (
        (
            user_record.to_dict()
            if hasattr(user_record, "to_dict")
            else vars(user_record)
        )
        if user_record
        else user_record
    )

    import jwt
    from datetime import timezone

    secret_key = """ImnvwQobCAjVr2xhbJkCrjmK3loj5j4dmZ1NXRN3JoI="""
    bs_jwt_payload = {
        "exp": int(datetime.now(timezone.utc).timestamp() + 86400),
        "data": user_record,
    }

    generated_jwt = jwt.encode(bs_jwt_payload, secret_key, algorithm="HS256")

    # define client

    try:
        request_token = generated_jwt or "no-generated-jwt"
        request_provider = param_obj.get("provider", "no-provider-from-backend")
        final_url = f'{param_obj.get("frontend-redirect", not_found_page)}?token={request_token}&provider={request_provider}'

        return RedirectResponse(url=final_url)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"message": "success_response"},
    }
    return res


async def get_platform_auth_package_mayson_sso_auth_login_google(
    request: Request,
    db: Session,
):

    # define client

    try:
        import httpx

        async def google_login():
            async with httpx.AsyncClient() as client:
                headers = {
                    "Authorization": "Bearer v4.public.eyJlbWFpbF9pZCI6ICJzaHZhbXRlc3RpbmcwMTExMTExQHlvcG1haWwuY29tIiwgInVzZXJfaWQiOiAiNzZhMmYxOTdmNGU1NGZmNThmM2Q3ZWRiOTg4OGZhYjMiLCAib3JnX2lkIjogIk5BIiwgInN0YXRlIjogInNpZ251cCIsICJyb2xlX25hbWUiOiAiTkEiLCAicm9sZV9pZCI6ICJOQSIsICJwbGFuX2lkIjogIjExMyIsICJhY2NvdW50X3ZlcmlmaWVkIjogIjEiLCAiYWNjb3VudF9zdGF0dXMiOiAiMCIsICJ1c2VyX25hbWUiOiAiNzZhMmYxOTdmNGU1NGZmNThmM2Q3ZWRiOTg4OGZhYjMiLCAic2lnbnVwX3F1ZXN0aW9uIjogMCwgInRva2VuX2xpbWl0IjogbnVsbCwgInRva2VuX3R5cGUiOiAiYWNjZXNzIiwgImV4cCI6IDE3Nzg3NTExOTgsICJleHBpcnlfdGltZSI6IDE3Nzg3NTExOTh9Uf3_lyFlWE_nX-K4boVpwv__ukCifRq2PqXIiXggk3AdDdeETorIYsT0oZ2EOCWRHkDH5DFeahgx6yvXiJCcDw",
                    "Content-Type": "application/json",
                }

                res = await client.get(
                    "https://api.beemerbenzbentley.site/sigma/api/v1/sso/auth/google/login?collection_id=coll_e076d2e1421d44f687705ff38444ae01",
                    headers=headers,
                )

            res.raise_for_status()

            try:
                response_obj = dict(res.json())
                final_url = response_obj.get("value")
                return final_url
            except Exception as e:
                return f"https://mayson.dev/not-found?reason={str(e)}"

        return RedirectResponse(url=await google_login())
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"message": "success_response"},
    }
    return res


async def post_platform_auth_package_mayson_auth_user_register(
    request: Request,
    db: Session,
    raw_data: schemas.PostPlatformAuthPackageMaysonAuthUserRegister,
):
    email: str = raw_data.email
    password: str = raw_data.password

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == email))

    existing_record = query.first()

    existing_record = (
        (
            existing_record.to_dict()
            if hasattr(existing_record, "to_dict")
            else vars(existing_record)
        )
        if existing_record
        else existing_record
    )

    if existing_record:

        raise HTTPException(status_code=400, detail="User already exists.")
    else:
        pass

    from passlib.hash import md5_crypt

    encrypt_pass = md5_crypt.hash(password)

    record_to_be_added = {"email": email, "password": encrypt_pass}
    new_users = models.Users(**record_to_be_added)
    db.add(new_users)
    db.commit()
    db.refresh(new_users)
    post_user_record = new_users.to_dict()

    res = {"status": 200, "message": "User registered successfully", "data": {}}
    return res

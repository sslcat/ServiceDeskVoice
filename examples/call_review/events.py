"""Synthetic post-call fixtures, signature checks and routing input.

Only demo agents and synthetic conversation identifiers are accepted here.
"""
from collections.abc import Mapping
import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Literal

import httpx
from elevenlabs.client import ElevenLabs
from elevenlabs.errors import BadRequestError
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Rejected(ValueError):
    def __init__(self, status: int, reason: str):
        self.status = status
        self.reason = reason
        super().__init__(reason)


class Turn(BaseModel):
    model_config = ConfigDict(strict=True)
    role: Literal['agent', 'user']
    message: str | None = Field(default=None, max_length=500)
    time_in_call_secs: int = Field(ge=0, le=7200)


class Conversation(BaseModel):
    model_config = ConfigDict(strict=True)
    agent_id: Literal['demo_service']
    conversation_id: str = Field(pattern=r'^demo-[0-9a-z-]{1,45}$')
    status: Literal['done']
    transcript: list[Turn] = Field(min_length=1, max_length=60)


class Event(BaseModel):
    model_config = ConfigDict(strict=True)
    type: Literal['post_call_transcription']
    event_timestamp: int = Field(gt=0)
    data: Conversation


def fixture(key: str, text: str, *, status='done') -> bytes:
    event = {
        'type': 'post_call_transcription',
        'event_timestamp': int(time.time()),
        'data': {'agent_id': 'demo_service', 'conversation_id': key, 'status': status,
                 'transcript': [
                     {'role': 'agent', 'message': 'Welcome to the demo desk.', 'time_in_call_secs': 0},
                     {'role': 'user', 'message': text, 'time_in_call_secs': 3},
                     {'role': 'agent', 'message': 'I have recorded the request.', 'time_in_call_secs': 6},
                 ]},
    }
    return json.dumps(event, separators=(',', ':'), ensure_ascii=False).encode()


def signature(raw: bytes, secret: str, timestamp: int | None = None) -> str:
    """Local producer for synthetic events. No service-account material is used."""
    stamp = int(time.time()) if timestamp is None else timestamp
    mac = hmac.new(secret.encode(), str(stamp).encode() + b'.' + raw, 'sha256')
    return f't={stamp},v0={mac.hexdigest()}'


def block_outbound(request: httpx.Request):
    raise RuntimeError('This lab accepts offline SDK operations only')


class Receiver:
    def __init__(self, secret: str | None = None):
        self.secret = secret or secrets.token_hex(32)
        self._offline = httpx.Client(transport=httpx.MockTransport(block_outbound), trust_env=False)
        # Do not resolve API keys from a local user profile or reach a hosted model.
        self.sdk = ElevenLabs(api_key=secrets.token_hex(24), httpx_client=self._offline,
                              base_url='http://127.0.0.1:1').webhooks

    def close(self):
        self._offline.close()

    def receive(self, raw: bytes, headers: Mapping[str, str]) -> tuple[str, str, str]:
        sig = headers.get('elevenlabs-signature', '')
        match = re.fullmatch(r't=([0-9]{10}),v0=[0-9a-f]{64}', sig)
        if not match or abs(int(time.time()) - int(match[1])) > 300:
            raise Rejected(401, 'Invalid or expired signature')
        try:
            decoded = self.sdk.construct_event(raw.decode('utf-8'), sig, self.secret)
        except BadRequestError:
            raise Rejected(401, 'Invalid or expired signature') from None
        except (UnicodeError, ValueError, RecursionError):
            raise Rejected(400, 'Malformed event') from None
        try:
            call = Event.model_validate(decoded).data
        except ValidationError:
            raise Rejected(422, 'Unsupported synthetic call') from None
        if any(b.time_in_call_secs < a.time_in_call_secs for a,b in zip(call.transcript,call.transcript[1:])):
            raise Rejected(422, 'Turns are out of order')
        messages = [t.message.strip() for t in call.transcript if t.role=='user' and t.message and t.message.strip()]
        if not messages:
            raise Rejected(422, 'No customer turn')
        # Re-deliveries may have different send times. Content identity excludes envelope metadata.
        digest = hashlib.sha256(call.model_dump_json().encode()).hexdigest()
        return call.conversation_id, digest, messages[-1]


def route_input(line: str) -> str:
    """Retain only the routing vocabulary. Never enqueue a source utterance."""
    matches = re.findall(r'\b(?:agent|person|human|hours|open|close)\b',line.lower())
    return ' '.join(dict.fromkeys(matches)) or 'unclear'

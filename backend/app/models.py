from typing import Literal
from pydantic import BaseModel, Field

Role = Literal["admin","manager","engineer","viewer"]
MemberAccessRole = Literal["manager","engineer","viewer"]
Severity = Literal["critical","high","medium","low"]
Status = Literal["detected","assigned","investigating","mitigated","resolved","closed"]

class Credentials(BaseModel):
    code: str | None = Field(default=None,max_length=6)
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=8,max_length=128)

class Register(Credentials):
    name: str = Field(min_length=2,max_length=80)

class Invite(Credentials):
    name: str = Field(min_length=2,max_length=80)
    role: MemberAccessRole

class MemberRole(BaseModel):
    role: MemberAccessRole

class ServiceInput(BaseModel):
    name: str = Field(min_length=2,max_length=80)
    description: str = Field(default="",max_length=500)
    heartbeat_enabled: bool = False

class LogInput(BaseModel):
    cpu_percent: float | None = Field(default=None,ge=0,le=100)
    memory_percent: float | None = Field(default=None,ge=0,le=100)
    probe_ok: bool | None = None
    level: Literal["INFO","WARN","ERROR"]
    message: str = Field(min_length=1,max_length=2000)
    trace_id: str | None = Field(default=None,max_length=120)
    status_code: int | None = Field(default=None,ge=100,le=599)
    response_time_ms: int | None = Field(default=None,ge=0,le=3600000)

class RuleInput(BaseModel):
    name: str = Field(min_length=2,max_length=100)
    kind: Literal["errors","latency","heartbeat"]
    threshold: int = Field(ge=1,le=1000000)
    window_seconds: int = Field(ge=5,le=3600)
    severity: Severity
    service_id: int | None = None
    enabled: bool = True

class IncidentUpdate(BaseModel):
    revision: int = Field(ge=1)
    status: Status | None = None
    assignee_id: int | None = None
    severity: Severity | None = None
    cause: str | None = Field(default=None,max_length=2000)

class Note(BaseModel):
    detail: str = Field(min_length=1,max_length=2000)

class Document(BaseModel):
    title: str = Field(min_length=2,max_length=160)
    body: str = Field(min_length=10,max_length=15000)

class PostmortemUpdate(BaseModel):
    revision: int = Field(ge=1)
    body: str = Field(min_length=10,max_length=20000)
    approved: bool = False

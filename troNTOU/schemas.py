from dataclasses import dataclass, fields, is_dataclass
import json
import types
from typing import Any, Union, get_args, get_origin, get_type_hints

# i like gemini-chan
__all__ = ["Rollcall", "VisitedCourses", "StudentRollcall", "Config"]


def _coerce(value: Any, annotation: Any) -> Any:
    if annotation is Any:
        return value

    origin = get_origin(annotation)
    args = get_args(annotation)

    if origin in (Union, types.UnionType):
        if value is None and type(None) in args:
            return None
        non_none = [a for a in args if a is not type(None)]
        if len(non_none) == 1:
            return _coerce(value, non_none[0])
        for candidate in non_none:
            try:
                return _coerce(value, candidate)
            except (TypeError, ValueError):
                continue
        raise TypeError(f"Expected {annotation}, got {type(value).__name__}")

    if value is None:
        raise TypeError(f"Expected {annotation}, got None")

    if origin is list:
        if not isinstance(value, list):
            raise TypeError(f"Expected list, got {type(value).__name__}")
        item_type = args[0] if args else Any
        return [_coerce(item, item_type) for item in value]

    if origin is dict:
        if not isinstance(value, dict):
            raise TypeError(f"Expected dict, got {type(value).__name__}")
        key_type = args[0] if len(args) > 0 else Any
        val_type = args[1] if len(args) > 1 else Any
        return {_coerce(k, key_type): _coerce(v, val_type) for k, v in value.items()}

    if isinstance(annotation, type) and is_dataclass(annotation):
        return annotation.model_validate(value)

    if annotation is bool:
        if isinstance(value, bool):
            return value
        raise TypeError(f"Expected bool, got {type(value).__name__}")

    if annotation is int:
        if isinstance(value, bool):
            raise TypeError("Expected int, got bool")
        return int(value)

    if annotation is float:
        if isinstance(value, bool):
            raise TypeError("Expected float, got bool")
        return float(value)

    if annotation is str:
        if isinstance(value, str):
            return value
        raise TypeError(f"Expected str, got {type(value).__name__}")

    return value


class _BaseModel:
    @classmethod
    def model_validate(cls, data: Any):
        if isinstance(data, cls):
            return data
        if not isinstance(data, dict):
            raise TypeError(f"{cls.__name__} expected a mapping, got {type(data).__name__}")
        hints = get_type_hints(cls)
        kwargs = {}
        for f in fields(cls):
            if f.name not in data:
                raise ValueError(f"{cls.__name__} missing required field: {f.name}")
            kwargs[f.name] = _coerce(data[f.name], hints[f.name])
        return cls(**kwargs)

    @classmethod
    def model_validate_json(cls, raw: str | bytes):
        return cls.model_validate(json.loads(raw))


# --- rollcall ---
@dataclass
class _rollcall(_BaseModel):
    avatar_big_url: str
    class_name: str
    course_id: int
    course_title: str
    created_by: int
    created_by_name: str
    department_name: str
    grade_name: str
    group_set_id: int
    is_expired: bool
    is_number: bool
    is_radar: bool
    published_at: str | None
    rollcall_id: int
    rollcall_status: str
    rollcall_time: str
    scored: bool
    source: str
    status: str
    student_rollcall_id: int
    title: str
    type: str


@dataclass
class Rollcall(_BaseModel):
    rollcalls: list[_rollcall]


# --- recently-visited-courses ---
@dataclass
class CourseAttributes(_BaseModel):
    teaching_class_name: str | None


@dataclass
class Course_Department(_BaseModel):
    name: str


@dataclass
class Course_Grade(_BaseModel):
    name: str


@dataclass
class Course_Klass(_BaseModel):
    name: str


@dataclass
class Course(_BaseModel):
    course_attributes: CourseAttributes
    course_code: str
    course_type: int
    cover: str
    current_user_is_member: bool
    department: Course_Department
    grade: Course_Grade
    id: int
    klass: Course_Klass
    name: str
    org_id: int
    teaching_unit_type: str
    url: str


@dataclass
class VisitedCourses(_BaseModel):
    visited_courses: list[Course]


# --- rollcall-detail ---
@dataclass
class Detail_Department(_BaseModel):
    code: str
    id: int
    name: str


@dataclass
class Detail_Grade(_BaseModel):
    id: int
    name: str


@dataclass
class Detail_Klass(_BaseModel):
    code: str | None
    id: int
    name: str


@dataclass
class StudentRollcallItem(_BaseModel):
    comment: str | None
    department: Detail_Department
    distance: float | None
    grade: Detail_Grade
    klass: Detail_Klass
    name: str
    nickname: str | None
    rollcall_status: str
    status: str
    status_detail: str
    student_id: int
    updated_at: str
    user_no: str


@dataclass
class StudentRollcall(_BaseModel):
    comment: str | None
    end_time: str
    external_api_key_id: int | None
    is_number: bool
    is_radar: bool
    number_code: str
    published_at: str | None
    scored: bool
    section: str
    status: str
    student_rollcalls: list[StudentRollcallItem]
    title: str
    type: str


# --- user's config ---
@dataclass
class Account(_BaseModel):
    user: str
    passwd: str


@dataclass
class NotificationChannel(_BaseModel):
    enable: bool
    key: str
    chat: str


@dataclass
class Notifications(_BaseModel):
    tg: NotificationChannel
    dc: NotificationChannel


@dataclass
class GeneralConfig(_BaseModel):
    enable_log: bool
    Senkaku: int
    retries: int

    def __post_init__(self):
        if self.Senkaku < 1:
            raise ValueError("GeneralConfig.Senkaku must be >= 1")
        if self.retries < 1:
            raise ValueError("GeneralConfig.retries must be >= 1")


@dataclass
class OperatingDay(_BaseModel):
    enable: bool
    range: list[str]


@dataclass
class Config(_BaseModel):
    account: Account
    notifications: Notifications
    config: GeneralConfig
    operating: dict[int, OperatingDay]

"""Application errors with messages localized to Ukrainian and English."""

from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.config import get_settings

# Starlette renamed the 422 constant between versions, so the plain number is used.
HTTP_422_UNPROCESSABLE = 422

# Message catalog: error code -> text for every supported locale.
MESSAGES: dict[str, dict[str, str]] = {
    "not_found": {
        "uk": "Об'єкт «{entity}» не знайдено.",
        "en": "Entity '{entity}' was not found.",
    },
    "forbidden": {
        "uk": "Недостатньо прав для виконання операції.",
        "en": "You do not have permission to perform this operation.",
    },
    "unauthorized": {
        "uk": "Потрібна автентифікація.",
        "en": "Authentication is required.",
    },
    "invalid_credentials": {
        "uk": "Неправильна електронна пошта або пароль.",
        "en": "Invalid email or password.",
    },
    "invalid_refresh_token": {
        "uk": "Токен оновлення недійсний або прострочений. Увійдіть повторно.",
        "en": "The refresh token is invalid or expired. Please sign in again.",
    },
    "invalid_device_key": {
        "uk": "Недійсний ключ пристрою.",
        "en": "Invalid device key.",
    },
    "already_exists": {
        "uk": "Об'єкт «{entity}» з такими даними вже існує.",
        "en": "Entity '{entity}' with these data already exists.",
    },
    "consent_required": {
        "uk": "Для реєстрації потрібна згода на обробку персональних даних.",
        "en": "Consent to personal data processing is required for registration.",
    },
    "invalid_value": {
        "uk": "Некоректне значення поля «{field}».",
        "en": "Invalid value of the field '{field}'.",
    },
    "conflict": {
        "uk": "Операцію неможливо виконати: {reason}.",
        "en": "The operation cannot be performed: {reason}.",
    },
    "validation_error": {
        "uk": "Дані запиту не пройшли перевірку.",
        "en": "Request data failed validation.",
    },
}


class AppError(Exception):
    """Base application error that is converted into a localized JSON response."""

    def __init__(self, code: str, status_code: int, **params: str) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.params = params


class NotFoundError(AppError):
    def __init__(self, entity: str) -> None:
        super().__init__("not_found", status.HTTP_404_NOT_FOUND, entity=entity)


class ForbiddenError(AppError):
    def __init__(self) -> None:
        super().__init__("forbidden", status.HTTP_403_FORBIDDEN)


class UnauthorizedError(AppError):
    def __init__(self, code: str = "unauthorized") -> None:
        super().__init__(code, status.HTTP_401_UNAUTHORIZED)


class AlreadyExistsError(AppError):
    def __init__(self, entity: str) -> None:
        super().__init__("already_exists", status.HTTP_409_CONFLICT, entity=entity)


class ConflictError(AppError):
    def __init__(self, reason: str) -> None:
        super().__init__("conflict", status.HTTP_409_CONFLICT, reason=reason)


class ConsentRequiredError(AppError):
    def __init__(self) -> None:
        super().__init__("consent_required", status.HTTP_400_BAD_REQUEST)


class InvalidValueError(AppError):
    def __init__(self, field: str) -> None:
        super().__init__("invalid_value", HTTP_422_UNPROCESSABLE, field=field)


def resolve_locale(accept_language: str | None) -> str:
    """Pick the best supported locale from the Accept-Language header."""
    supported = get_settings().supported_locales
    if not accept_language:
        return supported[0]
    for part in accept_language.split(","):
        language = part.split(";")[0].strip().lower()[:2]
        if language in supported:
            return language
    return supported[0]


def translate(code: str, locale: str, **params: str) -> str:
    """Return the localized message for the error code."""
    templates = MESSAGES.get(code, {})
    template = templates.get(locale) or templates.get("en") or code
    try:
        return template.format(**params)
    except KeyError:
        # A missing parameter must not turn an error response into a server crash.
        return template


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """Convert AppError into the unified error body {"error": {"code", "message"}}."""
    locale = resolve_locale(request.headers.get("accept-language"))
    body = {"error": {"code": exc.code, "message": translate(exc.code, locale, **exc.params)}}
    return JSONResponse(status_code=exc.status_code, content=body)


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return validation errors in the same unified format, with field details."""
    locale = resolve_locale(request.headers.get("accept-language"))
    details = [
        {"field": ".".join(str(item) for item in error["loc"]), "issue": error["msg"]}
        for error in exc.errors()
    ]
    body = {
        "error": {
            "code": "validation_error",
            "message": translate("validation_error", locale),
            "details": details,
        }
    }
    return JSONResponse(status_code=HTTP_422_UNPROCESSABLE, content=body)

class DomainError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class NotFound(DomainError):
    def __init__(self, message: str = "Resource not found", code: str = "not_found") -> None:
        super().__init__(code, message)


class Conflict(DomainError):
    def __init__(self, message: str = "Conflict", code: str = "conflict") -> None:
        super().__init__(code, message)


class QuotaExceeded(DomainError):
    def __init__(self, message: str = "Quota exceeded", code: str = "quota_exceeded") -> None:
        super().__init__(code, message)


class InvalidInput(DomainError):
    def __init__(self, message: str = "Invalid input", code: str = "invalid_input") -> None:
        super().__init__(code, message)


class Forbidden(DomainError):
    def __init__(self, message: str = "Недостаточно прав") -> None:
        super().__init__("forbidden", message)


class RateLimited(DomainError):
    def __init__(self) -> None:
        super().__init__("rate_limit_exceeded", "Слишком много рассылок. Подождите минуту.")


class Frozen(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__("maintenance", message)

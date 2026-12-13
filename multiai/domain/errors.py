class DomainError(Exception):
    """An error whose message is safe and useful to show to the user."""


class NotFound(DomainError):
    pass


class Invalid(DomainError):
    pass

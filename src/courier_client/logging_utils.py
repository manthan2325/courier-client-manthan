import logging
import re
import sys


_BEARER_RE = re.compile(r"(Bearer\s+)[^\s,;\"']+", re.IGNORECASE)
_PHONE_RE = re.compile(r"(?<!\w)(\+?\d[\d\s\-]{8,14}\d)(?!\w)")


def mask_phone(phone: str) -> str:
    """Mask all but the last 4 digits of a phone number."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) <= 4:
        return "*" * len(digits)
    return "*" * (len(digits) - 4) + digits[-4:]


def redact_sensitive(text: str) -> str:
    """Redact Bearer tokens and full phone numbers from log text."""
    redacted = _BEARER_RE.sub(r"\1********", text)
    redacted = _PHONE_RE.sub(lambda match: mask_phone(match.group(1)), redacted)
    return redacted


class SensitiveDataFilter(logging.Filter):
    """Logging filter that redacts tokens and full phone numbers."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        sanitized = redact_sensitive(message)
        if sanitized != message:
            record.msg = sanitized
            record.args = ()
        return True


class _DynamicStderrHandler(logging.StreamHandler):
    """StreamHandler that always writes to the current sys.stderr."""

    def __init__(self):
        super().__init__()

    @property
    def stream(self):
        return sys.stderr

    @stream.setter
    def stream(self, _value):
        pass


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure stderr logging with sensitive-data redaction for courier_client."""
    pkg_logger = logging.getLogger("courier_client")
    pkg_logger.setLevel(level)

    if not pkg_logger.handlers:
        handler = _DynamicStderrHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )
        handler.addFilter(SensitiveDataFilter())
        pkg_logger.addHandler(handler)
    else:
        for handler in pkg_logger.handlers:
            if not any(isinstance(f, SensitiveDataFilter) for f in handler.filters):
                handler.addFilter(SensitiveDataFilter())

    return pkg_logger

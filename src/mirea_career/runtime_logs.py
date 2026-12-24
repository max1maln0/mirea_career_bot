"""Keep transport responses, database diagnostics and Telegram updates out of service logs."""

import logging


class ServiceFormatter(logging.Formatter):
    def format(self, record):
        if record.name.startswith("mirea_career.") and not record.exc_info:
            return super().format(record)
        # Library messages and tracebacks may interpolate request bodies and tokens.
        error = record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else "library event"
        return f"{record.levelname} {record.name} {record.funcName}:{record.lineno} ({error})"


def configure_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(ServiceFormatter("%(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.WARNING, handlers=[handler], force=True)
    logging.getLogger("mirea_career").setLevel(logging.INFO)

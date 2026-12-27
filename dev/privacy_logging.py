"""Logs retain event locations, never document values, paths, or exceptions."""

import logging
import math
import time
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from performance_metrics import metrics_manager


TIMING_OPERATIONS = frozenset({
    "startup", "configuration loading", "settings loading", "product loading", "application loading",
    "record scanning", "navigator creation", "UI initialization", "record lookup",
    "detail panel refresh", "navigator refresh", "document tree refresh",
    "PDF loading", "PDF preview inspection", "PDF rendering (Qt paint)",
    "product detail generation", "application association calculations",
    "chronology generation", "chronology sorting", "workspace restoration",
    "current startup path", "snapshot startup path", "workspace restoration dialog",
    "workspace application restoration", "total workspace restoration",
    "workspace item loading", "non-eCTD tree construction",
    "scan directory enumeration", "scan file classification", "scan PDF opening",
    "scan bookmark extraction", "scan metadata extraction", "scan text extraction",
    "scan bounded file reads",
    "scan index creation", "scan cache reads", "scan cache writes", "scan settings overrides",
    "navigator record retrieval", "navigator sorting", "navigator filtering",
    "navigator tree creation", "navigator model population", "navigator rendering preparation",
    "viewer initialization",
    "library scanning", "filesystem discovery", "regulatory parsing",
    "indexed PDF inspection", "application UI construction", "application finalization", "total application loading",
    "startup checkpoint T0", "startup checkpoint T1", "startup checkpoint T2", "startup checkpoint T3",
})

SCAN_STEPS = (
    "scan directory enumeration", "scan file classification", "scan PDF opening",
    "scan bookmark extraction", "scan metadata extraction", "scan text extraction",
    "scan bounded file reads",
    "scan index creation", "scan cache reads", "scan cache writes", "scan settings overrides",
)
NAVIGATOR_STEPS = (
    "navigator record retrieval", "navigator sorting", "navigator filtering",
    "navigator tree creation", "navigator model population", "navigator rendering preparation",
)
_active_profile: ContextVar[dict[str, float] | None] = ContextVar("timing_profile", default=None)


def log_timing_ms(operation: str, elapsed: float) -> None:
    if operation not in TIMING_OPERATIONS or type(elapsed) is not float or not math.isfinite(elapsed) or elapsed < 0:
        raise ValueError("Invalid timing measurement")
    if operation != "record scanning":
        metrics_manager.record_timing(operation, elapsed)
    logging.getLogger("desktop_app").info(
        "Timing: %s %.2f ms", operation, elapsed,
        extra={"timing_operation": operation, "timing_ms": elapsed},
    )


def log_timing(operation: str, started: float) -> None:
    if operation not in TIMING_OPERATIONS:
        raise ValueError("Unknown timing operation")
    log_timing_ms(operation, (time.perf_counter() - started) * 1000)


@contextmanager
def collect_profile():
    measurements: dict[str, float] = {}
    token = _active_profile.set(measurements)
    try:
        yield measurements
    finally:
        _active_profile.reset(token)


@contextmanager
def profile_step(operation: str):
    profile = _active_profile.get()
    if profile is None:
        yield
        return
    if operation not in TIMING_OPERATIONS:
        raise ValueError("Unknown timing operation")
    started = time.perf_counter()
    try:
        yield
    finally:
        profile[operation] = profile.get(operation, 0.0) + (time.perf_counter() - started) * 1000


def profile_iterator(iterator, operation: str):
    iterator = iter(iterator)
    while True:
        try:
            with profile_step(operation):
                item = next(iterator)
        except StopIteration:
            return
        yield item


def profile_timed(operation: str):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            with profile_step(operation):
                return function(*args, **kwargs)
        return wrapped
    return decorate


def profile_elapsed(operation: str, started: float) -> None:
    profile = _active_profile.get()
    if profile is not None:
        if operation not in TIMING_OPERATIONS:
            raise ValueError("Unknown timing operation")
        profile[operation] = profile.get(operation, 0.0) + (time.perf_counter() - started) * 1000


def profiled(operations):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            with collect_profile() as measurements:
                try:
                    return function(*args, **kwargs)
                finally:
                    for operation in operations:
                        if operation in measurements:
                            log_timing_ms(operation, measurements[operation])
                        else:
                            logging.getLogger("desktop_app").info(
                                "Timing not performed: %s", operation,
                                extra={"timing_skipped": operation},
                            )
        return wrapped
    return decorate


@contextmanager
def timing(operation: str):
    if operation not in TIMING_OPERATIONS:
        raise ValueError("Unknown timing operation")
    started = time.perf_counter()
    scan_token = metrics_manager.begin_scan() if operation == "record scanning" else None
    try:
        yield
    finally:
        elapsed = (time.perf_counter() - started) * 1000
        if operation == "record scanning":
            metrics_manager.end_scan(scan_token, elapsed)
        log_timing_ms(operation, elapsed)


def timed(operation: str):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            with timing(operation):
                return function(*args, **kwargs)
        return wrapped
    return decorate


class PrivacyFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        text = "{}:{}:{}:{}: details withheld for privacy".format(
            record.levelname, record.name, record.funcName, record.lineno,
        )
        if (record.name in {"desktop_app", "__main__"}
                and getattr(record, "startup_event", None) == "verification_successful"):
            text += ": URV test environment verification successful."
        count = getattr(record, "chronology_node_count", None)
        if (record.name in {"desktop_app", "__main__"} and record.funcName == "_refresh_application"
                and type(count) is int and count >= 0):
            text += ": chronology nodes created: {}".format(count)
        if record.name in {"desktop_app", "__main__"} and record.funcName == "run":
            for attribute, label in (
                ("loading_file_count", "file entries scanned"),
                ("loading_folder_count", "folders visited"),
                ("loading_sequence_count", "sequences identified"),
            ):
                value = getattr(record, attribute, None)
                if type(value) is int and value >= 0:
                    text += ": {}: {}".format(label, value)
        if (record.name in {"desktop_app", "__main__"}
                and record.funcName == "_log_workspace_restoration_counts"):
            for attribute, label in (
                ("loading_application_count", "applications restored"),
                ("loading_failure_count", "restoration errors"),
            ):
                value = getattr(record, attribute, None)
                if type(value) is int and value >= 0:
                    text += ": {}: {}".format(label, value)
        operation = getattr(record, "timing_operation", None)
        elapsed = getattr(record, "timing_ms", None)
        if (record.name == "desktop_app" and record.levelno == logging.INFO
                and isinstance(operation, str) and operation in TIMING_OPERATIONS
                and type(elapsed) is float and math.isfinite(elapsed) and elapsed >= 0):
            category = ("very slow" if elapsed > 1000 else "slow" if elapsed > 200
                        else "warning" if elapsed > 50 else "normal")
            text += ": timing: {}: {:.2f} ms ({})".format(operation, elapsed, category)
        skipped = getattr(record, "timing_skipped", None)
        if (record.name == "desktop_app" and record.levelno == logging.INFO
                and isinstance(skipped, str) and skipped in TIMING_OPERATIONS):
            text += ": timing: {}: not performed".format(skipped)
        if record.name == "user_data_manager" or (
                record.name in {"desktop_app", "__main__"}
                and getattr(record, "user_store_event", None) == "unavailable"):
            events = {
                "location_windows": "user data location: %LOCALAPPDATA%\\URV",
                "location_macos": "user data location: macOS application support or legacy store",
                "location_other": "user data location: ~/.local/share/URV",
                "created": "created user data store",
                "unavailable": "user data folder unavailable",
                "missing": "user data file missing",
                "read_error": "user data file unreadable or invalid",
                "write_error": "user data write failed",
                "cleanup_error": "user data temporary file cleanup failed",
            }
            message = events.get(getattr(record, "user_store_event", None))
            if message:
                text += ": " + message
        if record.name == "user_preferences":
            events = {
                "manifest": "user data manifest unavailable or unsupported; using existing settings",
                "invalid": "invalid user preference; using existing settings",
                "write_error": "unable to encode user preference",
                "authority_manifest": "user data manifest unavailable; authoritative settings cannot be read",
                "authority_invalid": "authoritative preference invalid; legacy fallback blocked",
                "authority_write": "unable to save authoritative preferences",
            }
            message = events.get(getattr(record, "preference_event", None))
            if message:
                text += ": " + message
        if record.name in {"user_review_data", "hidden_records"}:
            events = {
                "manifest": "user data manifest unavailable or unsupported; using existing settings",
                "read_error": "user review data unreadable or invalid; using existing settings",
                "write_error": "user review data write or migration failed",
                "authority_manifest": "user data manifest unavailable; authoritative review data cannot be read",
                "authority_invalid": "authoritative hidden records invalid; legacy fallback blocked",
            }
            message = events.get(getattr(record, "review_event", None))
            if message:
                text += ": " + message
        if record.name in {"identity_registry", "user_entity_data", "desktop_app", "__main__"}:
            events = {
                "invalid": "identity registry is invalid",
                "unavailable": "identity registry unavailable; existing behavior is unchanged",
                "authority_unavailable": "authoritative entity data or identity registry unavailable; legacy fallback blocked",
                "link_conflict": "link endpoint identity conflict; legacy identifier retained",
            }
            message = events.get(getattr(record, "identity_event", None))
            if message:
                text += ": " + message
        if record.name == "record_links":
            events = {
                "unavailable": "link endpoint identity registry unavailable; legacy identifiers retained",
                "link_conflict": "link endpoint identity conflict; legacy identifier retained",
                "link_write_error": "link endpoint identity migration failed; legacy identifiers retained",
            }
            message = events.get(getattr(record, "identity_event", None))
            if message:
                text += ": " + message
        if (record.name == "restore_authority"
                and getattr(record, "restore_authority_event", None) == "invalid"):
            text += ": restore authority invalid or unavailable; legacy fallback blocked"
        if record.name == "session_manager":
            events = {
                "registered": "user data session registered",
                "released": "user data session released",
                "error": "user data session coordination failed",
            }
            message = events.get(getattr(record, "session_event", None))
            if message:
                text += ": " + message
        if (record.name == "restore_transaction"
                and getattr(record, "restore_transaction_event", None) == "recovery_failed"):
            text += ": restore recovery failed; transaction evidence preserved"
        return text


def configure_logging() -> None:
    root = logging.getLogger()
    logging.getLogger("desktop_app").setLevel(logging.INFO)
    if not root.handlers:
        root.addHandler(logging.StreamHandler())
    for handler in root.handlers:
        handler.setFormatter(PrivacyFormatter())

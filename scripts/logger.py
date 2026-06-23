import os
import logging
import sys
from datetime import datetime

# Determine project root and log directory
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

# Ensure logs directory exists
os.makedirs(LOG_DIR, exist_ok=True)

# Formatter with precise timestamp
LOG_FORMAT = logging.Formatter(
    "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

def _setup_logger(name: str, filename: str, level=logging.INFO, to_console=False) -> logging.Logger:
    """
    Helper to configure a logger with a specific log file and optional console logging.
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False  # Avoid root logger propagation double-logging
    
    # Clear existing handlers to prevent duplicates in case of hot-reloads
    if logger.hasHandlers():
        logger.handlers.clear()
        
    log_path = os.path.join(LOG_DIR, filename)
    
    # File handler
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(LOG_FORMAT)
    file_handler.setLevel(level)
    logger.addHandler(file_handler)
    
    # Console handler (if requested)
    if to_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_formatter = logging.Formatter("[%(levelname)s] [%(name)s] %(message)s")
        console_handler.setFormatter(console_formatter)
        console_handler.setLevel(level)
        logger.addHandler(console_handler)
        
    return logger

# Configure individual loggers
factory_logger = _setup_logger("Factory", "factory.log", level=logging.INFO, to_console=True)
task_logger = _setup_logger("Task", "task.log", level=logging.INFO, to_console=False)
review_logger = _setup_logger("Review", "review.log", level=logging.INFO, to_console=False)
error_logger = _setup_logger("Error", "error.log", level=logging.ERROR, to_console=True)

def log_system_info(message: str):
    """Logs system information to factory.log and console."""
    factory_logger.info(message)

def log_system_warning(message: str):
    """Logs system warning to factory.log and console."""
    factory_logger.warning(message)

def log_task(task_id: str, message: str, level: str = "INFO"):
    """
    Logs task-specific information to task.log.
    If the level is ERROR, it also logs to error.log.
    """
    msg = f"Task[{task_id}]: {message}"
    if level.upper() == "INFO":
        task_logger.info(msg)
    elif level.upper() == "WARNING":
        task_logger.warning(msg)
    elif level.upper() == "ERROR":
        task_logger.error(msg)
        error_logger.error(msg)

def log_review(task_id: str, version: str, message: str, level: str = "INFO"):
    """
    Logs review-specific information to review.log.
    If the level is ERROR, it also logs to error.log.
    """
    msg = f"Task[{task_id}] Version[{version}]: {message}"
    if level.upper() == "INFO":
        review_logger.info(msg)
    elif level.upper() == "WARNING":
        review_logger.warning(msg)
    elif level.upper() == "ERROR":
        review_logger.error(msg)
        error_logger.error(msg)

def log_error(module_name: str, message: str, exception: Exception = None):
    """
    Logs general error details to both factory.log and error.log with optional traceback.
    """
    err_msg = f"Module[{module_name}]: {message}"
    if exception:
        err_msg += f" | Exception: {str(exception)}"
    factory_logger.error(err_msg)
    error_logger.error(err_msg, exc_info=exception is not None)

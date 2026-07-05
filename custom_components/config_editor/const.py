"""Constants for Config Editor Panel."""

DOMAIN = "config_editor"
CONF_ALLOW_SECRETS = "allow_secrets"
CONF_ALLOW_ALL_FILES = "allow_all_files"
CONF_BACKUP_KEEP_PER_FILE = "backup_keep_per_file"
CONF_READ_ONLY_MODE = "read_only_mode"
CONF_ALLOW_RESTART = "allow_restart"
CONF_ALLOW_YAML_RELOAD = "allow_yaml_reload"
CONF_EDITABLE_PATHS = "editable_paths"
CONF_IGNORED_DIRECTORIES = "ignored_directories"
CONF_ALLOWED_EXTENSIONS = "allowed_extensions"
CONF_BACKUP_SECRETS = "backup_secrets"

DEFAULT_ALLOW_SECRETS = False
DEFAULT_ALLOW_ALL_FILES = False
DEFAULT_BACKUP_KEEP_PER_FILE = 10
DEFAULT_READ_ONLY_MODE = False
DEFAULT_ALLOW_RESTART = True
DEFAULT_ALLOW_YAML_RELOAD = True
DEFAULT_EDITABLE_PATHS: tuple[str, ...] = ()
DEFAULT_IGNORED_DIRECTORIES: tuple[str, ...] = ()
DEFAULT_ALLOWED_EXTENSIONS: tuple[str, ...] = ()
DEFAULT_BACKUP_SECRETS = False
MIN_BACKUP_KEEP_PER_FILE = 1
MAX_BACKUP_KEEP_PER_FILE = 100

STATIC_URL = "/config_editor_static"
API_BASE = "/api/config_editor"
PANEL_URL_PATH = "config-editor"
PANEL_NAME = "ha-config-editor-panel"
PANEL_ASSET_VERSION = "1.0.0"

DEFAULT_EXCLUDED_DIRS = (
    ".git",
    ".svn",
    ".hg",
    ".idea",
    ".vscode",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    "dist",
    "build",
)

COMMON_TEXT_EXTENSIONS = (
    ".bat",
    ".c",
    ".cc",
    ".cfg",
    ".cmd",
    ".conf",
    ".cpp",
    ".cs",
    ".css",
    ".csv",
    ".cxx",
    ".dockerignore",
    ".editorconfig",
    ".env",
    ".gitattributes",
    ".gitignore",
    ".go",
    ".gradle",
    ".h",
    ".hpp",
    ".html",
    ".ini",
    ".java",
    ".js",
    ".json",
    ".jsx",
    ".kt",
    ".kts",
    ".less",
    ".log",
    ".lua",
    ".md",
    ".php",
    ".properties",
    ".ps1",
    ".py",
    ".pyi",
    ".pyw",
    ".rb",
    ".rs",
    ".rst",
    ".scala",
    ".scss",
    ".sh",
    ".sql",
    ".swift",
    ".toml",
    ".ts",
    ".tsx",
    ".tsv",
    ".txt",
    ".vue",
    ".xml",
    ".yaml",
    ".yml",
)

COMMON_TEXT_FILENAMES = (
    "cmakelists.txt",
    "dockerfile",
    "license",
    "makefile",
    "readme",
    "requirements.txt",
)

STATUS_UNCHANGED = "unchanged"
STATUS_CONVERTIBLE = "convertible"
STATUS_AMBIGUOUS = "ambiguous"
STATUS_SKIPPED = "skipped"
STATUS_ERROR = "error"

SAFE_CONFIDENCE_THRESHOLD = 0.80


"""datadetox: profile and clean messy CSV and Excel files."""

from .clean import Change, CleanResult, clean_table
from .io import Loaded, read_table
from .profile import ColumnProfile, Issue, Profile, profile_table

__all__ = [
    "Change",
    "CleanResult",
    "ColumnProfile",
    "Issue",
    "Loaded",
    "Profile",
    "clean_table",
    "profile_table",
    "read_table",
]

__version__ = "0.1.0"

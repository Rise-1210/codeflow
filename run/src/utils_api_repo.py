"""Legacy API imports use the same Repo prompts and output handling as local inference."""

if __package__:
    from .utils_repo import *  # noqa: F403
else:
    from utils_repo import *  # noqa: F403

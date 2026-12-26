"""Legacy API imports use the same Comp prompts and output handling as local inference."""

if __package__:
    from .utils import *  # noqa: F403
else:
    from utils import *  # noqa: F403

"""References to secrets, written in place of the secrets themselves (blueprint section 7)."""

from typing import Annotated

from pydantic import ConfigDict, RootModel, StringConstraints

_SCHEME = "secret://"


class SecretRef(RootModel[Annotated[str, StringConstraints(pattern=rf"^{_SCHEME}[A-Za-z0-9][A-Za-z0-9._/-]*$")]]):
    """A `secret://name` reference. It holds the secret's name, never its value, so it is safe to print."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    @property
    def name(self) -> str:
        """The name to ask the secret store for."""
        return self.root.removeprefix(_SCHEME)

"""Environment-configured backends, kept apart from the implementation registry."""

from __future__ import annotations

from collections.abc import Mapping

from web_router._environment import env_value
from web_router.constants import (
    BROWSE_ENV_BY_PROVIDER,
    BROWSER_ENV_BY_PROVIDER,
    ENV_BY_PROVIDER,
    EXTRACT_ENV_BY_PROVIDER,
    PROVIDER_AUTO,
    PROVIDER_OBSCURA,
    RESEARCH_ENV_BY_PROVIDER,
)
from web_router.constants_litellm import LITELLM_SEARCH_SETTINGS_BY_PROVIDER as SEARCH_SETTINGS
from web_router.constants_live_data import EXTRACT_ALT_ENV_BY_PROVIDER, LIVE_DATA_CREDENTIAL_SETS
from web_router.types import Provider


def is_set(env_var: str) -> bool:
    """Whether ``env_var`` holds a value, counting whitespace-only as unset, as the providers do.

    Never, inside a router built with ``use_environment=False``: see :mod:`web_router._environment`.
    """
    return bool(env_value(env_var))


def configured_providers() -> list[str]:
    """Every builtin search provider you currently have a credential for, plus the keyless ones.

    Reports what the environment makes usable, which :func:`available_providers` deliberately does not: that
    lists every name the router knows, key or no key.

    This reads environment variables only. A key passed as ``provider_config`` is invisible here, and a key that is
    present may still be rejected by the service -- so treat this as "worth trying", not as a guarantee, and let the
    provider itself raise when a credential is actually missing or bad. A backend that needs a setting beside its
    credential -- a LiteLLM proxy's URL -- is reported only when it has both.
    """
    return sorted(
        name
        for name, env_var in ENV_BY_PROVIDER.items()
        if (env_var is None or is_set(env_var)) and all(map(is_set, SEARCH_SETTINGS.get(name, ())))
    )


def configured_extract_providers() -> list[str]:
    """Every builtin extract provider you currently have credentials for, plus the keyless ones.

    The same caveats as :func:`configured_providers`. A backend needing more than one variable -- Oxylabs its
    username and password, Bright Data its token and zone -- is reported only when it has all of them, or its
    second set (Oxylabs' Web API key, from ``EXTRACT_ALT_ENV_BY_PROVIDER``). Local extract providers are reported
    only when their executables are found.
    """
    from web_router.providers.obscura import obscura_installed  # its module imports the provider base classes
    from web_router.providers.youtube_available import captions_installed

    local_checks = {PROVIDER_OBSCURA: obscura_installed, Provider.YOUTUBE_CAPTIONS.value: captions_installed}
    return sorted(
        name
        for name, env_vars in EXTRACT_ENV_BY_PROVIDER.items()
        if (
            all(map(is_set, env_vars))
            or (name in EXTRACT_ALT_ENV_BY_PROVIDER and all(map(is_set, EXTRACT_ALT_ENV_BY_PROVIDER[name])))
        )
        and (name not in local_checks or local_checks[name]())
    )


def configured_live_data_providers() -> list[str]:
    """Every builtin live data provider you currently have credentials for.

    The same caveats as :func:`configured_providers`. A live data run fetches and parses on the backend's account,
    so there is no keyless member and no ``auto``; with no key at all this is empty.
    """
    return sorted(name for name, sets in LIVE_DATA_CREDENTIAL_SETS.items() if any(all(map(is_set, e)) for e in sets))


def configured_research_providers() -> list[str]:
    """Every builtin research provider you currently have credentials for, with ``auto`` once there is one.

    The same caveats as :func:`configured_providers`. Every research backend bills for the run, so there is no
    keyless member, and with no key at all this is empty: ``auto`` would have nothing to run, and calling it
    then says which variables would fix that.
    """
    return _auto_beside_a_key(RESEARCH_ENV_BY_PROVIDER)


def configured_browser_providers() -> list[str]:
    """Every builtin browser provider you currently have credentials for.

    The same caveats as :func:`configured_providers`. A cloud browser bills for every minute it is open; ``local`` needs
    no key and is always listed, whether or not a browser is installed for it to launch.
    """
    return sorted(
        name for name, env_vars in BROWSER_ENV_BY_PROVIDER.items() if all(is_set(env_var) for env_var in env_vars)
    )


def configured_browse_providers() -> list[str]:
    """As :func:`configured_research_providers`, for browse: no keyless tier, so with no key this is empty."""
    return _auto_beside_a_key(BROWSE_ENV_BY_PROVIDER)


def _auto_beside_a_key(table: Mapping[str, tuple[str, ...]]) -> list[str]:
    """The names in ``table`` whose variables are all set, with ``auto`` only beside one: alone it runs nothing."""
    names = sorted(name for name, env_vars in table.items() if name != PROVIDER_AUTO and all(map(is_set, env_vars)))
    return sorted([PROVIDER_AUTO, *names]) if names else []

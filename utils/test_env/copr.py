"""
Test environment from a plain copr build.
"""

from __future__ import annotations

import functools
import logging
import os

from ._base import TestEnv

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path

    import copr.v3

logger = logging.getLogger("tmt_plans.utils.test_env.copr")


class CoprTestEnv(TestEnv):
    """
    Test environment from a copr build.
    """

    # TODO(python3.12): Add typing.override
    @classmethod
    def is_valid_env(cls) -> bool:  # noqa: D102
        return bool(os.environ.get("COPR_BUILD_ID"))

    @functools.cached_property
    def client(self) -> copr.v3.Client:
        """
        The copr build being tested.
        """
        from copr.v3 import Client

        return Client.create_from_config_file()

    @functools.cached_property
    def build_id(self) -> int:
        """
        The copr build being tested.
        """
        return int(os.environ["COPR_BUILD_ID"])

    @functools.cached_property
    def chroot(self) -> str:
        """
        The build chroot we are trying to get.
        """
        return os.environ.get("COPR_CHROOT", "fedora-rawhide-x86_64")

    # TODO(python3.12): Add typing.override
    @property
    def git_dir(self) -> Path | None:  # noqa: D102
        return None

    # TODO(python3.12): Add typing.override
    def get_rpms(self) -> None:  # noqa: D102
        import requests

        urls = self.client.build_chroot_proxy.get_results_urls(
            self.build_id,
            self.chroot,
        )
        for url in urls:
            name = url.rsplit("/", 1)[-1]
            dst = self.workdir / name

            logger.info("Downloading: %s/%s", self.workdir, name)
            response = requests.get(url)
            response.raise_for_status()
            dst.write_bytes(response.content)

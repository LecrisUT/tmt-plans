"""
Test environment from a copr build in packit.
"""

from __future__ import annotations

import functools
import logging
import os
import subprocess
from pathlib import Path

from .copr import CoprTestEnv

logger = logging.getLogger("tmt_plans.utils.test_env.packit_copr")


class PackitCoprTestEnv(CoprTestEnv):
    """
    Test environment from a copr build in packit.
    """

    _order = 75

    # TODO(python3.12): Add typing.override
    @classmethod
    def is_valid_env(cls) -> bool:  # noqa: D102
        return bool(os.environ.get("PACKIT_COPR_BUILD_ID"))

    # TODO(python3.12): Add typing.override
    @property
    def git_dir(self) -> Path:  # noqa: D102
        return self.packit_git_dir

    # TODO(python3.12): Add typing.override
    @functools.cached_property
    def build_id(self) -> int:  # noqa: D102
        return int(os.environ["PACKIT_COPR_BUILD_ID"])

    # TODO(python3.12): Add typing.override
    @functools.cached_property
    def chroot(self) -> str:  # noqa: D102
        return os.environ["PACKIT_COPR_CHROOT"]

    @functools.cached_property
    def packit_git_dir(self) -> Path:
        """
        Download the git from the packit folder.
        """
        # TODO: This would not be a dist-git, what name to give?
        if dist_git_path_env := os.environ.get("DIST_GIT_PATH"):
            return Path(dist_git_path_env)

        url = os.environ["PACKIT_TARGET_URL"]
        ref = os.environ["PACKIT_TARGET_SHA"]
        dist_git_path = self.workdir / "dist-git"
        subprocess.run(
            ["git", "clone", url, dist_git_path],
            check=True,
        )
        subprocess.run(
            ["git", "checkout", "-d", ref],
            cwd=dist_git_path,
            check=True,
        )
        # TODO: navigate to the actual `specfile_path` of the requested project
        self.save_env("DIST_GIT_PATH", dist_git_path)
        return dist_git_path

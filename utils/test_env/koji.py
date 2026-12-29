"""
Test environment from a koji (scratch) build.
"""

from __future__ import annotations

import functools
import logging
import os
import re
import subprocess
from pathlib import Path

from ._base import TestEnv

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, ClassVar

    import koji

logger = logging.getLogger("tmt_plans.utils.test_env.koji")


class KojiTestEnv(TestEnv):
    """
    Test environment from a koji (scratch) build.
    """

    KOJI_PROFILE: ClassVar[str] = "koji"

    # TODO(python3.12): Add typing.override
    @classmethod
    def is_valid_env(cls) -> bool:  # noqa: D102
        return bool(os.environ.get("KOJI_TASK_ID"))

    @functools.cached_property
    def task_id(self) -> str:
        """
        The koji taskID being tested.
        """
        return os.environ["KOJI_TASK_ID"]

    @functools.cached_property
    def client(self) -> koji.ClientSession:
        """
        The koji session to query.
        """
        import koji

        try:
            config = koji.read_config(self.KOJI_PROFILE)
        except koji.ConfigurationError as exc:
            logger.error("Could not read the koji profile: %s", self.KOJI_PROFILE)
            raise SystemExit(2) from exc
        session = koji.ClientSession(config.get("server"))
        logger.info("Configured koji session for %s", session.baseurl)
        return session

    @functools.cache
    def get_task_info(self) -> tuple[dict[str, Any], list[Any]]:
        """
        Get the ``koji taskinfo``.
        """
        task_info = self.client.getTaskInfo(self.task_id)
        if not task_info:
            logger.error("Could not find the koji task: %s", self.task_id)
            raise SystemExit(2)
        request = self.client.getTaskRequest(self.task_id)
        return task_info, request

    @functools.cached_property
    def dist_git_path(self) -> Path | None:
        """
        Dist-git path from src.fedoraproject.org.
        """
        if dist_git_path_env := os.environ.get("DIST_GIT_PATH"):
            return Path(dist_git_path_env)

        _, request = self.get_task_info()
        assert isinstance(request[0], str)  # narrow type
        source_match = re.search(r"git\+(?P<url>.*)#(?P<ref>.*)", request[0])
        if source_match is None:
            logger.info("Koji task not built from dist-git: %s", request[0])
            return None

        repo_url = source_match.group("url")
        repo_ref = source_match.group("ref")

        # Clone the dist-git used in the build
        dist_git_path = self.workdir / "dist-git"
        subprocess.run(
            ["git", "clone", repo_url, dist_git_path],
            check=True,
        )
        subprocess.run(
            ["git", "checkout", "-d", repo_ref],
            cwd=dist_git_path,
            check=True,
        )
        self.save_env("DIST_GIT_PATH", dist_git_path)
        return dist_git_path

    # TODO(python3.12): Add typing.override
    def get_rpms(self) -> None:  # noqa: D102
        # Not aware of a clean way to get these rpms with the koji python api
        subprocess.run(
            ["koji", "download-task", str(self.task_id)],
            cwd=self.rpms_dir,
            check=True,
        )

    # TODO(python3.12): Add typing.override
    @property
    def git_dir(self) -> Path | None:  # noqa: D102
        return self.dist_git_path

    # TODO(python3.12): Add typing.override
    def get_previous_build(self) -> str | None:  # noqa: D102
        if not self.dist_git_branch:
            logger.info(
                "The context 'dist-git-branch' was not provided, can't figure out where to "
                "get the previous koji build",
            )
            return None

        if self.dist_git_branch in ("rawhide", "eln"):
            # For rawhide and eln we can use the branch name as the koji tag
            koji_tag = self.dist_git_branch
        elif re.fullmatch(r"epel\d+", self.dist_git_branch):
            # Starting with epel10 the koji tag tracking the latest builds is `epelXs`
            koji_tag = f"{self.dist_git_branch}s"
        elif self.dist_git_branch.startswith("epel"):
            # For all other epel branches, we can just use the branch name as is
            koji_tag = self.dist_git_branch
        elif re.fullmatch(r"f\d+", self.dist_git_branch):
            # For Fedora release branches we need to include the `-updates` tag,
            # otherwise we get the last build at the branch release time
            koji_tag = f"{self.dist_git_branch}-updates"
        else:
            logger.error("Unsupported dist-git-branch format: %s", self.dist_git_branch)
            raise SystemExit(2)

        builds = self.client.listTagged(
            koji_tag,
            package=self.srpm_name,
            inherit=True,
            latest=True,
        )
        if not builds:
            return None
        assert len(builds) == 1
        previous_build = builds[0]["nvr"]
        assert isinstance(previous_build, str)  # narrow type
        return previous_build

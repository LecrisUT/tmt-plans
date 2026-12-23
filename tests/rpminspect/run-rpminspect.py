#!/usr/bin/python3
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from utils import SomeError, TestEnv

logger = logging.getLogger(Path(__file__).name)

DIR = Path(__file__).parent

CI_CONFIG_SECTION = "rpminspect"
RPMINSPECT_FILES = [
    "rpminspect.yaml",
    "rpminspect.json",
    "rpminspect.dson",
]
VIEWER_HTML = DIR / "viewer.html"
# note: this is the config to determine if we run `rpminspect-fedora` or `rpminspect-centos`,
# NOT the user config
RPMINSPECT_CONFIG = os.environ.get(
    "RPMINSPECT_CONFIG",
    "/usr/share/rpminspect/fedora.yaml",
)


def get_user_config(env: TestEnv) -> None:
    config_file: Path | None = None
    if config := env.get_config(CI_CONFIG_SECTION):
        # Get config from Fedora-CI file
        config_file = env.workdir / "rpminspect.json"
        with config_file.open("w") as f:
            json.dump(config, f)
    elif env.git_dir is not None:
        # Get config from dist-git
        config_file = next(
            (
                file
                for file_name in RPMINSPECT_FILES
                if (file := env.git_dir / file_name).exists()
            ),
            None,
        )
        if config_file:
            shutil.copy(
                config_file,
                env.workdir / config_file.name,
            )
    if config_file:
        logger.info("Using config file: %s", config_file)
        env.main_result.add_file(config_file)


def get_last_build() -> str | None:
    return None


def get_profile() -> str | None:
    if profile := os.environ.get("RPMINSPECT_PROFILE"):
        return profile

    # TODO: Figure out what profile to give.
    #  https://github.com/dcantrell/rpminspect/issues/1632
    return None


def main(env: TestEnv) -> None:
    get_user_config(env)

    workdir: Path = env.workdir / "rpminspect-workdir"
    workdir.mkdir(exist_ok=True)
    rpminspect_args = [
        f"--config={RPMINSPECT_CONFIG}",
        f"--workdir={workdir}",
        "--verbose",
    ]
    result_json: Path = env.workdir / "result.json"

    rpminspect_args.extend(
        [
            "--format=json",
            f"--output={result_json}",
        ],
    )
    # TODO: Should also pass the release?
    #  https://github.com/dcantrell/rpminspect/issues/1632
    if profile := get_profile():
        rpminspect_args.append(f"--profile={profile}")
    # Add the previous build
    if last_build := get_last_build():
        logger.info("Fetching last build: %s", last_build)
        subprocess.run(
            [
                "rpminspect",
                *rpminspect_args,
                "--fetch-only",
                last_build,
            ],
            cwd=env.workdir,
            check=True,
        )
        rpminspect_args.append(str(workdir / last_build))
    rpminspect_args.append(str(env.rpms_dir))

    logger.info("Running rpminspect with: %s", rpminspect_args)
    output = subprocess.run(
        ["rpminspect", *rpminspect_args],
        cwd=env.workdir,
        check=False,
    )
    if output.returncode == 0:
        env.main_result.result = "pass"
    elif output.returncode == 1:
        env.main_result.result = "fail"
    else:
        env.main_result.result = "error"
    if result_json.exists():
        env.main_result.add_viewer_html(VIEWER_HTML)
        env.main_result.add_file(result_json)
    env.main_result.save()


if __name__ == "__main__":
    env = TestEnv.from_env_variables(custom_results=True)
    try:
        main(env)
    except subprocess.CalledProcessError:
        logger.error("Rpminspect failed!")
        raise SystemExit(1) from None
    except SomeError as ex:
        logger.error(str(ex))
        logger.error("Rpminspect failed!")
        raise SystemExit(1) from None
    except Exception as ex:
        logger.exception("Unexpected error!", exc_info=ex)
        raise SystemExit(2) from None

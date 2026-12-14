# pylint: disable=missing-function-docstring
import subprocess
import sys
from unittest import mock

import pytest
import requests
from click.testing import CliRunner

from FLIR.conservator import util
from FLIR.conservator.cli import main


@pytest.fixture(autouse=True)
def clear_version_cache():
    util.get_conservator_cli_version.cache_clear()
    yield
    util.get_conservator_cli_version.cache_clear()


def make_response(status, body):
    response = requests.Response()
    response.status_code = status
    response._content = body
    return response


RATE_LIMITED = make_response(403, b'{"message": "API rate limit exceeded"}')
TAGS = make_response(200, b'[{"name": "2.15.4"}, {"name": "2.15.3"}]')


def test_latest_version_is_cached():
    with mock.patch.object(util.requests, "get", return_value=TAGS) as get:
        assert util.get_conservator_cli_version() == "2.15.4"
        assert util.get_conservator_cli_version() == "2.15.4"
    assert get.call_count == 1


@pytest.mark.parametrize(
    "result",
    [
        RATE_LIMITED,
        make_response(200, b"[]"),
        make_response(200, b"{}"),
        make_response(200, b"not json"),
        requests.ConnectionError("offline"),
        requests.Timeout("too slow"),
    ],
)
def test_failed_lookup_is_not_fatal(result):
    with mock.patch.object(util.requests, "get", side_effect=[result]) as get:
        assert util.get_conservator_cli_version() is None
        assert util.compare_conservator_cli_version() is False
    assert get.call_count == 1


@pytest.mark.parametrize(
    "response, latest", [(TAGS, "2.15.4"), (RATE_LIMITED, "unknown")]
)
def test_version_option(response, latest):
    with mock.patch.object(util.requests, "get", return_value=response):
        result = CliRunner().invoke(main, ["--version"])
    assert result.exit_code == 0
    assert "conservator-cli, version " in result.output
    assert f"Latest version on github is {latest}" in result.output


def test_importing_cli_does_not_query_github():
    # needs a fresh interpreter, as the cli is already imported here
    code = (
        "from unittest import mock\n"
        "with mock.patch('requests.get') as get:\n"
        "    import FLIR.conservator.cli\n"
        "get.assert_not_called()\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)

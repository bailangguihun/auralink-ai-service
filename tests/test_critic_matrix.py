"""The v1 sample stays pinned even in a single-repository CI checkout."""
from pathlib import Path

import pytest

from scripts.check_critic_contract import require_cases, verify_fixtures


def test_fixture_identity_and_one_sided_drift(tmp_path):
    fixture = Path(__file__).parent / "fixtures/critic-report-v1.json"
    core = tmp_path / "core/src/test/resources" / fixture.name
    web = tmp_path / "web/tests/fixtures" / fixture.name
    for copy in (core, web):
        copy.parent.mkdir(parents=True)
        copy.write_bytes(fixture.read_bytes())

    verify_fixtures(tmp_path / "core", tmp_path / "web")
    web.write_bytes(web.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Web.*SHA-256"):
        verify_fixtures(tmp_path / "core", tmp_path / "web")


def test_zero_exit_with_skipped_or_absent_cases_is_insufficient(tmp_path):
    report = tmp_path / "web.xml"
    report.write_text('<testsuite><testcase name="a"/><testcase name="b"><skipped/></testcase></testsuite>')
    require_cases(report, {"a"})
    with pytest.raises(ValueError, match="missing or skipped: b, c"):
        require_cases(report, {"a", "b", "c"})


@pytest.mark.parametrize("tag", ["failure", "error"])
def test_zero_exit_with_a_failed_result_is_insufficient(tmp_path, tag):
    report = tmp_path / "web.xml"
    report.write_text(f'<testsuite><testcase name="a"><{tag}/></testcase></testsuite>')
    with pytest.raises(ValueError, match="a"):
        require_cases(report, {"a"})


@pytest.mark.parametrize("defect", ["missing", "fewer", "skipped", "failure", "error", "duplicate", "flakyFailure"])
def test_surefire_reports_must_account_for_all_three_suites(tmp_path, defect):
    from scripts.check_critic_contract import require_surefire_reports

    def write_suite(name, size, issue=""):
        path = tmp_path / f"TEST-{name}.xml"
        entries = "".join(f'<testcase classname="{name}" name="case{i}">{issue}</testcase>' for i in range(size))
        path.write_text(f'<testsuite name="{name}" tests="{size}" failures="0" errors="0" skipped="0">'
                        f'{entries}</testsuite>')
        return path

    write_suite("com.auralink.critic.service.CriticResponseValidatorTest", 9)
    provider = "com.auralink.critic.provider.PythonCriticProviderTest"
    path = write_suite(provider, 4)
    write_suite("CriticHttpContractTest", 1)
    require_surefire_reports(tmp_path)
    if defect == "duplicate":
        path.write_text(path.read_text().replace("case1", "case0"))
    elif defect == "missing":
        path.unlink()
    elif defect == "fewer":
        write_suite(provider, 3)
    else:
        write_suite(provider, 4, f"<{defect}/>")
    with pytest.raises(ValueError, match="PythonCriticProviderTest"):
        require_surefire_reports(tmp_path)

"""Verify the three local Critic v1 checkouts without fetching dependencies."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

AI = Path(__file__).resolve().parents[1]
FIXTURE = "critic-report-v1.json"
SHA256 = "530598c5ece2853fd2d4b9900fef1f3ac0fcce78e23c4bbcf7547ca300bc514c"


def verify_fixtures(core: Path, web: Path) -> set[str]:
    for name, directory in (
        ("AI", AI / "tests/fixtures"),
        ("Core", core / "src/test/resources"),
        ("Web", web / "tests/fixtures"),
    ):
        path = directory / FIXTURE
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != SHA256:
            raise ValueError(f"{name} SHA-256 mismatch for {path}: {digest}, expected {SHA256}")
    print(f"AI = Core = Web: {FIXTURE} SHA-256 {SHA256}", flush=True)
    samples = json.loads((AI / "tests/fixtures" / FIXTURE).read_bytes())
    return {case["id"] for case in samples["cases"]}


REJECTED = {"error", "failure", "skipped", "flakyFailure", "flakyError", "rerunFailure", "rerunError"}


def require_cases(report: Path, expected: set[str]) -> None:
    tests = list(ElementTree.parse(report).iter("testcase"))
    passed = [t.get("name") for t in tests if not any(child.tag in REJECTED for child in t)]
    missing = sorted(name for name in expected if passed.count(name) != 1)
    if missing:
        raise ValueError(f"{report.name} missing or skipped: {', '.join(missing)} (need one pass each)")


def require_surefire_reports(directory: Path) -> None:
    for name, minimum in (
        ("com.auralink.critic.service.CriticResponseValidatorTest", 9),
        ("com.auralink.critic.provider.PythonCriticProviderTest", 4),
        ("CriticHttpContractTest", 1),
    ):
        report = directory / f"TEST-{name}.xml"
        if not report.is_file():
            raise ValueError(f"Missing Surefire report for {name}")
        suite = ElementTree.parse(report).getroot()
        tests = suite.findall("testcase")
        names = {test.get("name") for test in tests if test.get("name")}
        if (suite.tag != "testsuite" or suite.get("name") != name or suite.get("tests") != str(len(tests))
                or len(names) != len(tests) or len(tests) < minimum
                or any(suite.get(key) != "0" for key in ("errors", "failures", "skipped"))
                or any(test.get("classname") != name for test in tests)
                or any(child.tag in REJECTED for test in tests for child in test)):
            raise ValueError(f"Expected at least {minimum} distinct successful tests in {name}, no skips or errors")
        print(f"{name}: {len(tests)} passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, required=True, help="Core checkout root")
    parser.add_argument("--web", type=Path, required=True, help="Web checkout root")
    args = parser.parse_args()
    env = {key: os.environ[key] for key in ("HOME", "PATH", "JAVA_HOME", "LANG") if key in os.environ}
    try:
        cases = verify_fixtures(args.core, args.web)
        with TemporaryDirectory() as temp:
            web_report, ai_report = Path(temp) / "web.xml", Path(temp) / "ai.xml"
            subprocess.run([
                "node", "--experimental-transform-types", "--test",
                "--test-reporter=spec", "--test-reporter-destination=stdout",
                "--test-reporter=junit", f"--test-reporter-destination={web_report}",
                "tests/critic-report.test.ts",
            ], cwd=args.web, env=env, check=True)
            require_cases(web_report, cases)
            env.update(CORE_CHECKOUT=str(args.core.resolve()), WEB_CHECKOUT=str(args.web.resolve()))
            subprocess.run([
                sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q", "-s",
                "--basetemp", str(Path(temp) / "pytest"), "--junitxml", str(ai_report),
                "tests/test_critic_contract.py::test_final_report_contract", "tests/critic_http.py",
            ], cwd=AI, env=env, check=True)
            sdk_cases = {f"test_final_report_contract[{case}]" for case in cases}
            require_cases(ai_report, sdk_cases | {"test_core_critic_http"})
    except (OSError, ValueError, ElementTree.ParseError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Critic verification failed: {exc}\n")
    print(f"Critic v1 verified: {len(cases)} cases across AI, Core and Web.")


if __name__ == "__main__":
    main()

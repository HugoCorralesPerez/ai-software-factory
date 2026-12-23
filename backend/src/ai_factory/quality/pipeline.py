"""The order of the suites: cheapest first, and nothing is run on top of something broken.

A suite that cannot run says why instead of disappearing.
"""

from ai_factory.domain.blueprint import Blueprint
from ai_factory.quality.e2e import run_e2e
from ai_factory.quality.results import Report, SuiteName, SuiteResult, SuiteStatus
from ai_factory.quality.smoke import run_smoke
from ai_factory.quality.suites import run_code_suites
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools


def run_everything(tools: ProjectTools, files: ProjectFiles, blueprint: Blueprint) -> Report:
    report = Report(tuple(run_code_suites(tools, files, blueprint)))
    tools.check_stop()
    return report.updated(run_application(tools, blueprint, report.suite(SuiteName.BUILD)))


def run_application(
    tools: ProjectTools, blueprint: Blueprint, build: SuiteResult | None
) -> list[SuiteResult]:
    """The suites that need the finished application running, given the result of its build."""
    if build is None or build.status is not SuiteStatus.PASSED:
        smoke = SuiteResult.not_run(SuiteName.SMOKE, "The production build failed")
    else:
        smoke = run_smoke(tools, blueprint)
        tools.check_stop()
    if smoke.status is SuiteStatus.PASSED:
        return [smoke, run_e2e(tools, blueprint)]
    reason = "The application does not run on its own"
    return [smoke, SuiteResult.not_run(SuiteName.E2E, reason)]

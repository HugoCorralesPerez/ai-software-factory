"""Security checks that need no opinion: rules, patterns, advisories and requests.

Each check either ran and has a result, or says why it did not run. Rules are executed with the
platform's own configuration, so generated code cannot switch them off.
"""

import json
import re
from collections.abc import Callable
from typing import Any

import httpx2

from ai_factory.agents.profiles import AgentRole
from ai_factory.domain.blueprint import Blueprint, FieldType
from ai_factory.generator import samples
from ai_factory.persistence.models import Finding
from ai_factory.quality.audit import Audit, Check, CheckStatus, check_of
from ai_factory.quality.running import DidNotStartError, application, create_samples
from ai_factory.security.advisories import AdvisoryReport
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools

ROLE = AgentRole.SECURITY_AUDITOR

_SECRETS = {
    "private key": r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    "cloud access key": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "provider token": (
        r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|xox[abprs]-[\w-]{10,})"
    ),
    "password in code": (
        r"(?i)\b(?:password|passwd|secret|api_?key|token)\b\s*[:=]\s*[\"'][^\"'\s]{6,}[\"']"
    ),
}
_UNSAFE_FRONTEND = {
    "Raw HTML is inserted in the page": (
        r"dangerouslySetInnerHTML|\.innerHTML\s*=|insertAdjacentHTML"
    ),
    "Code is executed from text": r"\beval\s*\(|new\s+Function\s*\(",
    "A link can run code": r"(?i)[\"']javascript:",
}
_SEVERITIES = {"HIGH": "high", "MEDIUM": "medium", "LOW": "low"}
# Bandit classifies by rule; these are the ones that compromise the machine or the data.
_SERIOUS_RULES = re.compile(r"^S(10[1257]|30[1267]|32[14]|50[1-9]|60[1-9]|61[0-2]|70[12])$")


def static_checks(tools: ProjectTools, files: ProjectFiles) -> Audit:
    return _ruff_rules(tools, files).joined(_secrets(files)).joined(_unsafe_frontend(files))


def _ruff_rules(tools: ProjectTools, files: ProjectFiles) -> Audit:
    name = "Security rules on the backend"
    result = tools.ruff(
        "Security rules", "check", "--isolated", "--output-format", "json", "--exit-zero",
        "--ignore-noqa", "--select", "S", "app",
    )  # fmt: skip
    try:
        found = json.loads(result.stdout)
    except json.JSONDecodeError:
        return Audit([Check(name, CheckStatus.NOT_RUN, result.explain())])
    findings = [
        Finding(
            agent=ROLE,
            source="tool:ruff",
            category="code",
            severity="high" if _SERIOUS_RULES.match(item["code"] or "") else "medium",
            title=item["message"],
            description=f"Security rule {item['code']} of Ruff (flake8-bandit).",
            path=item["filename"].removeprefix(f"{files.root}/"),
            line=item["location"]["row"],
            recommendation="Use a safe alternative.",
        )
        for item in found
    ]
    return Audit([check_of(name, findings, clean="No rule was broken")], findings)


def _secrets(files: ProjectFiles) -> Audit:
    findings = _matches(files, lambda _: True, _SECRETS, "secrets", "critical")
    for finding in findings:
        finding.title = f"There is a {finding.title} in the code"
        finding.evidence = "(hidden)"
        finding.recommendation = "Remove it, revoke it and read it from the environment."
    return Audit([check_of("Secrets in the code", findings, clean="None found")], findings)


def _unsafe_frontend(files: ProjectFiles) -> Audit:
    findings = _matches(
        files, lambda path: path.startswith("frontend/src/"), _UNSAFE_FRONTEND, "code", "high"
    )
    for finding in findings:
        finding.recommendation = "Let React write the text; it escapes it."
    name = "Unsafe patterns on the frontend"
    return Audit([check_of(name, findings, clean="None found")], findings)


def _matches(
    files: ProjectFiles,
    wanted: Callable[[str], bool],
    patterns: dict[str, str],
    category: str,
    severity: str,
) -> list[Finding]:
    return [
        Finding(
            agent=ROLE,
            source="tool:patterns",
            category=category,
            severity=severity,
            title=title,
            description=f"{path} matches the pattern of: {title.lower()}.",
            path=path,
            line=number,
            evidence=line.strip()[:200],
        )
        for path in files.paths()
        if wanted(path) and not path.endswith(("package-lock.json", "uv.lock"))
        for number, line in enumerate(files.read(path).splitlines(), start=1)
        for title, pattern in patterns.items()
        if re.search(pattern, line)
    ]


def advisories(report: AdvisoryReport) -> Audit:
    """Known vulnerabilities of the exact versions the application uses."""
    name = "Known vulnerabilities of the packages"
    if report.error:
        return Audit([Check(name, CheckStatus.NOT_RUN, report.error)])
    findings = [
        Finding(
            agent=ROLE,
            source="tool:osv",
            category="dependencies",
            severity=item.severity if item.severity in {"critical", "high", "low"} else "medium",
            title=f"{item.package.name} {item.package.version}: {item.id}",
            description=item.summary,
            recommendation="Update the package to a version without the vulnerability.",
        )
        for item in report.advisories
    ]
    when = f"{report.checked_at:%Y-%m-%d}"
    clean = f"{report.packages_checked} packages checked on {when} ({report.source})"
    return Audit([check_of(name, findings, clean=clean)], findings)


# Requests to the running application --------------------------------------------------------------

_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "deny",
    "content-security-policy": "default-src",
    "referrer-policy": "",
}
_INTERNALS = re.compile(r"Traceback|sqlalchemy|site-packages|File \"|/app/|sqlite3")
_HOSTILE = "<script>alert(1)</script>'; DROP TABLE x; --"


def runtime_checks(tools: ProjectTools, blueprint: Blueprint) -> Audit:
    """Behave like an attacker for a second. Needs the compiled frontend."""
    probes: list[tuple[str, str, Callable[[httpx2.Client, Blueprint], str | None]]] = [
        ("Protection headers are sent", "medium", _headers),
        ("Errors do not reveal internals", "high", _errors),
        ("Files outside the application cannot be read", "high", _traversal),
        ("Hostile text is stored as plain text", "high", _hostile_text),
        ("Other websites cannot read the API", "medium", _cross_origin),
    ]
    with application(tools, "security") as app:
        try:
            app.start()
        except DidNotStartError as error:
            reason = f"The application did not start: {error}"
            return Audit([Check(name, CheckStatus.NOT_RUN, reason) for name, _, _ in probes])
        audit = Audit()
        for name, severity, probe in probes:
            try:
                problem = probe(app.client, blueprint)
            except (httpx2.HTTPError, AssertionError, ValueError) as error:
                reason = f"{type(error).__name__}: {error}"
                audit = audit.joined(Audit([Check(name, CheckStatus.NOT_RUN, reason)]))
                continue
            audit = audit.joined(_probe_result(name, severity, problem))
        return audit


def _probe_result(name: str, severity: str, problem: str | None) -> Audit:
    if problem is None:
        return Audit([Check(name, CheckStatus.PASSED)])
    finding = Finding(
        agent=ROLE,
        source="tool:probe",
        category="runtime",
        severity=severity,
        title=f"Not met: {name.lower()}",
        description=problem,
        recommendation="Correct the behaviour observed in the running application.",
    )
    return Audit([Check(name, CheckStatus.FAILED, problem)], [finding])


def _headers(client: httpx2.Client, _: Blueprint) -> str | None:
    headers = client.get("/").headers
    missing = [
        name for name, value in _HEADERS.items() if value not in headers.get(name, "\0").lower()
    ]
    return f"The page is served without: {', '.join(missing)}" if missing else None


def _errors(client: httpx2.Client, blueprint: Blueprint) -> str | None:
    path = blueprint.entities[0].path
    attempts: list[Callable[[], httpx2.Response]] = [
        lambda: client.post(
            path, content=b"{not json", headers={"content-type": "application/json"}
        ),
        lambda: client.post(path, json=[1, 2, 3]),
        lambda: client.get(f"{path}/99999999999999999999999"),
        lambda: client.get(f"{path}/not-a-number"),
        lambda: client.get("/api/%00"),
    ]
    for attempt in attempts:
        response = attempt()
        request = f"{response.request.method} {response.request.url.path}"
        if response.status_code >= 500:
            return f"{request} answered {response.status_code}"
        if _INTERNALS.search(response.text):
            return f"The answer to {request} contains details of the implementation"
    return None


def _traversal(client: httpx2.Client, _: Blueprint) -> str | None:
    for path in (
        "/../backend/app/main.py",
        "/..%2f..%2fbackend%2fapp%2fmain.py",
        "/assets/..%2f..%2f..%2fbackend/pyproject.toml",
        "/%2e%2e/%2e%2e/README.md",
        "//etc/passwd",
    ):
        text = client.get(path).text
        if "FastAPI(" in text or "[project]" in text or "root:" in text:
            return f"GET {path} returned a private file"
    return None


def _hostile_text(client: httpx2.Client, blueprint: Blueprint) -> str | None:
    """Text with HTML and SQL must come back exactly as it was sent, from a table still alive."""
    created = create_samples(blueprint, client)
    for entity in blueprint.creation_order:
        field = next(
            (
                f
                for f in entity.fields
                if f.type is FieldType.STRING and (f.max_length or 0) >= len(_HOSTILE)
            ),
            None,
        )
        if field is None:
            continue
        payload: dict[str, Any] = dict(samples.sample_record(entity))
        for reference in entity.references:
            target = blueprint.entity(reference.references or "")
            payload[reference.name] = created[target.resource]["id"] if target else None
        payload[field.name] = _HOSTILE
        response = client.post(entity.path, json=payload)
        if response.status_code not in {201, 409, 422}:
            return f"POST {entity.path} answered {response.status_code} to hostile text"
        if response.status_code == 201 and response.json()[field.name] != _HOSTILE:
            return f"{entity.label}: the text was altered when it was stored"
        if client.get(entity.path).status_code != 200:
            return f"GET {entity.path} stopped working after storing hostile text"
    return None


def _cross_origin(client: httpx2.Client, blueprint: Blueprint) -> str | None:
    response = client.get(
        blueprint.entities[0].path, headers={"origin": "https://attacker.example"}
    )
    allowed = response.headers.get("access-control-allow-origin")
    if allowed in {"*", "https://attacker.example"}:
        return f"The API allows any website to read it (access-control-allow-origin: {allowed})"
    return None

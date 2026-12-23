"""Security audit: automatic checks first, then a reader who looks for what they cannot see."""

from ai_factory.agents.opinions import ask_opinion, opinions
from ai_factory.agents.profiles import AgentRole
from ai_factory.agents.workbench import Workbench, question
from ai_factory.domain.blueprint import Blueprint, Entity
from ai_factory.domain.errors import AgentOutputError
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.generator.units import schemas_unit, service_unit
from ai_factory.persistence.models import Finding
from ai_factory.quality.audit import Audit, Check, CheckStatus
from ai_factory.security.scanner import advisories, runtime_checks, static_checks

ROLE = AgentRole.SECURITY_AUDITOR


def audit_security(
    bench: Workbench,
    blueprint: Blueprint,
    requirements: RequirementsSpec,
    *,
    built: bool,
    read: bool = True,
    task_id: str | None = None,
) -> Audit:
    """Run every automatic check and, unless told otherwise, have the model read the code."""
    tools = bench.tools.for_task(task_id)
    known = tools.toolchain.manifest.advisories
    audit = static_checks(tools, bench.files).joined(advisories(known))
    if built:
        audit = audit.joined(runtime_checks(tools, blueprint))
    else:
        reason = "The production build failed, so the application could not be started"
        check = Check("Attacks on the running application", CheckStatus.NOT_RUN, reason)
        audit = audit.joined(Audit([check]))
    return audit.joined(_read(bench, blueprint, requirements, task_id)) if read else audit


def _read(
    bench: Workbench, blueprint: Blueprint, requirements: RequirementsSpec, task_id: str | None
) -> Audit:
    """One reading per resource: where its data enters and what is done with it."""
    rules = "\n".join(
        f"- {item.description}"
        for item in requirements.non_functional
        if item.category == "security"
    )
    findings: list[Finding] = []
    skipped = []
    for entity in blueprint.entities:
        opinion = _read_resource(bench, entity, rules, task_id)
        if opinion is None:
            skipped.append(entity.resource)
        else:
            findings += opinion
    total = len(blueprint.entities)
    detail = f"{total - len(skipped)} of {total} resources read"
    if skipped:
        detail += f"; not read: {', '.join(skipped)}"
    status = CheckStatus.NOT_RUN if skipped else CheckStatus.PASSED
    return Audit([Check("Reading of the data flow by a model", status, detail)], findings)


def _read_resource(
    bench: Workbench, entity: Entity, rules: str, task_id: str | None
) -> list[Finding] | None:
    paths = [schemas_unit(entity).path, service_unit(entity).path]
    sources = {path: bench.files.read(path) for path in paths if bench.files.exists(path)}
    code = "\n\n".join(f"{path}:\n```python\n{text.strip()}\n```" for path, text in sources.items())
    prompt = (
        f"Audit how the application receives, checks and stores {entity.label_plural.lower()}."
        + (f"\n\nSecurity requirements:\n{rules}" if rules else "")
        + f"\n\n{code}\n\nReport at most four real problems, or none: an empty list is a good "
        'answer. In "evidence" copy the line of the problem exactly.'
    )
    asked = question(ROLE, f"Security of {entity.resource}", prompt, task_id=task_id)
    try:
        draft = ask_opinion(bench.gateway, asked, sources)
    except AgentOutputError:
        return None
    return opinions(ROLE, "logic", draft, sources)

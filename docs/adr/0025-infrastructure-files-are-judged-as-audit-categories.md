# Infrastructure files are judged as audit categories

The code audit read CI workflows, Dockerfiles, compose files and env files only as reach paths for source code. They carry slop of their own: env variables nobody reads, Docker stages nothing copies from, the same job pasted into two workflows. ai-slop-audit now gives these files inventory rows of their own (`infra:ci`, `infra:docker`, `infra:compose`, `infra:env`) and judges them by three categories, each with the evidence it requires:

- `dead-config`: an env variable declared and read nowhere, a Docker stage other than the last that no `COPY --from`, `FROM`, `--target` or compose `target:` names, a CI job nothing `needs:` that repeats another job. Evidence: the declaration and the search over every reach path, including variables a dependency or tool reads by its documented name.
- `duplicate-config`: steps copied across workflows, jobs, services or stages. Evidence: both locations and the shared span, with the reusable workflow, composite action, YAML anchor or shared stage that would hold them once.
- `unpinned-input`: a GitHub Action used by a branch, a base image used by `latest` or by no tag. Evidence: the line.

## Decisions

- Infrastructure findings use the same ledger, falsification, plan, publish and fix flow as code findings, so one workflow covers both. `plan` protects an infrastructure batch with the commands that read those files: `docker compose config`, `docker build --target <stage>`, and `actionlint` when installed.
- `dead-config` and `duplicate-config` ship report-only, as every new category does until a judged sample measures its precision at 70% or more.
- `unpinned-input` is report-only for good. Pinning trades reproducibility against the updates a moving ref brings, and that trade is the user's to make: the report names the pin they could choose, and `plan` never batches it.
- The audit judges what the repository's files declare. Terraform state and plans, cloud resources and live accounts stay unread, and no `terraform`, cloud CLI or registry command runs. Env files are read for variable names; a value never enters a finding, since a tracked env file can still hold a secret.
- `tests/fixtures/engineering/infrastructure/` is one small repository holding a case of each category (an unread env variable, an unused Docker stage, a copied CI job, a branch-pinned action), checked by `tests/test_audit_infrastructure.py`. It is the start of the judged sample that can promote the first two categories.

## Considered options

- A separate infrastructure skill: rejected. The audit already owns reach paths, the ledger and the batches, and a variable is dead only when the search covers the source code too.
- Rules in the code scanner for these patterns: rejected for now. A dead variable or stage is proven by a search across every reach path, which is the audit's work; a line pattern would only list candidates.
- Reading Terraform plans or cloud state to find unused resources: rejected. It needs credentials and live accounts, and a read-only audit of the repository should never touch either.
- Treating unpinned inputs as slop: rejected. A branch ref is a deliberate choice in many projects, and nothing in the code's behaviour proves it wrong.

## Consequences

- An infrastructure category is promoted from report-only only with a judged sample on real repositories, as ADR 0010 asks of the scanner's rules.
- The inventory's completion criterion covers infrastructure files, so an audit is complete only when every tracked workflow, Dockerfile, compose file and env file belongs to a row.

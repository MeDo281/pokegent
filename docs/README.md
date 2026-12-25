# Documents

## Play

| Page | For |
|---|---|
| [SETUP](../SETUP.md) | From the repository to the first step, written for agents |
| [Platforms](getting-started/platforms.md) | What Ubuntu, Windows, macOS and other Linux systems need first |
| [Play with your agent](play.md) | Connect, choose, save, change settings, fix problems |
| [Run ledger](run-ledger.md) | Who played how well |
| [Local data](local-data.md) | What is generated from your ROM, and where it is |

## Build on it

| Page | For |
|---|---|
| [Bridge](server.md) | The HTTP interface |
| [Contracts](contracts.md) | The rules the runtime keeps; section 15 is for programs that watch a run |
| [Objectives](objective-file.md) | Goals and their fields |
| [Configuration](configuration.md) | Every setting |
| [`pokegent run`, step by step](getting-started/connect-your-agent.md) | The runtime without the `play` wrapper |
| [Clean start](getting-started/clean-start.md), [doctor](getting-started/setup-doctor.md) | A first run with evidence; the setup check |
| [Choice](choice-sdk.md), [event](event-sdk.md) and [objective](objective-sdk.md) SDK | Python helpers |
| [System One](addons.md) | The optional fast decision model: [endpoints](system-one.md), [integration](provider-integration.md), [visual diagnosis](visual-diagnosis.md) |

## Work on it

| Page | For |
|---|---|
| [Working agreement](working-agreement.md) | What we build, the one branch, what counts as a fix. **Read this first.** |
| [CONTRIBUTING](../CONTRIBUTING.md), [ROADMAP](../ROADMAP.md), [CONTEXT](../CONTEXT.md) | Rules, order of work, invariants |
| [Fix a live blocker](hotfix-guide.md), [debugging](debugging.md), [incident evidence](incident-evidence.md) | From a symptom to the wrong rule |
| [Live operations](live-ops.md), [supervisor](live-supervisor.md), [idle safety](realtime-idle.md) | Running a game around the clock |
| [Maintenance](maintenance.md), [release verification](release-verification.md) | Lock files, wheels, required checks |

## Background

Design notes and research. Many are proposals from November 2026, before open play, and describe the code
of that time. They are not instructions; where they disagree with the pages above, those win.

- `architecture/`: how parts are cut, for [game plugins](architecture/game-plugin-contract.md) and
  [add-ons](architecture/addon-extension-contract.md) among others; [plugin acceptance](game-plugin-acceptance.md)
- `research/`: other projects, emulators and data sources
- `benchmarks/`: evaluation and reports
- `capabilities/`: what the runtime covers, and [known failures](capabilities/failure-scenarios.md)
- `features/`, [controller recovery](controller-recovery.md): single optional guards
- `reference/`: [local knowledge](reference/local-data/README.md), fact by fact

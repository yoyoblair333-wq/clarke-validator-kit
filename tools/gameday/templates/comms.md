# Comms templates

Short, factual, on a schedule. Every update says **what is affected, what you are doing, and when the next update comes**. Never include key material, passphrases, full wallet addresses of other people, server IP addresses or internal hostnames.

Where to post: your delegators' channel, and the GenLayer validator operator channel for anything that may be network-wide. Send transaction-level details of a suspected abuse or security issue to the GenLayer team privately.

## First update (within the acknowledge time for the severity)

```
[SEV<n>] <moniker>: <one-line symptom> since <HH:MM UTC>.
Impact: <what duties are or may be missed / none yet>.
Action: <what we are doing now>.
Next update: <HH:MM UTC>.
```

## Follow-up

```
[SEV<n>] <moniker> update <HH:MM UTC>: <what changed>.
Impact now: <...>. Next update: <HH:MM UTC>.
```

## Resolved

```
[Resolved] <moniker>: <symptom> resolved at <HH:MM UTC> (started <HH:MM UTC>, <duration>).
Cause: <one line, or "under review">.
Impact: <missed duties / strikes, or none known>.
Follow-up: after-action report by <date>.
```

## Planned maintenance (upgrades)

```
[Planned] <moniker>: upgrading to <version> at <HH:MM UTC>, expected downtime <n> min,
inside epoch <n>. Rollback ready to <previous version>. Update when done.
```

## Severity targets

| Severity | Acknowledge | First update | Then every |
|---|---|---|---|
| SEV1 | 5 min | 15 min | 30 min |
| SEV2 | 15 min | 30 min | 60 min |
| SEV3 | 1 hour | when resolved | |
| SEV4 | next working day | none | |

The full scale is in [../playbooks/README.md](../playbooks/README.md#severity-scale).

# UMBRELLA — MISSION CONTRACT

A mission is a `correlationId`. There is no mission record: `umbrella/mission.py: mission_view` derives the mission
from the ledger on every read, so a mission can never disagree with the evidence.

| field | derived from |
|---|---|
| `missionId` | the correlationId |
| `principal` | the first event's principal |
| `requiredCapabilities` | capabilities of accepted messages |
| `participants` | systems that acted, in order |
| `state` | `OPEN`, `AWAITING_FOUNDER_CONFIRMATION`, `ANSWERED`, `DECLINED`, `EXECUTED`, `REFUSED`, `NOT_EXECUTED`, `FAILED`, `UNKNOWN`, `REJECTED` |
| `evidence`, `results`, `failures` | ledger event hashes |
| `openQuestions` | unexpired challenges awaiting the Founder |

`purpose` and `requiredAuthorities` from the directive's sketch are not fields: nothing in the protocol carries a
purpose, and required authorities are fixed per capability by the manifest. A mission may use MIND only (reads),
WHITEBOXX only (sessions), or both (every read and every protected action). Proven by H-mission.

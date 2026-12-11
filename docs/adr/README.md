# Architecture decision records

The 36 decisions accepted for MotUI through the 3.0 rewrite, in numeric order.
Each record has the same five sections: Context, Decision, Why, Consequences,
and Alternatives. A record is history: it explains why the tree looks the way
it does. When a 3.0 decision supersedes a 2.x decision, the newer ADR is the
current contract.

The current API is defined by [CONTRACT](../CONTRACT.md) and
[WIDGETS](../WIDGETS.md).

| ADR | Title | Status |
|---|---|---|
| [001](ADR-001.md) | Surface is the only frame type | Accepted (historical) |
| [002](ADR-002.md) | No measure/render split | Superseded by ADR-031 |
| [003](ADR-003.md) | Capabilities are attributes, interaction is hooks | Accepted |
| [004](ADR-004.md) | Delete Revisioned | Superseded by ADR-032 |
| [005](ADR-005.md) | core has no I/O | Accepted |
| [006](ADR-006.md) | Timers schedule by deadline | Accepted |
| [007](ADR-007.md) | Dispatch order is data | Accepted |
| [008](ADR-008.md) | Golden frames are semantic | Accepted |
| [009](ADR-009.md) | 2.0 is intentionally incompatible | Accepted (historical) |
| [010](ADR-010.md) | The performance ceiling is 30 fps | Accepted |
| [011](ADR-011.md) | Grow without placeholder fields | Accepted |
| [012](ADR-012.md) | Wrapping is a content policy | Accepted |
| [013](ADR-013.md) | Scroll is a 2D value; horizontal windows ship in 2.0 | Superseded by 3.0 `ScrollModel` |
| [014](ADR-014.md) | Screen is an ABC | Accepted |
| [015](ADR-015.md) | Terminal metrics stay out of Constraints | Accepted |
| [016](ADR-016.md) | Values own behavior | Accepted |
| [017](ADR-017.md) | One concept, one door | Accepted |
| [018](ADR-018.md) | TerminalOptions and MouseMode | Accepted |
| [019](ADR-019.md) | add/get/remove return a Section; position is an enum | Superseded by ADR-031 |
| [020](ADR-020.md) | A command declaration wires itself | Accepted |
| [021](ADR-021.md) | Focus is derived from the tree | Superseded by ADR-033 |
| [022](ADR-022.md) | One-shot results are take() | Superseded by ADR-034 |
| [023](ADR-023.md) | Results are pulled, not pushed | Superseded by ADR-034 |
| [024](ADR-024.md) | Pixel is a medium, not kernel core | Superseded by ADR-035 content tier |
| [025](ADR-025.md) | Scene entry is the one reset door | Accepted (demo history) |
| [026](ADR-026.md) | Tests pin contracts, not implementation | Accepted |
| [027](ADR-027.md) | Composition is transparent overlay | Accepted |
| [028](ADR-028.md) | Drawing sizes explicitly and renders purely | Accepted (historical) |
| [029](ADR-029.md) | State, verbs and results are one vocabulary | Superseded by ADR-034 |
| [030](ADR-030.md) | Control styling is shared roles plus overlays | Accepted |
| [031](ADR-031.md) | Retained layout trees replace render-side hit maps | Accepted (3.0) |
| [032](ADR-032.md) | Explicit observable state replaces attribute invalidation | Accepted (3.0) |
| [033](ADR-033.md) | Capability protocols and shared models replace deep widget inheritance | Accepted (3.0) |
| [034](ADR-034.md) | Typed callbacks replace one-shot take results | Accepted (3.0) |
| [035](ADR-035.md) | Component tiers and a terminal-native default style | Accepted (3.0) |
| [036](ADR-036.md) | MotUI 3 is incompatible and the demo is external | Accepted (3.0) |

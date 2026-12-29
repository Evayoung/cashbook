# JHONREAL CASHBOOK UI Visual System

**Status:** Initial visual foundation for the cashbook workspace and ledger

## Product direction

JHONREAL is a daily cash desk for small businesses. The interface should feel calm, trustworthy and quick to scan. Cash values and money movement direction take priority over decoration. The authenticated workspace uses a compact operations layout; account pages share its typography, colors and controls.

## Visual tokens

| Role | Value | Use |
| --- | --- | --- |
| Ink | `#172923` | Main text and headings |
| Muted | `#68766f` | Supporting text |
| Canvas | `#f4f7f4` | Page background |
| Surface | `#ffffff` | Forms, panels and rows |
| Brand green | `#176b53` | Primary actions and active navigation |
| Deep green | `#10533f` | Hover and pressed action |
| Soft green | `#e7f3ee` | Selected and low-emphasis brand states |
| Money in | `#18734f` | Sale/inflow text and markers |
| Money out | `#b85a42` | Purchase/expense text and markers |
| Border | `#e3eae5` | Surface separation |

Use the system sans-serif stack already available on the device. Currency and count values use tabular numerals. Rounded corners remain consistent: softer for panels, tighter for controls. Shadows are reserved for major surfaces.

## Workspace composition

- Desktop: persistent left rail, utility bar, cashbook overview, then a two-column transaction-entry and ledger area.
- Phone: compact top bar, stacked overview and activity, collapsible entry form, and bottom navigation with safe-area padding.
- Business and cashbook selection remain available under Manage books. Business/category creation stays secondary to daily recording.
- Cash balance appears only where the existing membership rules permit it. Incoming and outgoing amounts carry both a sign and a text label/color cue.
- Empty business, empty book and empty ledger states point to an available next action.

## Interaction and motion

Use short opacity/vertical entrance motion for the initial workspace and form disclosure. Buttons communicate hover, focus and press states. The save remains a standard server-confirmed POST; no success state is shown before the server has accepted the record. Reduced-motion preferences remove nonessential motion.

## Acceptance checks for future screens

- Keep one clear primary action in each view and make setup actions visually secondary.
- Preserve visible keyboard focus, labels, 44px-class touch targets, semantic tables and non-color money direction cues.
- At 375px, show transaction descriptions and amounts without horizontal scrolling. At 768px, preserve readable column widths. At 1280px, use available width without stretching text excessively.
- Define loading, error, empty, selected and success states before building new workflow pages.
- Apply the same tokens to credit, reports, approvals, team access and settings when those areas are implemented.

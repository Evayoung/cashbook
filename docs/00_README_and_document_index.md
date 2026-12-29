Ten coordinated implementation documents prepared from the original client brief, the project discussion and the client's submitted final requirements confirmation dated 28 December 2026.

# Document index

Start with the [project README](../README.md) for setup and deployment. Track implemented updates in the [changelog](../CHANGELOG.md).

1.  JHONREAL CASHBOOK — Product Requirements & Software Requirements Specification

2.  JHONREAL CASHBOOK — Scope, Priorities & Release Plan

3.  JHONREAL CASHBOOK — Information Architecture & User Flows

4.  JHONREAL CASHBOOK — Domain Model & Database Design

5.  JHONREAL CASHBOOK — Financial Ledger & Credit Rules

6.  JHONREAL CASHBOOK — API Contracts & Endpoint Catalog

7.  JHONREAL CASHBOOK — Identity, Permissions & Approval Security

8.  JHONREAL CASHBOOK — PWA Offline & Synchronization Architecture

9.  JHONREAL CASHBOOK — Reporting, Summaries & PDF Specification

10. JHONREAL CASHBOOK — Quality Plan, Acceptance Criteria & Release Handover

## Supplementary application reference

- [UI Visual System](UI_VISUAL_SYSTEM.md) — initial product palette, workspace composition, interaction principles and future-screen acceptance checks.

# Important baseline decisions

- Opening balance is optional per book.

- Sales, purchases and general expenses are included.

- Credit sales, credit purchases, outstanding balances and subsequent/partial payments are included in the confirmed scope.

- SMS and email password recovery are both required; provider cost/configuration remains a deployment dependency.

- Representatives can record permitted entries but cannot view overall balances or financial summaries; edits require owner approval.

- Partners are supported with owner-approved permissions. The original owner retains protected ownership authority.

- The product is an installable, responsive, offline-capable PWA. Offline sync limits and expiry policy must be validated rather than guessed.

- Full inventory/stock tracking is not part of the confirmed cashbook scope.

# Interpretation and assumptions

Where the client did not specify implementation detail, the documents identify a recommended engineering default or mark the item for confirmation. These are not additional client commitments. In particular, refund/return/write-off behavior, invitation delivery, exact permission granularity, offline expiry, and the final SMS/email providers require implementation decisions.

The partner comment on page 3 of the submitted questionnaire is visibly truncated after the phrase “Creating hierarchy for partner offe...”. The pack therefore uses the confirmed intent—owner-approved partner access levels—without inventing the missing wording.

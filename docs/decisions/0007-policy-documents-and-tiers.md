# 0007: Policy documents and access tiers

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 1

## The problem

The assistant needs documents to search in Phase 3, and some of them must be visible to more people than others. That is how the project tests the promise that a role only sees what it is allowed to see. The documents must be real enough to be believable, but I must not invent rules and present them as real, or copy text I have no right to copy.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Where the content comes from | Six short summaries of real US government pages and regulations (IRS, FTC, 34 CFR, 29 CFR), each with its source link and the date I read it | The facts are real and checkable, and a reader can follow the link. Nothing is made up. | Inventing a fictional office handbook: easier, but a hiring manager could not tell what is true. |
| Words | Written in my own plain language, not pasted from the source | Summaries are readable by staff, and the text is not a copy of anyone's page. | Pasting source text: long, hard to read, and not mine to reproduce. |
| Honesty about gaps | Each document has a "Not covered here" section and says it is not legal advice | The assistant can say "that is not in my documents" instead of guessing. The golden set can test this. | Presenting summaries as complete rules. |
| Tiers | `public`, `staff`, `hr_only`, one folder each, two documents per tier | Enough to test three levels of access with realistic cases (a student caller asking about HR records must be refused). | One flat folder with a permission column: easier to get wrong. |
| Which topic goes where | Donor receipts and student directory rules are public. Email and phone appeal rules are staff-only. Leave and personnel records are HR-only. | Public rules are safe to share, appeal rules are operating guidance, and leave and personnel files are sensitive. | Everything staff-only: would not test the public tier. |
| Role mapping | A draft `TIER_ROLES` table: public to all four roles, staff to gift officer, data steward and admin, HR-only to admin | Gives Phase 2 a starting point. The admin role stands in for HR in this fictional office. | Adding an HR role now: a Phase 2 decision. |
| Manifest | `manifest.json` lists the files, and a test checks that the list and the folders agree | A document cannot silently sit in the wrong tier or go missing. | Relying on folder names alone. |

## What I checked

I read each source page before summarizing it, and kept every claim to what the page says. Where the page was silent (the TSR calling-hours detail, nonprofit coverage under CAN-SPAM, the length of the time to sue), the summary says so. Unit tests check the manifest against the files, that tiers match folders, that every document cites an allowed public source and says it is not legal advice, and that the role mapping gets stricter at each tier.

## What this costs

- Summaries can go stale if a law changes, so each one carries its read date.
- Six documents are few. The 100-question golden set (next PR) will use them for about a quarter of its questions, and more documents can be added later with a manifest line.

## Risks

- **A summary could be wrong.** I checked each against its source, but I am not a lawyer. The header and the "not legal advice" line say so.
- **The role mapping is a draft.** Phase 2 may change it.
- **The sources are US-centric.** That fits the fictional US office.

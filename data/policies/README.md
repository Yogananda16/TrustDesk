# data/policies/

Policy documents the assistant will search in Phase 3. Each one is a short plain-language summary of a **real public source** (a US government page or regulation), with the source link in its header. They are not legal advice, and no text is copied from a private or internal document.

Documents are sorted into three access tiers, one folder each:

| Tier | Meaning | Documents |
|---|---|---|
| `public` | Anyone, including a student caller | Donor gift receipts (IRS); directory information (FERPA) |
| `staff` | Advancement staff only | Email appeals (CAN-SPAM); phonathon calls (Telemarketing Sales Rule) |
| `hr_only` | HR only | FMLA records (29 CFR 825.500); personnel record retention (29 CFR 1602.14) |

`manifest.json` lists every document. The planned mapping from roles to tiers is in `loader.py` (`TIER_ROLES`). It is a draft until Phase 2 enforces it.

Each file starts with a header: `id`, `title`, `tier`, `source_name`, `source_url`, `retrieved`. To add a document, add the file and a line in `manifest.json`. A test checks that the two agree.

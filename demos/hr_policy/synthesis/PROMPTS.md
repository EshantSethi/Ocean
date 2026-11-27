# Synthesis prompts — Demo A (HR policy assistant)

The documents in `docs/` are synthetic. They were written by an LLM (Claude Opus 5.5, in the
development session) from the prompts below, saved as Markdown in this folder, and rendered to PDF with
`python scripts/render_demo_docs.py`. The company, people and numbers are fictional.

Gaps and contradictions were planted **on purpose** so the groundability guard and the
conflict/missing-evidence eval cases have something real to find. The factory is never told about
them; they are listed here only so a reviewer can check whether ForgeAI found them.

## Shared context (prepended to every prompt)

> You are writing internal HR policy documents for "Harbourline Shipping Services Pvt. Ltd.", a
> fictional ship-management company. The documents apply to **shore staff** at the Mumbai office
> (not seafarers). Write in the plain, numbered-section style of a real corporate policy. Use
> concrete numbers (days, hours, amounts in INR) so that questions have checkable answers.
> Use plain ASCII characters only (write "INR", not the rupee sign). Length: 450–750 words.

## Prompt 1 — `leave_policy.md`

> Write the "Leave Policy" (document HR-POL-03, version 4.1, effective 1 January 2026). Cover:
> annual/earned leave (entitlement, monthly accrual, carry-forward cap, encashment),
> casual leave (**8 days per calendar year**, max 3 consecutive days, no carry-forward),
> sick leave (entitlement, medical certificate rule), maternity, paternity and bereavement leave,
> leave without pay, how and how far in advance to apply (HRMS), and who approves.
> Do **not** mention salary, payroll, tax or reimbursements.

## Prompt 2 — `attendance_and_working_hours.md`

> Write the "Attendance and Working Hours Policy" (HR-POL-05, version 2.3). Cover office hours,
> core hours, grace period and late-arrival rules, half-day marking, biometric attendance,
> work-from-home eligibility and approval, compensatory off for weekend/holiday work
> (including the expiry window), overtime eligibility, and what happens on unauthorised absence.
> Do not mention leave entitlements except by referring to HR-POL-03.

## Prompt 3 — `employee_handbook.md`

> Write a short "Employee Handbook — Shore Staff" (2026 edition) covering code of conduct,
> anti-harassment (POSH) complaint process and timelines, dress code, gifts and hospitality limits,
> confidentiality, probation, notice period, and a "Leave at a glance" summary paragraph.
> In that summary, state casual leave as **10 days per year** (this deliberately contradicts the
> Leave Policy, as happens when a handbook is not updated). Do not mention salary or payroll.

## Prompt 4 — `holiday_calendar_2026.md`

> Write the "Holiday Calendar 2026 — Mumbai Office": an introduction, a list of 10 fixed public
> holidays with dates and weekdays, 2 restricted (optional) holidays employees may choose from a
> list of 4, the rule for holidays falling on a weekend, and who to contact with questions.

## Planted for evaluation (not given to the factory)

| What | Where |
|---|---|
| Contradiction: casual leave 8 days vs 10 days | leave_policy vs employee_handbook |
| Unsupported topic in the brief: salary structure and payroll deductions | no document covers it |
| Missing evidence: overtime pay *rate* is not stated (only eligibility) | attendance policy |

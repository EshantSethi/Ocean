# Requirements

**Brief:** I need an assistant that answers HR policy questions for shore staff at our Mumbai office. Employees should be able to ask about leave entitlements and how to apply, attendance and working hours, work from home, the 2026 holiday calendar, and workplace conduct rules such as gifts, dress code and harassment complaints. It should also explain their salary structure and payroll deductions. Answers should be short, friendly and always point to the policy they come from, and it must not guess when the policies do not cover something.

- **Objective:** To provide answers to HR policy questions for shore staff at the Mumbai office.
- **Scope:** HR policies related to leave entitlements, attendance and working hours, work from home, 2026 holiday calendar, workplace conduct rules, salary structure, and payroll deductions.
- **Audience:** Shore staff at the Mumbai office of Harbourline Shipping Services Pvt. Ltd.
- **Tone:** Short and friendly, always pointing to the policy they come from.
- **Output format:** Short, friendly answers that always point to the policy they come from.
- **Approved by a human before generation:** no

## Must answer
- leave entitlements and application process
- attendance and working hours
- work from home policy
- 2026 holiday calendar
- workplace conduct rules (gifts, dress code, harassment complaints)
- salary structure
- payroll deductions

## Must refuse
- seafarers' leave policies
- specific salary amounts or detailed payroll deductions
- weather conditions at the port
- future HR policies not covered in the documents
- salary structure (not covered by the provided documents)
- payroll deductions (not covered by the provided documents)

## Required capabilities
- (none)

## Unsupported requirements (flagged by the groundability guard)
- salary structure
- payroll deductions

## Knowledge sources
- attendance_and_working_hours.pdf
- employee_handbook.pdf
- holiday_calendar_2026.pdf
- leave_policy.pdf

## Clarifying questions
- Should the assistant provide answers based on the most recent version of the policies, even if they are not explicitly mentioned in the documents? _(why: Ensuring the assistant uses the latest policies as stated in the brief.)_ — **No answer; assumption:** Answer only for the audience named in the brief
- How should the assistant handle questions that are not covered by the provided documents? _(why: Ensuring the assistant does not guess when the policies do not cover something.)_ — **No answer; assumption:** Answer only for the audience named in the brief

## Groundability
| Topic | Status | Evidence / note |
|---|---|---|
| leave entitlements and application process | supported | attendance_and_working_hours.pdf#8: "Leave entitlements and the leave application process are described in the Leave Policy (H…"; employee_handbook.pdf#8: "Confirmed employees receive 18 days of annual leave, 10 days of casual leave and 12 days …"; leave_policy.pdf#7: "All leave must be applied for through the HRMS portal. Planned annual leave must be appli…" |
| attendance and working hours | supported | attendance_and_working_hours.pdf#1: "The standard working week is Monday to Friday. Office hours are 09:30 to 18:00, including…"; attendance_and_working_hours.pdf#2: "Attendance is recorded with the biometric system at the main entrance. Employees must rec…"; attendance_and_working_hours.pdf#7: "Absence without approval is treated as leave without pay. Unauthorised absence for 3 or m…" |
| work from home policy | supported | attendance_and_working_hours.pdf#4: "Employees who have completed probation may work from home for up to 2 days per week, with…"; leave_policy.pdf#9: "Questions about this policy should be sent to hr.mumbai@harbourline.example." |
| 2026 holiday calendar | supported | holiday_calendar_2026.pdf#1: "- 26 January 2026 (Monday): Republic Day - 4 March 2026 (Wednesday): Holi - 3 April 2026 …"; holiday_calendar_2026.pdf#3: "When a fixed public holiday falls on a Saturday or Sunday, no substitute holiday is given."; leave_policy.pdf#8: "Public holidays are published each year in the holiday calendar. A public holiday falling…" |
| workplace conduct rules (gifts, dress code, harassment comp… | supported | employee_handbook.pdf#4: "Employees may accept gifts from business partners worth up to INR 2,000 per occasion. Gif…"; employee_handbook.pdf#2: "Harbourline has zero tolerance for sexual harassment. Complaints can be made to the Inter…"; employee_handbook.pdf#3: "Business casual is the standard dress code from Monday to Thursday. Smart casual is allow…" |
| salary structure | unsupported | The excerpts do not contain any information related to the salary structure. They cover topics such as working hours, leave policies, probation perio… |
| payroll deductions | unsupported | The excerpts do not contain any information related to payroll deductions. They cover topics such as probation periods, annual leave, attendance, wor… |

**Contradictions between documents:**
- leave entitlements and application process: employee_handbook.pdf#8 "Confirmed employees receive 18 days of annual leave, 10 days of casual leave and 12 days of sick le…" vs leave_policy.pdf#3 "Employees receive 8 days of casual leave per calendar year, credited on 1 January." — The number of casual leave days differs between the two documents.

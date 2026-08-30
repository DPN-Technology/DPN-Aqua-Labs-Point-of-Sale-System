# DPN Aqua Labs v2.11.1 - Store Operations

Publisher: DPN Technology

## Time & Attendance
- Employee clock in/out from the assigned terminal.
- Paid Break and Meal Break tracking with separate paid/unpaid calculations.
- Employee shift notes and punch-correction requests.
- Employee personal time history, schedule and request status.
- Sales Lead+ manager time review, correction approval/denial and team scheduling.
- PDF time-clock export.

## End of Day Control Center
End of Day is now a controlled business-day close rather than a manual summary.

A close is hard-blocked until all required controls pass:
- Every cash drawer is closed.
- Every closed drawer has expected cash, counted cash and a variance.
- Every completed cash sale belongs to a drawer included in the close.
- Every employee time entry is closed.
- Every break is ended.
- Every card sale has an APPROVED processor record and external transaction reference.
- The business date has not already been posted.

Operational items such as pending punch corrections, critical alerts, overdue maintenance and open special orders are shown as management warnings. A Sales Lead+ must explicitly acknowledge remaining warnings before posting.

Posting re-runs all readiness checks to prevent a drawer/shift race, writes an immutable drawer reconciliation snapshot, records the management audit event and automatically generates the final PDF closeout.

## Reports & Analytics
- Today, Yesterday, Last 7/30 Days, This/Last Month and custom ranges.
- Revenue, refunds, tax, gross profit and payment mix.
- Drawer reconciliation and tender variance.
- Product performance and employee sales.
- Workforce hours.
- Maintenance activity.
- End of Day integrity/history, including report-generation state.
- Full Store Operations PDF export.
- Selected final End of Day PDF re-export.

The final EOD PDF and Reports data use the same posted closeout records and immutable drawer snapshots so the reporting layer cannot silently disagree with the close process.

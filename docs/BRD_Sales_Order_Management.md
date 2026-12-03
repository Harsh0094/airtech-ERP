**AIRTECH ERP**

**SALES & ORDER MANAGEMENT SYSTEM**

**BUSINESS REQUIREMENTS DOCUMENT**

Version 1.0 \| Draft for Business Review & Approval

**132 Business Decisions Confirmed**

Enquiry → Follow-up → Quotation → PO/WO → SOR → Store Review → Order & Delivery

## BUSINESS REQUIREMENTS DOCUMENT (BRD)

**Version:**1.0 \| \*\*Status:\*\* Draft for Business Review & Approval \| \*\*Business decisions confirmed:\*\* 132

**Scope:**Sales Enquiry → Follow-up → Quotation → PO/WO → SOR → Store Review → Order & Delivery

# Document Control

  ----------------------------------------------------------------------------------
  **Field**                           **Value**
  ----------------------------------- ----------------------------------------------
  Document                            Airtech ERP --- Sales & Order Management BRD

  Version                             1.0

  Status                              Draft for Business Review & Approval

  Decisions                           132 business decisions confirmed

  Implementation                      Not authorized by this BRD
  ----------------------------------------------------------------------------------

This BRD consolidates confirmed business requirements for review, approval, UI/UX design, technical design, QA planning and later implementation.

**Labels:**CONFIRMED = accepted business requirement. CONFIGURABLE = Admin may configure rules. OPEN FOR TECHNICAL DESIGN = implementation details remain undecided and must not be inferred.

# 1. Executive Summary

The module manages the complete Sales and Order lifecycle from enquiry creation to order execution and delivery tracking. It centralizes Sales enquiries, ownership, follow-ups, meetings, quotations, customer confirmation, PO/WO registration, SOR review, Change Requests, Store/inventory progress, delivery, notifications, dashboards, reports, configuration and audit.

# 2. Business Objectives

-   Centralize Sales enquiries and activities.

-   Establish clear ownership and responsibility.

-   Improve follow-up discipline and reduce missed opportunities.

-   Give Sales Managers team visibility and workload management.

-   Maintain quotation versions and approval history.

-   Control Sales-to-Store handover.

-   Improve SOR rejection/customer follow-up visibility.

-   Preserve PO/WO, quotation, SOR, order and delivery history.

-   Improve order execution visibility and analytics.

-   Enforce role-based access and audit critical actions.

-   Reduce duplicates and support configurable rules.

# 3. Scope

## 3.1 In Scope

-   Enquiries, categories, customer/contact/site, assignment, queue, status, priority, timeline, Lost and Won.

-   Follow-ups, Meetings, Site Visits, scheduling, completion, rescheduling, cancellation and calendars.

-   Quotations: creation, pricing, approval, rejection/resubmission, issuance, response, revisions, comparison, PDF retention and expiry.

-   PO/WO registration, multiple documents, amendments, SOR creation/review/approval/rejection/resubmission.

-   Change Requests, clarification, commercial decisions, quotation revision and new SOR.

-   Store/order/inventory/delivery milestones and partial delivery/quantity tracking.

-   Notifications, dashboards, reports, exports, Admin settings, audit and attachment management.

## 3.2 Out of Scope Unless Separately Approved

-   Email notification integration; external customer portal; customer self-service acceptance; external messaging.

-   Payment gateway, accounting ledger, automated invoicing, automated procurement, external logistics integrations.

-   Automatic enquiry assignment, partial SOR approval, business approval based solely on SDE developer access.

# 4. Roles & Access Control

## 4.1 Sales Employee

-   Create enquiries; view enquiries created by them and assigned to them; access linked quotations/follow-ups.

-   Manage follow-ups, activities, Meetings, Site Visits, customer responses and quotations within permission.

-   Submit quotation approvals and respond to rejection; handle permitted Lost closure and SOR rejection follow-up.

-   Create/track Change Requests and clarification; view accessible order/SOR progress.

-   \*\*Cannot:\*\* self-assign, transfer enquiries, assign others, reopen Lost, or bypass Manager approvals.

## 4.2 Sales Manager

Team-wide Sales access. Can view team enquiries, quotations, follow-ups, activities, workload, pipeline, overdue work and Change Requests; assign/reassign; manage unassigned queue; reopen Lost and choose reopening assignment; review/approve/reject/request clarification for commercial Change Requests; access team reports.

### Manager workspace

-   \*\*My Work (default):\*\* own enquiries, follow-ups, quotations, tasks, Meetings, Site Visits and pending work.

-   \*\*Team Overview:\*\* team enquiries, workload, follow-ups, overdue, quotations, pipeline, Change Requests and SOR rejection follow-ups.

-   \*\*Assignments:\*\* unassigned queue, assignment/reassignment actions and workload visibility.

## 4.3 Admin

Complete Sales operational access; can view all Sales records/workflows, assign/reassign, reopen Lost, configure rules, reasons, categories, priorities, reminders, notifications, retention and approval rules; view audit logs and perform authorized operational corrections.

## 4.4 SDE --- Software Developer

SDE means Software Developer, not Sales Development Executive. Admin-like Sales access for development, debugging, testing, maintenance and troubleshooting is audited. SDE access does not automatically grant business approval authority.

## 4.5 Store Team

-   Review SOR; approve complete SOR or reject.

-   Record rejection category, mandatory remarks and affected items/fields.

-   Update order/inventory progress, delivery milestones and partial deliveries; attach supporting documents.

-   Partial SOR approval is prohibited; partial delivery tracking is allowed.

# 5. Sales Enquiry Management

## 5.1 Creation

Enquiry information supports enquiry number, customer, contact, site, category, description, assigned employee, creator, creation date, status, priority, follow-up, quotations, activity history, attachments and history. Exact fields/data types are technical-design items.

## 5.2 Ownership & Assignment

-   Sales cannot self-assign or transfer enquiries.

-   Admin and Sales Manager assign/reassign.

-   Unassigned enquiries remain in central queue; no automatic assignment.

-   Creator retains view access after reassignment.

-   Assigned employee owns future follow-up responsibility.

## 5.3 Notifications

-   New unassigned enquiry: notify Admin + Sales Manager; show queue count/badge.

-   Assignment: notify assigned employee in-app.

-   Reassignment: notify new assigned employee in-app.

-   Notification click opens linked enquiry.

-   Email notifications are not included currently.

## 5.4 Status & Priority

Status transitions are controlled and preserve previous/new status, actor, timestamp and reason where applicable. Exact status codes/transitions require technical validation. Priority supports manual and rule-based indicators, override with reason, score explanation and Admin configuration.

# 6. Follow-up Management

## 6.1 Completion

-   Manual completion requires outcome.

-   Remarks optional except workflow-specific mandatory cases.

-   System suggests next follow-up date based on outcome.

-   Employee accepts or modifies suggestion.

-   Next date required where follow-up applies.

-   History preserved.

Outcome-to-action mapping is system-supported and Admin-configurable; employee override is allowed where configured.

## 6.2 Overdue & Reminders

-   Highlight overdue on dashboard; notify assigned employee and Sales Manager.

-   Recurring reminders follow configuration and stop when completed.

-   Default frequency: every working day; default working days: Monday--Saturday.

-   Admin configures working days, frequency, rules and reminder time.

-   Support caps, pause and stop rules. Manager/Admin can pause, set pause period and reassign responsibility.

# 7. Lost Enquiry Management

## 7.1 Closure

Lost closure requires Lost reason and remarks. Admin-configurable reasons/rules determine direct closure versus approval-required closure. Reason categories and mandatory remarks are configurable.

## 7.2 Lost Tab & Filters

Columns: Enquiry No., Customer, Lost Reason, Lost Date, Assigned Employee, Quotation Amount, Last Activity, Lost Remarks.

Filters: Lost date range, reason, employee, customer and quotation amount range. Saved filters are not required.

## 7.3 History & Reopening

-   Lost records preserved; historical records read-only.

-   Each cycle preserves reason, remarks, date, Lost by, reopened date/by/reason.

-   Only Admin and Sales Manager may reopen; reason mandatory.

-   Reopening assignment: restore previous owner, assign new, or leave unassigned.

-   Notify assigned employee (if assigned) and Sales Manager.

-   Reopened enquiry starts Follow-up. Old follow-ups remain historical; new follow-up is required.

# 8. Meetings & Site Visits

-   Scheduled and unscheduled activities supported.

-   Start/end date-time and duration.

-   Status: Scheduled, Completed, Cancelled, Rescheduled; history retained.

-   Internal and customer participants.

-   Site Visit: address, contact, purpose, checklist, observations and attachments.

-   Reminder to organizer.

-   Rescheduling requires reason; original/new schedules, actor, time and history preserved.

-   Personal and team calendar with permission-based visibility.

-   Conflict warning with details; authorized override possible and auditable.

-   Completion captures outcome, remarks, next follow-up suggestion and attachments.

-   Cancellation requires reason; preserves history and notifies organizer/participants as configured.

# 9. Quotation Management

## 9.1 Ownership & Creation

Track quotation creator, enquiry owner and historical ownership. Permissions follow enquiry. Quotation supports customer, enquiry, category, items, description, quantity, rate, duration where applicable, tax, freight, security deposit, validity, terms, revision, approval and customer response.

## 9.2 Pricing

Auditable components: item quantity, rate, duration, subtotal, freight, tax, security deposit and total. Exact calculation/tax policy requires technical verification and business approval.

## 9.3 Approval

Admin-configurable rules may use amount, category, customer and other criteria. Track approver, delegated approver, decision, rejection, comments and history. Delegation is configurable and audited.

## 9.4 Rejection & Resubmission

Rejection reason and history required. Sales edits/resubmits according to configured rules. Commercial changes may create new revision; routine corrections may remain in draft.

## 9.5 Issuance, Expiry & Response

-   Track issued quotation, revision, PDF, issuance history, customer response and follow-up.

-   Automatic expiry, expiry date, dashboard alerts, pre-expiry reminders, Sales task and history.

-   Customer outcomes: Won, Lost, Negotiation, Revision Requested; track details/date/actor/history.

-   Customer revision request creates structured request, task and linked revision workflow.

## 9.6 Comparison & PDF

Compare items, quantities, rates, taxes, terms, totals and changed fields. Retain PDFs linked to quotation, revision/version, generated date and issued/sent history; previous PDFs must not be silently overwritten.

# 10. Won Enquiry Management

Won enquiries have a dedicated tab separate from active enquiries.

Dashboard fields: Enquiry No., Customer, PO/WO, Won Date, Quotation Amount, SOR No., SOR Status, Store/Order Status, Delivery Date and Last Update.

Timeline: PO/WO registration, SOR creation/review/approval/rejection, re-handover, Change Requests, quotation revisions, Store progress, inventory/order progress and delivery.

# 11. PO/WO Management

-   Multiple PO/WO documents supported and linked to customer, enquiry, relevant quotation and order/SOR.

-   Amendments preserve original document, amendment details, date, actor, history and impact against quotation/SOR.

-   Amendments must not silently overwrite history.

# 12. Sales Order Request (SOR)

-   SOR links enquiry, customer, PO/WO, applicable quotation revision and Sales employee.

-   Admin-configurable numbering: prefix, year and sequence.

-   Default to valid latest quotation revision; authorized alternate selection requires reason.

-   Store review queue displays priority, ageing, customer, Sales owner and rejection history.

-   Store approves full SOR only; partial approval prohibited.

-   Rejection requires category, mandatory remarks and affected items/fields.

-   Item corrections track before/after values, reason and correction history.

-   Correction after rejection creates new SOR; previous rejected SOR preserved.

-   New SOR links prior SOR, enquiry, PO/WO, quotation and Change Request as relevant; fresh review.

# 13. SOR Rejection & Customer Follow-up

Rejected SOR assigns Sales follow-up and notifies Sales Manager. Rejection reason is visible; history preserved.

-   \*\*Customer proceeds:\*\* create new SOR; preserve rejected SOR; link relevant PO/WO and quotation; fresh Store review.

-   \*\*Customer needs changes:\*\* create structured Change Request; optional attachments; determine operational/commercial handling.

-   \*\*Customer cancels:\*\* direct Lost closure; Lost reason and remarks mandatory; rejected SOR history preserved.

Routine operational changes are Sales-handled; quotation revision may not be required. Commercial changes require Manager decision. Admin defines commercial categories/rules; system may detect category and Manager may reclassify with reason.

# 14. Change Request Management

## 14.1 Creation & Status

Request number, enquiry, previous rejected SOR, customer, Sales owner, category, details, optional attachments, status, submission/clarification/approval history. Multiple related changes may be grouped. Approval status and execution/completion status are tracked separately; exact labels are technical design.

## 14.2 Manager Decision

-   \*\*Approve:\*\* record decision and continue workflow.

-   \*\*Reject:\*\* reason required; history preserved.

-   \*\*Clarification:\*\* structured clarification, notify Sales, Sales response/resubmission, preserve full history.

## 14.3 Commercial Change

1.  Manager approves commercial Change Request.

2.  System automatically creates draft quotation revision from existing quotation.

3.  Sales reviews and edits.

4.  Revised quotation follows normal quotation approval.

5.  New SOR follows applicable workflow.

## 14.4 Visibility & Notifications

-   Submission notifies Manager in-app and shows pending count/badge.

-   No automatic Change Request reminder/escalation selected.

-   Visible to assigned Sales, Manager, Admin and SDE for developer access; SDE has no implied approval authority.

-   Dashboard widget, dedicated tab, status counts, action-required highlights and enquiry timeline.

## 14.5 Resubmission & Validity

Resubmit same Change Request with version/history; rejected decision preserved. Approval validity configurable and expiry may trigger re-review.

# 15. Order, Inventory & Delivery

## 15.1 Post-SOR Approval

Track order/inventory progress, milestones, Store updates, Sales visibility and delivery. Standard lifecycle with Admin-configurable milestone labels where allowed; exact status model is technical design.

## 15.2 Delivery

Multiple delivery records; delivery dates; item-level delivered and remaining quantities; partial deliveries; remarks; attachments; delivery history. Display ordered, delivered and remaining quantities as applicable. Preserve history.

# 16. Notifications

-   Inbox, read/unread, category filters and linked navigation.

-   Admin controls mandatory notification categories; users control optional categories.

-   Store milestone notification matrix targets assigned Sales and Manager as configured.

-   Configurable notification retention and quiet hours.

-   Failure retry, logging and Admin operational visibility.

# 17. Dashboards

-   \*\*Sales Employee:\*\* My enquiries, follow-ups, overdue, Meetings, Site Visits, quotations, Change Requests, SOR rejection follow-ups, order progress, priority work.

-   \*\*Manager --- My Work:\*\* own work; default tab.

-   \*\*Manager --- Team Overview:\*\* team enquiries, workload, follow-ups, overdue, quotations, pipeline, Change Requests, SOR rejection follow-ups.

-   \*\*Manager --- Assignments:\*\* unassigned queue, assignment/reassignment, workload.

-   \*\*Admin:\*\* Sales oversight, queue, workload, overdue, quotations, CRs, Lost/Won, SOR, Store, delivery, configuration visibility.

-   \*\*Priority Dashboard:\*\* follow-ups, overdue, enquiries, quotations, Change Requests, SOR rejection follow-up.

-   \*\*Workload:\*\* enquiries, follow-ups, quotations, overdue, Change Requests.

Filters: date, employee, customer, status, category, priority and amount.

# 18. Reports & Analytics

-   Sales: funnel, conversion, ageing, workload, follow-ups, quotations, Lost reasons.

-   Manager: team performance, funnel, overdue, employee comparison, pipeline.

-   Lost: reasons, trends, employee, customer, category, amount.

-   Excel/PDF exports; permission-aware and filter-aware; export audited.

-   Date presets and custom ranges.

-   Ownership filters: current owner, creator and historical owner.

-   Critical operational widgets real-time; heavy analytics may be cached/refreshed.

# 19. Admin Configuration & Governance

  --------------------------------------------------------------------------------------------------------------
  **Area**                            **Settings**
  ----------------------------------- --------------------------------------------------------------------------
  Follow-up                           Working days, frequency, rules, reminder time, caps, pause/stop

  Lost                                Categories, reasons, mandatory remarks, direct/approval closure rules

  Enquiry                             Category management

  Priority                            Manual/rule-based, override, reason, score explanation

  Notifications                       Mandatory/optional, targeting, milestone matrix, quiet hours, retention

  Approvals                           Quotation rules, routing, delegation, CR rules, critical config approval

  SOR                                 Prefix, year, sequence

  Lifecycle                           Milestones/labels where permitted, retention
  --------------------------------------------------------------------------------------------------------------

Configuration changes preserve actor, timestamp, old/new values and effective date. Impact preview and approval may apply. Critical changes may require approval under configurable policy.

# 20. Employee Deactivation, Duplicates & Corrections

-   Employee deactivation shows assigned work and requires reassignment or explicit unassigned handling.

-   Customer/contact duplicates trigger warning and review; authorized merge preserves business history.

-   Critical historical correction uses controlled workflow, authorization, audit, old/new values, actor and timestamp; ordinary fields follow normal permissions.

# 21. Attachments & Workflow Reliability

-   Permission-controlled attachments, validation, version/history, retention and orphan cleanup across enquiries, quotations, Meetings, Site Visits, Change Requests, PO/WO, SOR and delivery.

-   Workflow operations atomic where possible; avoid partial state.

-   Failure logging, safe retry and recovery without duplicates.

-   UI double-submit prevention and server idempotency/duplicate protection.

# 22. Time/Date & Audit

UTC is canonical storage; configured business/user timezone is used for display. Applies to follow-ups, Meetings, Site Visits, reminders, delivery and audit timestamps.

Critical audit records preserve entity, ID, action, actor, timestamp, previous/new values, reason, related workflow and context where applicable.

Audit coverage: enquiry creation/assignment/reassignment/status; Lost closure/reopening; follow-up completion; Meeting/Site Visit schedule/reschedule/cancellation; quotation create/edit/approve/reject/revision/issuance/customer response; PO/WO registration/amendment; SOR create/approve/reject; Change Request create/decision/clarification/resubmission; Store progress; delivery updates; configuration; correction; exports; access-sensitive actions.

# 23. Business Rules Summary

  -------------------------------------------------------------------------------------------
  **ID**                              **Rule**
  ----------------------------------- -------------------------------------------------------
  BR-001                              Sales employees cannot self-assign

  BR-002                              Sales employees cannot transfer enquiries

  BR-003                              Admin/Manager can assign/reassign

  BR-004                              Unassigned enquiries remain in central queue

  BR-005                              Creator retains access after reassignment

  BR-006                              Assigned employee owns future follow-ups

  BR-007                              No automatic assignment

  BR-008                              Follow-up completion requires outcome

  BR-009                              Next date required where applicable

  BR-010                              Overdue reminders stop on completion

  BR-011                              Default working days Monday--Saturday

  BR-012                              Lost closure requires reason and remarks

  BR-013                              Lost closure rules configurable

  BR-014                              Only Admin/Manager reopen Lost

  BR-015                              Reopening requires reason

  BR-016                              Reopened enquiry starts Follow-up

  BR-017                              Lost cycles preserved

  BR-018                              Meetings/Site Visits support scheduling

  BR-019                              Rescheduling requires reason

  BR-020                              Original schedule preserved

  BR-021                              Quotation approval configurable

  BR-022                              Quotation rejection reason required

  BR-023                              Quotation revision history preserved

  BR-024                              Customer response history preserved

  BR-025                              Quotation expiry automatic

  BR-026                              Multiple PO/WO supported

  BR-027                              PO/WO amendment history preserved

  BR-028                              Partial SOR approval prohibited

  BR-029                              SOR rejection details required

  BR-030                              SOR rejection history preserved

  BR-031                              Customer proceeds → new SOR

  BR-032                              Customer changes → Change Request

  BR-033                              Commercial changes → Manager decision

  BR-034                              Manager approve/reject/clarify

  BR-035                              Approved commercial change → draft quotation revision

  BR-036                              Revised quotation follows normal approval

  BR-037                              Customer cancels → Lost

  BR-038                              CR approval and execution statuses separate

  BR-039                              Store full SOR approval only

  BR-040                              Partial deliveries supported

  BR-041                              Critical changes audited

  BR-042                              Duplicate submissions protected

  BR-043                              Failure safely recoverable

  BR-044                              Historical records preserved

  BR-045                              Configurable business rules audited
  -------------------------------------------------------------------------------------------

# 24. End-to-End Workflows

**A --- New Enquiry:**Created → Unassigned Queue → Admin/Manager Assignment → Notification → Sales Follow-up → Meeting/Site Visit/Quotation → Won or Lost.

**B --- Follow-up:**Scheduled → Reminder → Contact → Outcome → Suggested Next Follow-up → Accept/Modify → Next Follow-up or Closure.

**C --- Quotation:**Draft → Approval → Rejection/Approval → Resubmission where required → Issued → Customer Response → Negotiation/Revision/Won/Lost.

**D --- Won & SOR:**Quotation Won → PO/WO Registration → SOR Creation → Store Review → Approval or Rejection.

**E --- SOR Rejection:**Rejected → Sales Follow-up → Customer Outcome. Proceeds → New SOR/fresh review. Changes → Change Request → Operational Sales handling or Commercial Manager decision → Draft quotation revision → Normal approval → New SOR. Cancels → Lost closure with reason/remarks.

**F --- Delivery:**SOR Approved → Order/Inventory Progress → Store Updates → Delivery Milestones → Partial Deliveries → Final Delivery Completion.

# 25. Acceptance Criteria

## Sales

-   Permission-based enquiry visibility.

-   Assignment/reassignment and queue work.

-   Ownership history preserved.

-   Follow-up outcome enforced.

-   Notifications/reminders follow configuration.

-   Lost closure/reopening follows rules.

## Meetings & Site Visits

-   Scheduling and conflict warnings work.

-   Reschedule/cancellation history preserved.

-   Calendar permissions enforced.

-   Completion captures required information.

## Quotations

-   Calculations validated.

-   Approval/rejection/resubmission works.

-   Revision history and customer response preserved.

-   Expiry/reminders work.

-   PDF history and comparison work.

## Order Management

-   Multiple PO/WO and amendments tracked.

-   SOR creation/review works.

-   Partial SOR approval blocked.

-   Rejection details captured.

-   New SOR preserves old.

-   Change Request workflow works.

-   Store progress visible.

-   Partial deliveries tracked.

## Notifications, Reports & Audit

-   Notification inbox, filters, navigation and retry visibility work.

-   Reports permission-aware; filters and Excel/PDF exports work.

-   Ownership history reportable; analytics refresh appropriate.

-   Critical actions audited; actors/timestamps/old-new values recorded; exports audited.

# 26. Open for Technical Design

6.  Database schema and relationships.

7.  Exact status codes/enumerations.

8.  API contracts.

9.  Approval rule engine.

10. Notification delivery/retry architecture.

11. Scheduler architecture.

12. Calendar UI/implementation.

13. Timezone configuration model.

14. Audit schema.

15. Attachment storage.

16. Idempotency implementation.

17. Transaction/recovery strategy.

18. Analytics caching.

19. Export implementation.

20. Migration strategy.

21. SOR numbering implementation.

22. Quotation numbering/revision numbering.

23. Delivery/inventory status model.

24. UI/UX layouts and navigation.

25. Performance/scalability targets.

26. Technical security controls.

27. Testing strategy and coverage.

28. Deployment and rollback strategy.

# 27. Approval

This BRD consolidates 132 confirmed business decisions. Approval confirms business workflows, roles/permissions, rules, notifications, dashboards, reports, configurable behavior and history/audit requirements. Technical details remain subject to technical design review.

  ----------------------------------------------------------------------------
  **Approver Role**      **Name**          **Approval**      **Date**
  ---------------------- ----------------- ----------------- -----------------
  Business Owner                           Pending           

  Sales Representative                     Pending           

  Sales Manager                            Pending           

  Admin                                    Pending           

  Technical Reviewer                       Pending           
  ----------------------------------------------------------------------------

END OF DOCUMENT --- Airtech ERP Sales & Order Management BRD --- Version 1.0 --- Draft for Review
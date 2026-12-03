**AIRTECH ERP**

**SALES & ORDER MANAGEMENT SYSTEM**

**PRODUCT REQUIREMENTS DOCUMENT**

Version 1.0 \| Draft for Review

Source baseline: Airtech ERP Sales & Order Management BRD v1.0\
132 business decisions confirmed in the source BRD\
Product scope: Enquiry → Follow-up → Quotation → PO/WO → SOR → Store Review → Order & Delivery

# Document Control

  ------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Field**                           **Value**
  ----------------------------------- ------------------------------------------------------------------------------------------------------------------------
  Document                            Airtech ERP --- Sales & Order Management PRD

  Version                             1.0

  Status                              Draft for Review

  Source                              Airtech ERP Sales & Order Management BRD v1.0 (uploaded baseline)

  Scope baseline                      All product requirements are derived from the source BRD; unresolved implementation details are identified as pending.

  Implementation authorization        Not granted by this PRD
  ------------------------------------------------------------------------------------------------------------------------------------------------------------

# How to Read This PRD

-   BRD-CONFIRMED: product behavior directly grounded in the source BRD.

-   CONFIGURABLE: behavior the BRD states Admin may configure.

-   PENDING DESIGN: product or technical detail not defined in the BRD; must not be guessed.

-   This PRD translates the business requirements into product capabilities, workflows, and acceptance criteria. It does not authorize development.

# 1. Product Overview

Airtech ERP Sales & Order Management provides a unified workspace for Sales and Store roles to manage the lifecycle from customer enquiry through quotation, PO/WO registration, Sales Order Request (SOR), Store review, order/inventory progress, milestones, and delivery tracking. It preserves ownership, history, approvals, and audit evidence across the lifecycle.

# 2. Product Goals

-   Centralize Sales enquiries and activities.

-   Establish clear ownership and responsibility.

-   Improve follow-up discipline and reduce missed opportunities.

-   Give Sales Managers team visibility and workload management.

-   Maintain quotation versions and approval history.

-   Control Sales-to-Store handover.

-   Improve SOR rejection and customer follow-up visibility.

-   Preserve PO/WO, quotation, SOR, order, and delivery history.

-   Improve order execution visibility and analytics.

-   Enforce role-based access and audit critical actions.

-   Reduce duplicate records and support configurable rules.

# 3. Scope & Boundaries

## 3.1 In Scope

-   Enquiries, categories, customer/contact/site, assignment, queue, status, priority, timeline, Lost and Won.

-   Follow-ups, Meetings, Site Visits, scheduling, completion, rescheduling, cancellation, and calendars.

-   Quotation creation, pricing, approval, rejection/resubmission, issuance, customer response, revisions, comparison, PDF retention, and expiry.

-   PO/WO registration, multiple documents, amendments, SOR creation/review/approval/rejection/resubmission.

-   Change Requests, clarification, commercial decisions, quotation revision, and new SOR.

-   Store/order/inventory/delivery milestones and partial delivery/quantity tracking.

-   Notifications, dashboards, reports, exports, Admin settings, audit, and attachment management.

## 3.2 Out of Scope Unless Separately Approved

-   Email notification integration; external customer portal; customer self-service acceptance; external messaging.

-   Payment gateway, accounting ledger, automated invoicing, automated procurement, and external logistics integrations.

-   Automatic enquiry assignment.

-   Partial SOR approval.

-   Business approval based solely on SDE developer access.

## 3.3 Product Boundary

The PRD covers the complete lifecycle represented in the BRD, including Store review and delivery tracking. It does not add business processes beyond the source baseline. Exact implementation status models, data schemas, APIs, layouts, and integrations remain pending design.

# 4. Personas, Roles & Permissions

  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Role**                     **Product capabilities**                                                                                                                                                                                           **Restrictions / notes**
  ---------------------------- ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ --------------------------------------------------------------------------------------------------
  Sales Employee               Create enquiries; access own-created and assigned enquiries; manage permitted follow-ups, activities, meetings/site visits, quotations, customer responses, Change Requests; view accessible order/SOR progress.   Cannot self-assign, transfer enquiries, assign others, reopen Lost, or bypass Manager approvals.

  Sales Manager                Team-wide Sales visibility; assign/reassign; manage unassigned queue; reopen Lost; choose reopening assignment; commercial CR decisions; team reporting.                                                           Business approval authority follows configured workflows, not assumed from role.

  Admin                        Complete Sales operational access; assign/reassign; reopen Lost; configure rules/reasons/categories/priorities/reminders/notifications/retention/approval rules; audit and authorized corrections.                 Critical configuration may require approval under configured policy.

  SDE --- Software Developer   Admin-like Sales access for development, debugging, testing, maintenance, and troubleshooting; access is audited.                                                                                                  SDE access does not automatically grant business approval authority.

  Store Team                   Review SOR; approve complete SOR or reject; record rejection details; update order/inventory progress, delivery milestones, partial deliveries, and attachments.                                                   Partial SOR approval prohibited; partial delivery allowed.
  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## 4.1 Visibility Rules

Manager My Work (default) must include the Manager's own enquiries, follow-ups, quotations, tasks, Meetings, Site Visits, and pending work. Manager Team Overview includes team enquiries, workload, follow-ups, overdue items, quotations, pipeline, Change Requests, and SOR rejection follow-ups. The Assignments workspace covers the unassigned queue, assignment/reassignment, and workload.

-   Sales employee sees enquiries created by them and assigned to them.

-   Creator retains view access after reassignment.

-   Assigned employee owns future follow-up responsibility.

-   Manager has team-wide Sales access; Admin has full Sales operational access.

-   SDE access is audited and must not be treated as business approval.

-   Calendar visibility is permission-based; Manager/Admin can access team details, while others see busy/free unless participant or authorized.

# 5. Product Navigation & Workspaces

The exact navigation layout and screen design are pending UI/UX design. The PRD requires role-appropriate workspaces and the following product areas:

-   Sales Enquiries / My Work

-   Team Overview and Assignments (Manager)

-   Follow-ups and Activities

-   Meetings & Site Visits / Calendar

-   Quotations

-   Lost and Won

-   PO/WO

-   SOR / Store Review Queue

-   Change Requests

-   Order, Inventory & Delivery progress

-   Notifications

-   Dashboards

-   Reports & Analytics

-   Admin Configuration

-   Audit / History

# 6. Enquiry Management

## 6.1 Enquiry Creation

The product must support an enquiry record with enquiry number, customer, contact, site, category, description, assigned employee, creator, creation date, status, priority, follow-up, quotations, activity history, attachments, and history. Exact fields and data types are pending design.

## 6.2 Ownership & Assignment

-   Sales employees cannot self-assign or transfer enquiries.

-   Admin and Sales Manager can assign/reassign.

-   Unassigned enquiries remain in a central queue; no automatic assignment.

-   Creator retains view access after reassignment.

-   Assigned employee owns future follow-up responsibility.

## 6.3 Notifications

-   New unassigned enquiry notifies Admin and Sales Manager in-app and updates queue badge/count.

-   Assignment notifies the assigned employee in-app.

-   Reassignment notifies the new assigned employee in-app.

-   Notification navigation opens the linked enquiry.

-   Email notifications are excluded from current scope.

## 6.4 Status & Priority

Status transitions must be controlled and preserve previous/new status, actor, timestamp, and applicable reason. Exact status codes and transitions are pending design. Priority supports manual and rule-based indicators, override with reason, score explanation, and Admin configuration.

# 7. Follow-up Management

-   Manual completion requires an outcome.

-   Remarks are optional except where workflow rules make them mandatory.

-   System suggests the next follow-up date based on outcome; employee accepts or modifies it.

-   Next date is required where follow-up applies.

-   Follow-up history is preserved.

-   Outcome-to-action mapping is system-supported and Admin-configurable; employee override is permitted where configured.

-   Overdue follow-ups are highlighted and notify assigned employee and Sales Manager.

-   Recurring reminders follow configuration and stop when completed.

-   Default reminder frequency is every working day; default working days Monday--Saturday.

-   Admin configures working days, frequency, rules, reminder time, caps, pause and stop rules.

-   Manager/Admin can pause reminders, set pause period, and reassign responsibility.

# 8. Lost Enquiry Management

Each Lost/reopen cycle must explicitly preserve Lost reason, remarks, date, Lost-by actor, reopened date, reopened-by actor, and reopening reason. Historical Lost records are read-only. Saved filters are not required.

-   Lost closure requires Lost reason and remarks.

-   Admin-configurable reasons/rules determine direct closure versus approval-required closure.

-   Lost reasons/categories and mandatory remarks are configurable.

-   Lost tab includes Enquiry No., Customer, Lost Reason, Lost Date, Assigned Employee, Quotation Amount, Last Activity, and Lost Remarks.

-   Filters include Lost date range, reason, employee, customer, and quotation amount range.

-   Lost records and historical cycles are preserved; historical records are read-only.

-   Only Admin and Sales Manager may reopen Lost; reason is mandatory.

-   Reopening assignment choice: restore previous owner, assign new, or leave unassigned.

-   Reopened enquiry starts Follow-up; old follow-ups remain historical and a new follow-up is required.

-   Reopening notifies assigned employee (if assigned) and Sales Manager.

# 9. Meetings & Site Visits

-   Scheduled and unscheduled activities are supported.

-   Capture start/end date-time and duration.

-   Status supports Scheduled, Completed, Cancelled, Rescheduled; history retained.

-   Internal and customer participants supported.

-   Site Visit supports address, contact, purpose, checklist, observations, and attachments.

-   Reminder sent to organizer.

-   Rescheduling requires reason; original/new schedules, actor, time, and history preserved.

-   Personal and team calendars with permission-based visibility.

-   Conflict warning includes details; authorized override is possible and auditable.

-   Completion captures outcome, remarks, next-follow-up suggestion, and attachments.

-   Cancellation requires reason, preserves history, and notifies organizer/participants as configured.

# 10. Quotation Management

## 10.1 Ownership & Creation

Track quotation creator, enquiry owner, and historical ownership. Permissions follow enquiry. Quotation supports customer, enquiry, category, items, description, quantity, rate, duration where applicable, tax, freight, security deposit, validity, terms, revision, approval, and customer response.

## 10.2 Pricing

Pricing components must be auditable: item quantity, rate, duration, subtotal, freight, tax, security deposit, and total. Exact calculation and tax policy require technical verification and business approval.

## 10.3 Approval

-   Admin-configurable approval rules may use amount, category, customer, and other criteria.

-   Track approver, delegated approver, decision, rejection, comments, and history.

-   Delegation is configurable and audited.

## 10.4 Rejection & Resubmission

-   Rejection reason and history are required.

-   Sales edits and resubmits according to configured rules.

-   Commercial changes may create a new revision; routine corrections may remain in draft.

## 10.5 Issuance, Expiry & Customer Response

-   Track issued quotation, revision, PDF, issuance history, customer response, and follow-up.

-   Automatic expiry, expiry date, dashboard alerts, pre-expiry reminders, Sales task, and history.

-   Customer outcomes: Won, Lost, Negotiation, Revision Requested; track details, date, actor, and history.

-   Customer revision request creates structured request, task, and linked revision workflow.

## 10.6 Comparison & PDF

-   Compare items, quantities, rates, taxes, terms, totals, and changed fields.

-   Retain PDFs linked to quotation, revision/version, generated date, and issued/sent history.

-   Previous PDFs must not be silently overwritten.

# 11. Won Enquiry Management

-   Won enquiries have a dedicated tab separate from active enquiries.

-   Dashboard fields: Enquiry No., Customer, PO/WO, Won Date, Quotation Amount, SOR No., SOR Status, Store/Order Status, Delivery Date, and Last Update.

-   Timeline covers PO/WO registration, SOR creation/review/approval/rejection, re-handover, Change Requests, quotation revisions, Store progress, inventory/order progress, and delivery.

# 12. PO/WO Management

-   Support multiple PO/WO documents linked to customer, enquiry, relevant quotation, and order/SOR.

-   Amendments preserve original document, amendment details, date, actor, history, and impact against quotation/SOR.

-   Amendments must not silently overwrite history.

# 13. Sales Order Request (SOR)

-   SOR links enquiry, customer, PO/WO, applicable quotation revision, and Sales employee.

-   Admin-configurable numbering supports prefix, year, and sequence.

-   Default to valid latest quotation revision; authorized alternate selection requires reason.

-   Store review queue displays priority, ageing, customer, Sales owner, and rejection history.

-   Store approves full SOR only; partial approval is prohibited.

-   Rejection requires category, mandatory remarks, and affected items/fields.

-   Item corrections track before/after values, reason, and correction history.

-   Correction after rejection creates a new SOR; previous rejected SOR is preserved.

-   New SOR links prior SOR, enquiry, PO/WO, quotation, and Change Request as relevant; fresh review is required.

# 14. SOR Rejection & Customer Follow-up

-   Rejected SOR assigns Sales follow-up and notifies Sales Manager; rejection reason is visible and history preserved.

-   Customer proceeds: create new SOR, preserve rejected SOR, link relevant PO/WO and quotation, and require fresh Store review.

-   Customer needs changes: create structured Change Request with optional attachments; determine operational/commercial handling.

-   Customer cancels: direct Lost closure; Lost reason and remarks mandatory; rejected SOR history preserved.

-   Routine operational changes are Sales-handled; quotation revision may not be required.

-   Commercial changes require Manager decision.

-   Admin defines commercial categories/rules; system may detect category and Manager may reclassify with reason.

# 15. Change Request Management

## 15.1 Creation & Tracking

Change Request includes request number, enquiry, previous rejected SOR, customer, Sales owner, category, details, optional attachments, status, submission/clarification/approval history. Multiple related changes may be grouped. Approval status and execution/completion status are tracked separately; exact labels remain pending design.

## 15.2 Manager Decision

-   Approve: record decision and continue workflow.

-   Reject: reason required; history preserved.

-   Clarification: structured clarification, notify Sales, Sales response/resubmission, preserve full history.

## 15.3 Commercial Change

1.  Manager approves commercial Change Request.

2.  System automatically creates draft quotation revision from existing quotation.

3.  Sales reviews and edits.

4.  Revised quotation follows normal quotation approval.

5.  New SOR follows applicable workflow.

## 15.4 Visibility & Notifications

The BRD does not select automatic Change Request reminders or escalation; the PRD must not add them by default.

-   Submission notifies Manager in-app and shows pending count/badge.

-   Visible to assigned Sales, Manager, Admin, and SDE for developer access; SDE has no implied approval authority.

-   Dashboard widget, dedicated tab, status counts, action-required highlights, and enquiry timeline.

## 15.5 Resubmission & Validity

-   Resubmit the same Change Request with version/history; rejected decision preserved.

-   Approval validity is configurable; expiry may trigger re-review.

# 16. Order, Inventory & Delivery

## 16.1 Post-SOR Approval

Track order/inventory progress, milestones, Store updates, Sales visibility, and delivery. Standard lifecycle with Admin-configurable milestone labels where permitted; exact status model remains pending design.

## 16.2 Delivery

-   Support multiple delivery records and delivery dates.

-   Track item-level delivered and remaining quantities.

-   Support partial deliveries.

-   Capture remarks, attachments, and delivery history.

-   Display ordered, delivered, and remaining quantities as applicable.

-   Preserve delivery history.

# 17. Notifications

-   Notification inbox with read/unread state, category filters, and linked navigation.

-   Admin controls mandatory notification categories; users control optional categories.

-   Store milestone notification matrix targets assigned Sales and Manager as configured.

-   Configurable notification retention and quiet hours.

-   Failure retry, logging, and Admin operational visibility.

# 18. Dashboards & Workspaces

  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Workspace**                       **Required dashboard content**
  ----------------------------------- -------------------------------------------------------------------------------------------------------------------------------------------------
  Sales Employee                      My enquiries, follow-ups, overdue, Meetings, Site Visits, quotations, Change Requests, SOR rejection follow-ups, order progress, priority work.

  Manager --- My Work                 Own work; default tab.

  Manager --- Team Overview           Team enquiries, workload, follow-ups, overdue, quotations, pipeline, Change Requests, SOR rejection follow-ups.

  Manager --- Assignments             Unassigned queue, assignment/reassignment, workload.

  Admin                               Sales oversight, queue, workload, overdue, quotations, CRs, Lost/Won, SOR, Store, delivery, configuration visibility.

  Priority Dashboard                  Follow-ups, overdue, enquiries, quotations, Change Requests, SOR rejection follow-up.

  Workload                            Enquiries, follow-ups, quotations, overdue, Change Requests.
  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

Dashboard filters: date, employee, customer, status, category, priority, and amount.

# 19. Reports & Analytics

-   Sales reports: funnel, conversion, ageing, workload, follow-ups, quotations, Lost reasons.

-   Manager reports: team performance, funnel, overdue, employee comparison, pipeline.

-   Lost reports: reasons, trends, employee, customer, category, amount.

-   Excel/PDF exports must be permission-aware and filter-aware; export actions audited.

-   Date presets and custom ranges supported.

-   Ownership filters: current owner, creator, and historical owner.

-   Critical operational widgets real-time; heavy analytics may be cached/refreshed.

# 20. Admin Configuration & Governance

  ----------------------------------------------------------------------------------------------------------------------
  **Configuration area**              **Admin configuration required**
  ----------------------------------- ----------------------------------------------------------------------------------
  Follow-up                           Working days, frequency, rules, reminder time, caps, pause/stop.

  Lost                                Categories, reasons, mandatory remarks, direct/approval closure rules.

  Enquiry                             Category management.

  Priority                            Manual/rule-based, override, reason, score explanation.

  Notifications                       Mandatory/optional, targeting, milestone matrix, quiet hours, retention.

  Approvals                           Quotation rules, routing, delegation, CR rules, critical configuration approval.

  SOR                                 Prefix, year, sequence.

  Lifecycle                           Milestones/labels where permitted, retention.
  ----------------------------------------------------------------------------------------------------------------------

Configuration changes preserve actor, timestamp, old/new values, and effective date. Impact preview and approval may apply. Critical changes may require approval under configurable policy.

# 21. Employee Deactivation, Duplicates & Corrections

-   Employee deactivation displays assigned work and requires reassignment or explicit unassigned handling.

-   Customer/contact duplicates trigger warning and review; authorized merge preserves business history.

-   Critical historical correction uses controlled workflow, authorization, audit, old/new values, actor, and timestamp.

-   Ordinary fields follow normal permissions.

# 22. Attachments & Workflow Reliability

-   Permission-controlled attachments, validation, version/history, retention, and orphan cleanup across enquiries, quotations, Meetings, Site Visits, Change Requests, PO/WO, SOR, and delivery.

-   Workflow operations atomic where possible; avoid partial state.

-   Failure logging, safe retry, and recovery without duplicates.

-   UI double-submit prevention and server idempotency/duplicate protection.

# 23. Time, Date & Audit

-   UTC is canonical storage; configured business/user timezone is used for display.

-   Applies to follow-ups, Meetings, Site Visits, reminders, delivery, and audit timestamps.

-   Critical audit records preserve entity, ID, action, actor, timestamp, previous/new values, reason, related workflow, and context where applicable.

Audit coverage includes enquiry creation/assignment/reassignment/status; Lost closure/reopening; follow-up completion; Meeting/Site Visit schedule/reschedule/cancellation; quotation create/edit/approve/reject/revision/issuance/customer response; PO/WO registration/amendment; SOR create/approve/reject; Change Request create/decision/clarification/resubmission; Store progress; delivery updates; configuration; correction; exports; and access-sensitive actions.

# 24. End-to-End Product Workflows

  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Workflow**                        **Product flow**
  ----------------------------------- --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  A --- New Enquiry                   Created → Unassigned Queue → Admin/Manager Assignment → Notification → Sales Follow-up → Meeting/Site Visit/Quotation → Won or Lost.

  B --- Follow-up                     Scheduled → Reminder → Contact → Outcome → Suggested Next Follow-up → Accept/Modify → Next Follow-up or Closure.

  C --- Quotation                     Draft → Approval → Rejection/Approval → Resubmission where required → Issued → Customer Response → Negotiation/Revision/Won/Lost.

  D --- Won & SOR                     Quotation Won → PO/WO Registration → SOR Creation → Store Review → Approval or Rejection.

  E --- SOR Rejection                 Rejected → Sales Follow-up → Customer Outcome. Proceeds → New SOR/fresh review. Changes → Change Request → Operational Sales handling or Commercial Manager decision → Draft quotation revision → Normal approval → New SOR. Cancels → Lost closure with reason/remarks.

  F --- Delivery                      SOR Approved → Order/Inventory Progress → Store Updates → Delivery Milestones → Partial Deliveries → Final Delivery Completion.
  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

# 25. Product Acceptance Criteria

## 25.1 Sales

-   Permission-based enquiry visibility.

-   Assignment/reassignment and queue work.

-   Ownership history preserved.

-   Follow-up outcome enforced.

-   Notifications/reminders follow configuration.

-   Lost closure/reopening follows rules.

## 25.2 Meetings & Site Visits

-   Scheduling and conflict warnings work.

-   Reschedule/cancellation history preserved.

-   Calendar permissions enforced.

-   Completion captures required information.

## 25.3 Quotations

-   Calculations validated.

-   Approval/rejection/resubmission works.

-   Revision history and customer response preserved.

-   Expiry/reminders work.

-   PDF history and comparison work.

## 25.4 Order Management

-   Multiple PO/WO and amendments tracked.

-   SOR creation/review works.

-   Partial SOR approval blocked.

-   Rejection details captured.

-   New SOR preserves old.

-   Change Request workflow works.

-   Store progress visible.

-   Partial deliveries tracked.

## 25.5 Notifications, Reports & Audit

-   Notification inbox, filters, navigation, and retry visibility work.

-   Reports are permission-aware; filters and Excel/PDF exports work.

-   Ownership history reportable; analytics refresh appropriate.

-   Critical actions audited; actors/timestamps/old-new values recorded; exports audited.

-   Access check: a Sales Employee can access created-by and assigned enquiries, while records outside that permission are not exposed; creator access remains after reassignment.

-   Assignment check: Sales Employee self-assignment/transfer is blocked; Admin/Manager assignment and reassignment are available; unassigned records remain in a queue.

-   Follow-up check: completion cannot be recorded without an outcome; next date is required where follow-up applies; completed follow-ups stop recurring reminders.

-   Lost check: closure requires reason and remarks; reopening requires Admin/Manager permission and a reason; reopening begins Follow-up and preserves prior cycle history.

-   Meeting/Site Visit check: reschedule/cancellation reasons and schedule history are retained; completion captures required outcome and remarks; calendar permissions are enforced.

-   Quotation check: approval/rejection decisions, reasons/comments, revisions, customer responses, expiry and PDF versions remain traceable; prior PDFs are not overwritten silently.

-   SOR check: partial approval is blocked; rejection captures category, remarks and affected items/fields; corrections after rejection create a new SOR while preserving rejected history.

-   Change Request check: Manager approve/reject/clarify actions are recorded; rejection requires reason; clarification and resubmission history is retained; commercial approval produces a draft quotation revision.

-   Delivery check: multiple/partial delivery records can be captured; item delivered and remaining quantities are shown where applicable; delivery history is retained.

-   Reporting check: exports respect permissions and active filters; export actions are audited.

-   Audit check: critical actions retain actor, timestamp, old/new values and reason where applicable.

-   Reliability check: duplicate submission protection and safe recovery are required; exact technical mechanisms remain pending design.

Acceptance criteria clarification (testability): The criteria below express observable checks using only BRD-confirmed behavior. Exact fields, codes, calculations, and implementation-specific expectations remain pending design.

# 26. Pending Product & Technical Decisions

The following are not defined by the BRD and must remain pending until review/design:

-   Database schema and relationships.

-   Exact status codes and enumerations.

-   API contracts.

-   Approval rule engine and precedence.

-   Notification delivery/retry architecture.

-   Scheduler architecture.

-   Calendar UI and implementation.

-   Timezone configuration model.

-   Audit schema.

-   Attachment storage.

-   Idempotency implementation.

-   Transaction/recovery strategy.

-   Analytics caching.

-   Export implementation.

-   Migration strategy.

-   SOR numbering implementation.

-   Quotation numbering/revision numbering.

-   Delivery/inventory status model.

-   UI/UX layouts and navigation.

-   Performance/scalability targets.

-   Technical security controls.

-   Testing strategy and coverage.

-   Deployment and rollback strategy.

-   Exact mandatory field matrix and detailed validation rules where not stated.

# 27. Release Boundary & Approval

This PRD is a product requirements translation of the uploaded BRD v1.0 baseline. It is a Draft for Review and does not authorize implementation. Any scope changes, conflicts, or additional business rules require explicit review and approval.

  ----------------------------------------------------------------------------
  **Approval role**      **Name**          **Approval**      **Date**
  ---------------------- ----------------- ----------------- -----------------
  Business Owner                           Pending           

  Sales Representative                     Pending           

  Sales Manager                            Pending           

  Admin                                    Pending           

  Technical Reviewer                       Pending           
  ----------------------------------------------------------------------------

END OF DOCUMENT --- Airtech ERP Sales & Order Management PRD --- Version 1.0 --- Draft for Review

# 28. BRD-to-PRD Gap Check

Review performed against the uploaded Airtech ERP Sales & Order Management BRD v1.0. This is a requirements coverage review, not implementation verification.

## 28.1 Coverage Result

**Overall:** No major scope area from the BRD was found missing from the PRD structure. The PRD covers the same end-to-end lifecycle and role areas. A few explicit details needed strengthening to avoid losing BRD wording/constraints.

## 28.2 Minor Gaps Corrected in This PRD Draft

-   Manager My Work: explicitly listed own enquiries, follow-ups, quotations, tasks, Meetings, Site Visits, and pending work.

-   Lost-cycle history: explicitly listed Lost-by, reopened date, reopened-by, and reopening reason for each cycle.

-   Lost tab: explicitly stated that saved filters are not required.

-   Change Requests: explicitly reiterated that automatic reminders/escalations are not selected and must not be introduced by default.

## 28.3 BRD Coverage Checklist

  ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **BRD Area**                                   **Result**                               **Coverage notes**
  ---------------------------------------------- ---------------------------------------- -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  Roles & permissions                            Covered                                  Sales Employee, Manager, Admin, SDE, Store Team; access restrictions and developer approval boundary.

  Enquiry & assignment                           Covered                                  Creation fields, central unassigned queue, creator visibility after reassignment, assigned-owner responsibility.

  Notifications                                  Covered                                  Unassigned/assignment/reassignment, in-app, linked navigation, no email.

  Status & priority                              Covered                                  Controlled transitions/history, manual/rule-based priority, override reason and score explanation.

  Follow-ups                                     Covered                                  Outcome, next-date suggestion/override, reminders, working days, pause/caps/stop.

  Lost & reopen                                  Covered; explicit details strengthened   Reasons/remarks, configurable closure approval, filters, cycle history, Admin/Manager reopening and assignment choices.

  Meetings/Site Visits                           Covered                                  Scheduling, statuses, participants, site-visit details, reminders, conflict handling, reschedule/cancel history.

  Quotations                                     Covered                                  Ownership, pricing components, approvals/delegation, rejection/resubmission, expiry, customer outcomes, revisions, comparison and PDF history.

  Won, PO/WO                                     Covered                                  Won tab/timeline, multiple PO/WO and amendment history.

  SOR                                            Covered                                  Numbering configuration, quotation revision selection, Store review, full approval only, rejection detail, correction history, new SOR linkage.

  SOR rejection/customer outcomes                Covered                                  Sales follow-up; proceed/change/cancel outcomes; new SOR, Change Request or Lost path.

  Change Requests                                Covered                                  Grouped requests, separate approval/execution statuses, approve/reject/clarify, commercial revision, visibility and history.

  Order/inventory/delivery                       Covered                                  Progress, milestones, Store updates, multiple/partial deliveries, item quantities and history.

  Dashboards/reports                             Covered                                  Role dashboards, filters, team reports, Lost analytics, exports, ownership history and caching distinction.

  Admin/governance                               Covered                                  Configuration, effective date, old/new values, impact/approval where applicable.

  Employee deactivation/duplicates/corrections   Covered                                  Reassignment/unassigned handling, duplicate review/merge, controlled historical correction.

  Attachments/reliability                        Covered                                  Permissions, validation, versions, retention, cleanup, atomicity, retry, idempotency, duplicate-submit protection.

  Time/audit                                     Covered                                  UTC storage, timezone display, audit metadata and audit coverage.

  Acceptance/workflows                           Covered                                  All six BRD end-to-end workflows and grouped acceptance criteria.

  Out-of-scope items                             Covered                                  Email, customer portal/self-service, messaging, payment/accounting/invoicing, automated procurement/logistics, automatic assignment, partial SOR approval, SDE business approval.
  ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## 28.4 Remaining Review Items

-   PRD is still a draft; business approval remains pending.

-   Detailed field matrix, validations, status enumeration, layouts, APIs, database, approval engine, notification/scheduler, timezone, audit schema, attachment storage, idempotency, recovery, analytics, export, migration, numbering, security, performance, test coverage, and deployment/rollback remain design items.

-   The BRD says 132 business decisions are confirmed; the PRD does not independently enumerate all 132 decision IDs. This review validates section-level coverage against the available BRD text, not a decision-ID traceability matrix.

## 28.5 Review Conclusion

The PRD is structurally aligned with BRD v1.0 and the minor explicit omissions identified in this review have been added. Next recommended step is a detailed PRD review/approval pass, followed by UI/UX planning only after approval.

# 29. BRD-to-PRD Traceability

Traceability is section-level and maps the uploaded BRD v1.0 sections to PRD sections. This is not yet a mapping of all 132 individual confirmed decisions.

  --------------------------------------------------------------------------------------------------------------------------------------------------------------
  **BRD section**                                           **PRD section**         **Traceability note**
  --------------------------------------------------------- ----------------------- ----------------------------------------------------------------------------
  BRD §1--2 Executive Summary / Objectives                  PRD §1--2               Product overview and objectives

  BRD §3 Scope                                              PRD §3                  In-scope and out-of-scope boundaries

  BRD §4 Roles & Access                                     PRD §4                  Role permissions and visibility

  BRD §5 Sales Enquiry                                      PRD §6                  Enquiry creation, ownership, notifications, status/priority

  BRD §6 Follow-up                                          PRD §7                  Completion, outcome mapping, overdue/reminders

  BRD §7 Lost Enquiry                                       PRD §8                  Closure, filters, cycle history, reopening

  BRD §8 Meetings & Site Visits                             PRD §9                  Scheduling, calendars, conflicts, completion/cancellation

  BRD §9 Quotation                                          PRD §10                 Creation, pricing, approval, revision, issuance, expiry, comparison/PDF

  BRD §10 Won Enquiry                                       PRD §11                 Won tab, dashboard and timeline

  BRD §11 PO/WO                                             PRD §12                 Multiple documents and amendments

  BRD §12 SOR                                               PRD §13                 SOR linkage, numbering, Store review, rejection and resubmission

  BRD §13 SOR Rejection & Customer Follow-up                PRD §14                 Customer outcome paths

  BRD §14 Change Requests                                   PRD §15                 CR lifecycle, decisions, commercial changes and visibility

  BRD §15 Order, Inventory & Delivery                       PRD §16                 Progress, milestones and partial delivery

  BRD §16 Notifications                                     PRD §17                 Inbox, preferences, Store milestone targets, retry/logging

  BRD §17 Dashboards                                        PRD §18                 Role dashboards and filters

  BRD §18 Reports & Analytics                               PRD §19                 Reports, exports, ownership filters and caching

  BRD §19 Admin Configuration                               PRD §20                 Configurable settings, history, impact/approval

  BRD §20 Employee Deactivation, Duplicates & Corrections   PRD §21                 Deactivation, duplicate review/merge, correction controls

  BRD §21 Attachments & Workflow Reliability                PRD §22                 Attachment governance, atomicity, retry/idempotency

  BRD §22 Time/Date & Audit                                 PRD §23                 UTC/timezone and audit metadata/coverage

  BRD §23 Business Rules Summary                            PRD §4--23 and §25      Business rules reflected across feature requirements and acceptance checks

  BRD §24 End-to-End Workflows                              PRD §24                 Six end-to-end workflows

  BRD §25 Acceptance Criteria                               PRD §25                 Acceptance criteria and observable checks

  BRD §26 Open for Technical Design                         PRD §26                 Pending product/technical decisions

  BRD §27 Approval                                          PRD §27                 Draft status and approval table
  --------------------------------------------------------------------------------------------------------------------------------------------------------------

## 29.1 Traceability Limit

The BRD states that 132 business decisions are confirmed, but the source document does not present them as individually numbered traceability IDs in this PRD. A decision-ID-level matrix would require a separate extraction/verification exercise. No missing decision IDs are inferred here.

## 29.2 Final Refinement Status

Duplicate Change Request reminder wording removed. Acceptance checks strengthened into observable criteria grounded in the BRD. Section-level BRD-to-PRD traceability added. PRD remains Draft for Review; business approval is pending.
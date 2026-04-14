# Airtable Schema — Debtors Table

Create a base called **DebtCollectionAgent** with a table named **Debtors**.

## Fields

| Field Name        | Type            | Notes                                              |
|-------------------|-----------------|----------------------------------------------------|
| Name              | Single line text | Debtor full name                                  |
| Phone             | Phone number    | E.164 format e.g. +919876543210                   |
| Email             | Email           | Optional                                          |
| DebtAmount        | Number (decimal)| Outstanding balance                               |
| Currency          | Single line text| e.g. USD, INR, AED                               |
| DueDate           | Date            | ISO 8601 date                                     |
| Product           | Single line text| e.g. Personal Loan, Credit Card, Mortgage         |
| CompanyName       | Single line text| Creditor / collection agency name                 |
| Timezone          | Single line text| IANA timezone e.g. Asia/Kolkata, America/New_York |
| CallStatus        | Single select   | pending / scheduled / in_progress / completed / failed / skipped |
| CallOutcome       | Single select   | payment_promised / payment_made / needs_callback / disputed / voicemail / no_answer / wrong_number / unknown |
| LastCalledAt      | Date & time     | Auto-updated on each call attempt                 |
| CallAttempts      | Number (integer)| Auto-incremented                                  |
| Notes             | Long text       | Agent notes, reason for deferral, etc.            |
| WhatsAppThreadId  | Single line text| Optional — link to WhatsApp conversation thread   |

## Single Select Options

### CallStatus
- `pending` — not yet attempted
- `scheduled` — deferred to a future time
- `in_progress` — call currently active
- `completed` — call finished (see CallOutcome)
- `failed` — call could not be placed
- `skipped` — holiday / outside hours

### CallOutcome
- `payment_promised`
- `payment_made`
- `needs_callback`
- `disputed`
- `voicemail`
- `no_answer`
- `wrong_number`
- `unknown`

## Views to Create

1. **Pending Calls** — Filter: CallStatus = pending OR scheduled. Sort: DueDate ASC
2. **Completed Today** — Filter: LastCalledAt = today
3. **High Priority** — Filter: DebtAmount > 10000, Sort: DueDate ASC

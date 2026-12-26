# 234 News Commercial Management

## Scope

The commercial workspace is an operator-only sales and sponsorship control plane. It records advertiser relationships, agencies, programme sponsorship inventory, campaign proposals, reservations tied to actual programme occurrences, creative approval, delivery evidence, invoices and manually reconciled payments.

The API lives under `/api/commercial`; the operator screen is `/operator/commercial`.

## Workflow

1. Register an advertiser and, where appropriate, its agency and contact. Contact permission and do-not-contact are tracked separately; the newsroom does not send outreach from this module.
2. Use the seeded sponsorship packages to scope an offer. Every active programme receives four quote-only package types: title sponsorship, segment sponsorship, commercial break and sponsored production. Prices are intentionally blank until 234 News sets its own rate card.
3. Create a campaign proposal and submit it for review.
4. A named reviewer must record approval and explicitly acknowledge that sponsorship cannot influence or suppress editorial coverage.
5. Activate the deal only after an agreed amount and contract document reference are recorded.
6. Reserve a placement against an actual upcoming programme occurrence. The package must belong to the programme, the date must fall inside the campaign contract, and the placement time must be inside the scheduled occurrence. A unique position key prevents two campaigns from booking the same slot.
7. A named reviewer checks creative rights, sponsor labelling and brand safety. Each decision is stored in an append-only review history.
8. Only approved placements can be recorded as delivered. Delivery requires evidence (for example, a private playout log or authorised campaign proof). Impressions and viewer counts remain null unless supplied from a real measurement source.
9. Create invoices against active/completed campaigns and record bank/payment references and reconciliation evidence. The system rejects duplicate payment references, currency mismatch and payment amounts above the outstanding invoice balance.

## API routes

- `GET/POST /api/commercial/advertisers`
- `POST /api/commercial/advertisers/{id}/contacts`
- `GET/POST /api/commercial/agencies`
- `GET /api/commercial/packages`
- `GET/POST /api/commercial/deals`
- `POST /api/commercial/deals/{id}/submit`
- `POST /api/commercial/deals/{id}/review`
- `POST /api/commercial/deals/{id}/activate`
- `GET /api/commercial/occurrences`
- `GET/POST /api/commercial/placements`
- `POST /api/commercial/placements/{id}/review`
- `POST /api/commercial/placements/{id}/delivery`
- `GET/POST /api/commercial/invoices`
- `GET/POST /api/commercial/invoices/{id}/payments`
- `GET /api/commercial/summary`

All routes require the newsroom operator key. Commercial tables have RLS enabled and public `anon` and `authenticated` grants revoked; the application accesses them server-side.

## Current live seed and boundaries

At initial deployment the database contains 52 programme sponsorship packages: 13 active programmes × 4 package types. All are `quote_required=true` and `base_price=NULL`. No advertisers, deals, placements, invoices or payments were created by the migration.

This module does not yet inject video ads into a live playout stream, deliver website banner ads, automatically email advertisers, connect a payment gateway, or prove audience reach. It stores the commercial agreement and delivery evidence that those later systems will need. Do not quote audience numbers unless an approved analytics source provides them.

## Editorial independence

A brand may sponsor a programme or clearly labelled segment; it does not purchase favourable coverage. Campaign approval records a named reviewer and an explicit independence acknowledgement. Placement approval records the named reviewer and separate creative-rights, sponsor-label and brand-safety checks. Sponsored productions must be labelled and editorially separated from independent reporting.

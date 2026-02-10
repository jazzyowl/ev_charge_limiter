# CardPoints Pro

## What This Is

A travel credit card recommendation site built for a consultant who helps clients find the best cards for their spending and travel habits. Clients can take a quiz to get matched with cards, browse and compare a curated selection, and book consulting sessions. The consultant manages the card database, views client results, and provides personalized recommendations through an admin panel.

## Core Value

Clients get matched to the right travel credit card for their specific spending patterns and travel goals — quickly through a quiz, or by browsing and comparing a curated selection.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] Client-facing quiz that matches spending/travel habits to credit cards
- [ ] Card browse and compare experience with filtering
- [ ] Consultant admin panel to manage card database (add/edit/remove cards)
- [ ] Simple scoring engine that matches spending categories to card reward structures
- [ ] Consultant can view client quiz results and recommendations
- [ ] Consultant can override/customize recommendations for specific clients
- [ ] Affiliate links on card recommendations
- [ ] Consulting fee integration (paid tiers for personalized advice)
- [ ] Curated card database with points values, annual fees, perks, and category bonuses
- [ ] Side-by-side card comparison

### Out of Scope

- Detailed points transfer partner calculations — start simple, enhance later
- Third-party API integration for card data — consultant curates manually for now
- Mobile native app — web-first
- Real-time points valuation tracking — static values managed by consultant
- 50+ card database — starting with under 20 curated cards

## Context

- The consultant currently works with clients through a mix of 1-on-1 sessions and self-serve guidance
- Revenue model is dual: affiliate commissions when clients apply for cards through the site, plus consulting fees for personalized advice
- Card data starts as manually curated by the consultant (under 20 cards), with potential for API integration later
- Matching logic is simple category-based scoring (e.g., dining spend → cards with dining bonuses), not detailed redemption value calculations
- Two distinct user experiences: client-facing (quiz + browse) and consultant admin (card management + client insights + custom recs)
- No tech stack preference — choose what fits best

## Constraints

- **Card count**: Under 20 cards initially — UI and data model should work well at this scale
- **Scoring simplicity**: Category-based matching, not complex points valuation engines
- **Manual data**: Consultant enters and maintains all card data through admin panel

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Manual card curation over API | Consultant wants editorial control, small card set | — Pending |
| Simple scoring over detailed calculator | Ship fast, enhance matching sophistication later | — Pending |
| Dual revenue (affiliate + consulting) | Multiple income streams for consultant | — Pending |

---
*Last updated: 2026-02-09 after initialization*

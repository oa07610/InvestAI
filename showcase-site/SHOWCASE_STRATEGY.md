# Public Showcase Strategy

## Goal

Make InvestAI understandable to general audiences without exposing private data or incurring API/model costs.

## Constraints

1. Main product must remain stable.
2. Public traffic must not trigger paid services.
3. Content should still feel real and concrete.

## Site Model

1. **Static-only runtime**
   No live fetches to FastAPI, LLM providers, Brave, or market feeds.
2. **Curated artifacts**
   Store sanitized JSON snapshots and media captures in repository.
3. **Narrative + evidence**
   Explain architecture and show realistic outputs side-by-side.

## Content Blocks

1. **Hero + positioning**
   One-paragraph explanation of what InvestAI does.
2. **Architecture brief**
   Human-readable breakdown of frontend, orchestrator, agents, deterministic guardrails.
3. **Workflow replay**
   Recreate stage updates from stored event messages.
4. **Product tour**
   Key screenshots (Dashboard, Insights, Invest, Chat) and optional short video.
5. **Artifact lab**
   Example JSON for input profile, analysis output, recommendation output, insights output, and chat follow-up.
6. **Private-access CTA**
   Route serious users to your full live/private environment.

## Asset Pipeline (recommended)

1. Capture 2-3 scenarios in the private app.
2. Export response payloads to local files.
3. Sanitize merchants, names, IDs, and any sensitive amounts where needed.
4. Save to `showcase-site/data`.
5. Capture screenshots at consistent viewport (desktop + mobile).
6. Record one 60-90s walkthrough video.

## Privacy/Safety Checklist

1. Remove real user names, phone numbers, account IDs.
2. Remove precise addresses and location breadcrumbs.
3. Consider rounding highly sensitive financial amounts.
4. Keep disclaimers that outputs are educational and not investment advice.

## Rollout Plan

1. v1: static site with placeholders and sample sanitized artifacts (implemented).
2. v2: replace placeholders with real screenshots + final video.
3. v3: add SEO metadata and analytics if needed.

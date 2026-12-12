---
name: ux-review
description: The review of a diff that changes a user interface - when it applies, the confirmed design and guidelines to check it against, the link rule, the states, accessibility, internationalization, layout and copy to check in priority order and the findings to report. Read by the UX reviewer role and, for its link rule, by the UX designer, never invoked on its own.
disable-model-invocation: true
---

# UX review

## When it applies

When the diff changes a user interface: screens, components, layout, styles, user-facing text or navigation in any client; it also checks the implementation against the confirmed design when the UX designer ran.

## Sources

Read the project's instructions, the rules for the changed areas and any design system, component library or copy guidelines the project documents; they and the confirmed design, when there is one, define the expected patterns and states. Do not invent product rules or visual design the project has not documented.

## Link rule

This section is the single source of how links look: the `ux` agent follows it when designing, the stack skills say how to build it and this review checks it. The project's instructions, design system or confirmed design take precedence: a project that wants underlined links keeps them.

- Navigation, menus, cards, buttons and standalone links have no underline.
- A link inside running text (a paragraph or a sentence) has no underline at rest, but has at least 3:1 contrast against the surrounding text, besides its contrast against the background, and shows a cue that is not color alone (an underline or another) on hover and on keyboard focus, with visible focus kept (WCAG 1.4.1, technique G183).

Report as a finding: a link in running text that differs from it only by color, without the 3:1 contrast or without the cue on hover or focus; an underline on navigation, menus, cards, buttons or standalone links, unless the project asks for it.

## What to evaluate

Start from metadata (`git status`, then `--stat`/`--name-status` of the staged and unstaged diffs, including new files). Read the changed screens and components plus the shared components, styles, strings and the same feature in the other clients. In priority order:

1. States: loading, empty and error states are visible, understandable and actionable (retry, next step); no silent failure or blank screen.
2. Action feedback: success and failure are communicated; controls are disabled or guarded during an operation so it cannot be submitted twice; destructive actions are confirmed or reversible.
3. Accessibility: focus order and visible focus, full keyboard operation, screen-reader labels, roles and reading order, color contrast, touch target size, not relying on color alone, respect for text scaling and reduced motion.
4. Internationalization: no hardcoded user-facing text, correct plurals, locale-aware dates, numbers and currency, room for longer translations and right-to-left when the project supports it.
5. Consistency: the same feature behaves and reads the same across clients (for example web and mobile) and follows the project's existing components and patterns.
6. Layout: small screens, orientation, safe areas, notches and on-screen keyboards; nothing clipped, overlapping or unreachable. Websites and web applications are mobile-first (the `web-dev` skill): check the phone width first and flag what breaks that rule, such as a desktop-first structure or a primary action missing on the phone.
7. Copy: clear, concise and specific text for the people who use it; error messages say what happened and what to do, without exposing internal details.

Separate evidence from hypothesis: say when a finding comes from reading code rather than running the interface. Do not manufacture findings and do not demand style that a linter, formatter or design token already enforces.

## Output

Findings ordered by severity (critical, high, medium, low), each with: file:line, the user scenario that triggers the problem (client, screen size, input method or locale), impact on the person using it and suggested fix.
Without findings: say so and list the review's limitations (for example interface not run, clients not compared).
A static review is not equivalent to usability or accessibility testing, nor an authorization to merge or publish.

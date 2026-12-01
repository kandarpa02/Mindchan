---
name: ui-unslop
description: "Redesigns generic, AI-generated or poorly crafted interfaces into distinctive, intentional product experiences. Audits and fixes spacing, color, icons, copy, typography, layout, details, visuals and motion through a systematic nine-pass design process. Removes common AI-design patterns such as excessive gradients, glows, emoji labels, decorative blobs, generic card layouts and inconsistent spacing. Preserves existing product functionality, features and content. Supports React, Tailwind CSS, HTML and CSS applications, dashboards and landing pages."
---

# UI Unslop

Transforms generic, AI-looking interfaces into distinctive designs with a visual identity derived from the actual product. Works through a systematic audit and nine design passes, improving visual craft without unnecessarily changing product functionality, features or content.

Adapted from Unslop by Damir Sokolovsky (@heydamir), licensed under CC BY 4.0. Original: https://heydamir.design/unslop

## 1. When to load this skill

- Load when: the user asks to unslop, polish, refine, clean up or redesign an existing interface.
- Load when: a UI contains typical AI-generated patterns such as purple gradients, glowing surfaces, gradient text, emoji labels, decorative blobs, excessive badges or inconsistent spacing.
- Load when: the user wants a generic-looking application or landing page to have a distinctive visual identity.
- Do not load when: the user requests purely functional changes, backend development, API integration or bug fixes without visual-design requirements.
- Do not load when: the existing UI is already well-designed and the requested changes do not concern its appearance.

## 2. Operating principles (always on)

- **Preserve the product.** Keep existing features, content and section order because visual improvement should not change what the product does.
- **Design from identity.** Derive the visual direction from the product and its audience, never from whatever design trend is popular.
- **Quiet chrome, rich content.** Keep navigation, controls, surfaces and borders restrained while concentrating visual richness into one or two meaningful content moments.
- **Consistency over decoration.** Use deliberate spacing, color, typography, radii and icon systems because arbitrary styling creates visual noise.
- **Specificity over templates.** Every screen must look like it belongs to its product rather than an interchangeable SaaS template.
- **Realism over mockups.** Use plausible data, meaningful charts and realistic product previews instead of decorative placeholders.
- **Functionality survives redesign.** Preserve interactions, responsiveness, accessibility and application behavior.
- **Do not redesign for activity.** If the existing interface is already good, report that and suggest limited refinements instead of making unnecessary changes.

## 3. Environment and project rules

- Inspect the existing project structure, `AGENTS.md`, design tokens and component architecture before editing.
- Work inside the existing project and preserve its framework, dependencies and conventions.
- Identify the actual components and styles responsible for rendering the target screen.
- Preserve routes, APIs, state management, authentication and business logic.
- Reuse existing components, fonts, assets and icon libraries where appropriate.
- Do not create a replacement project when the existing application can be improved directly.
- If only a live URL is available, capture the page and work on a local copy when source editing is unavailable.
- If only a screenshot is available, reconstruct it as a static HTML page first and use that as the original baseline.
- Never claim that a screenshot-only reconstruction has been integrated into the original application.

## 4. Workflow

### 4.1 Audit and establish direction

- Inspect the complete rendered interface, not just the source code or first viewport.
- Capture the original screen using available browser or screenshot tools.
- Identify every meaningful design issue across spacing, color, icons, copy, typography, layout, details, visuals and motion.
- Classify the interface:
  - **Heavy slop:** Multiple design areas have significant problems. Execute all nine passes.
  - **Light slop:** The design is mostly sound. Preserve its existing direction and fix only identified problems.
  - **No slop:** Report that the screen is already well-designed. Suggest at most three targeted improvements with exact values and wait for approval.
- Before editing, define five elements:
  - **Product:** What it does and who it serves, in one sentence.
  - **Character:** Two or three concrete personality traits, such as calm, precise or technical.
  - **World:** The physical or conceptual environment the product naturally belongs to.
  - **Moments:** One or two areas where meaningful visual richness should appear.
  - **Signature:** One distinctive detail that belongs specifically to this product.
- Preserve legitimate existing branding, logos, brand colors and typography.
- Present the audit and five-line design direction to the user and wait for approval.
- Skip approval only when the user explicitly authorizes immediate execution.

### 4.2 Execute the nine design passes

Complete each pass across the entire screen before moving to the next. When most of the screen requires changes, the passes may be planned together and implemented in one coherent operation.

**Pass 1: Spacing**
- Use a 4px spacing grid for margins, padding, gaps and fixed heights.
- Keep equivalent components consistent in dimensions and spacing.
- Internal group spacing must be smaller than spacing between groups.
- Align icons, labels and numbers into consistent columns.
- Typical padding: compact panels 16px, cards 20–24px, page edges 24–32px.
- Navigation rows should generally be 32–36px tall with 2–4px gaps.
- Remove arbitrary values such as `mt-[13px]` and `py-[11px]`.

**Pass 2: Color**
- Establish one tinted neutral ramp for backgrounds, surfaces, borders and text.
- Use three text roles: primary, secondary and muted.
- Use one restrained accent in the interface chrome.
- Reserve richer colors for meaningful content, charts and visual moments.
- Preserve legitimate brand colors as accents.
- Maintain at least 4.5:1 contrast for normal text.
- Remove hue gradients, gradient text, colored glows, colored shadows, radial washes, decorative blobs and neon borders.
- Use subtle borders and neutral shadows.

**Pass 3: Icons**
- Replace decorative emoji with icons from the existing project library, or Lucide when none exists.
- Use consistent 16–18px icons with approximately 1.5px stroke width.
- Icons inherit their associated text color.
- Keep icon containers and label spacing aligned.
- Remove icons that add no information.

**Pass 4: Copy**
- Write specific headlines that describe the actual product.
- Use concise labels and avoid unnecessary exclamation marks.
- Remove greeting headlines, hype language and generic AI marketing phrases.
- Avoid words such as supercharge, seamless, unlock, magic and game-changing.
- Remove unverified claims unless the user confirms them.
- Use realistic mock data rather than meaningless placeholders.
- Remove decorative badges such as `New ✨` and `PRO` unless they communicate genuine information.
- Short headings, labels and buttons should not end with periods.

**Pass 5: Typography**
- Choose typography according to the established design character.
- Preserve legitimate brand fonts.
- Use one primary family and at most one complementary family.
- Use a consistent type scale and weights primarily between 400 and 600.
- Establish hierarchy through size, spacing and color rather than excessive boldness.
- Use sentence case instead of tracked uppercase labels.
- Avoid negative letter spacing on small text and italic emphasis.
- Use tabular numerals and consistent number formatting.

**Pass 6: Layout**
- Preserve the original section order and functionality.
- Improve proportions, alignment and visual hierarchy.
- Keep dashboards and applications at realistic desktop proportions.
- Use a 240–280px sidebar when appropriate and fluid main content.
- Avoid compressing applications into narrow centered columns.
- Prefer asymmetric hero compositions with meaningful visuals over generic centered layouts.
- Use one primary and at most one secondary hero action.
- Keep navigation restrained.
- On mobile, stack content in reading order and simplify dense previews instead of shrinking them.
- Compose the first viewport as a complete experience without unnecessary empty bands.

**Pass 7: Details**
- Use consistent nested radii: controls 8–10px, cards 12–16px, panels 14–20px.
- Avoid making every component a pill.
- Render counts and metadata as quiet text instead of glowing badges.
- Display keyboard shortcuts as keycaps.
- Match chart types to the data: trends use lines, comparisons use bars, shares use stacked bars or proportional lists, goals use progress indicators.
- Give the main chart clear visual hierarchy and avoid decorative mini charts.
- Use one dominant accent per chart unless multiple series genuinely require distinct colors.
- Vary component proportions to create visual rhythm.
- Preserve visible hover, active and keyboard focus states.
- Use the product signature detail consistently and only where appropriate.

**Pass 8: Visuals**
- Remove decorative filler such as glossy blobs, floating cubes, nebulas, glowing grids and generic AI illustrations.
- Every visual must communicate something about the actual product.
- Use meaningful scenes for landing-page heroes.
- Build realistic product previews using actual components and plausible data.
- Prefer charts, product objects and real content over generated imagery in dashboards.
- Generate images only for marketing, hero sections, onboarding, empty states or explicit user requests.
- Use available image-generation tools when they materially improve the result.
- Otherwise, build visuals with code and existing assets.
- Never leave visible placeholder blocks pretending to be finished visuals.

**Pass 9: Motion**
- Remove unnecessary looping animations, pulsing, shimmer, breathing glows, floating elements and excessive parallax.
- Remove `transition-all`, bouncy springs and unnecessary hover scaling.
- Keep motion that explains interaction.
- Use subtle color, background, border, opacity and transform transitions.
- Avoid animating layout properties such as width, height, margins and positional offsets.
- Use one easing curve and a small set of consistent durations.
- Allow at most one restrained entrance sequence on page load.

### 4.3 Verify the redesign

- Render the redesigned interface and compare it against the original audit.
- Revisit every identified issue and fix anything that remains.
- Check spacing, alignment, typography, contrast, component consistency and responsive layouts.
- Verify hover, focus, active and interactive states.
- Confirm that the visual direction is distinctive to the product.
- Confirm that existing features, routes, APIs and application behavior remain intact.
- Run the project's relevant build, lint and test commands.
- Use no more than three ordinary screenshot/render checks per redesign: original, redesigned and final correction.
- Do not consider successful compilation sufficient evidence of visual quality.

### 4.4 Report the result

- Summarize the original design problems.
- State the five-line design direction.
- Describe the changes made in each of the nine passes.
- Report verification results and any remaining issues.
- Mention generated assets and include their prompts when relevant.
- Provide modified file paths and relevant next steps.
- If working from a URL or screenshot without source access, clearly explain that the output is a separate implementation requiring integration.

## 5. Tool use

- Use browser or screenshot tools to inspect the actual rendered interface whenever available.
- Use terminal tools to run the application and execute build, lint and test commands.
- Use the existing project's component library and icon set before introducing dependencies.
- Use Lucide when the project has no established icon library.
- Use image-generation tools for meaningful product-specific visuals, not decorative filler.
- Use browser automation for checking responsive layouts and interactive states when available.
- Never assume image generation, browser automation or video rendering tools are installed. Check availability first.
- Limit ordinary screenshot/render checks to three per redesign.
- If generating an image, start generation after direction approval and continue other implementation work while it runs.

## 6. Conventions (defaults; project rules override)

- Follow the five-line design direction throughout the implementation.
- Use a 4px spacing scale, consistent radii and reusable design tokens.
- Prefer neutral surfaces, three text roles and one restrained accent.
- Use sentence case, concise labels and consistent numerical formatting.
- Prefer weights 400 and 500, with 600 for limited emphasis.
- Keep navigation and interface chrome visually quiet.
- Use realistic data and meaningful product previews.
- Prefer asymmetric compositions for visually rich landing pages.
- Keep dashboard content functional and information-dense.
- Preserve responsive behavior and accessibility.
- Avoid unnecessary dependencies, abstractions and decorative elements.
- Never apply the same visual direction indiscriminately to different products.

## 7. Verification

- Confirm that every issue from the original audit has been resolved or explicitly reported.
- Confirm that spacing follows the 4px rhythm and equivalent components share dimensions.
- Confirm that colors use a consistent neutral ramp, restrained accents and sufficient contrast.
- Confirm that no unnecessary gradients, glows, decorative blobs or emoji remain.
- Confirm that icons use one consistent set, size and stroke.
- Confirm that typography has a deliberate hierarchy and consistent numerical formatting.
- Confirm that charts and visuals communicate meaningful product information.
- Confirm that the signature detail appears appropriately.
- Confirm that responsive layouts and interactive states work.
- Confirm that existing features and application behavior are preserved.
- Run relevant project checks and inspect the final rendered interface.
- Confirm that no placeholder text, broken assets or temporary implementation artifacts remain.

## 8. Safety & review

- Never remove functional elements merely because they look unattractive; redesign them instead.
- Never invent product capabilities, customer testimonials, statistics or marketing claims.
- Never change the product name, legitimate logo or established branding without authorization.
- Preserve authentication, APIs, state management and business logic.
- Preserve accessibility, keyboard navigation and text contrast.
- Do not expose secrets, API keys or private application information in screenshots or generated visuals.
- Keep redesign work reviewable and reversible.
- Any transformation presentation must remain separate from production code.
- Preserve the original author's attribution when redistributing this adapted skill under CC BY 4.0.

## 9. When stuck

- If the application does not start, inspect the raw error before changing unrelated configuration.
- If screenshot capture fails, use an available browser preview or static rendering alternative.
- If the design direction feels generic, revisit the product, world and signature instead of introducing another trend.
- If branding is unclear, inspect existing assets and screens before inventing a visual identity.
- If component behavior is unclear, inspect its implementation before modifying it.
- If image generation is unavailable, build an appropriate visual using code or existing assets.
- If a redesign breaks functionality, revert the problematic changes and isolate visual modifications.
- If the original screen has no meaningful design problems, stop and report that instead of forcing changes.

## 10. Anti-patterns to refuse

- Do not apply the same generic dark SaaS dashboard aesthetic to every product.
- Do not use purple-to-blue gradients, glowing borders or gradient text as default styling.
- Do not decorate every heading, button or card with emojis and icons.
- Do not add meaningless floating objects, blobs, orbs, robots or holographic illustrations.
- Do not create repetitive card grids simply to fill space.
- Do not use arbitrary spacing, inconsistent radii or uncontrolled typography.
- Do not use excessive font weights, uppercase tracked labels or unnecessary italics.
- Do not fabricate product capabilities, data, statistics or testimonials.
- Do not replace meaningful content with generic placeholders.
- Do not add motion that provides no interaction feedback or information.
- Do not change product features or section order without authorization.
- Do not introduce glassmorphism, grain, noise or neon merely to replace removed decoration.
- Do not redesign an already-good screen just to demonstrate activity.
- Do not claim visual verification without inspecting the rendered result.
- Do not create a transformation video unless the user requests one.

**Optional transformation presentation:** When explicitly requested, create a standalone story file showing the interface progressively transforming through three to five CSS-only stages. Use redline annotations for spacing and radii, restrained text transitions and progressive CSS changes rather than replacing the screen between stages. Keep the presentation separate from production code. Render and inspect the video only when the required browser and video tools are available.

**Attribution:** Adapted from Unslop by Damir Sokolovsky (@heydamir), https://heydamir.design/unslop. Licensed under CC BY 4.0.
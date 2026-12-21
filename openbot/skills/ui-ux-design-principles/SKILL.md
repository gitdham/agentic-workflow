---
name: UI/UX Design Principles
description: Apply Laws of UX and Figma UI Design Principles across all UI/UX reviews and design critiques, covering cognition, gestalt grouping, hierarchy, affordance, states, accessibility, emotion, and multi-zoom evidence. Use on every interface, layout, component, or flow review.
example-prompt: Review this web interface and its controls using Laws of UX and Figma UI Design Principles across full-page layout, zoomed component craft, and interactive states.
---

# UI/UX Design Principles Review

Use this framework on every UI or UX review, critique, or ideation pass. Ground findings in observed evidence across all seven lenses rather than judging only high-level concept or mood.

Source tags (preserve attribution accurately; never cite Figma for general UX terms absent from its page):
- `[L]` Laws of UX (`https://lawsofux.com/`, 30-law index)
- `[F]` Figma UI Design Principles (`https://www.figma.com/resource-library/ui-design-principles/`, linked from `https://www.figma.com/resource-library/ui-ux-design-principles/`)
- `[G]` General UX practice (not stated verbatim on those two pages)

## 1. Cognition and memory load
1. **Minimize choices and steps:** Fewer, grouped choices reduce decision time and mental effort (`[L]` Hick's Law, Choice Overload, Miller's Law, Chunking, Cognitive Load, Working Memory).
2. **Progressive disclosure:** Show only what the current step needs and reveal secondary details later; let the system absorb unavoidable complexity (`[F]` Principle 2 Progressive disclosure; `[L]` Tesler's Law).
3. **Familiar mental models:** Match established platform and web conventions so controls look and behave as users expect (`[L]` Jakob's Law, Mental Model; `[F]` Stick to familiar patterns).
4. **Self-explanatory UI:** Assume users skip instructions; labels and sublines must explain what changes on screen without docs (`[L]` Paradox of the Active User; `[F]` Write clear UI copy).

## 2. Perception, grouping, and layout
5. **Single clear grouping signal:** Group related items once via spacing, a shared region, or a connector; never stack competing borders (`[L]` Law of Proximity, Law of Common Region, Law of Uniform Connectedness, Law of Similarity; `[F]` Principle 6 Proximity).
6. **Simple forms:** Resolve each component to the simplest clear shape; remove lines, boxes, or decorations that carry no meaning (`[L]` Law of Prägnanz, Occam's Razor).
7. **Alignment, white space, and balance:** Keep a shared grid, one spacing scale, even internal breathing room (including curved-corner clearance where left-aligned text has horizontal padding at least equal to the corner radius), concentric nested radii (`inner = outer - padding`), and no lopsided empty zones (`[F]` Principle 7 Alignment).

## 3. Hierarchy, contrast, and emphasis
8. **One clear first read:** Establish a single focal entry per screen and per component using size, weight, contrast, and spacing aligned to what matters most (`[F]` Principle 1 Hierarchy).
9. **Scarce emphasis:** Only the primary or selected state should stand out; inactive siblings must not carry competing high-contrast outlines, and destructive actions need distinct treatment (`[F]` Principle 4 Contrast; `[L]` Von Restorff Effect, Selective Attention).
10. **Sibling consistency:** Parallel options share structure (icons, titles, sublines), sizing, alignment, and design-system tokens (`[F]` Principle 3 Consistency; `[L]` Law of Similarity).

## 4. Interaction, affordance, and control
11. **Ergonomic targets:** Keep interactive targets large enough and close to user attention, at least `24x24` CSS px (`[L]` Fitts's Law; `[F]` Principle 5 Accessibility).
12. **Clear signifiers:** Interactive items look interactive, selected items look unmistakably selected, and static elements never mimic controls (`[G]` affordance/signifiers).
13. **Complete state coverage:** Judge default, hover, focus (visible ring matching the component's radius), pressed, selected, disabled, loading, empty, error (what failed and how to fix), and success states; keep feedback responsive within `400 ms` (`[F]` Show users what's happening; `[L]` Doherty Threshold).
14. **User control and forgiveness:** Make mode switches and actions safely reversible or clearly confirmed, accept forgiving inputs while producing strict outputs, and support shortcuts for frequent tasks (`[L]` Postel's Law; `[F]` Add shortcuts for common tasks; `[G]` user control/undo).

## 5. Accessibility
15. **WCAG 2.2 baseline:** Verify readable contrast for muted sublines as well as primary text, never convey state by color alone (pair with weight, fill, or icon), support full keyboard navigation with visible focus, provide alt text, and preserve assistive-tech semantics (`[F]` Principle 5 Accessibility).

## 6. Experience and emotion
16. **Craft drives trust:** Rough spacing, clipped corners, or messy borders lower perceived usability (`[L]` Aesthetic-Usability Effect).
17. **Peaks, endings, and progress:** Design key moments and completion states deliberately, show progress toward goals, keep unfinished work visible, and put priority items first or last (`[L]` Peak-End Rule, Goal-Gradient Effect, Zeigarnik Effect, Serial Position Effect).
18. **Protect flow:** Avoid needless interruptions, modals, or delays (`[L]` Flow, Doherty Threshold, Parkinson's Law).
19. **Focus on high-impact paths:** Spend deepest craft effort on the 20% of screens and controls carrying 80% of use (`[L]` Pareto Principle).

## 7. Review method and evidence bar
20. **Inspect at 3 zoom levels:** (a) full screen for hierarchy and balance, (b) each reusable component zoomed to `200%` or more for corner clearance, concentric radii, border count, and alignment, and (c) each interactive state. Cite a crop, timestamp, quote, or measured `px` gap for every finding; "looks clean" is never sufficient evidence.
21. **Multi-viewport and honest gaps:** Check mobile, narrow, and wide widths (`[F]` Design for every screen size), list anything unobservable (motion, hover/focus, screen readers, real users) under `What I could not judge`, and recommend lightweight user checks when stakes are high (`[F]` Test with real users).

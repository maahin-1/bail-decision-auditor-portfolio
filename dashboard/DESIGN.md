# Research workspace presentation

The December 3, 2026 redesign is a presentation change to the existing dashboard. Keep every route, result, source qualification, analytical calculation, data contract and interaction intact.

Use the semantic tokens in `src/index.css`: cool white and grey canvas, clear blue for navigation and actions, neutral headings, quiet amber for limitations, and separate semantic pass/fail states. The interface uses the native system sans/monospace stacks, with the existing local Fira fonts as fallbacks. No new runtime dependencies or remote fonts were introduced. This light direction supersedes the initial forest-green draft at the user's request.

Group navigation into Project, Explore findings, and Evidence and limits. Use flat comparison sections, modest panel radii, divider-based statistics and accessible tables. Keep the provisional status of the benchmark, unvalidated labels, and descriptive-only court comparison next to their results. Secondary engineering details may use native disclosures; no disclosure may hide the essential meaning of a figure.

Preserve route-change heading focus, same-page navigation, Escape and focus return on mobile, visible focus, skip links, and chart data tables. Use brief opacity/transform motion for controls, opening a disclosure, the phone menu, and page headings. Content stays visible without scripting; reduced motion disables decorative animation entirely. Never animate blur or run an ambient animation loop.

Glass belongs to the sidebar, top bar, segmented controls and snapshot disclosure. Tables, charts and research content remain on opaque surfaces. Apply blur only as an enhancement over a solid fallback. Reduced transparency and forced colours restore solid surfaces. The user explicitly requested glass, soft glass edges and interface animation; these choices override the design lint's generic preference for flat surfaces.

The generated decorative illustrations were removed at the user's request. Do not reintroduce them. The dashboard uses its actual charts, tables and interface icons; no decorative image columns or empty illustration slots remain.

Official visual references checked on December 3, 2026:

- Apple materials: https://developer.apple.com/design/human-interface-guidelines/materials
- Google colour relationships: https://design.google/library/colors-change
- Google motion: https://m3.material.io/styles/motion
- Meta brand palette reference: https://www.meta.com/brand/resources/meta/company-brand/

These are references for clarity, colour and material hierarchy. No third-party logo, proprietary font, or claimed affiliation is used.

References consulted: Astryx navigation and elevation guidance; Hallmark app-screen and redesign guidance; Modern Web Guidance responsive-table, navigation and layout guides; and Unslop by Damir Sokolovsky, https://heydamir.design/unslop (CC BY 4.0). The 21st CLI was checked, but catalog access required a sign-in; no catalog component was retrieved or added. Astryx Core was unavailable, so this redesign preserves the project's existing primitives instead of migrating frameworks.

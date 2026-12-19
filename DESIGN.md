# FinTract

## Intent

FinTract helps people see where their money goes and decide what to do next. The public page should make that useful within a few seconds. The signed-in experience should make repeated, precise work feel easy.

## Visual direction

- Give the public page a wide, quiet landscape. Use layers of evergreen, grey-green mist and a warm sun behind a single centered headline. Keep the tree line clear of the text. Continue the landscape into the edges of the sample dashboard.
- Use the slanted three-stroke F mark beside the FinTract wordmark. Keep the mark visible in the top bar, app navigation and sign-in dialog.
- Reserve the italic display serif for a short phrase in a headline. Set the rest in DM Sans with a system sans fallback. Use tabular figures for amounts, charts and table columns.
- Give the app a pale neutral canvas, white panels, a narrow navigation rail and an emerald primary action. Dark mode uses charcoal green and mint text accents. Both modes share the same layout and reading order.

## Tokens

| Role | Day | Night |
| --- | --- | --- |
| Page | #f5f8f6 | #0c1815 |
| Surface | #ffffff | #14241f |
| Ink | #102f27 | #eff9f4 |
| Secondary text | #50675f | #b2c7be |
| Divider | #dfe8e3 | #2a4038 |
| Action | #07674f | #79e0b6 |
| Loss or destructive action | #b43544 | #ff919b |

Use 4 px spacing increments, 10 px radii for app controls, 18 px for panels and rounded capsule buttons on the public page. Reserve strong shadows for overlays and the preview. Use 1.75 px outline icons on a 24 px grid. Ensure a visible focus indicator and pair semantic colors with labels or symbols.

## Layout and behavior

1. Present sign-in and signup as separate actions. Make the demo easy to try. Mark fictional figures as examples and keep them out of account data.
2. Group the app sidebar by everyday tasks, planning and analysis. Keep an Add expense shortcut close to the current view. Let cards shrink, wrap controls and scroll wide tables inside their own containers.
3. Keep forms and tables quiet. Write amounts in rupees, use Indian digit grouping and label forecasts as estimates. Use plain language for notices and empty states.
4. Switch to a dismissible drawer below 961 px. At phone widths, stack the charts and keep both the sign-in form and action buttons within reach. Avoid page-level horizontal scrolling.

## Motion

Buttons respond immediately to press, then spring back gently with a short wash of light originating at the pointer. Keyboard activation starts at the center. Apply the same response to controls rendered after a data fetch. Never delay an action for motion. Keep animations below 450 ms. Under reduced motion, remove movement, chart animation and smooth scrolling. Keep color, focus and selection feedback.

## Review

Check the public page, dialog, demo, all dashboard views and mobile drawer in both themes. Exercise keyboard navigation, long amounts, empty data, chart resizing and repeated clicks. Verify that motion leaves no extra elements behind and never intercepts a click.

# 03. UI Design System

## 1. Exact Colour Palette

MediCue AI uses only the six approved colours defined in `src/app/globals.css`:

| Colour Name | Hex | CSS Token | Tailwind Class Prefix | Purpose |
|---|---|---|---|---|
| **Deep Medical Blue** | `#123B70` | `--color-medical-blue` | `medical-blue` | Top bar, primary buttons, active nav items, primary brand accents |
| **Red Alert** | `#E74750` | `--color-medical-red` | `medical-red` | Clinical alerts, validation errors, critical actions, AI brand accent |
| **Clinical White** | `#FFFFFF` | `--color-clinical-white` | `clinical-white` | Primary page surfaces, cards, inputs, tables, sidebar panel |
| **Ice Blue** | `#EAF1F8` | `--color-ice-blue` | `ice-blue` | Page backgrounds, subtle section fills, hover backgrounds, table headers |
| **Charcoal** | `#25364A` | `--color-charcoal` | `charcoal` | Main text, headings, labels, icon strokes |
| **Navy Grey** | `#DCE3EA` | `--color-navy-grey` | `navy-grey` | Borders, dividers, secondary button borders, input outlines |

## 2. Typography System

Configured via `next/font/google` in `src/app/layout.tsx`:

- **Manrope (`font-heading`)**: Page titles, card titles, modal titles, prominent section headings.
- **Inter (`font-sans`)**: Body copy, descriptions, button labels, form inputs, navigation links.
- **Roboto (`font-medical`)**: Medical metadata, scan specs, badges, uppercase table column headers, technical labels.

## 3. Button Specifications (`src/components/ui/Button.tsx`)

- **Variants**: `primary`, `secondary`, `outline`, `danger`, `ghost`.
- **Consistent Sizes**:
  - `sm`: height `36px` (`h-9`), padding `px-3`, `text-xs`
  - `md`: height `40px` (`h-10`), padding `px-4`, `text-sm`
  - `lg`: height `44px` (`h-11`), padding `px-6`, `text-sm`
- **Border Radius**: `rounded-md` (`6px`).
- **Required States**:
  - **Default**: Approved solid/surface colours with crisp border.
  - **Hover**: Subtle opacity/surface tint (`hover:bg-medical-blue/90`, `hover:bg-ice-blue`) preserving dimensions and text readability.
  - **Active**: Distinct pressed surface (`active:bg-medical-blue/80`, `active:bg-navy-grey/60`).
  - **Focus**: Visible 2px keyboard ring (`focus-visible:ring-2 focus-visible:ring-offset-2`).
  - **Disabled**: `opacity-50` with `pointer-events-none`.
  - **Loading (`isLoading`)**: Inline `Spinner`, optional `loadingText`, `aria-busy="true"`, and interaction disabled.

## 4. Form Input Specifications

Applies consistently across `Input.tsx`, `Textarea.tsx`, and `Select.tsx`:

- **Default**: `h-10` (for `Input`/`Select`), `bg-clinical-white`, `border-navy-grey`, `text-charcoal`, `rounded-md`.
- **Hover**: `hover:border-medical-blue/60`.
- **Focus**: `focus:border-medical-blue` with `focus:ring-2 focus:ring-medical-blue/20`.
- **Error**: `border-medical-red`, red alert message below field (`role="alert"`), `aria-invalid="true"`.
- **Disabled**: `bg-ice-blue`, `text-charcoal/50`, `cursor-not-allowed`.

## 5. Surfaces, Feedback & Data Components

- **Card (`Card.tsx`)**: Flat clinical surface (`border-navy-grey`, `rounded-lg`), `default` (`#FFFFFF`) or `muted` (`#EAF1F8`).
- **Badge (`Badge.tsx`)**: Roboto metadata tags (`info`, `alert`, `neutral`, `solid-primary`, `solid-alert`).
- **Alert (`Alert.tsx`)**: `info`, `alert`, and `neutral` banners for guidance and clinical disclaimers.
- **Table (`Table.tsx`)**: Responsive horizontal wrapper (`overflow-x-auto`), `bg-ice-blue` headers in `Roboto`, subtle row hover (`hover:bg-ice-blue/50`).
- **EmptyState (`EmptyState.tsx`)**: Clean placeholder for backend-pending lists with `TODO(backend)` note slot.
- **FileUploadZone (`FileUploadZone.tsx`)**: Drag-and-drop + browse zone with MIME type and size validation, error state, loading state, and `Retry` / `Remove` actions.
- **DropdownMenu (`DropdownMenu.tsx`)**: Opens only on trigger click; closes on item selection, outside click, or `Escape`.
- **Modal (`Modal.tsx`)**: Accessible dialog (`role="dialog"`, `aria-modal="true"`) supporting `Escape`, backdrop click, and explicit Close button.

## 6. Navigation & Responsive Rules

- **Top Header (`AppHeader.tsx`)**: `#123B70` bar (`h-16`) with menu icon toggle (`aria-expanded`), `BrandLogo` (`variant="dark"`), and role/user indicator.
- **Collapsible Sidebar (`CollapsibleSidebar.tsx`)**:
  - **Closed by default** on both desktop and mobile viewports.
  - Opens on menu button click and closes on second menu click, nav item click, drawer Close button, backdrop click, or `Escape`.
  - Fixed item height (`h-10`) so hover/active states never cause layout shift.
  - Active page highlighted in `bg-medical-blue text-clinical-white`; non-active items use `hover:bg-ice-blue hover:text-medical-blue`.
- **Responsive Breakpoints**: Single-column stacking on mobile (`< 640px`), 2-column layouts on `md`/`lg`, horizontal scroll wrapper on data tables, and `max-w-7xl` centered content container in `AppShell.tsx`.

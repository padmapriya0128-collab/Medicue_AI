# 02. Technology Stack

MediCue AI uses **strictly** the seven approved frontend technologies listed below (along with `@hookform/resolvers`, the official React Hook Form–Zod adapter approved for form schema binding).

| Technology | Installed Version | Purpose in MediCue AI |
|---|---|---|
| **React** | `19.3.1` | Building reusable UI components and interactive client interfaces |
| **Next.js** | `16.5.2` (App Router) | File-based routing (`src/app/`), layouts, metadata, and font loading (`next/font/google`) |
| **TypeScript** | `^5` (`strict: true`) | Static type safety across routes, components, schemas, and API contracts |
| **Tailwind CSS** | `4.3.3` (`@tailwindcss/turbopack`) | Clinical styling, layout spacing, responsive rules, and `@theme inline` design tokens |
| **React Hook Form** | `^7.93.0` | Controlled form state, submission handling, and field error binding |
| **Zod** | `^4.6.7` (`@hookform/resolvers ^7.0.21`) | Declarative validation schemas and structured validation error messages |
| **TanStack Query** | `^5.108.7` | Server-state fetching, caching, loading/error states, and backend integration hooks |

## Phase 1 Configuration Notes

- **Fonts**: Configured via `next/font/google` in `src/app/layout.tsx`:
  - `Manrope` (`--font-manrope`) → `--font-heading`
  - `Inter` (`--font-inter`) → `--font-sans`
  - `Roboto` (`--font-roboto`) → `--font-medical` / `--font-mono`
- **Approved Color Palette**: Configured as CSS custom properties and Tailwind `@theme inline` tokens in `src/app/globals.css`:
  - Deep Medical Blue: `#123B70` (`--color-medical-blue`)
  - Red Alert: `#E74750` (`--color-medical-red`)
  - Clinical White: `#FFFFFF` (`--color-clinical-white`)
  - Ice Blue: `#EAF1F8` (`--color-ice-blue`)
  - Charcoal: `#25364A` (`--color-charcoal`)
  - Navy Grey: `#DCE3EA` (`--color-navy-grey`)
- **HTTP Requests**: Uses native browser `fetch` inside `src/lib/api/client.ts` (no Axios or third-party HTTP libraries).

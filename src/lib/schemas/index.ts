import { z } from "zod";

/**
 * Shared baseline Zod primitives prepared for Phase 3+ form schemas.
 */
export const nonEmptyStringSchema = z.string().trim().min(1, "Required field");

const viteEnv = (
  import.meta as ImportMeta & { env?: Record<string, string | undefined> }
).env;

/**
 * Controlled temporary Demo/Guest Mode flag.
 * Set VITE_DEMO_MODE=false to restore manual Sign In / Google OAuth entry points.
 */
export const DEMO_GUEST_MODE = viteEnv?.VITE_DEMO_MODE !== 'false';
